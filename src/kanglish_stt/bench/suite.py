"""The full benchmark run for one model (scripts/bench/bench.py run --model X) and the locked noisy test set.

Parts (each can be run alone with --parts):
  clean        every clip of the locked test sets (configs/bench.yaml test_sets), unique audio, tagged with its sets
  noisy        bench_noisy_v1 (built from TEST clips only, locked): noise x SNR, pitch, gain, codecs
  reliability  the first reliability_clips of bench_noisy_v1: packet loss, jitter, gap, barge-in
  reconnect    real WebSocket through the service app: drop the connection mid-speech, reconnect, send the rest
  nospeech     hallucination: silence and background sounds without speech
  streams      1 / 2 / 4 real-time streams at once (service settings unchanged, partials on): latency under load
Resources are sampled every 2 s for the whole run (phase = the part running).
"""
import asyncio
import hashlib
import json
import random
import threading
import time
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

import numpy as np

from kanglish_stt.bench import BENCH_DIR, ROOT
from kanglish_stt.bench import variants as V
from kanglish_stt.bench.runner import Engine, bench_config, response_row, save_wav, stream_clip
from kanglish_stt.manifest import read_manifest

PARTS = ("clean", "noisy", "reliability", "reconnect", "nospeech", "streams")
NOISY_DIR = ROOT / "data/work/manifests/bench_noisy_v1"


# ---------------------------------------------------------------- test clips
def test_clips(sets: list[str] | None = None) -> list[dict]:
    """Unique clips (by source file) of the locked test sets, each with 'sets' = every set it is in.
    The reference is the first non-empty one among its sets: test_v2 and test_v2_core have NO reference text in
    their manifests (2026-11-16), so their clips are scored only where test_v2_meta / test_v2_script give one, and
    are otherwise unscored (latency, RTF and output only). Sets that disagree on a clip's reference raise an error
    (checked 2026-11-16: the 68 clips shared by meta and script have identical references)."""
    from kanglish_stt.split_guard import load_locks
    locks = load_locks()
    by_src: dict[str, dict] = {}
    for name in sets or bench_config()["test_sets"]:
        if name not in locks:
            continue
        for r in read_manifest(ROOT / locks[name]["split_dir"] / "test_tel.jsonl"):
            c = by_src.setdefault(r["source_file"], {**r, "text": "", "sets": [], "primary": None})
            if name not in c["sets"]:
                c["sets"].append(name)
            t = (r.get("text") or "").strip()
            if t:
                if c["text"] and c["text"] != r["text"]:
                    raise ValueError(f"clip {r['id']}: different references in {c['primary']} and {name}")
                if not c["text"]:
                    c.update({k: v for k, v in r.items() if v not in (None, "")}, text=r["text"], primary=name)
    for c in by_src.values():
        c["primary"] = c["primary"] or c["sets"][0]
        if not c["text"].strip():
            c["text"] = None   # unscored
    return list(by_src.values())


def pitch_info(clips: list[dict]) -> dict:
    """{audio_filepath: median F0 Hz} for the clean clips (cached in data/bench/cache/pitch.json)."""
    cache = BENCH_DIR / "cache" / "pitch.json"
    known = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
    todo = [c for c in clips if c["audio_filepath"] not in known]
    for c in todo:
        known[c["audio_filepath"]] = V.median_f0(V._clip8k(c["audio_filepath"]))
    if todo:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(known), encoding="utf-8")
    return known


def seed_of(*parts) -> int:
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:8], 16)


# ---------------------------------------------------------------- noisy test set
def build_noisy() -> Path:
    """Write data/work/manifests/bench_noisy_v1/{test_clean,test_tel}.jsonl + variants.json. Refuses to overwrite."""
    cfg = bench_config()["noisy_set"]
    if (NOISY_DIR / "test_tel.jsonl").exists():
        raise SystemExit(f"REFUSED: {NOISY_DIR} exists (locked sets are never rebuilt)")
    rng = random.Random(cfg["seed"])
    from kanglish_stt.split_guard import load_locks
    locks = load_locks()
    picked = []
    half = cfg["clips"] // 2
    for name in ("test_new_speakers", "test_v2"):
        rows = [r for r in read_manifest(ROOT / locks[name]["split_dir"] / "test_tel.jsonl")
                if r["text"].strip() and 1.0 <= float(r.get("duration") or 0) <= 12.0]
        for side in ("C", "A"):  # stratified by side: customers first (60%), agents (40%)
            pool = sorted((r for r in rows if r.get("side") == side), key=lambda r: r["id"])
            k = round(half * (0.6 if side == "C" else 0.4))
            picked += [(name, r) for r in rng.sample(pool, min(k, len(pool)))]
    rng.shuffle(picked)
    ids = {r["id"] for _, r in picked}
    NOISY_DIR.mkdir(parents=True)
    for kind in ("clean", "tel"):
        out = []
        for name in ("test_new_speakers", "test_v2"):
            out += [dict(r, bench_source_set=name) for r in read_manifest(ROOT / locks[name]["split_dir"] / f"test_{kind}.jsonl")
                    if r["id"] in ids]
        order = {r["id"]: i for i, (_, r) in enumerate(picked)}
        out.sort(key=lambda r: order[r["id"]])
        with open(NOISY_DIR / f"test_{kind}.jsonl", "w", encoding="utf-8", newline="\n") as f:
            for r in out:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    sources = {}
    for t, files in V.NOISE_TYPES.items():
        for rel in files:
            p = V.NOISE_DIR / rel
            sources[rel] = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
    agents = [r for r in test_clips(["test_new_speakers"]) if r.get("side") == "A" and r["id"] not in ids]
    spec = {"name": cfg.get("name", "bench_noisy_v1"), "built": time.strftime("%Y-%m-%d"), "config": cfg,
            "noise_sources_sha256": sources, "order": [r["id"] for _, r in picked],
            "bargein_agents": [a["audio_filepath"] for a in random.Random(cfg["seed"] + 1).sample(agents, 50)]}
    (NOISY_DIR / "variants.json").write_text(json.dumps(spec, indent=1, ensure_ascii=False), encoding="utf-8")
    return NOISY_DIR


def noisy_conditions(clip_idx: int, clip: dict, spec: dict, reliability: bool) -> list[tuple[str, str, dict]]:
    """[(condition, family, variant spec)] for one noisy-set clip. Seeds come from the set seed + clip + condition."""
    c = spec["config"]
    cid = clip["id"]
    out = []
    avail = set(V.available_noise_types())
    for t in c["noise_types"]:
        if t not in avail:
            continue
        for snr in c["snr_db"]:
            cond = f"noise:{t}@{snr}"
            out.append((cond, "noise", {"kind": "noise", "type": t, "snr_db": snr, "seed": seed_of(c["seed"], cid, cond)}))
    vc = bench_config().get("variants") or {}
    for band, st in c["pitch_semitones"].items():
        ps = {"kind": "pitch", "semitones": st}
        if vc.get("pitch_method"):   # pv256 from 2026-11-16 (runs 1-3: librosa default, smeared at 8 kHz)
            ps["method"] = vc["pitch_method"]
        out.append((f"pitch:{band}", "pitch", ps))
    for g, db in c["gain_db"].items():
        out.append((f"gain:{g}", "gain", {"kind": "gain", "db": db}))
    for k in c["codecs"]:
        out.append((f"codec:{k}", "codec", {"kind": "codec", "codec": k}))
    for t in (vc.get("line") or {}).get("types", []):   # added 2026-11-18: end of turn with line / room noise
        cond = f"line:{t}"
        lc = {k: v for k, v in vc["line"].items() if k != "types"}
        out.append((cond, "turnend", {"kind": "line", "type": t, **lc, "seed": seed_of(c["seed"], cid, cond)}))
    if reliability:
        for p in c["loss_pct"]:
            cond = f"loss:{p}"
            out.append((cond, "reliability", {"kind": "loss", "pct": p, "frame_ms": 20, "seed": seed_of(c["seed"], cid, cond)}))
        for j in c["jitter_levels"]:
            cond = f"jitter:{j['mean_ms']}+-{j['sd_ms']}"
            out.append((cond, "reliability", {"kind": "jitter", **j, "frame_ms": 20, "seed": seed_of(c["seed"], cid, cond)}))
        out.append(("gap", "reliability", {"kind": "gap", **c["gap"]}))
        agents = spec["bargein_agents"]
        out.append(("bargein", "reliability", {"kind": "bargein", **c["bargein"],
                                               "agent_clip": agents[clip_idx % len(agents)]}))
        if vc.get("bargein_echo_path"):  # added 2026-11-16: the same, through a delayed room / handset echo path
            out.append(("bargein_ir", "reliability", {"kind": "bargein", **c["bargein"], **vc["bargein_echo_path"],
                                                      "agent_clip": agents[clip_idx % len(agents)],
                                                      "seed": seed_of(c["seed"], cid, "bargein_ir")}))
    return out


def load_noisy() -> tuple[list[dict], dict]:
    rows = read_manifest(NOISY_DIR / "test_tel.jsonl")
    spec = json.loads((NOISY_DIR / "variants.json").read_text(encoding="utf-8"))
    return rows, spec


# ---------------------------------------------------------------- no-speech clips
def nospeech_audio(kind: str, k: int, cfg: dict) -> tuple[np.ndarray, dict]:
    n = int(cfg["seconds"] * V.SR)
    rng = np.random.default_rng(seed_of("nospeech", kind, k))
    if kind == "silence":
        x = 10 ** (-60 / 20) * rng.standard_normal(n).astype(np.float32)
        return x, {"kind": "nospeech", "type": "silence", "seed": seed_of("nospeech", kind, k)}
    nz, info = V.noise_signal(kind, n, rng)
    nz = nz / (np.sqrt(np.mean(nz ** 2)) + 1e-9) * 10 ** (cfg["level_dbfs"] / 20)
    return np.clip(nz, -1, 1).astype(np.float32), {"kind": "nospeech", "type": kind, "seed": seed_of("nospeech", kind, k),
                                                   "level_dbfs": cfg["level_dbfs"], "source": info}


def regenerate(row: dict) -> tuple[np.ndarray, int]:
    """Re-create the audio a response heard, from its source path + variant spec (dashboard playback)."""
    v = dict(row.get("variant") or {})
    if v.get("kind") == "nospeech":
        bc = bench_config()["nospeech"]
        k = int(row["clip_id"].rsplit("_", 1)[-1])
        return nospeech_audio(v["type"], k, bc)[0], V.SR
    x = V._clip8k(row["audio_path"])
    if not v or v.get("kind") in (None, "clean", "reconnect", "upload", "live"):
        return x, V.SR
    return V.make(x, v)[0], V.SR


# ---------------------------------------------------------------- the run
class FullRun:
    def __init__(self, model: str, store, parts=PARTS, limit: int | None = None, label: str = "",
                 overrides: dict | None = None, conditions: list[str] | None = None,
                 stream_levels: list[int] | None = None, scored_only: bool = False, enrol: str = "same_call",
                 echo_input: str = "ref"):
        self.model, self.store, self.parts, self.limit, self.label = model, store, list(parts), limit, label
        self.overrides, self.conditions, self.stream_levels = overrides or {}, conditions, stream_levels
        self.scored_only = scored_only
        # enrol (loudness gate / voice lock): "same_call" (2026-11-17, owner): the caller's first turn of the SAME
        # conversation and side, through the same channel condition; "other_clip": the 2026-11-16 method (another
        # clean clip of the speaker; it penalised gain / pitch conditions)
        self.enrol_mode, self.echo_input = enrol, echo_input   # echo_input "flag": agent_speaking only, no reference
        self.cfg = bench_config()
        self.count = defaultdict(int)
        self.worst = defaultdict(list)   # condition -> [(wer, response id, row for regenerate)]

    # ---- setup
    def start(self):
        from kanglish_stt.bench import engines, resources
        rec, load_s, cold_ms = engines.load(self.model)
        self.engine = Engine(rec, offline=True, overrides=self.overrides)
        for s in self.engine.service_cfg.warmup_seconds:  # the service's own warm-up before the first caller
            self.engine.rec.transcribe((0.01 * np.random.default_rng(0).standard_normal(int(16000 * s))).astype(np.float32))
        self.engine.post("warm up")
        from kanglish_stt.service.pipeline import ServiceConfig
        snapshot = {"bench": self.cfg, "service": self.engine.service_cfg.public(),
                    "service_file": ServiceConfig.load(ROOT / "configs/service.yaml").public(),
                    "overrides": self.overrides, "conditions": self.conditions, "stream_levels": self.stream_levels,
                    "scored_only": self.scored_only, "enrol": self.enrol_mode, "echo_input": self.echo_input,
                    "offline_overrides": self.cfg["offline"], "parts": self.parts, "limit": self.limit,
                    "load_s": round(load_s, 2), "first_decode_no_warmup_ms": round(cold_ms, 1),
                    "noisy_set": json.loads((NOISY_DIR / "variants.json").read_text(encoding="utf-8"))
                    if (NOISY_DIR / "variants.json").exists() else None}
        snapshot["noisy_set"] = {k: v for k, v in (snapshot["noisy_set"] or {}).items() if k != "order"} or None
        self.run_id = self.store.start_run(
            "full", self.model, label=self.label, model_sha256=engines.sha256_file(engines.model_file(self.model)),
            model_version=rec.version, hardware=resources.hardware(), config=snapshot)
        from kanglish_stt.bench.store import Store
        sampler_store = Store(test=self.store.test)
        extra = [rec.pid] if hasattr(rec, "pid") else []
        import os
        self.sampler = resources.Sampler(lambda row: sampler_store.add_resource(self.run_id, row),
                                         pids_fn=lambda: [os.getpid(), *extra]).start()
        print(f"run {self.run_id}: {self.model} ({rec.version}) loaded in {load_s:.1f}s, first decode {cold_ms:.0f} ms",
              flush=True)
        return self

    def run(self):
        self.start()
        status = "failed"
        try:
            for part in self.parts:
                self.sampler.phase = part
                t0 = time.time()
                getattr(self, f"part_{part}")()
                print(f"  {part}: {self.count[part]} responses in {time.time() - t0:.0f}s", flush=True)
                self.store.progress(self.run_id, dict(self.count))
            self.save_worst()
            status = "done"
        except KeyboardInterrupt:
            status = "aborted"
            raise
        finally:
            self.sampler.stop()
            self.store.close_run(self.run_id, status)
            if hasattr(self.engine.rec.rec, "close"):
                self.engine.rec.rec.close()
        return self.run_id

    # ---- one response
    def record(self, part: str, x: np.ndarray, clip: dict, condition: str, family: str, variant: dict,
               events: list[dict] | None = None, extra: dict | None = None, ref: str | None = "__clip__") -> int:
        x, fe_info, refsig, enrol = self._frontend_in(x, clip, variant)
        flag = refsig is not None and self.echo_input == "flag"
        out = stream_clip(self.engine, x, ref=refsig, enrol=enrol, agent_flag=flag)
        if out.get("aec_cpu_ms") is not None:
            fe_info["aec"] = {"cpu_ms_per_20ms": round(out["aec_cpu_ms"] / max(1, len(x) / 160), 4), "algo_delay_ms": 0.0,
                              "path": "service (8 kHz stream)"}
        if fe_info or out["dropped"]:
            fe_info["dropped"] = out["dropped"]
        reference = clip.get("text") if ref == "__clip__" else ref
        f0 = self.pitch.get(clip.get("audio_filepath")) if hasattr(self, "pitch") else None
        meta = {"clip_id": clip["id"], "test_set": clip.get("primary") or clip.get("bench_source_set") or part,
                "sets": clip.get("sets") or [], "condition": condition, "family": family,
                "audio_path": clip.get("audio_filepath"), "sample_rate": V.SR, "variant": variant,
                "noise_type": variant.get("type") if variant.get("kind") in ("noise", "nospeech") else None,
                "snr_db": variant.get("snr_db"), "codec": variant.get("codec"),
                "pitch_band": V.pitch_band(f0), "pitch_hz": round(f0, 1) if f0 else None,
                "pitch_shift": variant.get("semitones"), "gain_db": variant.get("db"),
                "dropout": {k: v for k, v in variant.items() if k not in ("kind", "seed")}
                if variant.get("kind") in ("loss", "jitter", "gap", "bargein", "reconnect") else None,
                "speaker": clip.get("speaker"), "gender": clip.get("gender"), "side": clip.get("side"),
                "duration_s": round(len(x) / V.SR, 3), **(extra or {})}
        row = response_row(out, reference, meta)
        row["frontend"] = fe_info
        if family == "nospeech":
            row["hallucination"] = bool(out["text"].strip())
        evs = list(events or [])
        for e in evs:
            if e["kind"] == "gap":
                e["recovery_ms"] = self._recovery(out["events"], e["at_s"], e["at_s"] + e["duration_ms"] / 1000)
            if e["kind"] == "barge_in":
                # the customer starts at at_s over the agent's echo. recovery_ms = how long until the system is in
                # a turn that covers the customer: 0 when a turn was already open (the echo opened it: the customer's
                # words join it, echo words may be inserted), else the first speech_start emitted after at_s.
                starts = [ev for ev in out["events"] if ev["type"] == "speech_start"]
                ends = [ev for ev in out["events"] if ev["type"] in ("final", "turn_discarded")]
                open_at = any(s_["t"] <= e["at_s"] and not any(s_["t"] <= f["t"] <= e["at_s"] for f in ends)
                              for s_ in starts)
                e.setdefault("detail", {})["echo_triggered_vad"] = bool(starts and starts[0]["t"] < e["at_s"])
                e["detail"]["merged_with_echo"] = open_at
                after = [ev for ev in starts if ev["t"] >= e["at_s"]]
                e["recovery_ms"] = 0.0 if open_at else (round(1000 * (after[0]["t"] - e["at_s"]), 1) if after else None)
        for e in out["events"]:
            if e["type"] == "candidate_cancelled":
                evs.append({"kind": "candidate_cancelled", "at_s": e["t"]})
        # dropout events: one summary row per response, not one per lost frame
        lost = [e for e in evs if e["kind"] in ("dropout", "late_frames")]
        evs = [e for e in evs if e["kind"] not in ("dropout", "late_frames")]
        if lost:
            evs.append({"kind": lost[0]["kind"], "at_s": lost[0]["at_s"], "duration_ms": sum(e["duration_ms"] for e in lost),
                        "detail": {"frames": len(lost), "first_s": lost[0]["at_s"], "last_s": lost[-1]["at_s"]}})
        rid = self.store.add_response(self.run_id, row, out["timings"], evs)
        self.count[part] += 1
        if self.count[part] % 100 == 0:
            self.store.progress(self.run_id, dict(self.count))
            print(f"    {part}: {self.count[part]}", flush=True)
        if family != "clean" and row.get("n_words"):
            wer = (row["subs"] + row["dels"] + row["ins"]) / row["n_words"]
            flagged = any(s["outcome"] == "wrong" for s in row["slots"].values() if s["expected"] is not None)
            self.worst[condition].append((wer, flagged, rid, {"clip_id": clip["id"], "audio_path": clip.get("audio_filepath"),
                                                               "variant": variant}))
        if family == "nospeech" and row.get("hallucination"):
            self.worst[condition].append((1.0, True, rid, {"clip_id": clip["id"], "audio_path": None, "variant": variant}))
        return rid

    def wanted(self, condition: str) -> bool:
        import fnmatch
        return not self.conditions or any(fnmatch.fnmatch(condition, c) for c in self.conditions)

    def _frontend_in(self, x, clip, variant):
        """The agent reference for the echo gate (AEC runs inside the session) and the caller enrolment audio."""
        fe = self.engine.cfg.frontend
        info, refsig, enrol = {}, None, None
        if variant.get("kind") == "bargein" and fe.echo != "none":
            agent = V._clip8k(variant["agent_clip"])   # the agent's playback, from t = 0 (what the TTS sent)
            refsig = np.zeros(len(x), np.float32)
            refsig[: min(len(agent), len(x))] = agent[: len(x)]
            # 2026-11-17: AEC runs inside the session (the live service's 8 kHz streaming path, frame by frame);
            # runs 13 / 15 used the offline 16 kHz worker method "aec" before the session
        if fe.loudness_gate_mode == "adaptive" and fe.loudness_gate_db > 0 and self.enrol_mode == "same_call":
            # the adaptive gate learns from every accepted caller turn: give it the caller's earlier turns of the same
            # call (oldest first, at most gate_history), each through the clip's channel, as a live call would have
            es = self._earlier_turns(clip)
            if es:
                enrol = [self._enrol_audio(e, variant) for e in es]
                info["enrol"] = [e["id"] for e in es]
            elif clip.get("conversation"):
                info["enrol"] = "first turn of the call: accepted, enrols the caller"
        elif fe.loudness_gate_db > 0:
            if self.enrol_mode == "same_call":
                e = self._enrol_same_call(clip)
                if e is not None:
                    enrol = self._enrol_audio(e, variant)
                    info["enrol"] = e["id"]
                elif clip.get("conversation"):
                    info["enrol"] = "first turn of the call: accepted, enrols the caller"
            else:
                e = self._enrol_clip(clip)
                if e is not None:
                    enrol = V._clip8k(e["audio_filepath"])
                    info["enrol"] = e["id"]
        return x, info, refsig, enrol

    def _enrol_same_call(self, clip):
        """As in a real call: the caller's first turn (>= enrol_min_s) of the SAME conversation and side (one person
        per side of a call, also for 'agent_pool'). None when this clip is that first turn (accepted: it enrols).
        No-speech clips: a seeded real caller turn (as before)."""
        if not hasattr(self, "_by_call"):
            self._by_call = defaultdict(list)
            for c in test_clips():
                if c.get("conversation"):
                    self._by_call[self._call_key(c)].append(c)
            for v in self._by_call.values():
                v.sort(key=lambda c: (int(c.get("turn") or 0), c["id"]))
        if not clip.get("conversation"):
            return self._enrol_clip(clip)
        need = self.engine.cfg.frontend.enrol_min_s
        call = [c for c in self._by_call.get(self._call_key(clip), [])
                if float(c.get("duration") or 0) >= need]
        if not call:
            return None
        first = call[0]
        if first["id"] == clip["id"] or int(first.get("turn") or 0) >= int(clip.get("turn") or 0):
            return None
        return first

    def _earlier_turns(self, clip):
        """Adaptive gate: the caller's turns (>= enrol_min_s) before this one in the SAME call, the last gate_history
        of them, oldest first. No-speech clips (no call): the seeded caller of _enrol_clip and that speaker's next
        clips (same side), as the turns a caller had before the background came in."""
        fe = self.engine.cfg.frontend
        first = self._enrol_same_call(clip)          # also builds self._by_call
        if first is None:
            return []
        if not clip.get("conversation"):
            same = [c for c in self._by_spk.get(first.get("speaker"), []) if c.get("side") == first.get("side")]
            return (same or [first])[:fe.gate_history]
        call = [c for c in self._by_call.get(self._call_key(clip), [])
                if float(c.get("duration") or 0) >= fe.enrol_min_s
                and int(c.get("turn") or 0) < int(clip.get("turn") or 0) and c["id"] != clip["id"]]
        return call[-fe.gate_history:]

    @staticmethod
    def _call_key(c):
        """One recorded call side = one person: batch, conversation, side and (Q4: several speakers recorded the same
        conversation number) the speaker, unless the id is a pool of people ('agent_pool')."""
        spk = str(c.get("speaker") or "")
        return (c.get("batch"), c["conversation"], c.get("side"), "" if spk.endswith("pool") else spk)

    def _enrol_audio(self, e, variant):
        """The enrolment turn through the same channel as the clip (same call: same gain, pitch, codec, background
        type and SNR; another noise segment)."""
        x = V._clip8k(e["audio_filepath"])
        if variant.get("kind") in ("noise", "codec", "gain", "pitch"):
            x, _ = V.make(x, {**variant, "seed": seed_of("enrol", variant.get("seed", 0))})
        return x

    def _enrol_clip(self, clip):
        """Another clean clip of the same speaker (>= 2 s, first by id): the caller's earlier turn in the call.
        No-speech clips get a seeded caller from bench_noisy_v1 (background must be rejected against a real caller)."""
        if not hasattr(self, "_by_spk"):
            self._by_spk = defaultdict(list)
            for c in sorted(test_clips(), key=lambda c: c["id"]):
                if c.get("speaker") and float(c.get("duration") or 0) >= 2.0:
                    self._by_spk[c["speaker"]].append(c)
        spk = clip.get("speaker")
        if spk and str(spk).endswith("pool"):
            return None   # "agent_pool": many people under one id; the session enrols on its first turn instead
        if spk:
            same = [c for c in self._by_spk.get(spk, []) if c["source_file"] != clip.get("source_file")]
            same_side = [c for c in same if c.get("side") == clip.get("side")]
            pick = (same_side or same or [None])[0]
            return pick
        pool = [c for cs in self._by_spk.values() for c in cs if c.get("side") == "C"]
        return pool[seed_of("enrol", clip["id"]) % len(pool)] if pool else None

    @staticmethod
    def _recovery(events, gap_start, gap_end):
        """0 when the turn simply continued over the gap; when the gap closed the turn: the time from the gap's end
        until the next speech_start was emitted (the system noticed speech again). None: speech never resumed."""
        closed = [e for e in events if e["type"] in ("final", "turn_discarded") and gap_start <= e["t"] <= gap_end + 0.5]
        if not closed:
            return 0.0
        nxt = [e for e in events if e["type"] == "speech_start" and e["t"] >= gap_end]
        return round(1000 * (nxt[0]["t"] - gap_end), 1) if nxt else None

    # ---- parts
    def part_clean(self):
        clips = test_clips()
        if self.scored_only:   # only clips with a reference (the 530 test_v2-only clips add latency, not accuracy)
            clips = [c for c in clips if c["text"]]
        clips = clips[: self.limit] if self.limit else clips
        self.pitch = pitch_info(clips)
        for c in clips:
            self.record("clean", V._clip8k(c["audio_filepath"]), c, "clean", "clean", {"kind": "clean"})

    def _noisy(self):
        rows, spec = load_noisy()
        rows = rows[: self.limit] if self.limit else rows
        if not hasattr(self, "pitch"):
            self.pitch = {}
        self.pitch.update(pitch_info(rows))
        return rows, spec

    def part_noisy(self):
        rows, spec = self._noisy()
        for i, c in enumerate(rows):
            x = V._clip8k(c["audio_filepath"])
            for cond, fam, vs in noisy_conditions(i, c, spec, reliability=False):
                if not self.wanted(cond):
                    continue
                y, ev = V.make(x, dict(vs))
                self.record("noisy", y, c, cond, fam, vs, ev)

    def part_reliability(self):
        rows, spec = self._noisy()
        n = spec["config"]["reliability_clips"]
        for i, c in enumerate(rows[:n]):
            x = V._clip8k(c["audio_filepath"])
            for cond, fam, vs in noisy_conditions(i, c, spec, reliability=True):
                if fam != "reliability" or not self.wanted(cond):
                    continue
                y, ev = V.make(x, dict(vs))
                self.record("reliability", y, c, cond, fam, vs, ev)

    def part_nospeech(self):
        cfg = self.cfg["nospeech"]
        avail = set(V.available_noise_types()) | {"silence"}
        k_max = min(cfg["clips_per_kind"], self.limit or 10 ** 9)
        for kind in cfg["kinds"]:
            if kind not in avail or not self.wanted(f"nospeech:{kind}"):
                continue
            for k in range(k_max):
                x, vs = nospeech_audio(kind, k, cfg)
                clip = {"id": f"nospeech_{kind}_{k}", "primary": "nospeech"}
                self.record("nospeech", x, clip, f"nospeech:{kind}", "nospeech", vs, ref=None)

    def part_reconnect(self):
        """Real WebSocket: the service app (same loaded model) on 127.0.0.1, a client that drops the connection
        mid-speech and reconnects. Both halves are paced in real time."""
        import uvicorn

        from kanglish_stt.realcalls import RealCallsConfig
        from kanglish_stt.service.app import create_app
        app = create_app(self.engine.service_cfg, recognizer=self.engine.rec.rec, real_calls=RealCallsConfig(enabled=False))
        port = 8095
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
        th = threading.Thread(target=server.run, daemon=True)
        th.start()
        while not server.started:
            time.sleep(0.1)
        rows, spec = self._noisy()
        cfg = spec["config"]["reconnect"]
        try:
            for c in rows[: min(cfg["clips"], self.limit or 10 ** 9)]:
                x = V._clip8k(c["audio_filepath"])
                res = asyncio.run(self._reconnect_one(port, x, cfg["cut_frac"]))
                self._record_ws(c, x, res, cfg)
        finally:
            server.should_exit = True
            th.join(10)

    async def _reconnect_one(self, port: int, x: np.ndarray, cut_frac: float) -> dict:
        import websockets
        pcm = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
        fr = x[: len(x) // 160 * 160].reshape(-1, 160)
        e = np.mean(fr ** 2, axis=1)
        act = np.flatnonzero(e > e.max() * 1e-3)
        cut = int((act[0] + cut_frac * (act[-1] - act[0])) * 160) if len(act) else len(x) // 2
        cut -= cut % 160
        url = f"ws://127.0.0.1:{port}/v1/stream?sample_rate=8000&slots=1"
        got1, got2 = [], []

        async def send(ws, a, b, got):
            t0 = time.perf_counter()
            for k, i in enumerate(range(a, b, 320)):
                await asyncio.sleep(max(0.0, t0 + k * 0.02 - time.perf_counter()))
                await ws.send(pcm[i:min(i + 320, b)])
                while True:  # drain what arrived
                    try:
                        got.append((time.perf_counter(), json.loads(await asyncio.wait_for(ws.recv(), 0.0001))))
                    except (asyncio.TimeoutError, TimeoutError):
                        break
        async with websockets.connect(url) as ws:
            ready = json.loads(await ws.recv())
            await send(ws, 0, cut * 2, got1)
        t_drop = time.perf_counter()  # connection closed mid-speech (no "end")
        token = ready.get("resume_token")   # frontend.resume_s > 0: reconnect into the same session
        async with websockets.connect(url + (f"&resume={token}" if token else "")) as ws:
            ready2 = json.loads(await ws.recv())
            t_ready = time.perf_counter()
            await send(ws, cut * 2, len(pcm), got2)
            await ws.send("end")
            while True:
                m = json.loads(await ws.recv())
                got2.append((time.perf_counter(), m))
                if m["type"] == "end":
                    break
        first = [t for t, m in got2 if m["type"] in ("speech_start", "partial", "final_candidate", "final")]
        return {"cut_s": cut / V.SR, "reconnect_ms": 1000 * (t_ready - t_drop),
                "recovery_ms": 1000 * (first[0] - t_ready) if first else None,
                "finals": [m for _, m in got1 + got2 if m["type"] == "final" and not m.get("joined")],
                "lost_before_drop": not any(m["type"] == "final" for _, m in got1),
                "resumed": bool(ready2.get("resumed"))}

    def _record_ws(self, c, x, res, cfg):
        from kanglish_stt.bench.runner import response_row
        finals = res["finals"]
        out = {"finals": finals, "raw": " ".join(f["raw"] for f in finals if f["raw"]),
               "text": " ".join(f["text"] for f in finals if f["text"]),
               "confidence": None, "low_conf_words": [], "flags": [], "rtf": None, "model_calls": None,
               "model_ms_total": None}
        vs = {"kind": "reconnect", "cut_frac": cfg["cut_frac"], "cut_s": round(res["cut_s"], 3)}
        meta = {"clip_id": c["id"], "test_set": c.get("bench_source_set") or "bench_noisy_v1", "sets": [],
                "condition": "reconnect", "family": "reliability", "audio_path": c["audio_filepath"],
                "sample_rate": V.SR, "variant": vs, "dropout": vs, "speaker": c.get("speaker"),
                "gender": c.get("gender"), "side": c.get("side"), "duration_s": round(len(x) / V.SR, 3)}
        row = response_row(out, c["text"], meta)
        timings = [{"turn_idx": k, "speech_start_s": f["start"], "speech_end_s": f["end"],
                    "final_candidate_ms": f.get("stt_latency_ms"), "end_of_turn_ms": f.get("eot_latency_ms"),
                    "model_ms": f.get("model_ms"), "cleanup_ms": f.get("post_ms"), "slots_ms": f.get("slots_ms"),
                    "endpoint_wait_ms": f.get("endpoint_wait_ms"), "first_turn": k == 0, "realtime": True}
                   for k, f in enumerate(finals)]
        ev = [{"kind": "reconnect", "at_s": res["cut_s"], "duration_ms": round(res["reconnect_ms"], 1),
               "recovery_ms": round(res["recovery_ms"], 1) if res["recovery_ms"] is not None else None,
               "detail": {"turn_lost_at_drop": res["lost_before_drop"] and not res["resumed"],
                          "resumed": res["resumed"]}}]
        self.store.add_response(self.run_id, row, timings, ev)
        self.count["reconnect"] += 1

    def part_streams(self):
        """N real-time streams at once through one loaded model (the service's settings, partials on). Each stream
        plays test clips with pauses between them. Latency is wall time: the frame that ended the speech was sent ->
        the final_candidate came back."""
        cfg = self.cfg["streams"]
        clips = [c for c in test_clips([cfg["set"]]) if 1.0 <= float(c.get("duration") or 0) <= 8.0]
        rng = random.Random(7)
        rng.shuffle(clips)
        live_cfg = replace(self.engine.service_cfg, join_window=0.0)
        for n in (self.stream_levels or cfg["levels"]):
            self.sampler.phase, self.sampler.streams = f"streams_{n}", n
            stop = time.perf_counter() + (cfg["seconds"] if not self.limit else 8)
            threads = [threading.Thread(target=self._one_stream, args=(k, n, clips[k::n], live_cfg, stop, cfg))
                       for k in range(n)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.sampler.streams = None

    def _one_stream(self, k: int, n: int, clips: list[dict], live_cfg, stop: float, cfg: dict):
        from kanglish_stt.service.pipeline import StreamSession
        from kanglish_stt.bench.runner import response_row
        rng = random.Random(100 + k)
        s = StreamSession(live_cfg, self.engine.rec, self.engine.post, V.SR, self.engine.run, slots=True)
        t0 = time.perf_counter()
        pos = 0
        sent_at = {}
        first = True
        for c in clips:
            if time.perf_counter() > stop:
                break
            x = V._clip8k(c["audio_filepath"])
            x = np.concatenate([x, np.zeros(int(rng.uniform(*cfg["pause_s"]) * V.SR), np.float32)])
            start_pos = pos
            evs = []
            for i in range(0, len(x), 160):
                target = t0 + (pos + 160) / V.SR
                time.sleep(max(0.0, target - time.perf_counter()))
                chunk = x[i:i + 160]
                pos += len(chunk)
                sent_at[pos] = time.perf_counter()
                for e in s.feed(chunk):
                    evs.append((time.perf_counter(), e))
            finals = [e for _, e in evs if e["type"] == "final" and not e.get("joined")]
            if not finals:
                continue
            timings = []
            for j, f in enumerate(finals):
                end_pos = int((f["end"] - live_cfg.endpointer.end_pad) * V.SR)
                end_pos = min(sent_at, key=lambda p: abs(p - end_pos))
                cand = [t for t, e in evs if e["type"] == "final_candidate" and e["utterance"] == f["utterance"]]
                fin = [t for t, e in evs if e is f]
                timings.append({"turn_idx": j, "speech_start_s": round(f["start"] - start_pos / V.SR, 3),
                                "speech_end_s": round(f["end"] - live_cfg.endpointer.end_pad - start_pos / V.SR, 3),
                                "final_candidate_ms": round(1000 * (cand[-1] - sent_at[end_pos]), 1) if cand else None,
                                "end_of_turn_ms": round(1000 * (fin[0] - sent_at[end_pos]), 1) if fin else None,
                                "model_ms": f["model_ms"], "cleanup_ms": f["post_ms"], "slots_ms": f.get("slots_ms"),
                                "endpoint_wait_ms": f.get("endpoint_wait_ms"), "first_turn": first and j == 0,
                                "streams": n, "realtime": True,
                                "candidate_cancelled": sum(1 for _, e in evs if e["type"] == "candidate_cancelled"
                                                           and e["utterance"] == f["utterance"]),
                                "forced_cut": bool(f.get("forced_cut")), "reason": (f.get("end_of_turn") or {}).get("reason")})
            first = False
            out = {"finals": finals, "raw": " ".join(f["raw"] for f in finals if f["raw"]),
                   "text": " ".join(f["text"] for f in finals if f["text"]), "confidence": None, "low_conf_words": [],
                   "flags": [], "rtf": None, "model_calls": None, "model_ms_total": None}
            meta = {"clip_id": c["id"], "test_set": cfg["set"], "sets": c.get("sets") or [], "condition": f"streams:{n}",
                    "family": "streams", "audio_path": c["audio_filepath"], "sample_rate": V.SR,
                    "variant": {"kind": "clean", "stream": k, "streams": n}, "speaker": c.get("speaker"),
                    "gender": c.get("gender"), "side": c.get("side"), "duration_s": round(len(x) / V.SR, 3)}
            self.store_lock_add(response_row(out, c["text"], meta), timings)

    _store_lock = threading.Lock()

    def store_lock_add(self, row, timings):
        with self._store_lock:
            self.store.add_response(self.run_id, row, timings)
            self.count["streams"] += 1

    # ---- saved audio for the worst / flagged variants
    def save_worst(self):
        k = self.cfg["save_audio"]["worst_per_condition"]
        out_dir = BENCH_DIR / ("audio_testdb" if self.store.test else "audio") / f"run_{self.run_id}"
        saved = 0
        for cond, items in self.worst.items():
            items.sort(key=lambda t: -t[0])
            keep = {rid: (r, "worst") for _, _, rid, r in items[:k]}
            if self.cfg["save_audio"]["flagged"]:
                for _, fl, rid, r in items:
                    if fl and rid not in keep:
                        keep[rid] = (r, "flagged")
            for rid, (r, reason) in keep.items():
                try:
                    y, sr = regenerate(r)
                except Exception as e:  # noqa: BLE001
                    print(f"    could not re-create {r['clip_id']} {cond}: {e}", flush=True)
                    continue
                p = save_wav(out_dir / cond.replace(":", "_").replace("@", "_") / f"{r['clip_id']}_{rid}.wav", y, sr)
                self.store.add_audio(rid, p, reason)
                saved += 1
        print(f"  saved audio: {saved} files (worst {k} per condition + flagged)", flush=True)
