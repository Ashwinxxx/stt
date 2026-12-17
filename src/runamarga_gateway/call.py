"""One phone call through the gateway.

Every 20 ms (one clock for both directions, so the echo reference is exactly what the caller hears):
  caller frame from the jitter buffer (or a concealment frame) + the agent frame being played  -> STT (ref=1)
  the agent frame (mock TTS)                                                                     -> adapter, encoded
STT events drive the brain through the Dialog API (docs/DIALOG_API.md):
  final_candidate -> turn at once: the speculative reply and its speech (mock TTS) are prepared, never played
  candidate_cancelled / turn_discarded / an empty final -> cancel: the prepared reply is dropped
  end_of_turn + final (final alone if the STT runs without candidates) -> commit -> the prepared speech plays (or
  the brain's fresh reply if the final text differs); only now are actions recorded (end_call / handoff -> hang up).
  A `joined` final repeats turns already committed: no second commit. The service sends end_of_turn and final back
  to back (one decode), so the commit waits for the final text rather than committing the candidate's words on
  end_of_turn alone.
Acknowledgement: on final_candidate the brain is asked `ack_check` beside the running turn (rules only, ~2 ms). A
recorded clip (clips.py) plays when `ack_ok` says yes, ACK_WAIT_S after the candidate, if by then the reply is not being
played, the line is free, the caller has not gone on, and the agent's last sound was not a clip. reply_end `ack` false
(the later answer) also forbids it; it decides alone when the brain gives no ack_ok. The clip says "sir" / "madam" only
when that same answer carries `hon`: the gateway never guesses one, remembers one or reads one out of the reply text.
candidate_cancelled / turn_discarded (the caller went on) stop it like a barge-in. The full reply still plays only on
commit, after the clip. `ack_skip_prepared`: also no clip when the reply is prepared (it still waits for the turn's end).
Early commit: when the brain's speculative reply says `commit_early` (it awaited a specific answer and the candidate
gives exactly that, complete and sure), the gateway commits at the candidate and plays the prepared reply at once
(no ack, no 450 ms wait); that turn's later end_of_turn / final are ignored. If the caller goes on
(candidate_cancelled), the reply stops like a barge-in and the rest of the utterance is a new turn (`u<n>.<part>`,
its text without the words already committed).
Barge-in: the caller starts speaking (speech_start) while the agent plays -> playback stops, the adapter's buffered
audio is cleared ("clear"), agent_speaking off.
STT events never wait for the brain: candidates and commits go through one queue (one brain call at a time, in
order), while barge-in and cancel act at once. A cancelled candidate that is still queued is never sent; one whose
brain call is running has its result ignored (no reply, no ack, no early commit). A reply that becomes ready after
the caller has started to speak again is not played (the barge-in it would have been), unless that speech turns out
to be no words (turn_discarded, an empty final): then it is played after all.
Silence after a refusal or deletion confirmation (DIALOG_API.md): once a committed reply with the segment
`refusal_confirm` or `delete_confirm` has been played, `refusal_silence_s` without speech -> an empty turn and its
commit; the brain answers with the closing and end_call (do_not_call / data_deletion_request). Speech stops the timer;
a turn that turns out to hold no words starts it again.
Disclosure: the caller may interrupt it; `spoken` tells the brain how much was heard (whole clauses), and the brain repeats
a short one before it collects anything. No clip in a call until a disclosure (or consent notice) has been heard to its end; none
before the fixed answers and deletion sentences (NO_CLIP_BEFORE) either, whatever the brain's `ack` says.
Deletion request and do-not-call: logged (`on_action`), also when they come as the answer to `end`; `data_deletion_request`
ends the call and counts as do-not-call. The gateway deletes nothing.
Hindi (reply_end `lang`): the reply needs a voice of that language; without one it is not said, and the caller is handed
off at once (logged).
Spoken: a reply is played clause by clause (speech.py). After each committed reply the brain gets `spoken`: the whole
clauses that were played (all, some at a barge-in or a hang-up, none when it was not played), before its next `turn`.
Abort: with `abort_message` set (the brain's message, configs/gateway.yaml `brain_abort`), cancelling a candidate whose
`turn` is still running also sends that message at once, beside the queue, so that the next candidate need not wait.
`timeline` keeps, per turn, the wall-clock times of candidate, ack_ok, clip, final, commit, brain reply and first agent
audio, and the brain's milliseconds per message.
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import time
from collections import deque
from dataclasses import asdict, dataclass, field

import numpy as np

from runamarga_gateway.clips import HONORIFICS, LANGS, ClipBank, Rotation
from runamarga_gateway.codecs import FRAME, get_codec
from runamarga_gateway.jitter import JitterBuffer
from runamarga_gateway.mock_tts import MockTTS
from runamarga_gateway.speech import Speech, speak

STT_FIELDS = ("text", "lang", "lang_confidence", "lang_shares", "other_script", "confidence", "low_confidence_words")
ACK_WAIT_S = 0.15                        # after the candidate: a clip only if the reply is not there by then
CONFIRMS = frozenset({"refusal_confirm", "delete_confirm"})   # reply segments whose silence ends the call
REFUSAL_SILENCE_S = 6.0                  # silence after it was played: an empty turn ends the call
UTTERANCE_MAX_S = 10.0                   # an utterance has ended by then (STT: 8 s cut), even if no event says so
HANGUP_ACTIONS = ("end_call", "handoff", "schedule_callback", "screening_result", "data_deletion_request")
DELETION = "data_deletion_request"
DO_NOT_CALL = ("do_not_call", DELETION)  # end_call reasons (and the action) after which nobody calls again
DISCLOSURE = frozenset({"disclosure", "consent"})
# no clip before these, also if the brain's ack said yes (its own list is in Runamarga-LLM dialog.py)
NO_CLIP_BEFORE = DISCLOSURE | CONFIRMS | {"delete_recorded", "answer_ai", "answer_approval", "answer_duration",
                                          "refusal_closing", "do_not_call", "not_interested", "consent_refused",
                                          "handoff", "handoff_language"}


def discloses(segments) -> bool:
    """Does a reply hold the disclosure (the first, long one or a short repetition) or the consent notice?"""
    return any(s in DISCLOSURE or s.startswith("disclosure") for s in segments)


def lead_honorific(v) -> str | None:
    """sir / madam from the lead data; anything else is unknown (never guessed)."""
    v = v.strip().lower() if isinstance(v, str) else None
    return v if v in HONORIFICS else None


@dataclass
class CallMeta:
    call_id: str
    codec: str = "ulaw"
    consent: str = "unknown"          # given / unknown / refused (Dialog API `start`)
    ai_disclosed: bool = False
    synthetic: bool = False           # test call: never recorded as a real call
    lang: str | None = None
    transport: str = ""
    honorific: str | None = None      # sir / madam from the lead data (Dialog API `start`); else unknown
    direction: str = ""               # outbound / inbound (unknown: "")
    has_number: bool = False          # a number came with the call (number_hash None: it could not be read or hashed)
    number_hash: str | None = None    # the customer's number, hashed when it came in (suppression.py); never the number


@dataclass
class Turn:
    utterance: int
    part: int = 0                              # > 0: speech that went on after an early commit (a new turn)
    early_commit: bool = False
    interrupted: bool = False                  # the caller went on after the early commit
    speech_start_at: float | None = None
    candidate_at: float | None = None
    cand_stt_latency_ms: float | None = None   # the STT's own candidate latency (from its end of speech)
    speculative_reply_at: float | None = None
    ack_ok_at: float | None = None             # the brain's answer to ack_check
    ack_ok: bool | None = None                 # None: no answer (an older brain, an error)
    ack_reason: str | None = None              # why not, as the brain says it
    ack_skipped: str | None = None             # why no clip was played (the keys of CallSession.acks)
    clip: str | None = None                    # id and words of the clip (PLACEHOLDER-... : a tone)
    clip_text: str | None = None
    ack_audio_at: float | None = None          # first acknowledgement frame sent to the phone
    clip_stopped_at: float | None = None       # the caller went on
    cancelled: int = 0
    end_of_turn_at: float | None = None
    final_at: float | None = None
    commit_at: float | None = None             # `commit` sent to the brain (early or not)
    reply_at: float | None = None
    first_audio_at: float | None = None
    stt_latency_ms: float | None = None
    eot_latency_ms: float | None = None
    ack_check_ms: float | None = None          # the brain's own time per message
    turn_wait_ms: float | None = None          # candidate -> the brain starts on it (it waited for an earlier call)
    turn_ms: float | None = None
    commit_ms: float | None = None
    spoken: str | None = None                  # all / part / nothing of the reply was played
    no_voice: str | None = None                # the language the TTS has no voice for: nothing was said
    reply: str = ""
    spec_used: bool = False                     # the committed reply was the speculative one (speech prepared)
    actions: list = field(default_factory=list)


@dataclass
class Candidate:
    """One final_candidate on its way through the brain."""
    turn: Turn
    tid: str
    fields: dict
    seq: int                                   # speech_seq when it came: changed = the caller has started again
    dropped: bool = False                      # cancelled or replaced: its result is ignored
    sent: bool = False                         # its `turn` is with the brain (or done)
    running: bool = False                      # ... and not answered yet
    attempt: int = 1                           # counts the candidates of one turn_id
    at: float = 0.0                            # loop time
    reply_ack: bool | None = None              # reply_end.ack, when the turn has been answered
    hon: str | None = None                     # reply_end.hon
    over: bool = False                         # cancelled, committed or replaced: no clip any more
    answered: asyncio.Event = field(default_factory=asyncio.Event)


@dataclass
class Playing:
    """A committed reply on the line."""
    speech: Speech
    tid: str | None                            # None: nothing to report
    turn: Turn | None
    fed: int = 0                               # clauses handed to the line
    sent: int = 0                              # frames sent to the phone


class CallSession:
    def __init__(self, meta: CallMeta, stt, brain, send_audio, send_clear=None, hangup=None, tts: MockTTS | None = None,
                 depth_frames: int = 3, tick_s: float = 0.02, refusal_silence_s: float = REFUSAL_SILENCE_S,
                 clips: ClipBank | None = None, ack_wait_s: float = ACK_WAIT_S, ack_skip_prepared: bool = False,
                 abort_message: str | None = None, on_action=None):
        self.meta, self.stt, self.brain, self.tts = meta, stt, brain, tts or MockTTS()
        self.send_audio, self.send_clear, self.hangup_cb = send_audio, send_clear, hangup
        self.decode, self.encode = get_codec(meta.codec)
        self.jb = JitterBuffer(depth_frames)
        self.tick = tick_s
        self.out: deque[np.ndarray] = deque()
        self.playing = False
        self.speaking: deque[Playing] = deque()    # committed replies being played, in order
        self.turns: dict[int, Turn] = {}
        self.spec: dict[str, dict] = {}            # turn_id -> speculative reply {text, speech}: prepared, never played
        self.spec_stats = {"replies": 0, "cancelled": 0, "used": 0, "replaced": 0, "ignored": 0, "unplayed": 0}
        self.cands: dict[str, Candidate] = {}      # turn_id -> the candidate queued, running or ready
        self.jobs: asyncio.Queue = asyncio.Queue()  # (coroutine function, args): brain work, one at a time, in order
        self.final_seen: set = set()               # (utterance, part) whose final has come
        self.speech_seq = 0                        # utterances started, without those that turned out to be noise
        self.speech_counted: set = set()
        self.held: tuple | None = None             # (turn, speech, seq, tid, brain told): not played, the caller spoke
        self.last_lang: str | None = None          # of the last final (the empty turn keeps the caller's language)
        self.refusal_silence_s = refusal_silence_s
        self.refusal_open = False                  # the last committed reply asked to stop calling / to delete the data
        self.disclosed = False                     # a disclosure has been heard to its end (or there is none)
        self.disclosing: set[str] = set()          # turn_ids of the replies that hold one
        self.on_action = on_action                 # called with {call_id, name, args, ...} of compliance actions
        self.do_not_call = False
        self.data_deletion: dict | None = None     # {confirmed}
        self.refused: str | None = None            # why the call was not allowed (suppression list); it never started
        self.refusal_timer = None
        self.refusal_timeouts = 0
        self.clips = Rotation(clips or ClipBank.placeholders())
        self.ack_wait_s, self.ack_skip_prepared = ack_wait_s, ack_skip_prepared
        self.acks = {"played": 0, "stopped": 0, "not_allowed": 0, "twice": 0, "busy": 0, "ready": 0, "cancelled": 0}
        self.ack_tasks: set[asyncio.Task] = set()
        self.attempts: dict[str, int] = {}
        self.abort_message = abort_message or None
        self.aborts = 0
        self.silence_running: str | None = None    # turn_id of the empty turn the brain is deciding
        self.spoken = {"all": 0, "part": 0, "nothing": 0}
        self.ack_left = 0                          # acknowledgement frames at the front of `out`
        self.ack_turn: Turn | None = None
        self.last_played = "reply"                 # "ack" | "reply": never two acks in a row
        self.part: dict[int, int] = {}            # utterance -> current part (after early commits)
        self.done_words: dict[int, int] = {}      # utterance -> words already committed early
        self.early_done: set = set()               # (utterance, part) committed at the candidate
        self.early_stats = {"committed": 0, "resumed": 0}
        self.log: list[dict] = []
        self.barge_ins: list[float] = []
        self.actions: list[dict] = []
        self.hangup_after_play = False
        self.done = asyncio.Event()
        self.started_at = time.time()
        self.tasks: list[asyncio.Task] = []
        self.inbound_frames = 0
        self.outbound_frames = 0
        # the brain (rules, LLM jobs) runs on its own thread, one per call: the 20 ms audio clock and the STT events
        # never wait for it; one worker keeps the order of turn / cancel / commit
        self._bx = ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"brain-{meta.call_id}")
        # ack_check and abort go past that queue: they only read, or stop, what is being decided
        self._fast = ThreadPoolExecutor(max_workers=2, thread_name_prefix=f"brain-fast-{meta.call_id}")
        self.brain_ms: dict[str, list[float]] = {}  # message type -> milliseconds of each brain call

    # ------------------------------------------------------------------ life cycle
    async def start(self) -> None:
        await self.stt.open(self.meta)
        self.tasks = [asyncio.create_task(self._events()), asyncio.create_task(self._clock()),
                      asyncio.create_task(self._work())]
        hon = lead_honorific(self.meta.honorific)
        out = await self._brain({"type": "start", "call_id": self.meta.call_id, "consent": self.meta.consent,
                                 "ai_disclosed": self.meta.ai_disclosed, "lang": self.meta.lang,
                                 "synthetic": self.meta.synthetic, **({"honorific": hon} if hon else {})})
        self._note("brain", out)
        text, end = self._reply(out)
        segments = set(end.get("segments") or ())
        self.refusal_open = bool(CONFIRMS & segments)   # a reloaded call
        if text and discloses(segments):
            self.disclosing.add("start")
        else:
            self.disclosed = True
        for a in (o for o in out if o["type"] == "action"):
            self._action(a)
        if text:
            await self._play(self._speech(text, end), None, "start")

    def push(self, seq: int, payload: bytes) -> None:
        """Caller audio from the adapter: one or more 20 ms frames of encoded audio starting at frame `seq`."""
        x = self.decode(payload)
        for i in range(0, len(x) - FRAME + 1, FRAME):
            self.jb.push(seq + i // FRAME, x[i:i + FRAME])
            self.inbound_frames += 1

    async def stop(self, reason: str = "caller_hung_up") -> None:
        if self.done.is_set():
            return
        self.done.set()
        self._refusal_off()
        for c in list(self.cands.values()):
            self._abort(c)
        self._stop_replies()                    # what the caller heard of a reply that was cut by the hang-up
        self._held_not_heard()
        self._bx.submit(self._end, reason)
        self._bx.shutdown(wait=False)
        self._fast.shutdown(wait=False)
        me = asyncio.current_task()
        for t in [*self.tasks, *self.ack_tasks]:
            if t is not me:                     # the agent hung up from one of these: it must still close the STT
                t.cancel()
        try:
            await self.stt.close()
        except Exception:  # noqa: BLE001
            pass
        self.log.append({"at": time.time(), "kind": "end", "reason": reason})

    def _end(self, reason: str) -> None:
        """On the brain's thread: `end`, and what it answers (a deletion request the caller hung up on)."""
        try:
            for o in self._handle({"type": "end", "reason": reason}):
                if o.get("type") == "action":
                    self._action(o)
        except Exception as e:  # noqa: BLE001
            self._note("error", {"in": "end", "error": type(e).__name__})

    # ------------------------------------------------------------------ audio clock
    async def _clock(self) -> None:
        loop = asyncio.get_running_loop()
        nxt = loop.time()
        silence = np.zeros(FRAME, dtype=np.float32)
        while not self.done.is_set():
            mic = self.jb.pop()
            ref = None
            if self.out:
                ref = self.out.popleft()
                if self.ack_left:
                    self.ack_left -= 1
                    if self.ack_turn is not None and self.ack_turn.ack_audio_at is None:
                        self.ack_turn.ack_audio_at = time.time()
                elif self.speaking:
                    p = self.speaking[0]
                    p.sent += 1
                    if p.turn is not None and p.turn.first_audio_at is None:
                        p.turn.first_audio_at = time.time()
                await self.send_audio(self.encode(ref))
                self.outbound_frames += 1
            if self.playing and not self.out:
                self.ack_left = 0
                self._replies_played()
                if not self.speaking:           # else a streaming TTS is behind: a gap, not the end
                    await self._stopped_playing()
                    if self.done.is_set():      # that hung up
                        return
            await self.stt.send(mic if mic is not None else silence, ref if ref is not None else silence)
            for _ in range(self.jb.behind()):       # late audio (a slow start, a stall): the STT takes it faster
                late = self.jb.pop()
                if late is not None:
                    self.jb.stats["caught_up"] += 1
                    await self.stt.send(late, silence)
            nxt += self.tick
            delay = nxt - loop.time()
            if delay > 0:
                await asyncio.sleep(delay)
            elif delay < -0.2:                      # far behind (debugger, overload): resync, don't burst
                nxt = loop.time()

    async def _play(self, speech: Speech, turn: Turn | None, tid: str | None) -> None:
        speech.on_change = self._feed
        self.speaking.append(Playing(speech, tid, turn))
        self.last_played = "reply"
        self._feed()
        if not self.playing:
            self.playing = True
            await self.stt.control({"type": "agent_speaking", "on": True})

    def _feed(self) -> None:
        """Clauses to the line, replies one after the other; a reply still being synthesized holds back the next one."""
        for p in self.speaking:
            for c in p.speech.clauses[p.fed:]:
                self.out.extend(c.frames)
                p.fed += 1
            if not p.speech.closed:
                return

    def _replies_played(self) -> None:
        while self.speaking and self.speaking[0].speech.closed:
            p = self.speaking.popleft()
            self._report_spoken(p.tid, p.speech, p.sent, p.turn)

    def _stop_replies(self) -> None:
        """The line is cut: nothing of the replies on it is played any more."""
        self.out.clear()
        self.ack_left = 0
        while self.speaking:
            p = self.speaking.popleft()
            p.speech.cancel()
            self._report_spoken(p.tid, p.speech, p.sent, p.turn)

    def _report_spoken(self, tid: str | None, speech: Speech, sent: int, turn: Turn | None) -> None:
        """Tell the brain what the caller heard of a committed reply (in order: before its next `turn`)."""
        heard = speech.heard(sent)
        all_of_it = bool(heard) and " ".join(heard) == " ".join(speech.text.split())
        what = "all" if all_of_it else "part" if heard else "nothing"
        if all_of_it and tid in self.disclosing:
            self.disclosed = True
        self.spoken[what] += 1
        if turn is not None:
            turn.spoken = what
        if tid is not None:
            try:
                self._bx.submit(self._handle, {"type": "spoken", "turn_id": tid, "complete": all_of_it,
                                               "text": speech.text if all_of_it else " ".join(heard)})
            except RuntimeError:                    # the call is over
                pass

    async def _stopped_playing(self) -> None:
        self.playing = False
        await self.stt.control({"type": "agent_speaking", "on": False})
        if self.hangup_after_play:
            if self.hangup_cb:
                await self.hangup_cb()
            await self.stop("agent_ended")
        else:
            self._refusal_wait()                # the confirmation has been said: the silence counts from here

    async def _barge_in(self) -> None:
        if self.ack_left:
            self.acks["stopped"] += 1
            if self.ack_turn is not None:
                self.ack_turn.clip_stopped_at = time.time()
        self._stop_replies()
        self.playing = False                    # before anything is awaited: the clock must not end the playback too
        self.barge_ins.append(time.time())
        if self.send_clear:
            await self.send_clear()
        await self._stopped_playing()

    # ------------------------------------------------------------------ STT events -> brain
    def _call(self, msg: dict) -> tuple[list[dict], float]:
        t0 = time.perf_counter()
        try:
            out = self.brain.handle(msg)
        finally:
            ms = (time.perf_counter() - t0) * 1000
            self.brain_ms.setdefault(msg["type"], []).append(ms)
        return out, round(ms, 1)

    def _handle(self, msg: dict) -> list[dict]:
        return self._call(msg)[0]

    async def _brain_ms(self, msg: dict) -> tuple[list[dict], float]:
        """The brain off the event loop (its thread); the audio clock keeps its 20 ms while it works."""
        return await asyncio.get_running_loop().run_in_executor(self._bx, self._call, msg)

    async def _brain(self, msg: dict) -> list[dict]:
        return (await self._brain_ms(msg))[0]

    def _turn(self, ev: dict) -> Turn:
        u = int(ev.get("utterance", 0))
        p = self.part.get(u, 0)
        return self.turns.setdefault(u if p == 0 else (u, p), Turn(u, part=p))

    @staticmethod
    def _tid(t: Turn) -> str:
        return f"u{t.utterance}" if t.part == 0 else f"u{t.utterance}.{t.part}"

    def _fields(self, ev: dict) -> dict:
        """The STT fields for the brain; after an early commit, without the words already committed."""
        f = {k: ev[k] for k in STT_FIELDS if k in ev}
        n = self.done_words.get(int(ev.get("utterance", 0)), 0)
        if n and "text" in f:
            f["text"] = " ".join((f["text"] or "").split()[n:])
        return f

    def _note(self, kind: str, payload) -> None:
        self.log.append({"at": time.time(), "kind": kind, "data": payload})

    @staticmethod
    def _reply(out: list[dict]) -> tuple[str, dict]:
        """(the reply's text, its reply_end) of a brain answer."""
        return " ".join(o["text"] for o in out if o["type"] == "reply_delta"), \
            next((o for o in out if o["type"] == "reply_end"), {})

    # ------------------------------------------------------------------ brain work, in order
    def _job(self, fn, *args) -> None:
        self.jobs.put_nowait((fn, args))

    async def _work(self) -> None:
        while not self.done.is_set():
            fn, args = await self.jobs.get()
            try:
                await fn(*args)
            except Exception as e:  # noqa: BLE001  one failed brain call must not leave the call without a brain
                if self.done.is_set():
                    return
                self._note("error", {"in": fn.__name__, "error": type(e).__name__})
                self._refusal_wait()                # an open refusal confirmation never stays open because of it

    async def _events(self) -> None:
        """The STT's events. Nothing here waits for the brain: its work is queued (_job)."""
        async for ev in self.stt.events():
            kind = ev.get("type")
            now = time.time()
            if kind not in ("partial",):
                self._note("stt", {k: v for k, v in ev.items() if k not in ("slots",)})
            if kind == "speech_start":
                t = self._turn(ev)
                t.speech_start_at = now
                self.speech_seq += 1
                self.speech_counted.add(t.utterance)
                if self.silence_running is not None:
                    self._send_abort(self.silence_running, None)    # an ordinary turn after all
                if self._on_the_line():
                    await self._barge_in()
                self._refusal_wait(speaking=True)
            elif kind == "final_candidate":
                t = self._turn(ev)
                if (t.utterance, t.part) in self.early_done:
                    continue
                f = self._fields(ev)
                if not (f.get("text") or "").strip():
                    continue
                t.candidate_at, t.cand_stt_latency_ms = now, ev.get("stt_latency_ms")
                tid = self._tid(t)
                old = self.cands.get(tid)
                if old is not None:
                    self._abort(old)
                    old.dropped = old.over = True
                n = self.attempts[tid] = self.attempts.get(tid, 0) + 1
                c = self.cands[tid] = Candidate(t, tid, f, self.speech_seq, attempt=n,
                                                at=asyncio.get_running_loop().time())
                self._job(self._speculate, c)
                task = asyncio.create_task(self._ack(c))
                self.ack_tasks.add(task)
                task.add_done_callback(self.ack_tasks.discard)
                self._refusal_wait(speaking=True)
            elif kind in ("candidate_cancelled", "turn_discarded"):
                t = self._turn(ev)
                if (t.utterance, t.part) in self.early_done:   # the caller went on after an early commit
                    self.early_stats["resumed"] += 1
                    t.interrupted = True            # its reply, if not ready yet, is not played
                    if self._on_the_line():
                        await self._barge_in()
                    self.part[t.utterance] = t.part + 1      # the rest of the utterance is a new turn
                else:
                    t.cancelled += 1
                    self._cancel(self._tid(t))
                    if self.ack_left:               # the caller went on: stop the acknowledgement (barge-in)
                        await self._barge_in()
                if kind == "turn_discarded":
                    await self._noise(t)
                self._refusal_wait(speaking=kind == "candidate_cancelled")
            elif kind == "end_of_turn":
                t = self._turn(ev)
                if (t.utterance, t.part) in self.early_done:
                    continue
                t.end_of_turn_at, t.eot_latency_ms = now, ev.get("eot_latency_ms")
            elif kind == "final" and not ev.get("joined"):   # a joined final repeats committed turns
                t = self._turn(ev)
                if (t.utterance, t.part) in self.early_done:  # an early-committed turn: already done
                    continue
                t.final_at, t.stt_latency_ms = now, ev.get("stt_latency_ms")
                self.final_seen.add((t.utterance, t.part))
                f, tid = self._fields(ev), self._tid(t)
                if not (f.get("text") or "").strip():
                    self._cancel(tid)
                    await self._noise(t)
                    self._refusal_wait()
                    continue
                self.last_lang = f.get("lang") or self.last_lang
                self._refusal_off()                 # an ordinary answer: the brain decides
                c = self.cands.get(tid)
                if c is not None and (f.get("text") or "") != (c.fields.get("text") or ""):
                    c.over = True                   # ack_ok was about other words
                self._drop_held()
                self._job(self._commit, t, tid, f, self.speech_seq)

    async def _noise(self, t: Turn) -> None:
        """An utterance without words: as if it had not started. A reply held back because of it is played."""
        if t.utterance in self.speech_counted:
            self.speech_counted.discard(t.utterance)
            self.speech_seq -= 1
        if self.held is not None and self.held[2] == self.speech_seq:
            turn, speech, _, tid, _ = self.held
            self.held = None
            self.spec_stats["unplayed"] -= 1
            await self._play(speech, turn, tid)

    def _held_not_heard(self) -> None:
        """Before the caller's next words go to the brain: it must know that the held reply has not been heard."""
        if self.held is not None and not self.held[4]:
            turn, speech, seq, tid, _ = self.held
            self._report_spoken(tid, speech, 0, turn)
            self.held = (turn, speech, seq, tid, True)

    def _drop_held(self) -> None:
        if self.held is not None:
            self._held_not_heard()
            self.held[1].cancel()
            self.held = None

    async def _speculate(self, c: Candidate) -> None:
        t = c.turn
        if c.dropped:                               # cancelled while it was queued: the brain never sees it
            self.spec_stats["ignored"] += 1
            c.answered.set()
            return
        self._held_not_heard()
        c.sent = c.running = True
        t.turn_wait_ms = round((asyncio.get_running_loop().time() - c.at) * 1000, 1)
        msg = {"type": "turn", "turn_id": c.tid, **c.fields, **({"attempt": c.attempt} if self.abort_message else {})}
        try:
            out, t.turn_ms = await self._brain_ms(msg)
        except Exception:
            c.over = True
            c.answered.set()
            raise
        finally:
            c.running = False
        if c.dropped:                               # cancelled while the brain worked on it
            self.spec_stats["ignored"] += 1
            c.answered.set()
            return
        self._note("brain", out)
        text, end = self._reply(out)
        self.spec[c.tid] = {"text": text, "speech": self._speech(text, end), "segments": end.get("segments") or (),
                            "lang": end.get("lang")}
        self.spec_stats["replies"] += 1
        t.speculative_reply_at = time.time()
        c.reply_ack, c.hon = bool(text) and bool(end.get("ack")), end.get("hon")
        if NO_CLIP_BEFORE & set(end.get("segments") or ()) or discloses(end.get("segments") or ()):
            c.reply_ack = False
        key = (t.utterance, t.part)
        early = bool(end.get("commit_early")) and key not in self.final_seen   # a complete, sure answer to what was asked
        c.over = c.over or early
        c.answered.set()
        if early:
            t.early_commit = True
            self.early_done.add(key)                # before the brain call: a cancel from here on is "the caller went on"
            self.early_stats["committed"] += 1
            self.done_words[t.utterance] = self.done_words.get(t.utterance, 0) + len(c.fields["text"].split())
            await self._commit(t, c.tid, c.fields, c.seq)

    # ------------------------------------------------------------------ acknowledgement clip
    async def _ack_ok(self, c: Candidate) -> dict | None:
        """The brain's ack_ok for this candidate, from its rules, beside a running `turn`. None: no usable answer."""
        try:
            out, ms = await asyncio.get_running_loop().run_in_executor(
                self._fast, self._call, {"type": "ack_check", "turn_id": c.tid, **c.fields})
        except Exception as e:  # noqa: BLE001  the reply_end decides instead
            if not self.done.is_set():
                self._note("error", {"in": "ack_check", "error": type(e).__name__})
            return None
        ans = next((o for o in out if o.get("type") == "ack_ok" and o.get("turn_id") == c.tid), None)
        if ans is not None and not c.dropped:
            t = c.turn
            t.ack_ok_at, t.ack_ok, t.ack_reason, t.ack_check_ms = time.time(), ans.get("ok") is True, ans.get("reason"), ms
        return ans

    async def _ack(self, c: Candidate) -> None:
        ans = await self._ack_ok(c)
        await asyncio.sleep(max(0.0, c.at + self.ack_wait_s - asyncio.get_running_loop().time()))
        if ans is None:
            await c.answered.wait()                 # no ack_ok from this brain: the older, later form of the answer
        if self.done.is_set():
            return
        allowed = c.reply_ack is not False and (ans.get("ok") is True if ans is not None else c.reply_ack is True)
        t = c.turn
        # ready: the reply plays at the next tick, so a clip would only be in its way
        ready = c.tid in self.spec and (self.ack_skip_prepared or (t.utterance, t.part) in self.final_seen)
        why = ("cancelled" if c.dropped else "not_allowed" if not allowed or not self.disclosed else "ready" if c.over or ready else
               "twice" if self.last_played == "ack" else
               "busy" if self.out or self.speaking or c.seq != self.speech_seq else None)
        if why:
            self.acks[why] += 1
            t.ack_skipped = why
            return
        lang = ans.get("lang") if ans is not None and ans.get("lang") in LANGS else \
            "en" if c.fields.get("lang") == "en" else "kn"
        clip = self.clips.next(lang, ans.get("hon") if ans is not None else c.hon)
        self.acks["played"] += 1
        t.ack_skipped, t.clip, t.clip_text = None, clip.id, clip.text
        self.out.extend(clip.frames)
        self.ack_left, self.ack_turn, self.last_played = len(clip.frames), t, "ack"
        if not self.playing:
            self.playing = True
            await self.stt.control({"type": "agent_speaking", "on": True})

    # ------------------------------------------------------------------ cancel, abort, commit
    def _cancel(self, tid: str) -> None:
        """At once on this side; the brain gets its `cancel` in order, after a `turn` that is still running (and its
        abort message at once, when it has one)."""
        c = self.cands.pop(tid, None)
        if c is None:
            return
        self._abort(c)
        c.dropped = c.over = True
        spec = self.spec.pop(tid, None)
        if spec is not None:
            spec["speech"].cancel()
        self.spec_stats["cancelled"] += 1
        if c.sent:
            self._bx.submit(self._handle, {"type": "cancel", "turn_id": tid})   # not awaited

    def _abort(self, c: Candidate) -> None:
        if c.running and not c.dropped:
            self._send_abort(c.tid, c.attempt)

    def _send_abort(self, tid: str, attempt: int | None) -> None:
        """Stop the brain's work on a `turn` now. Only with a brain that has such a message; never for a commit."""
        if self.abort_message is None:
            return
        self.aborts += 1
        msg = {"type": self.abort_message, "turn_id": tid, **({"attempt": attempt} if attempt is not None else {})}

        def send():
            try:
                self._handle(msg)
            except Exception as e:  # noqa: BLE001  the cancel that follows does the same, later
                self._note("error", {"in": "abort", "error": type(e).__name__})
        self._fast.submit(send)

    async def _commit(self, t: Turn, tid: str, f: dict, seq: int) -> None:
        """Commit a turn and play its reply. seq: speech_seq at the turn's end; changed = the caller speaks again."""
        self._held_not_heard()
        t.commit_at = time.time()
        out, t.commit_ms = await self._brain_ms({"type": "commit", "turn_id": tid, **f})
        self._note("brain", out)
        c = self.cands.pop(tid, None)
        if c is not None:
            c.over = True                           # the reply plays now: no clip any more
        fresh, end = self._reply(out)
        spec = self.spec.pop(tid, None)
        if fresh:                                   # the final differs: the new reply replaces the speculative one
            reply, speech, segments, lang = fresh, self._speech(fresh, end), end.get("segments") or (), end.get("lang")
            self.spec_stats["replaced"] += spec is not None
            if spec is not None:
                spec["speech"].cancel()
        else:
            reply, speech, segments, lang = (spec["text"], spec["speech"], spec["segments"], spec["lang"]) if spec else \
                ("", Speech(""), (), None)
            t.spec_used = spec is not None and bool(reply)
            self.spec_stats["used"] += t.spec_used
        t.reply, t.reply_at = reply, time.time()
        t.actions = [{k: v for k, v in o.items() if k != "type"} for o in out if o["type"] == "action"]
        no_voice = bool(reply) and not self._voice(lang)
        if no_voice:                                # it cannot be said: a person takes over at once
            t.no_voice = lang
            self._note("no_voice", {"lang": lang})
            if not any(a.get("name") == "handoff" for a in t.actions):
                t.actions.append({"name": "handoff", "args": {"reason": f"no_voice:{lang}"}})
            self._log_action({"name": "no_voice", "args": {"lang": lang}})
        for a in t.actions:
            self._action(a)
        if any(a.get("name") in HANGUP_ACTIONS for a in t.actions):
            self.hangup_after_play = True
        self._refusal_off()
        self._drop_held()
        if reply and discloses(segments):           # said again: the first one was not heard to its end
            self.disclosing.add(tid)
        self.refusal_open = bool(CONFIRMS & set(segments))
        spoke = t.interrupted or seq != self.speech_seq     # the caller spoke before the reply was ready
        if reply and not spoke and not no_voice:
            await self._play(speech, t, tid)
            return
        if reply and no_voice:
            self._report_spoken(tid, Speech(reply), 0, t)
        elif reply:
            self.spec_stats["unplayed"] += 1
            if not t.interrupted and not self.hangup_after_play:
                self.held = (t, speech, seq, tid, False)   # played after all if the new speech turns out to be noise
            else:
                speech.cancel()
                self._report_spoken(tid, speech, 0, t)
        if self.hangup_after_play:
            await self._stopped_playing()
        else:
            self._refusal_wait(speaking=spoke)

    # ------------------------------------------------------------------ voices, compliance actions
    def _voice(self, lang) -> bool:
        return not lang or lang in getattr(self.tts, "langs", LANGS)

    def _speech(self, text: str, end: dict) -> Speech:
        """The reply's speech; nothing in a language the TTS has no voice for."""
        lang = end.get("lang")
        if not self._voice(lang):
            s = Speech(text)
            s.close()
            return s
        return speak(self.tts, text, lang)

    def _action(self, a: dict) -> None:
        """Keeps an action of the brain (also from its thread); do-not-call and deletion requests are logged."""
        a = {k: v for k, v in a.items() if k != "type"}
        self.actions.append(a)
        name, args = a.get("name"), a.get("args") or {}
        if name == DELETION:
            self.data_deletion = {"confirmed": bool((self.data_deletion or {}).get("confirmed")) or args.get("confirmed") is True}
        if name == DELETION or (name == "end_call" and args.get("reason") in DO_NOT_CALL):
            self.do_not_call = True
            self._log_action(a)

    def _log_action(self, a: dict) -> None:
        if self.on_action is None:
            return
        try:
            self.on_action({"at": time.time(), "call_id": self.meta.call_id, "synthetic": self.meta.synthetic,
                            "name": a.get("name"), "args": a.get("args") or {}, "do_not_call": self.do_not_call,
                            "number_hash": self.meta.number_hash})
        except Exception as e:  # noqa: BLE001  a full disk must not end the call, but it must be seen
            self._note("error", {"in": "on_action", "error": type(e).__name__})

    # ------------------------------------------------------------------ silence after a refusal confirmation
    def _on_the_line(self) -> bool:
        return self.playing and bool(self.out or self.speaking)

    def _refusal_off(self) -> None:
        if self.refusal_timer is not None:
            self.refusal_timer.cancel()
            self.refusal_timer = None

    def _refusal_wait(self, speaking: bool = False) -> None:
        """(Re)start the silence timer while a refusal confirmation is open. Not while the agent plays (it starts when
        the playback ends). speaking: the caller is in an utterance; its end starts the timer again, and the longest
        possible utterance bounds it in case no event ends it."""
        self._refusal_off()
        if self.refusal_open and not self.done.is_set() and not self._on_the_line():
            self.refusal_timer = asyncio.get_running_loop().call_later(
                self.refusal_silence_s + (UTTERANCE_MAX_S if speaking else 0), self._refusal_timeout)

    def _refusal_timeout(self) -> None:
        self.refusal_timer = None
        self._job(self._silence, self.speech_seq)

    async def _silence(self, seq: int) -> None:
        """The caller said nothing: an empty turn and its commit. The brain closes the call (do not call)."""
        if not self.refusal_open or self._on_the_line() or seq != self.speech_seq:
            return                                  # answered meanwhile; the event that did it looks after the timer
        tid = f"s{self.refusal_timeouts}"
        f = {"text": "", **({"lang": self.last_lang} if self.last_lang else {})}
        self._held_not_heard()
        self.silence_running = tid
        try:
            out = await self._brain({"type": "turn", "turn_id": tid, **f})
        finally:
            self.silence_running = None
        if seq != self.speech_seq:                  # spoke at the last moment: an ordinary turn after all
            self._bx.submit(self._handle, {"type": "cancel", "turn_id": tid})
            return
        self.refusal_timeouts += 1
        self._note("brain", out)
        text, end = self._reply(out)
        self.spec[tid] = {"text": text, "speech": self._speech(text, end), "segments": end.get("segments") or (),
                          "lang": end.get("lang")}
        await self._commit(Turn(-1), tid, f, seq)

    # ------------------------------------------------------------------ report
    def brain_times(self) -> dict:
        """The brain's milliseconds per message type (its own work, not the waiting before it)."""
        out = {}
        for kind, ms in list(self.brain_ms.items()):
            v = np.array(ms)
            out[kind] = {"n": len(v), "p50": round(float(np.percentile(v, 50)), 1),
                         "p90": round(float(np.percentile(v, 90)), 1), "max": round(float(v.max()), 1)}
        return out

    def timeline(self) -> dict:
        return {"call_id": self.meta.call_id, "transport": self.meta.transport, "codec": self.meta.codec,
                "consent": self.meta.consent, "synthetic": self.meta.synthetic, "started_at": self.started_at,
                "ended": self.done.is_set(), "jitter": dict(self.jb.stats), "inbound_frames": self.inbound_frames,
                "outbound_frames": self.outbound_frames, "speculative": dict(self.spec_stats), "acks": dict(self.acks),
                "early": dict(self.early_stats), "refusal_timeouts": self.refusal_timeouts,
                "clips": self.clips.bank.summary(), "spoken": dict(self.spoken), "aborts": self.aborts,
                "refused": self.refused, "do_not_call": self.do_not_call, "data_deletion": self.data_deletion, "brain_ms": self.brain_times(), "barge_ins": self.barge_ins, "actions": self.actions,
                "turns": [asdict(t) for t in sorted(self.turns.values(), key=lambda t: (t.utterance, t.part))]}
