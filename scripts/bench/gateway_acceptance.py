"""Acceptance test of the gateway (Runamarga-LLM docs/RESPONSE_STRATEGY.md section 8): 50 locked test clips as fake calls.

    .venv\\Scripts\\python.exe -X utf8 scripts\\bench\\gateway_acceptance.py --write experiments\\<file>.json [--turns 50]

Needs the STT service (8091), the gateway (8093, --brain dialog) and, for hybrid, the brain's llama-server. One call per
conversation of the locked new-speakers set (customer clips in order, loan types in turn: the selection of the brain's
e2e_latency.py), WebSocket μ-law 8 kHz with network jitter and loss. The caller speaks a clip, waits for the reply to end, then the
next. Calls are synthetic (never stored as real calls); the honorific of the lead data goes round: sir, madam, none.
Nothing said or recognised is written or printed: times, counts, ids and the clips' words ("ಸರಿ" ...) only.
Times are ms after the true end of speech (Silero on the clean clip), as in GATEWAY.md.
The result also has "per_clip" (2026-11-29): per clip its manifest id, the matched turn's event times, flags and
candidate cancels; a clip without a turn lists the call's nearby turns instead. Numbers only, never words.
"""
import argparse
import asyncio
import base64
import json
import random
import subprocess
import sys
import time
import uuid
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts/run"))
MANIFEST = ROOT / "data/work/manifests/new_speakers/test_tel.jsonl"
PRODUCTS = ("personal", "business", "home")


def pick(rows: list[dict], turns: int) -> list[tuple[str, list[dict]]]:
    calls: dict[str, list[dict]] = {}
    for r in rows:
        if r["role"] == "customer" and r["loan_type"] in PRODUCTS and 0.8 <= r["duration"] <= 8.0:
            calls.setdefault(r["conversation"], []).append(r)
    by = {p: [c for c in sorted(calls) if calls[c][0]["loan_type"] == p] for p in PRODUCTS}
    order = [by[p][i] for i in range(max(map(len, by.values()))) for p in PRODUCTS if i < len(by[p])]
    out, n = [], 0
    for c in order:
        if n >= turns:
            break
        out.append((c, sorted(calls[c], key=lambda r: int(r["turn"]))))
        n += len(out[-1][1])
    return out


def vram() -> int:
    r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True)
    return int(r.stdout.split()[0]) if r.returncode == 0 else 0


class Call:
    def __init__(self, a, hon, rng):
        self.a, self.hon, self.rng = a, hon, rng
        self.id, self.audio_at, self.n, self.closed, self.hung = "SYNTH-acc-" + uuid.uuid4().hex[:8], [], 0, False, False

    async def open(self):
        import websockets
        from runamarga_gateway import codecs as C
        self.C = C
        self.ws = await websockets.connect(f"ws://{self.a.gateway}/v1/media?dialect=twilio", max_size=None)
        self.sid = "MZ" + uuid.uuid4().hex
        meta = {"call_id": self.id, "consent": "given", "ai_disclosed": "true", "synthetic": "true", "lang": "kn-en"}
        if self.hon:
            meta["honorific"] = self.hon
        await self.ws.send(json.dumps({"event": "start", "sequenceNumber": "1", "start": {
            "streamSid": self.sid, "callSid": self.id, "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1},
            "customParameters": meta}}))
        self.rx = asyncio.create_task(self._receive())
        self.queue: asyncio.Queue = asyncio.Queue()
        self.tx = asyncio.create_task(self._clock())

    async def _receive(self):
        try:
            async for m in self.ws:
                d = json.loads(m)
                if d.get("event") == "media":
                    self.audio_at.append(time.time())
                elif d.get("event") == "mark":
                    self.hung = True
        except Exception:  # noqa: BLE001
            pass
        self.closed = True

    async def _send(self, i, f):
        try:
            await self.ws.send(json.dumps({"event": "media", "sequenceNumber": str(i + 2), "streamSid": self.sid, "media": {
                "track": "inbound", "chunk": str(i + 1), "timestamp": str(i * 20),
                "payload": base64.b64encode(self.C.ulaw_encode(f)).decode()}}))
        except Exception:  # noqa: BLE001
            self.closed = True

    async def _clock(self):
        loop, silence, t0 = asyncio.get_running_loop(), np.zeros(160, np.float32), time.time()
        self.lag = 0.0          # this sender's worst lateness since speak(): a harness stall, not the gateway's
        while not self.closed:
            self.lag = max(self.lag, time.time() - (t0 + self.n * 0.02))
            f = silence if self.queue.empty() else self.queue.get_nowait()
            i, self.n = self.n, self.n + 1
            if not (self.a.loss and self.rng.random() < self.a.loss):
                loop.call_later(self.rng.uniform(0, self.a.jitter_ms / 1000), lambda i=i, f=f: asyncio.ensure_future(self._send(i, f)))
            await asyncio.sleep(max(0.0, t0 + self.n * 0.02 - time.time()))

    async def until(self, cond, limit):
        t = time.time()
        while not cond() and not self.closed and not self.hung and time.time() - t < limit:
            await asyncio.sleep(0.02)
        return cond()

    async def speak(self, x) -> float:
        """Plays a clip; returns its start (the moment its first frame leaves)."""
        x = np.concatenate([x, np.zeros(-len(x) % 160, np.float32)])
        t, self.lag = time.time(), 0.0
        for i in range(0, len(x), 160):
            self.queue.put_nowait(x[i:i + 160])
        await self.until(self.queue.empty, len(x) / 8000 + 2)
        return t

    async def close(self):
        self.closed = True
        for t in (self.tx, self.rx):
            t.cancel()
        try:
            await self.ws.send(json.dumps({"event": "stop", "streamSid": self.sid}))
            await self.ws.close()
        except Exception:  # noqa: BLE001
            pass


async def run(a) -> dict:
    import httpx
    from fake_call import load_clip, vad_speech_end_s
    rows = [json.loads(x) for x in MANIFEST.read_text(encoding="utf-8").splitlines() if x.strip()]
    calls, rng = pick(rows, a.turns), random.Random(8)
    # every clip is read and measured BEFORE the first call (2026-12-01): the first load_clip / Silero load ran on this
    # event loop while a call streamed, stopped the 20 ms sender for up to 7.5 s, and the first clip went out as a
    # burst the gateway's jitter buffer had to drop
    audio = {}
    for _, cl in calls:
        for r in cl:
            p = Path(r["audio_filepath"])
            x = load_clip(p if p.is_absolute() else ROOT / p)
            audio[r["id"]] = (x, vad_speech_end_s(x))
    clips, timelines, top, restarted, done = [], [], await asyncio.to_thread(vram), 0, 0
    hons = ["sir", "madam", None]
    n_call = 0
    async with httpx.AsyncClient(timeout=20) as h:
        health = (await h.get(f"http://{a.gateway}/health")).json()

        async def finish(c):
            await c.close()
            await asyncio.sleep(0.6)
            timelines.append((c.hon, (await h.get(f"http://{a.gateway}/v1/calls/{c.id}/timeline")).json()))

        async def fresh():
            nonlocal n_call
            c = Call(a, hons[n_call % 3], rng)
            n_call += 1
            await c.open()
            await c.until(lambda: c.audio_at and time.time() - c.audio_at[-1] > 0.8, 25)
            return c
        for _, cl in calls:
            if done >= a.turns:
                break
            c = await fresh()
            for r in cl:
                if done >= a.turns:
                    break
                if c.hung or c.closed:
                    await finish(c)
                    restarted += 1
                    c = await fresh()
                x, end = audio[r["id"]]
                t0 = await c.speak(x)
                lag = c.lag
                stop = t0 + (end if end is not None else len(x) / 8000)
                await c.until(lambda: any(t > stop + 0.15 for t in c.audio_at) and time.time() - c.audio_at[-1] > 1.3, 12)
                clips.append({"id": r["id"], "call": c.id, "call_no": n_call, "start": t0, "stop": stop, "seconds": len(x) / 8000,
                              "sender_lag_ms": round(1000 * lag, 1), "audio_at": [t for t in c.audio_at if t > stop - 0.5][:200]})
                done += 1
                top = max(top, await asyncio.to_thread(vram))
                print(f"{done} clips", flush=True)
            await finish(c)
    return {"clips": clips, "timelines": timelines, "vram": top, "restarted": restarted, "health": health, "calls": n_call}


def pct(v):
    v = [x for x in v if x is not None]
    return {"n": len(v), "p50": round(float(np.percentile(v, 50)), 1), "p90": round(float(np.percentile(v, 90)), 1)} if v else {"n": 0}


TURN_TIMES = ("speech_start_at", "candidate_at", "ack_ok_at", "ack_audio_at", "speculative_reply_at", "end_of_turn_at",
              "final_at", "commit_at", "first_audio_at")
# numbers, flags and codes only: reply, clip and clip_text hold words and are never copied
TURN_FIELDS = ("utterance", "part", "cancelled", "early_commit", "interrupted", "spec_used", "ack_ok", "ack_skipped",
               "spoken", "cand_stt_latency_ms", "stt_latency_ms", "eot_latency_ms", "turn_ms", "commit_ms")
HARNESS_STALL_MS = 200  # this script's own sender ran this late while a clip was spoken: that clip's numbers are void
NEAR_S = (-1.0, 12.0)   # an unmatched clip lists the call's turns with any event this close to its speech end


def clip_turns(c: dict, turns: list[dict]) -> list[dict]:
    """The call's turns that belong to this clip: candidate (or final) after the clip starts, before speech end + 2.5 s."""
    return [t for t in turns if (t["candidate_at"] or t["final_at"] or 0) > c["start"]
            and (t["candidate_at"] or t["final_at"]) < c["stop"] + 2.5]


def turn_numbers(t: dict, stop: float) -> dict:
    out = {k: t.get(k) for k in TURN_FIELDS}
    out.update({k[:-3] + "_ms": None if t.get(k) is None else round(1000 * (t[k] - stop), 1) for k in TURN_TIMES})
    out["has_reply"] = bool(t.get("reply"))
    return out


def per_clip(d: dict) -> list[dict]:
    """One row per clip (numbers only, times in ms after the clip's true end of speech): which turn matched it, its
    event times and cancels; a clip with no turn lists the nearby turns instead, so a miss can be traced afterwards."""
    by = {tl["call_id"]: tl for _, tl in d["timelines"]}
    rows = []
    for i, c in enumerate(d["clips"], 1):
        turns = by[c["call"]]["turns"] if c["call"] in by else []
        ts = clip_turns(c, turns)
        row = {"clip": i, "id": c.get("id"), "call_no": c.get("call_no"), "seconds": round(c["seconds"], 2),
               "sender_lag_ms": c.get("sender_lag_ms"),
               "turns_matched": len(ts), "turn": turn_numbers(ts[-1], c["stop"]) if ts else None,
               "candidate_cancels": sum(t["cancelled"] for t in ts)}
        if not ts:
            lo, hi = c["stop"] + NEAR_S[0], c["stop"] + NEAR_S[1]
            row["nearby_turns"] = [turn_numbers(t, c["stop"]) for t in turns
                                   if any(t.get(k) is not None and lo <= t[k] <= hi for k in TURN_TIMES)]
        rows.append(row)
    return rows


def report(d: dict) -> dict:
    by = {tl["call_id"]: tl for _, tl in d["timelines"]}
    rows = []
    for c in d["clips"]:
        ts = clip_turns(c, by[c["call"]]["turns"])
        if not ts:
            continue
        t = ts[-1]                                  # the turn that ends the clip (an early commit + rest: the rest)
        m = lambda x: None if x is None else 1000 * (x - c["stop"])                                # noqa: E731
        phone = lambda g: next((x for x in c["audio_at"] if g is not None and x >= g), None)        # noqa: E731
        rows.append({"candidate": m(t["candidate_at"]), "ack_ok": m(t["ack_ok_at"]), "clip_audio": m(phone(t["ack_audio_at"])),
                     "reply_ready": m(t["speculative_reply_at"]), "final": m(t["final_at"]), "commit": m(t["commit_at"]),
                     "reply_audio": m(phone(t["first_audio_at"])), "first_sound": m(phone(t["ack_audio_at"] or t["first_audio_at"])),
                     "early": t["early_commit"], "clip_s": c["seconds"], "turns": len(ts)})
    turns = [t for _, tl in d["timelines"] for t in tl["turns"]]
    wrong = sum(1 for hon, tl in d["timelines"] for t in tl["turns"] if t["clip_text"] and
                any(w in t["clip_text"] for w in ("sir", "madam") if w != hon))
    tot = lambda k: dict(sum((Counter(tl[k]) for _, tl in d["timelines"]), Counter()))              # noqa: E731
    ms = {}
    for _, tl in d["timelines"]:
        for k, v in tl["brain_ms"].items():
            ms.setdefault(k, []).append(v)
    stage = lambda k, rs: pct([r[k] for r in rs])                                                    # noqa: E731
    ok = [r for r in rows if not r["early"]]
    return {"clips": len(d["clips"]), "clips_with_a_turn": len(rows), "calls": d["calls"], "calls_restarted": d["restarted"],
            "health": {k: d["health"].get(k) for k in ("brain", "ack_clips")}, "vram_mib_max": d["vram"],
            "stages_ms_all": {k: stage(k, rows) for k in ("candidate", "ack_ok", "clip_audio", "first_sound", "reply_ready", "final", "commit", "reply_audio")},
            "stages_ms_early_commit": {k: stage(k, [r for r in rows if r["early"]]) for k in ("candidate", "reply_ready", "commit", "reply_audio")},
            "stages_ms_normal": {k: stage(k, ok) for k in ("candidate", "clip_audio", "reply_ready", "final", "reply_audio")},
            "brain_turn_ms": pct([t["turn_ms"] for t in turns]), "brain_ack_check_ms": pct([t["ack_check_ms"] for t in turns]),
            "brain_commit_ms": pct([t["commit_ms"] for t in turns]), "turn_wait_ms": pct([t["turn_wait_ms"] for t in turns]),
            "acks": tot("acks"), "early": tot("early"), "speculative": tot("speculative"), "spoken": tot("spoken"),
            "aborts": sum(tl["aborts"] for _, tl in d["timelines"]), "refusal_timeouts": sum(tl["refusal_timeouts"] for _, tl in d["timelines"]),
            "barge_ins": sum(len(tl["barge_ins"]) for _, tl in d["timelines"]),
            "ack_reasons": dict(Counter(t["ack_reason"] for t in turns if t["ack_ok"] is False)),
            "ack_ok_yes": sum(t["ack_ok"] is True for t in turns), "clips_cut": sum(t["clip_stopped_at"] is not None for t in turns),
            "clip_words": dict(Counter(t["clip_text"] for t in turns if t["clip_text"])), "clips_with_a_wrong_honorific": wrong,
            "clip_although_ack_ok_said_no": sum(bool(t["clip"]) and t["ack_ok"] is not True for t in turns),
            "actions": dict(Counter(x["name"] for _, tl in d["timelines"] for x in tl["actions"])),
            "turns": len(turns), "turns_with_a_reply": sum(bool(t["reply"]) for t in turns),
            "clips_with_a_harness_stall": sum((c.get("sender_lag_ms") or 0) > HARNESS_STALL_MS for c in d["clips"]),
            "per_clip": per_clip(d)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gateway", default="127.0.0.1:8093")
    ap.add_argument("--turns", type=int, default=50)
    ap.add_argument("--jitter-ms", type=float, default=30)
    ap.add_argument("--loss", type=float, default=0.02)
    ap.add_argument("--write", help="the JSON file for the result (numbers only); without it: a dry run, nothing is sent")
    a = ap.parse_args()
    if not a.write:
        rows = [json.loads(x) for x in MANIFEST.read_text(encoding="utf-8").splitlines() if x.strip()]
        c = pick(rows, a.turns)
        print(f"DRY RUN: {sum(len(x) for _, x in c)} clips of {len(c)} conversations, the first {a.turns} would be played")
        return 0
    res = report(asyncio.run(run(a)))
    p = ROOT / a.write
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
