"""sv1_F training manifest (CPU). 2026-11-17, docs/history/plans/sv1_F.md (owner decisions 2026-11-17).

    .venv\\Scripts\\python.exe -X utf8 scripts\\data\\build_sv1_F_data.py [--write]   (default: a dry run, nothing written)

Rule (fixed before training; seeded):
  base        sv1_D's training data exactly (auto_v3/train_tel.jsonl): Kanglish clips (its pink copies kept as they
              are), sv1_D's empty-label clips. Two changes to sv1_D's rows:
              - its babble copies (IndicVoices voices, picked from the whole pool) are re-mixed from the clean original
                at the same SNR with voices from the ALLOWED pool (below);
              - its IndicVoices speech share is re-drawn from the ALLOWED pool, same hours, ~40% female by hours
                (gender from IndicVoices' own metadata).
  ALLOWED     IndicVoices train speakers minus dev_natural_kn's (the "nodevspk" pool) minus EVERY speaker whose clip
              the benchmark used (bench_noisy_v1 babble: noisy conditions, their same-call enrolment turns, no-speech
              clips; regenerated from the locked seeds) - owner, 2026-11-17.
  background  BG_SHARE of the Kanglish originals get ONE extra copy ("copy_of" = the original) mixed with a speech
              background at SNR uniform 0-15 dB, kind in equal thirds:
                tv       one broadcast voice (Wikimedia speech files, or one ALLOWED IndicVoices voice, 50/50) + music
                         (Wikimedia Indian music) 9 dB down
                chatter  3 ALLOWED IndicVoices voices (~40% female), or DEMAND OMEETING (60 / 40)
                cafe     DEMAND PRESTO or PSTATION
              Sources: data/train_noise/ (docs/TRAINING_SOURCES.md), none of them in the benchmark; sha1 / md5 checked.
              Mixed at 8 kHz, then telephone band -> 16 kHz like every training clip. Label unchanged (the caller only).
  high voice  Kanglish originals with median F0 >= 220 Hz (the bench's estimator) get ONE extra copy (same audio,
              "copy_of"): more weight on high / female voices we have. Not the bench's 200 Hz "high" band: spk05 (male)
              speaks at a median 207 Hz, so 200 Hz would double 471 of one male speaker's clips (60% of all Kanglish);
              220 Hz selects 292 clips, mostly Q1/Q3 customers and agents (dry run 2026-11-17).
Copies don't count against the 3-per-sentence cap (finetune_nemo.py): a copy is kept exactly when its original is.
Writes data/work/manifests/auto_v8/train_tel.jsonl + experiments/<date>_sv1_F_data/composition.json.
"""
import argparse
import glob
import json
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from kanglish_stt.audio import load_mono, resample, save_wav16, to_tel8k_16k  # noqa: E402
from kanglish_stt.manifest import read_manifest  # noqa: E402
from kanglish_stt.dryrun import Out  # noqa: E402

SEED = 20261117
BG_SHARE, HIGH_F0, FEMALE_SHARE, MAX_S = 0.5, 220.0, 0.40, 8.0
BASE = ROOT / "data/work/manifests/auto_v3/train_tel.jsonl"
POOL = ROOT / "data/work/manifests/external/indicvoices_kn_train_nodevspk_tel.jsonl"
NOISE = ROOT / "data/train_noise"
OUT = ROOT / "data/work/manifests/auto_v8"
AUG = ROOT / "data/work/audio/sv1_F_aug"
EXP = ROOT / "experiments" / f"{date.today().isoformat()}_sv1_F_data"
SR8 = 8000


def bench_iv_clips() -> set[str]:
    """Every IndicVoices clip the benchmark's babble used: the generator is run with audio loading stubbed out
    (the picks depend only on the seed)."""
    from kanglish_stt.bench import suite
    from kanglish_stt.bench import variants as V
    used = set()
    real = V._clip8k
    V._clip8k = lambda p: (used.add(p), np.zeros(SR8, np.float32))[1]
    try:
        rows, spec = suite.load_noisy()
        for i, c in enumerate(rows):
            for _, _, vs in suite.noisy_conditions(i, c, spec, reliability=True):
                if vs.get("type") == "babble_kn":
                    V.noise_signal("babble_kn", SR8, np.random.default_rng(int(vs["seed"])))
                    V.noise_signal("babble_kn", SR8, np.random.default_rng(suite.seed_of("enrol", vs["seed"])))
        ns = suite.bench_config()["nospeech"]
        for k in range(ns["clips_per_kind"]):
            if "babble_kn" in ns["kinds"]:
                V.noise_signal("babble_kn", SR8, np.random.default_rng(suite.seed_of("nospeech", "babble_kn", k)))
    finally:
        V._clip8k = real
    return used


def iv_gender() -> dict[str, str]:
    import pyarrow.parquet as pq
    g = {}
    for f in sorted(glob.glob(str(ROOT / "data/external/indicvoices_kn/kannada/train-*.parquet"))):
        t = pq.read_table(f, columns=["speaker_id", "gender"])
        for s, x in zip(t.column("speaker_id").to_pylist(), t.column("gender").to_pylist()):
            g[f"ivkn_{s}"] = x
    return g


def load8(path) -> np.ndarray:
    x, sr = load_mono(path)
    return resample(x, sr, SR8)


def norm(x):
    return x / (np.sqrt(np.mean(x.astype(np.float64) ** 2)) + 1e-9)


def mix(x, nz, snr):
    px = np.mean(x.astype(np.float64) ** 2) + 1e-12
    pn = np.mean(nz.astype(np.float64) ** 2) + 1e-12
    y = x + nz * np.sqrt(px / (pn * 10 ** (snr / 10)))
    peak = np.abs(y).max()
    return (y / peak * 0.99 if peak > 0.99 else y).astype(np.float32)


def segment(src, n, rng):
    if len(src) < n:
        src = np.tile(src, n // len(src) + 1)
    o = int(rng.integers(0, len(src) - n + 1))
    return src[o:o + n]


def main() -> int:
    ap = argparse.ArgumentParser()
    Out.add_flag(ap)   # 2026-12-01: --write, was --dry-run (a dry run is the default now)
    a = ap.parse_args()
    out = Out(a.write)
    dry = not a.write
    rng = np.random.default_rng(SEED)          # the plan: which clips, kinds, SNRs, the IndicVoices share
    rng_mix = np.random.default_rng(SEED + 1)  # the audio: voices, segments (dry run and build plan the same)

    # ---- sources, checked
    src = json.loads((NOISE / "sources.json").read_text(encoding="utf-8"))
    import hashlib
    for s in src:
        if "sha1" in s:
            h = hashlib.sha1((NOISE / s["file"]).read_bytes()).hexdigest()
            assert h == s["sha1"], f"sha1 changed: {s['file']}"
    bench_files = {p.name for p in (ROOT / "data/bench/noise_sources").rglob("*") if p.is_file()}
    assert not ({Path(s["file"]).name for s in src if "sha1" in s} & bench_files), "a training source is a bench file"
    speech_files = [NOISE / s["file"] for s in src if s.get("use") == "speech"]
    music_files = [NOISE / s["file"] for s in src if s.get("use") == "music"]
    demand = {k: NOISE / f"demand/{k}/ch01.wav" for k in ("PRESTO", "OMEETING", "PSTATION")}

    # ---- IndicVoices: allowed speakers, gender
    used = bench_iv_clips()
    pool = read_manifest(POOL)
    spk_of = {r["audio_filepath"]: r.get("speaker") for r in pool}
    bench_spk = {spk_of.get(p) for p in used} - {None}
    gender = iv_gender()
    allowed = [r for r in pool if r.get("speaker") not in bench_spk and 0.3 <= r["duration"] <= MAX_S]
    allowed_f = [r for r in allowed if gender.get(r["speaker"]) == "Female"]
    allowed_m = [r for r in allowed if gender.get(r["speaker"]) == "Male"]
    print(f"bench used {len(used)} IndicVoices clips from {len(bench_spk)} speakers; allowed pool "
          f"{len(allowed)} clips, {len({r['speaker'] for r in allowed})} speakers "
          f"({len({r['speaker'] for r in allowed_f})} female)", flush=True)

    # ---- sv1_D base
    base = read_manifest(BASE)
    kang = [r for r in base if r.get("label_source") not in ("indicvoices_kn", "noise_empty")]
    empty = [r for r in base if r.get("label_source") == "noise_empty"]
    iv_hours = sum(r["duration"] for r in base if r.get("label_source") == "indicvoices_kn") / 3600
    originals = {}
    for m in ("data/work/manifests/q4/verified_train_tel.jsonl", "data/work/manifests/auto_v2/train_script_tel.jsonl"):
        for r in read_manifest(ROOT / m):
            originals[r["id"]] = r["audio_filepath"]
    clean_path = {r["id"]: (originals[r["id"]] if r.get("augment") else r["audio_filepath"]) for r in kang}
    assert all(clean_path.values()), "a Kanglish clip without its clean original"

    def pick_voices(k):
        """k allowed IndicVoices clips, each female with probability FEMALE_SHARE."""
        out = []
        for _ in range(k):
            lst = allowed_f if rng_mix.random() < FEMALE_SHARE else allowed_m
            out.append(lst[int(rng_mix.integers(0, len(lst)))])
        return out

    cache = {}

    def src8(path):
        if path not in cache:
            cache[path] = load8(path)
        return cache[path]

    rows_out, stats = [], Counter()
    out.mkdir(AUG)

    # 1. sv1_D's babble copies: re-mix with allowed voices (same SNR); pink copies unchanged
    for r in kang:
        aug = r.get("augment") or ""
        if aug.startswith("babble"):
            snr = float(aug.split("_")[1].replace("db", ""))
            dst = AUG / f"{r['id']}_bab.wav"
            if not dry and not dst.exists():
                x = load8(ROOT / clean_path[r["id"]])
                nz = np.zeros(len(x), np.float32)
                for v in pick_voices(4):
                    nz += norm(np.resize(src8(ROOT / v["audio_filepath"]), len(x)))
                out.wav(dst, to_tel8k_16k(mix(x, nz, snr), SR8))
            r = {**r, "audio_filepath": dst.relative_to(ROOT).as_posix(), "augment": f"babble_allowed_{snr:.0f}db"}
            stats["babble_remixed"] += 1
        rows_out.append(r)

    # 2. background-voice copies
    order = rng.permutation(len(kang))
    chosen = [kang[i] for i in order[: int(BG_SHARE * len(kang))]]
    kinds = ["tv", "chatter", "cafe"]
    bg_rows = []
    for j, r in enumerate(chosen):
        kind, snr = kinds[j % 3], float(rng.uniform(0, 15))
        detail = kind
        dst = AUG / f"{r['id']}_bg.wav"
        if kind == "tv":
            use_iv = rng.random() < 0.5
            detail = "tv_iv" if use_iv else "tv_broadcast"
        elif kind == "chatter":
            use_meet = rng.random() >= 0.6
            detail = "chatter_omeeting" if use_meet else "chatter_iv3"
        else:
            scene = "PRESTO" if rng.random() < 0.5 else "PSTATION"
            detail = f"cafe_{scene.lower()}"
        if not dry and not dst.exists():
            x = load8(ROOT / clean_path[r["id"]])
            n = len(x)
            if kind == "tv":
                sp = norm(np.resize(src8(ROOT / pick_voices(1)[0]["audio_filepath"]), n)) if use_iv else \
                    norm(segment(src8(speech_files[int(rng_mix.integers(0, len(speech_files)))]), n, rng_mix))
                mu = norm(segment(src8(music_files[int(rng_mix.integers(0, len(music_files)))]), n, rng_mix))
                nz = sp + 0.35 * mu
            elif kind == "chatter":
                if use_meet:
                    nz = segment(src8(demand["OMEETING"]), n, rng_mix)
                else:
                    nz = sum(norm(np.resize(src8(ROOT / v["audio_filepath"]), n)) for v in pick_voices(3))
            else:
                nz = segment(src8(demand[scene]), n, rng_mix)
            out.wav(dst, to_tel8k_16k(mix(x, np.asarray(nz, np.float32), snr), SR8))
        bg_rows.append({**r, "id": f"{r['id']}_bg", "audio_filepath": dst.relative_to(ROOT).as_posix(),
                        "copy_of": r["id"], "augment": f"{detail}_{snr:.0f}db", "label_source": r.get("label_source")})
        stats[f"bg_{detail}"] += 1

    # 3. high-voice copies (median F0 of the clean original, the bench's estimator)
    from kanglish_stt.bench import variants as V
    f0_cache = EXP / "f0.json"
    f0 = json.loads(f0_cache.read_text(encoding="utf-8")) if f0_cache.exists() else {}
    for r in kang:
        if r["id"] not in f0:
            f0[r["id"]] = V.median_f0(load8(ROOT / clean_path[r["id"]]))
    out.mkdir(EXP)
    out.text(f0_cache, json.dumps(f0))
    hp_rows = [{**r, "id": f"{r['id']}_hp", "audio_filepath": clean_path[r["id"]], "copy_of": r["id"],
                "augment": "high_voice_copy"} for r in kang if (f0.get(r["id"]) or 0) >= HIGH_F0]

    # 4. IndicVoices speech share: allowed speakers, same hours as sv1_D, ~40% female by hours
    def draw(lst, hours):
        by = defaultdict(list)
        for r in lst:
            by[r["speaker"]].append(r)
        for v in by.values():
            rng.shuffle(v)
        spk = list(by)
        rng.shuffle(spk)
        out, h, rnd = [], 0.0, 0
        while h < hours * 3600 and rnd < 20:
            for s in spk:
                if rnd < len(by[s]) and h < hours * 3600:
                    out.append(by[s][rnd])
                    h += by[s][rnd]["duration"]
            rnd += 1
        return out
    iv = draw(allowed_f, FEMALE_SHARE * iv_hours) + draw(allowed_m, (1 - FEMALE_SHARE) * iv_hours)
    iv = [{**r, "label_source": "indicvoices_kn"} for r in iv]
    assert not ({r["speaker"] for r in iv} & bench_spk), "a bench IndicVoices speaker in the speech share"

    rows = rows_out + bg_rows + hp_rows + iv + empty

    def hrs(rs):
        return round(sum(r["duration"] for r in rs) / 3600, 3)
    f0v = [v for v in f0.values() if v]
    comp = {"rule": {"base": "auto_v3 (sv1_D)", "bg_share": BG_SHARE, "bg_snr_db": [0, 15], "high_f0_hz": HIGH_F0,
                     "iv_female_share_hours": FEMALE_SHARE, "seed": SEED},
            "hours": {"kanglish_sv1D": hrs(rows_out), "background_copies": hrs(bg_rows), "high_voice_copies": hrs(hp_rows),
                      "indicvoices_kn": hrs(iv), "noise_empty": hrs(empty), "total": hrs(rows)},
            "clips": {"kanglish_sv1D": len(rows_out), "background_copies": len(bg_rows), "high_voice_copies": len(hp_rows),
                      "indicvoices_kn": len(iv), "noise_empty": len(empty), "total": len(rows)},
            "background_by_kind": {k[3:]: v for k, v in stats.items() if k.startswith("bg_")},
            "sv1D_babble_copies_remixed": stats["babble_remixed"],
            "indicvoices": {"female_hours": hrs([r for r in iv if gender.get(r["speaker"]) == "Female"]),
                            "male_hours": hrs([r for r in iv if gender.get(r["speaker"]) == "Male"]),
                            "speakers": len({r["speaker"] for r in iv}),
                            "bench_clips_excluded": len(used), "bench_speakers_excluded": len(bench_spk)},
            "kanglish_f0": {"clips_with_f0": len(f0v), "median_hz": round(float(np.median(f0v)), 1),
                            "share_high_ge_200": round(float(np.mean(np.array(f0v) >= HIGH_F0)), 4)},
            "noise_sources": f"{len(src)} files, data/train_noise/sources.json", "dry_run": dry}
    print(json.dumps(comp, indent=1))
    out.text(EXP / "composition.json", json.dumps(comp, indent=1))
    out.manifest(OUT / "train_tel.jsonl", rows)
    out.done()
    return 0


if __name__ == "__main__":
    sys.exit(main())
