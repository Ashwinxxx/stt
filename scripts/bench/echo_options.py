"""Echo study (2026-11-24): which fixes keep the agent's own playback out of the caller's turns? No service default is
changed: every option is applied in front of the service's StreamSession, here.

    .venv\\Scripts\\python.exe -X utf8 scripts\\bench\\echo_options.py --set dev|bench [--n 50] [--scenes bench,call,clip]
        [--options off,aec,...] [--model sv1_D|fake] --out experiments/<file>.json

Clips: dev = data/work/manifests/auto_v2/dev_script_tel (settings are chosen here), bench = the locked noisy set's barge-in clips with
their agent clips (reported). Numbers only are written: no text, no audio.

Scenes
  bench  the benchmark's two barge-in conditions as they are: a fresh session, the agent's echo from t = 0, the caller 0.6 s
         later, the agent talks on to its end (open loop). direct: a scaled copy; ir: 40 ms + a 60 ms response; -18 dB
  call   a call: the agent's greeting (another clip), a pause, then the reply; the caller barges in 0.6 s into it; as in the
         gateway the agent stops at the first speech_start (closed loop). Echo level / round-trip delay vary (COND)
  clip   an acknowledgement clip (200 ms) 250 ms after the caller's last sound (150 ms after the candidate), and the same
         clip over the caller's own speech (they went on)

Measures per case
  self_stop   the agent stopped itself: speech_start while it plays, before the caller speaks
  merged      the caller's speech falls into a turn that was opened before it (bench: before the barge-in point, its own rule)
  missed      the caller's speech never opened (or joined) a turn;  delay_ms: from the caller's first sound to speech_start
  WER         all words of all turns against what the caller said (echo words are insertions)
"""
import argparse
import json
import sys
import time
from collections import defaultdict, deque
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

SR, FRAME = 8000, 160
IR_MS = 60
# call scene: name -> (echo dB under the playback, round-trip delay ms)
COND = {"-18dB/40ms": (-18, 40), "-18dB/200ms": (-18, 200), "-18dB/500ms": (-18, 500), "-30dB/200ms": (-30, 200),
        "-8dB/200ms": (-8, 200)}
PROVIDER = {"none": (-120, 200), "-38dB/200ms": (-38, 200), "-48dB/200ms": (-48, 200), "-58dB/200ms": (-58, 200)}   # -18 dB echo, 20 / 30 / 40 dB removed


def db(x) -> float:
    return float(10 * np.log10(np.mean(np.asarray(x, np.float64) ** 2) + 1e-10))


def echo_ir(level_db: float, delay_ms: float, rng) -> np.ndarray:
    """The echo path: delay, then a decaying response (as bench.variants bargein_ir)."""
    n = int(SR * IR_MS / 1000)
    ir = rng.standard_normal(n) * np.exp(-np.arange(n) / (n / 4))
    ir[0] += 1.0
    ir /= np.sqrt(np.sum(ir ** 2))
    return np.concatenate([np.zeros(int(SR * delay_ms / 1000)), ir * 10 ** (level_db / 20)]).astype(np.float32)


def speech_span(x) -> tuple[int, int]:
    """First and last sample of the clip's speech: frames within 25 dB of its 95th-percentile level."""
    n = len(x) // 80
    e = np.array([db(x[i * 80:(i + 1) * 80]) for i in range(n)])
    act = np.flatnonzero(e > np.percentile(e, 95) - 25)
    run = [i for i in act if i + 2 < n and e[i + 1] > np.percentile(e, 95) - 25]
    return ((run[0] if run else act[0]) * 80, (act[-1] + 1) * 80)


# ---------------------------------------------------------------------------------------------- the options
class Align:
    """Reference delayed to the echo: the round trip found by cross-correlation once the agent has spoken a second."""

    def __init__(self, known_ms: float | None = None, lead_ms: float = 12):
        self.lead, self.mic, self.ref, self.d, self.known = int(SR * lead_ms / 1000), [], [], 0, known_ms
        self.line, self.found, self.tried = np.zeros(0, np.float32), None, 0
        if known_ms is not None:
            self._set(known_ms)

    def _set(self, ms):
        self.found = ms
        self.d = max(0, int(SR * ms / 1000) - self.lead)
        self.line = np.zeros(self.d, np.float32)

    def __call__(self, mic, ref):
        if self.found is None:
            self.mic.append(mic), self.ref.append(ref)
            on = sum(db(r) > -45 for r in self.ref)
            if on >= 50 + 25 * self.tried and self.tried < 6:          # 1 s of playback, then every 0.5 s
                self.tried += 1
                m, r = np.concatenate(self.mic), np.concatenate(self.ref)
                n = 1 << int(np.ceil(np.log2(2 * len(m))))
                S = np.fft.rfft(m, n) * np.conj(np.fft.rfft(r, n))
                c = np.fft.irfft(S / (np.abs(S) + 1e-9), n)[:int(0.8 * SR)]       # GCC-PHAT
                k = int(np.argmax(np.abs(c)))
                if abs(c[k]) > 6 * np.std(c):
                    self._set(1000 * k / SR)
        if self.d:
            both = np.concatenate([self.line, ref])
            ref, self.line = both[:len(ref)], both[len(ref):]
        return ref


class Barge:
    """Does the caller speak over the agent? Delay-tolerant: the mic must be margin_db above the expected echo, and the
    expected echo is the loudest playback of the last window_ms plus the echo loss, learned while the agent alone plays (95th
    percentile of the last 3 s). ref False: only the agent_speaking flag; the echo's own level is learned."""

    def __init__(self, margin_db: float = 10, window_ms: int = 600, sustain: int = 4, hang: int = 15, ref: bool = True):
        self.margin, self.env = margin_db, deque(maxlen=window_ms // 20)
        self.noise = deque(maxlen=150)
        self.obs, self.up, self.sustain, self.hang, self.left, self.ref = deque(maxlen=150), deque(maxlen=5), sustain, hang, 0, ref

    def echo_db(self) -> float:
        """The echo under the playback (dB); careful until the agent has played alone for 2 s."""
        if len(self.obs) < 100:
            return -12.0 if self.ref else -38.0
        return float(np.percentile(self.obs, 95))

    def __call__(self, mic, ref) -> bool:
        """May this 20 ms frame count as the caller's?"""
        r = db(ref)
        self.env.append(r)
        top = max(self.env)
        if top < -50:
            if db(mic) > -80:
                self.noise.append(db(mic))
            self.up.clear()
            self.left = 0
            return True
        m, base = db(mic), top if self.ref else 0.0
        est = self.echo_db()
        noise = float(np.percentile(self.noise, 20)) if len(self.noise) >= 5 else -62.0      # the line's own noise
        loud = m >= max(base + est + self.margin, noise + 10)
        self.up.append(loud)
        if sum(self.up) >= self.sustain:
            self.left = self.hang
        if self.left > 0:
            self.left -= 1
            return True
        if not loud:                                     # line noise is not echo: it says that no echo is heard
            self.obs.append(m - base if m > noise + 6 else -60.0 if self.ref else -75.0)
        return False


class Option:
    """What stands between the line and the session."""

    def __init__(self, name: str, known_ms: float | None = None):
        self.name = name
        p = name.split("+")
        al = next((x for x in p if x.startswith(("align", "oracle"))), None)      # align40: the reference 40 ms ahead of the echo
        lead = float("".join(c for c in al if c.isdigit()) or 12) if al else 0
        self.align = None if al is None else Align(known_ms if al.startswith("oracle") else None, lead)
        self.aec = None
        if "aec" in p or "auto" in p:
            from kanglish_stt.service.frontend import StreamAEC
            self.aec = StreamAEC(SR)
        g = next((x for x in p if x.startswith(("barge", "supp", "flag"))), None)
        self.barge = None
        if g:
            m, _, w = g.partition("w")                                   # supp6w1000: margin 6 dB, window 1000 ms
            margin = float("".join(c for c in m if c.isdigit()) or 10)
            self.barge = Barge(margin, int(w or 600), ref=not g.startswith("flag"))
            self.barge_raw = Barge(margin, int(w or 600))
        self.auto, self.used_aec = "auto" in p, 0
        self.mode = "suppress" if g and g.startswith(("supp", "flag")) else "gate"
        self.half = "half" in p                  # mic closed while the agent plays, and 300 ms after
        self.tail, self.rng, self.bg = 0, np.random.default_rng(7), deque(maxlen=100)
        self.ok = True
        self.frontend = {"gate": "gate", "gateflag": "gate"}.get(name, "none")      # the service's own echo gate
        self.service = {"svc": {"barge_gate": True}, "svcauto": {"barge_gate": True, "aec_when_measured": True}}.get(name)
        self.flag_only = name == "gateflag"
        self.pend = (np.zeros(0, np.float32), np.zeros(0, np.float32))

    def _noise(self, n):
        """What a closed mic sends: the line's own noise level (silence would pull the endpointer's floor down)."""
        lv = float(np.median(self.bg)) if len(self.bg) >= 5 else -62.0
        return (10 ** (min(lv, -50.0) / 20) * self.rng.standard_normal(n)).astype(np.float32)

    def __call__(self, mic, ref):
        if db(ref) < -60 and -80 < db(mic) < -50 and not self.tail:
            self.bg.append(db(mic))
        if self.align is not None:
            aref = self.align(mic, ref)
        else:
            aref = ref
        raw = mic
        if self.aec is not None:
            mic, _ = self.aec.process(mic, aref)
        if self.auto:                                    # the canceller only on a line where echo is really heard
            ok, ok_aec = self.barge_raw(raw, ref), self.barge(mic, ref)
            b = self.barge_raw
            on = len(b.obs) >= 100 and b.echo_db() > -38
            self.used_aec += on
            self.ok = ok_aec if on else ok
            return mic if on else raw
        if self.half:
            self.tail = 15 if db(ref) > -60 else max(0, self.tail - 1)
            self.ok = not self.tail
            if self.tail:
                mic = self._noise(len(mic))
        if self.barge is not None:
            self.ok = self.barge(mic, ref) if len(mic) else self.ok
            if not self.ok and self.mode == "suppress":
                mic = self._noise(len(mic))
        return mic

    def close(self):
        if self.aec is not None:
            self.aec.close()


# ---------------------------------------------------------------------------------------------- one session
def session(engine, opt: Option):
    from dataclasses import replace

    from kanglish_stt.service.pipeline import StreamSession
    engine.rec.reset()
    cfg = replace(engine.cfg, frontend=replace(engine.cfg.frontend, echo=opt.frontend, **(opt.service or {})))
    s = StreamSession(cfg, engine.rec, engine.post, SR, engine.run, slots=False)
    if opt.barge is not None or opt.half:
        s.ep.gate = lambda mic_db, ref_db, idle: opt.ok
    return s


def feed(s, opt, mic, ref, t, events):
    y = opt(mic, ref)
    r = ref if opt.service else None
    if opt.frontend == "gate":
        if opt.flag_only:
            s.set_agent_speaking(bool(np.any(ref != 0)))
        else:
            r = ref
    for e in s.feed(y, r):
        e["t"] = t
        events.append(e)


def score(events, ref_text, at: int, end: int, playing_at=None, rule="start") -> dict:
    """at / end: the caller's first / last sound (samples)."""
    from kanglish_stt.bench import metrics as M
    fin = [e for e in events if e["type"] == "final" and not e.get("joined")]
    starts = [e for e in events if e["type"] == "speech_start"]
    ends = [e for e in events if e["type"] in ("final", "turn_discarded")]
    a = at / SR
    if rule == "bench":
        merged = any(s["t"] <= a and not any(s["t"] <= f["t"] <= a for f in ends) for s in starts)
    else:
        merged = any(e["start"] < a - 0.35 and e["end"] > a + 0.1 for e in fin)
    m = M.score(ref_text, " ".join(e["text"] for e in fin if e["text"]))
    first = next((s["t"] for s in starts if s["t"] >= a - 0.02), None)
    open_at = any(s["t"] <= a and not any(s["t"] <= f["t"] <= a for f in ends) for s in starts)
    covered = any(e["start"] < end / SR and e["end"] > a for e in fin)
    return {"merged": bool(merged), "missed": not covered, "delay_ms": 0.0 if open_at else (None if first is None else 1000 * (first - a)),
            "echo_turns": sum(e["end"] < a for e in fin), "cancelled": sum(e["type"] == "candidate_cancelled" for e in events),
            "turns": len(fin), "err": m["subs"] + m["dels"] + m["ins"], "ins": m["ins"], "dels": m["dels"], "words": m["n_words"]}


# ---------------------------------------------------------------------------------------------- scenes
def scene_bench(engine, name, x, agent, kind, seed, text):
    from kanglish_stt.bench import variants as V
    spec = {"kind": "bargein", "echo_db": -120 if kind == "noecho" else -18, "lead_s": 0.6, "agent_clip": agent, "seed": seed}
    if kind == "ir":
        spec.update(delay_ms=40, ir_ms=60)
    y, ev = V.make(x, spec)
    ref = np.zeros(len(y), np.float32)
    a = V._clip8k(agent)
    ref[:min(len(a), len(y))] = a[:len(y)]
    opt = Option(name, known_ms=40.0 if kind == "ir" else 0.0)
    s, events = session(engine, opt), []
    for i in range(0, len(y) - FRAME + 1, FRAME):
        feed(s, opt, y[i:i + FRAME], ref[i:i + FRAME], (i + FRAME) / SR, events)
    for e in s.close():
        e["t"] = len(y) / SR
        events.append(e)
    opt.close()
    out = score(events, text, int(ev[0]["at_s"] * SR), len(y), rule="bench")
    on = np.cumsum(np.abs(a) > 0.01)
    out["self_stop"] = any(e["type"] == "speech_start" and e["t"] < ev[0]["at_s"] for e in events)
    del on
    return out


def scene_call(engine, name, x, agent, greeting, level, delay, seed, text, caller=True):
    """The greeting, 1 s of pause, the reply; the caller 0.6 s into it. The agent stops at a speech_start."""
    from kanglish_stt.bench import variants as V
    rng = np.random.default_rng(seed)
    h = echo_ir(level, delay, rng)
    g, a = V._clip8k(greeting)[:4 * SR], V._clip8k(agent)
    s0 = int(0.2 * SR)
    r0 = (s0 + len(g) + SR) // FRAME * FRAME
    c0 = r0 + int(0.6 * SR)
    n = (max(c0 + len(x), r0 + len(a)) + int(1.2 * SR)) // FRAME * FRAME
    play = np.zeros(n, np.float32)
    play[s0:s0 + len(g)] = g
    play[r0:r0 + len(a)] = a
    near = np.zeros(n, np.float32)
    near[c0:c0 + len(x)] = x
    sp0, sp1 = speech_span(x)
    at, end = c0 + sp0, c0 + sp1
    opt = Option(name, known_ms=delay)
    s, events = session(engine, opt), []
    out = np.zeros(n, np.float32)                        # what is really played
    seg_stop = {}                                        # playback segment -> stopped from this sample on
    selfstops, stop_at = [], None
    noise = (10 ** (-62 / 20) * rng.standard_normal(n)).astype(np.float32)
    for i in range(0, n, FRAME):
        seg = "g" if i < r0 - SR // 2 else "r"
        if seg not in seg_stop:
            out[i:i + FRAME] = play[i:i + FRAME]
        lo = max(0, i - len(h) + 1)
        e = np.convolve(out[lo:i + FRAME], h)[i - lo:i - lo + FRAME]
        mic = np.clip(near[i:i + FRAME] + e + noise[i:i + FRAME], -1, 1).astype(np.float32)
        k = len(events)
        feed(s, opt, mic, out[i:i + FRAME], (i + FRAME) / SR, events)
        if any(ev["type"] == "speech_start" for ev in events[k:]) and seg not in seg_stop and \
                np.any(play[i:i + 10 * FRAME] != 0):
            seg_stop[seg] = i
            if i + FRAME < at:
                selfstops.append(seg)
            else:
                stop_at = i
    for ev in s.close():
        ev["t"] = n / SR
        events.append(ev)
    opt.close()
    r = score(events, text, at, end)
    r["self_stop"], r["self_stop_reply"] = bool(selfstops), "r" in selfstops
    r["stopped_by_caller_ms"] = None if stop_at is None else 1000 * (stop_at - at) / SR
    r["align_ms"] = None if opt.align is None else opt.align.found
    return r


def scene_clip(engine, name, x, agent, greeting, level, delay, seed, text, over: bool):
    """The 200 ms clip 250 ms after the caller's last sound (over False) or in the middle of their speech (over True)."""
    from kanglish_stt.bench import variants as V
    rng = np.random.default_rng(seed)
    h = echo_ir(level, delay, rng)
    g, a = V._clip8k(greeting)[:4 * SR], V._clip8k(agent)
    sp0, sp1 = speech_span(x)
    a0, _ = speech_span(a)
    clip = a[a0:a0 + int(0.2 * SR)]
    s0 = int(0.2 * SR)
    c0 = (s0 + len(g) + SR) // FRAME * FRAME
    n = (c0 + sp1 + int(2.5 * SR)) // FRAME * FRAME
    play = np.zeros(n, np.float32)
    play[s0:s0 + len(g)] = g
    k0 = (c0 + (sp0 + sp1) // 2 if over else c0 + sp1 + int(0.25 * SR)) // FRAME * FRAME
    play[k0:k0 + len(clip)] = clip
    near = np.zeros(n, np.float32)
    near[c0:c0 + sp1] = x[:sp1]
    noise = (10 ** (-62 / 20) * rng.standard_normal(n)).astype(np.float32)
    opt = Option(name, known_ms=delay)
    s, events, out, gstop = session(engine, opt), [], np.zeros(n, np.float32), False
    for i in range(0, n, FRAME):
        if i >= c0 - SR // 2 or not gstop:
            out[i:i + FRAME] = play[i:i + FRAME]
        lo = max(0, i - len(h) + 1)
        e = np.convolve(out[lo:i + FRAME], h)[i - lo:i - lo + FRAME]
        k = len(events)
        feed(s, opt, np.clip(near[i:i + FRAME] + e + noise[i:i + FRAME], -1, 1).astype(np.float32), out[i:i + FRAME],
             (i + FRAME) / SR, events)
        gstop = gstop or (i < c0 - SR // 2 and any(ev["type"] == "speech_start" for ev in events[k:]))
    for ev in s.close():
        ev["t"] = n / SR
        events.append(ev)
    opt.close()
    r = score(events, text, c0 + sp0, c0 + sp1)
    late = [ev for ev in events if ev["t"] > k0 / SR]
    r["clip_cancels"] = any(ev["type"] == "candidate_cancelled" for ev in late)
    r["clip_turn"] = any(ev["type"] == "speech_start" for ev in late) and not over
    f = next((ev for ev in events if ev["type"] == "final" and ev["t"] > (c0 + sp1) / SR), None)
    r["end_ms"] = None if f is None else 1000 * (f["t"] - (c0 + sp1) / SR)
    r["self_stop"] = gstop
    return r


# ---------------------------------------------------------------------------------------------- data, report
def cases(which: str, n: int) -> list[dict]:
    from kanglish_stt.bench import suite, variants as V
    out = []
    if which == "bench":
        rows, spec = suite.load_noisy()
        ag = spec["bargein_agents"]
        for i, r in enumerate(rows[:n]):
            out.append({"clip": r, "agent": ag[i % len(ag)], "greeting": ag[(i + 7) % len(ag)],
                        "seed": suite.seed_of(spec["config"]["seed"], r["id"], "bargein_ir")})
    else:
        rows = [json.loads(x) for x in open(ROOT / "data/work/manifests/auto_v2/dev_script_tel.jsonl", encoding="utf-8") if x.strip()]
        rows = [r for r in rows if r.get("text") and r["speaker"] not in ("spk03", "spk04")]
        ag = [r["audio_filepath"] for r in rows if r["side"] == "A" and 2.5 <= r["duration"] <= 8]
        c = [r for r in rows if r["side"] == "C" and 1.2 <= r["duration"] <= 6]
        rng = np.random.default_rng(20261124)
        for i, k in enumerate(rng.permutation(len(c))[:n]):
            out.append({"clip": c[k], "agent": ag[(3 * i) % len(ag)], "greeting": ag[(3 * i + 11) % len(ag)], "seed": 1000 + i})
    for o in out:
        o["x"] = V._clip8k(o["clip"]["audio_filepath"])
    return out


def summary(rs: list[dict]) -> dict:
    n = len(rs)
    d = [r["delay_ms"] for r in rs if r["delay_ms"] is not None and not r["self_stop"] and not r["merged"]]
    out = {"n": n, "self_stop": sum(r["self_stop"] for r in rs), "merged": sum(r["merged"] for r in rs),
           "missed": sum(r["missed"] for r in rs), "echo_turns": sum(r["echo_turns"] for r in rs),
           "wer": round(100 * sum(r["err"] for r in rs) / max(1, sum(r["words"] for r in rs)), 2),
           "ins": sum(r["ins"] for r in rs), "dels": sum(r["dels"] for r in rs), "words": sum(r["words"] for r in rs),
           "delay_p50": round(float(np.percentile(d, 50))) if d else None, "delay_p90": round(float(np.percentile(d, 90))) if d else None}
    for k in ("clip_cancels", "clip_turn", "self_stop_reply"):
        if k in rs[0]:
            out[k] = sum(r[k] for r in rs)
    if "end_ms" in rs[0]:
        e = [r["end_ms"] for r in rs if r["end_ms"] is not None]
        out["end_p50"], out["end_p90"] = round(float(np.percentile(e, 50))), round(float(np.percentile(e, 90)))
    if rs[0].get("align_ms") is not None or any(r.get("align_ms") for r in rs):
        v = [r["align_ms"] for r in rs if r.get("align_ms") is not None]
        out["align"] = f"{len(v)}/{n} p50 {np.percentile(v, 50):.0f} ms" if v else f"0/{n}"
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", choices=["dev", "bench"], required=True)
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--scenes", default="bench,call,clip")
    ap.add_argument("--options", required=True, help="comma-separated; parts joined by +: aec, align, oracle (the delay is known from the start), gate, "
                    "gateflag, auto (the canceller only when echo is heard; with barge), barge<margin> (speech decision only), supp<margin> (and the mic closed), flag<margin> (no reference), half, off; svc, svcauto: the same gate built into the service (barge6w1000, auto+barge6w1000)")
    ap.add_argument("--cond", help="call / clip conditions, comma-separated (default all; provider: the echo after a canceller)")
    ap.add_argument("--kinds", default="direct,ir,noecho", help="bench scene: its two echo paths, and the same without any echo")
    ap.add_argument("--model", default="sv1_D")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from kanglish_stt.bench import engines
    from kanglish_stt.bench.runner import Engine
    rec, load_s, _ = engines.load(a.model)
    engine = Engine(rec, offline=True)
    data = cases(a.set, a.n)
    allc = {**COND, **PROVIDER}
    conds = {k: allc[k] for k in (a.cond.split(",") if a.cond else COND)}
    res, p = defaultdict(list), ROOT / a.out
    t0 = time.time()
    for opt in a.options.split(","):
        for scene in a.scenes.split(","):
            if scene == "bench":
                for kind in a.kinds.split(","):
                    for c in data:
                        res[f"{opt}|bench|{kind}"].append(scene_bench(engine, opt, c["x"], c["agent"], kind, c["seed"], c["clip"]["text"]))
            elif scene == "call":
                for cn, (lv, dl) in conds.items():
                    for c in data:
                        res[f"{opt}|call|{cn}"].append(scene_call(engine, opt, c["x"], c["agent"], c["greeting"], lv, dl, c["seed"], c["clip"]["text"]))
            elif scene == "clip":
                for cn, (lv, dl) in conds.items():
                    if cn not in ("-18dB/200ms", "-30dB/200ms") and not a.cond:
                        continue
                    for over in (False, True):
                        for c in data:
                            res[f"{opt}|clip{'-over' if over else ''}|{cn}"].append(
                                scene_clip(engine, opt, c["x"], c["agent"], c["greeting"], lv, dl, c["seed"], c["clip"]["text"], over))
        for k, v in res.items():
            if k.startswith(opt + "|"):
                print(f"{time.time() - t0:6.0f}s {k:44}", json.dumps(summary(v), default=lambda o: o.item()), flush=True)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"set": a.set, "n": len(data), "model": a.model, "summary": {k: summary(v) for k, v in res.items()}},
                                indent=1, default=lambda o: o.item()), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
