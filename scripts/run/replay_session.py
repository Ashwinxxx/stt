"""Explain a recorded live session turn by turn, and replay it with other front-end settings.

    .venv\\Scripts\\python.exe -X utf8 scripts\\run\\replay_session.py                      # newest data/demo_debug session
    .venv\\Scripts\\python.exe -X utf8 scripts\\run\\replay_session.py <dir> --variants off first_turn:10 adaptive:10

Input: a folder written by `scripts/run/live_demo.py --record-debug` (audio.wav, events.jsonl, meta.json).
Output (console + <dir>/report.md, both local: the owner's own speech, never committed):
  - mic level: speech level and peaks (dBFS), noise floor, clipping, and whether the input is too low
  - LIVE: what the service sent in the session, per turn: partials, candidates, cancels, end of turn, final, or the
    reason a turn was dropped (with turn level vs enrolled level)
  - REPLAY: the same audio through the pipeline with the loudness gate at each setting (model calls on the GPU:
    stop the live demo first)
"""
import argparse
import json
import sys
import wave
from dataclasses import replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def load_wav(p: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(p)) as w:
        sr, b = w.getframerate(), w.readframes(w.getnframes())
    return np.frombuffer(b, "<i2").astype(np.float32) / 32768.0, sr


def levels(x: np.ndarray, sr: int) -> dict:
    from kanglish_stt.service.frontend import active_level_db
    n = int(0.02 * sr)
    fr = x[: len(x) // n * n].reshape(-1, n).astype(np.float64)
    db = 10 * np.log10(np.mean(fr ** 2, axis=1) + 1e-12)
    floor = float(np.percentile(db, 10))
    speech = db > floor + 15
    act = active_level_db(np.concatenate([f for f, s in zip(fr, speech) if s]) if speech.any() else x, sr)
    peak = float(20 * np.log10(np.max(np.abs(x)) + 1e-12))
    return {"seconds": round(len(x) / sr, 1), "speech_level_dbfs": None if act is None else round(act, 1),
            "peak_dbfs": round(peak, 1), "noise_floor_dbfs": round(floor, 1),
            "snr_db": None if act is None else round(act - floor, 1),
            "speech_frames_pct": round(100 * float(speech.mean()), 1),
            "clipped_pct": round(100 * float(np.mean(np.abs(x) > 0.99)), 3)}


def level_verdict(lv: dict) -> str:
    s = lv["speech_level_dbfs"]
    if s is None:
        return "no speech found"
    if lv["clipped_pct"] > 0.1:
        return "too hot: clipping"
    if s < -45:
        return "too low (speech below -45 dBFS): words get lost in noise; raise the mic / headset volume"
    if s < -35:
        return "low (-45 to -35 dBFS): usable, but quiet turns sit near the gate and the noise floor"
    if s > -10:
        return "very loud (above -10 dBFS): close to clipping"
    return "good (-35 to -10 dBFS)"


def turns(events: list[dict]) -> list[dict]:
    """Group events per utterance into one row: partials seen, candidates, cancels, end of turn, final / drop."""
    rows: dict[int, dict] = {}

    def row(u):
        return rows.setdefault(u, {"utt": u, "partial": "", "candidates": [], "cancelled": 0, "eot": None,
                                   "final": None, "dropped": None, "start": None, "end": None})
    for e in events:
        t, u = e.get("type"), e.get("utterance")
        if u is None or e.get("joined"):
            continue
        r = row(u)
        if t == "speech_start":
            r["start"] = e.get("start")
        elif t == "partial":
            r["partial"] = e.get("text", "")
        elif t == "final_candidate":
            r["candidates"].append(e.get("text", ""))
        elif t == "candidate_cancelled":
            r["cancelled"] += 1
        elif t == "end_of_turn":
            r["eot"] = e.get("reason")
        elif t == "final":
            r.update(final=e.get("text", ""), start=e.get("start"), end=e.get("end"), level=e.get("level_db"),
                     caller=e.get("caller_db"), forced=e.get("forced_cut"), merged=e.get("merged_pauses"))
        elif t == "turn_discarded":
            r.update(dropped=e.get("reason"), heard=e.get("text", ""), start=e.get("start"), end=e.get("end"),
                     level=e.get("level_db"), caller=e.get("caller_db"), gate=e.get("gate_db"))
    return [rows[k] for k in sorted(rows)]


def render(rows: list[dict]) -> list[str]:
    out = ["| # | time (s) | last partial seen | candidates / cancelled | end | result | level / enrolled (dBFS) |",
           "|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["final"] is not None:
            res = f"FINAL: {r['final']}" + (" (max-length cut)" if r.get("forced") else "") + \
                  (f" (merged {r['merged']} pause(s))" if r.get("merged") else "")
        elif r["dropped"]:
            res = f"**DROPPED ({r['dropped']})**: heard \"{r.get('heard', '')}\""
        else:
            res = "(no final: session ended mid-turn?)"
        lv = "" if r.get("level") is None else f"{r['level']:.1f}" + \
             ("" if r.get("caller") is None else f" / {r['caller']} (diff {r['level'] - r['caller']:+.1f})")
        tm = "" if r["start"] is None else f"{r['start']}–{r['end'] if r['end'] is not None else '?'}"
        out.append(f"| {r['utt']} | {tm} | {r['partial'].replace('|', '/')} | {len(r['candidates'])} / {r['cancelled']} "
                   f"| {r['eot'] or ''} | {res.replace('|', '/')} | {lv} |")
    return out


def lost(rows: list[dict]) -> list[dict]:
    """Turns where words were seen or heard (partial / candidate / a dropped turn's text) but no final text came."""
    return [r for r in rows if (r["partial"] or r["candidates"] or r.get("heard")) and not r["final"]]


# end-of-turn presets (2026-11-18): "old" = the energy endpointer as configured; "new" = Silero confirms the end of
# speech (not the start) + the 700 ms speaker-relative long-pause rule (docs/NOISE_FRONTEND.md, end of turn)
EP_PRESETS = {"cfg": None, "old": {"end_vad": "energy", "long_pause_s": 0.0},
              "new": {"end_vad": "silero", "long_pause_s": 0.7}}


def variant(spec: str) -> tuple[dict, dict | None]:
    """'<gate>[|<ep>]': gate 'off' | 'first_turn:10' (the old gate) | 'adaptive:10'; ep 'cfg' (service.yaml, default)
    | 'old' | 'new' -> (frontend overrides, endpointer overrides or None)."""
    gate, _, ep = spec.partition("|")
    if gate == "off":
        fe = {"loudness_gate_db": 0.0}
    else:
        mode, db = gate.split(":")
        fe = {"loudness_gate_mode": mode, "loudness_gate_db": float(db)}
    return fe, EP_PRESETS[ep or "cfg"]


def replay(x, sr, fe, rec, post, base):
    fe, ep = fe if isinstance(fe, tuple) else (fe, None)
    if ep:
        base = replace(base, endpointer=replace(base.endpointer, **ep))
    from kanglish_stt.service.pipeline import StreamSession
    cfg = replace(base, frontend=replace(base.frontend, echo="none", **fe))
    s = StreamSession(cfg, rec, post, sr, slots=False)
    ev = []
    hop = int(0.02 * sr)
    for i in range(0, len(x), hop):
        ev += s.feed(x[i:i + hop])
    return ev + s.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dir", nargs="?", help="session folder (default: newest in data/demo_debug)")
    ap.add_argument("--variants", nargs="*", default=["off", "first_turn:10", "first_turn:13", "adaptive:10"],
                    help="off | first_turn:<dB> (old gate) | adaptive:<dB> (new gate)")
    ap.add_argument("--no-replay", action="store_true")
    a = ap.parse_args()
    d = Path(a.dir) if a.dir else max((ROOT / "data/demo_debug").iterdir(), key=lambda p: p.name)
    x, sr = load_wav(d / "audio.wav")
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    live = [json.loads(line)["ev"] for line in (d / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    fe = meta["settings"].get("frontend", {})
    lv = levels(x, sr)
    rep = [f"# Session {d.name}", "",
           f"Sample rate {sr} Hz, {lv['seconds']} s. Live settings: loudness gate {fe.get('loudness_gate_db')} dB, "
           f"echo {fe.get('echo')}, turn mode {meta['settings'].get('turn_mode')}, "
           f"max utterance {meta['settings'].get('endpointer', {}).get('max_utterance')} s.", "",
           "## Mic input level", "", *(f"- {k}: {v}" for k, v in lv.items()), f"- **verdict: {level_verdict(lv)}**", "",
           "## LIVE (what the service sent)", ""]
    rows = turns(live)
    rep += render(rows)
    gone = lost(rows)
    rep += ["", f"Turns with text on screen but no final text: **{len(gone)}** "
                f"({', '.join(str(r['utt']) + ': ' + (r['dropped'] or 'no final') for r in gone) or 'none'})", ""]
    if not a.no_replay:
        from kanglish_stt.service.pipeline import Postprocessor, ServiceConfig
        from kanglish_stt.service.recognizers import load_recognizer
        base = ServiceConfig.load(ROOT / "configs/service.yaml")
        for k in ("turn_mode", "candidate_silence_ms", "eot_fallback_ms", "partial_interval",
                  "join_window"):
            if k in meta["settings"]:
                base = replace(base, **{k: meta["settings"][k]})
        rec = load_recognizer(base.model, base.dtype)
        post = Postprocessor(base.postprocess, rec.writes_latin_english)
        rep += ["## REPLAY (same audio, loudness gate setting varied)", "",
                "| variant (gate / end of turn) | finals | max-length | long-pause ends | cancellations | dropped by gate | "
                "dropped: no words | words in finals | turns with text seen but lost |",
                "|---|---|---|---|---|---|---|---|---|"]
        detail = []
        for g in a.variants:
            ev = replay(x, sr, variant(g), rec, post, base)
            r2 = turns(ev)
            fs = [r for r in r2 if r["final"]]
            gate = [r for r in r2 if r["dropped"] == "quieter than the caller"]
            nw = [r for r in r2 if r["dropped"] == "no words"]
            rep.append(f"| {g} | {len(fs)} | {sum(bool(r.get('forced')) for r in fs)} | "
                       f"{sum(r['eot'] == 'long_pause' for r in fs)} | {sum(r['cancelled'] for r in r2)} | "
                       f"{len(gate)} | {len(nw)} | {sum(len(r['final'].split()) for r in fs)} | {len(lost(r2))} |")
            detail += ["", f"### gate {g}", "", *render(r2)]
        rep += detail
    text = "\n".join(rep)
    (d / "report.md").write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"\nsaved {d / 'report.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
