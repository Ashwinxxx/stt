"""Q4 recordings (E:\\RAW VOICE RECORDINGS, read-only): overlap with everything we already have, then copy new audio.

    .venv\\Scripts\\python.exe scripts\\data\\audit_q4.py --features      # decode + fingerprint all (CPU, low priority)
    .venv\\Scripts\\python.exe scripts\\data\\audit_q4.py --match         # duplicate classes + report
    .venv\\Scripts\\python.exe scripts\\data\\audit_q4.py --copy          # copy truly new audio to data/raw/q4_2026-11/<spkNN>/

Duplicate classes for each new file (first that applies):
  exact       same file bytes as a reference (sha256)
  reencoded   same decoded audio (16 kHz mono int16 sha256), or the same recording through a lossy re-encode:
              fingerprint match (below)
  near        same conversation + turn + side as a reference AND duration within 0.3 s
  internal    a copy of another new file (keeps the first, in path order)
  new         none of the above
Fingerprint: log-mel (24 bands, 8 kHz band-limited), per-band mean removed, 10 frames/s. Candidates: duration within
0.5 s and global-feature cosine >= 0.97; match if the best of +-1 s alignments has mean frame cosine >= 0.90 over
>= 80 % of the shorter clip.
References: every recording of the audit (data/raw, train/dev/test/unused), golden clips, all benchmark audio.
Speaker folders -> spk01..spk06 (alphabetical); the name map stays in data/work/q4_audit/ (git-ignored). Non-audio
files (pdf, zip, mp4) are skipped. E: is never written.
"""
import argparse
import csv
import ctypes
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
from kanglish_stt.dryrun import Out  # noqa: E402

SRC = Path("E:/RAW VOICE RECORDINGS")
WORK = ROOT / "data/work/q4_audit"
# private (folder paths / names of people): classes.jsonl and name_map.json, git-ignored (moved here 2026-11-18)
PRIVATE = ROOT / "data/private"
AUDIO_EXT = (".wav", ".m4a", ".wav_", ".m4a_")
MIN_FP_SECONDS = 2.5  # fingerprint matches only between clips this long
NAME = re.compile(r"(?i)^[a-z]?(\d+)[\s_-]*t?\s*(\d+)\s*([ac])?\b")


def low_priority():
    try:
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00004000)
    except Exception:  # noqa: BLE001
        pass


# Folder names are people's names: the folder -> spkNN map and the "someone else inside this folder" rules live in
# data/private/speakers.json (git-ignored; 2026-11-11 moved out of the code, 2026-11-18 out of q4_audit). Keys: "pseudonym"
# {folder: spkNN}, "subfolder_speaker" {folder: {sub-folder prefix (lower case): folder name of that speaker}}.
_SPEAKERS = ROOT / "data/private/speakers.json"
_PRIVATE = json.loads(_SPEAKERS.read_text(encoding="utf-8")) if _SPEAKERS.exists() \
    else {"pseudonym": {}, "subfolder_speaker": {}}
PSEUDONYM = _PRIVATE["pseudonym"]
GENDER = {"spk01": "M", "spk02": "M", "spk03": "F", "spk04": "M", "spk05": "M", "spk06": "M", "spk07": "M"}
HELD_OUT = {"spk03", "spk04"}  # test_new_speakers (decision 2026-11-10): nothing from them in training


def person_of(path: str) -> str:
    """Each folder is one person voicing both sides, except listed sub-folders that hold another speaker
    (decision 2026-11-10; rules in speakers.json)."""
    rel = Path(path).relative_to(SRC).parts
    top, sub = rel[0], (rel[1] if len(rel) > 2 else "")
    for prefix, who in _PRIVATE["subfolder_speaker"].get(top, {}).items():
        if sub.lower().startswith(prefix):
            return who
    return top


_SCRIPT_LOAN = None
_SCRIPT_LINE = None


def script_line(key) -> str | None:
    """The script text at (conversation, turn, side); side None = either."""
    global _SCRIPT_LINE
    if not key:
        return None
    if _SCRIPT_LINE is None:
        _SCRIPT_LINE = {}
        for l in open(ROOT / "data/work/transcripts/lines.jsonl", encoding="utf-8"):
            r = json.loads(l)
            _SCRIPT_LINE.setdefault((str(r["conversation"]), str(r["turn"]), str(r["side"]).upper()), r["text"])
    conv, turn, side = key
    for sd in ([side] if side else ["C", "A"]):
        t = _SCRIPT_LINE.get((conv, turn, sd))
        if t:
            return t
    return None


def loan_type_of(path: str, key) -> str | None:
    """home / personal / business ... from the folder name, else from the conversation's script lines."""
    global _SCRIPT_LOAN
    low = str(Path(path).relative_to(SRC)).lower()
    for w in ("business", "personal", "home", "gold", "vehicle", "education", "mortgage"):
        if w in low:
            return w
    if not key:
        return None
    if _SCRIPT_LOAN is None:
        from kanglish_stt.slots import loan_type
        _SCRIPT_LOAN = {}
        for l in open(ROOT / "data/work/transcripts/lines.jsonl", encoding="utf-8"):
            r = json.loads(l)
            c = str(r["conversation"])
            if c not in _SCRIPT_LOAN:
                t = loan_type(r.get("text") or "")
                if t:
                    _SCRIPT_LOAN[c] = t
    return _SCRIPT_LOAN.get(key[0])


def key_of(name: str):
    """(conversation, turn, side) from a file name, e.g. '656 T4C_.wav', 'B99 T6 A.wav 2026...', '1439 T5 C.WAV'."""
    stem = Path(name).name
    m = re.match(r"(?i)^\s*([a-z]?)(\d+)\s*[_-]?\s*t\s*(\d+)\s*([ac])?", stem)
    if not m:  # '169-9.m4a', '182 1 (1).m4a': conversation-turn, no side
        m2 = re.match(r"^\s*(\d+)[-\s]+(\d+)", stem)
        return (m2.group(1), m2.group(2), None) if m2 else None
    prefix = m.group(1).upper()
    prefix = "" if prefix == "C" else prefix  # our Q3 files: 'C9 T1 A' = conversation 9; 'B99' stays its own series
    return (prefix + m.group(2), m.group(3), (m.group(4) or "").upper() or None)


def features(path: str):
    from kanglish_stt.audio import load_mono, resample
    try:
        b = Path(path).read_bytes()
        x, sr = load_mono(path)
    except Exception as e:  # noqa: BLE001
        return {"path": path, "error": str(e)[:120]}
    x16 = resample(x, sr, 16000).astype(np.float32)
    pcm = np.clip(x16 * 32767, -32768, 32767).astype("<i2").tobytes()
    x8 = resample(x16, 16000, 8000)
    n, hop = 256, 80  # 32 ms frames, 10 ms hop at 8 kHz
    if len(x8) < n:
        x8 = np.pad(x8, (0, n - len(x8)))
    frames = np.lib.stride_tricks.sliding_window_view(x8, n)[::hop] * np.hanning(n)
    spec = np.abs(np.fft.rfft(frames, axis=1)) ** 2
    edges = np.linspace(0, spec.shape[1], 25).astype(int)
    mel = np.log(np.stack([spec[:, a:b].sum(1) for a, b in zip(edges[:-1], edges[1:])], 1) + 1e-8)
    mel = mel - mel.mean(0)
    t = mel.shape[0] // 10 * 10
    fp = mel[:t].reshape(-1, 10, 24).mean(1) if t else mel.mean(0, keepdims=True)  # 10 frames/s
    g = np.concatenate([mel.std(0), np.abs(np.diff(mel, axis=0)).mean(0)])
    return {"path": path, "bytes_sha": hashlib.sha256(b).hexdigest(), "pcm_sha": hashlib.sha256(pcm).hexdigest(),
            "duration": round(len(x16) / 16000, 3), "fp": fp.astype(np.float16), "g": g.astype(np.float32)}


def ref_paths() -> list[tuple[str, str]]:
    """[(path, where)] for every reference recording."""
    from kanglish_stt.benchmarks import BENCHMARKS
    from kanglish_stt.manifest import read_manifest
    from kanglish_stt.split_guard import load_locks
    use = defaultdict(set)
    for s in ("train", "dev", "test"):
        for e in read_manifest(ROOT / f"data/work/manifests/v2/{s}_clean.jsonl"):
            use[e["source_file"]].add(s)
    for name, lock in load_locks().items():
        for e in read_manifest(ROOT / lock["split_dir"] / "test_clean.jsonl"):
            use[e["source_file"]].add(f"locked:{name}")
    out = []
    for row in csv.DictReader(open(ROOT / "data/work/audit_batch2/files.csv", encoding="utf-8")):
        if row["decodable"] == "True" or row.get("decodable") == "1":
            out.append((str(ROOT / "data/raw" / row["path"]), "+".join(sorted(use.get(row["path"], {"unused"})))))
    for g in sorted((ROOT / "tests/golden/clips").glob("*.wav")):
        out.append((str(g), "golden"))
    for name, loader in BENCHMARKS.items():
        out += [(str(r["audio"]), f"benchmark:{name}") for r in loader()]
    return out


def new_paths() -> list[tuple[str, str]]:
    out = []
    for spk in sorted(os.listdir(SRC)):
        for dp, _, fs in os.walk(SRC / spk):
            for f in sorted(fs):
                if f.lower().endswith(AUDIO_EXT):
                    out.append((str(Path(dp) / f), spk))
    return out


def run_features(paths: list[str], out: Path, workers: int, w):
    done = set()
    if out.exists():
        done = {json.loads(l)["path"] for l in open(out, encoding="utf-8")}
    todo = [p for p in paths if p not in done]
    print(f"{out.name}: {len(todo)} to do ({len(done)} done)", flush=True)
    fp_dir = out.with_suffix("")
    if not w.write:     # the features are only kept on disk: a dry run does not compute them
        print(f"DRY RUN: would compute features of {len(todo)} files into {out} and {fp_dir}")
        return
    w.mkdir(fp_dir)
    with Pool(workers, initializer=low_priority) as pool, w.open(out, "a") as f:
        for i, r in enumerate(pool.imap(features, todo, chunksize=16), 1):
            if "fp" in r:
                k = hashlib.md5(r["path"].encode()).hexdigest()
                w.savez(fp_dir / f"{k}.npz", fp=r.pop("fp"), g=r.pop("g"))
                r["fp_file"] = k
            f.write(json.dumps(r) + "\n")
            if i % 1000 == 0:
                f.flush()
                print(f"  {i}/{len(todo)}", flush=True)


def load_feats(path: Path) -> list[dict]:
    rows = [json.loads(l) for l in open(path, encoding="utf-8")]
    fp_dir = path.with_suffix("")
    for r in rows:
        if r.get("fp_file"):
            z = np.load(fp_dir / f"{r['fp_file']}.npz")
            r["fp"], r["g"] = z["fp"].astype(np.float32), z["g"]
    return rows


def aligned_sim(a: np.ndarray, b: np.ndarray) -> float:
    a = a / (np.linalg.norm(a, axis=1, keepdims=True) + 1e-8)
    b = b / (np.linalg.norm(b, axis=1, keepdims=True) + 1e-8)
    short = min(len(a), len(b))
    best = 0.0
    for off in range(-10, 11):
        if off >= 0:
            x, y = a[off:], b
        else:
            x, y = a, b[-off:]
        n = min(len(x), len(y))
        if n < max(2, 0.8 * short):
            continue
        best = max(best, float((x[:n] * y[:n]).sum(1).mean()))
    return best


def match(w) -> int:
    refs = load_feats(WORK / "refs.jsonl")
    news = load_feats(WORK / "new.jsonl")
    where = dict(ref_paths())
    rb, rp = defaultdict(list), defaultdict(list)
    rkey = defaultdict(list)
    for r in refs:
        if "error" in r:
            continue
        rb[r["bytes_sha"]].append(r)
        rp[r["pcm_sha"]].append(r)
        k = key_of(r["path"])
        if k:
            rkey[k].append(r)
    rs = [r for r in refs if "g" in r]
    rdur = np.array([r["duration"] for r in rs])
    rg = np.stack([r["g"] for r in rs])
    rg /= np.linalg.norm(rg, axis=1, keepdims=True) + 1e-8
    spk_map = dict(PSEUDONYM)
    seen_b, seen_p = {}, {}
    out = []
    for n in sorted(news, key=lambda r: r["path"]):
        spk = spk_map[person_of(n["path"])]
        k_ = key_of(n["path"])
        row = {"path": n["path"], "speaker": spk, "gender": GENDER[spk], "duration": n.get("duration"), "class": None,
               "match": None, "match_where": None, "key": k_, "b_series": bool(k_ and k_[0].startswith("B")),
               "loan_type": loan_type_of(n["path"], k_), "held_out": spk in HELD_OUT,
               "role": {"A": "agent", "C": "customer"}.get((k_ or [None] * 3)[2]),
               "loan_purpose": None, "folder": Path(n["path"]).relative_to(SRC).parts[1]
               if len(Path(n["path"]).relative_to(SRC).parts) > 2 else ""}
        from kanglish_stt.slots import loan_purpose
        lp = loan_purpose(script_line(k_) or "")
        row["loan_purpose"] = "+".join(sorted(lp)) if lp else None
        if "error" in n:
            row["class"] = "undecodable"
            out.append(row)
            continue
        hit = None
        if n["bytes_sha"] in rb:
            row["class"], hit = "exact", rb[n["bytes_sha"]][0]
        elif n["pcm_sha"] in rp:
            row["class"], hit = "reencoded", rp[n["pcm_sha"]][0]
        else:
            idx = np.where((np.abs(rdur - n["duration"]) <= 0.5) & (rdur >= MIN_FP_SECONDS))[0]
            if len(idx) and n["duration"] >= MIN_FP_SECONDS:  # short stock replies can't be told apart (2026-11-10)
                g = n["g"] / (np.linalg.norm(n["g"]) + 1e-8)
                cand = idx[rg[idx] @ g >= 0.97]
                for j in cand[np.argsort(-(rg[cand] @ g))][:20]:
                    if aligned_sim(n["fp"], rs[j]["fp"]) >= 0.90:
                        row["class"], hit = "reencoded_fp", rs[j]
                        break
            if row["class"] is None and row["key"]:
                conv, turn, side = row["key"]
                cands = rkey.get((conv, turn, side), []) if side else                     rkey.get((conv, turn, "A"), []) + rkey.get((conv, turn, "C"), []) + rkey.get((conv, turn, None), [])
                for r in cands:  # the name AND the audio must agree (2026-11-10)
                    if abs(r["duration"] - n["duration"]) <= 0.3 and "fp" in r and                             aligned_sim(n["fp"], r["fp"]) >= 0.90:
                        row["class"], hit = "near", r
                        break
        if row["class"] is None:
            if n["bytes_sha"] in seen_b or n["pcm_sha"] in seen_p:
                row["class"] = "internal"
                row["match"] = seen_b.get(n["bytes_sha"]) or seen_p.get(n["pcm_sha"])
                row["match_where"] = "new:" + spk_map[person_of(row["match"])]
            else:
                row["class"] = "new"
                seen_b[n["bytes_sha"]] = seen_p[n["pcm_sha"]] = n["path"]
        if hit is not None:
            row["match"], row["match_where"] = hit["path"], where.get(hit["path"], "?")
        out.append(row)
    # one-to-one: a reference "matched" by several new clips by fingerprint or name is not a copy of any of them
    fuzzy = Counter(r["match"] for r in out if r["class"] in ("reencoded_fp", "near"))
    for r in out:
        if r["class"] in ("reencoded_fp", "near") and fuzzy[r["match"]] > 1:
            r["class"], r["match"], r["match_where"] = "new", None, None
            r["note"] = "fuzzy match shared by several new clips: not a duplicate"
        elif r["class"] == "reencoded_fp":
            r["class"] = "reencoded"
    with w.open(PRIVATE / "classes.jsonl", "w", newline="\n") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    w.text(PRIVATE / "name_map.json", json.dumps(spk_map, indent=1))

    def h(rs_):
        return round(sum(r["duration"] or 0 for r in rs_) / 3600, 2)
    table = {}
    for spk in sorted(set(spk_map.values())):
        rs_ = [r for r in out if r["speaker"] == spk]
        c = defaultdict(list)
        for r in rs_:
            c[r["class"]].append(r)
        table[spk] = {k: {"files": len(v), "hours": h(v)} for k, v in sorted(c.items())}
        table[spk]["total"] = {"files": len(rs_), "hours": h(rs_)}
        table[spk]["gender"] = GENDER[spk]
        table[spk]["held_out"] = spk in HELD_OUT
        newr = [r for r in rs_ if r["class"] == "new"]
        table[spk]["new_b_series"] = {"files": sum(r["b_series"] for r in newr), "hours": h([r for r in newr if r["b_series"]])}
        table[spk]["new_by_loan_type"] = {str(k): h([r for r in newr if r["loan_type"] == k])
                                          for k in sorted({r["loan_type"] for r in newr}, key=str)}
        table[spk]["new_by_side"] = {str(k): h([r for r in newr if (r["key"] or [None, None, None])[2] == k])
                                     for k in ("A", "C", None)}
    risky = [r for r in out if r["match_where"] and ("test" in r["match_where"] or "benchmark" in r["match_where"]
                                                      or "golden" in r["match_where"])]
    held = [r for r in out if r["held_out"] and r["match_where"] and any(
        w in r["match_where"] for w in ("train", "dev"))]
    # the same audio filed under a held-out speaker AND anyone else (e.g. spk02's Loanpurpose folder): must not happen
    cross = [r for r in out if r["class"] == "internal" and r["match_where"] and
             (r["speaker"] in HELD_OUT) != (r["match_where"].split(":")[1] in HELD_OUT)]
    lp_rows = [r for r in out if r["speaker"] == "spk02" and r["folder"] == "Loanpurpose" and r["class"] == "new"]
    purpose_hours = {str(k): h([r for r in lp_rows if r["loan_purpose"] == k])
                     for k in sorted({r["loan_purpose"] for r in lp_rows}, key=str)}
    report = {"per_speaker": table, "overlaps_with_test_or_benchmark": len(risky),
              "held_out_speakers_already_in_train_or_dev": len(held),
              "held_out_audio_also_under_another_speaker": len(cross),
              "loanpurpose_folder_new_hours_by_purpose": purpose_hours}
    if cross:
        print(f"STOP: {len(cross)} clips shared between a held-out speaker (spk03/spk04) and another speaker")
    if held:
        print(f"STOP: {len(held)} clips of the held-out speakers (spk03, spk04) are already in train/dev")
    w.text(WORK / "report.json", json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    anon = lambda p: str(p).replace(str(SRC), "E:").replace("\\", "/")  # noqa: E731
    for k in ("exact", "reencoded", "near", "internal"):
        ex = [r for r in out if r["class"] == k][:10]
        print(f"\n10 examples: {k}")
        for r in ex:
            print(f"  {r['speaker']} {Path(r['path']).name} ({r['duration']} s) = "
                  f"{Path(r['match']).name if r['match'] else '?'} [{r['match_where'] or 'new folders'}]")
    print(f"\nEVERY overlap with test, golden or benchmark clips ({len(risky)}):")
    for r in risky:
        print(f"  {r['speaker']} {Path(r['path']).name} -> {Path(r['match']).name} [{r['match_where']}] ({r['class']})")
    w.done()
    return 0


def copy(w) -> int:
    rows = [json.loads(l) for l in open(PRIVATE / "classes.jsonl", encoding="utf-8")]
    dst_root = ROOT / "data/raw/q4_2026-11"
    n = 0
    for r in rows:
        if r["class"] != "new":
            continue
        rel = Path(r["path"]).relative_to(SRC)
        # sub-folder names can hold people's names: a stable short code instead (map kept in name_map.json)
        sub = "_".join("d" + hashlib.md5(p.encode()).hexdigest()[:6] for p in rel.parts[1:-1])
        name = (f"{sub}__" if sub else "") + rel.name
        dst = dst_root / r["speaker"] / name
        w.mkdir(dst.parent)
        if not dst.exists():
            w.copy(r["path"], dst)
            n += 1
    print(f"{'copied' if w.write else 'would copy'} {n} new files to {dst_root.relative_to(ROOT)}")
    w.done()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", action="store_true")
    ap.add_argument("--match", action="store_true")
    ap.add_argument("--copy", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    Out.add_flag(ap)
    a = ap.parse_args()
    w = Out(a.write)
    w.mkdir(WORK)
    w.mkdir(PRIVATE)
    if a.features:
        low_priority()
        run_features([p for p, _ in ref_paths()], WORK / "refs.jsonl", a.workers, w)
        run_features([p for p, _ in new_paths()], WORK / "new.jsonl", a.workers, w)
        w.done()
        return 0
    if a.match:
        return match(w)
    if a.copy:
        return copy(w)
    return 1


if __name__ == "__main__":
    sys.exit(main())
