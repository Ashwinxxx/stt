"""Q4 recordings -> metadata labels (--prepare, CPU) -> sv1_A verification (--verify, GPU). 2026-11-10.

    .venv\\Scripts\\python.exe scripts\\data\\label_q4.py --prepare      # rules + audio copies + audit hashes (CPU, 8 workers)
    .venv\\Scripts\\python.exe scripts\\data\\label_q4.py --verify       # sv1_A fp32 batched drafts, keep / drop, report

--prepare: every "new" Q4 clip (data/private/classes.jsonl), B-series skipped, gets a reference from METADATA ONLY,
with test_v2_meta's strict rules (scripts/data/make_meta_test.py): the conversation number is one block across all script
PDFs, exactly one line at (conversation, turn, side), no damaged glyphs / extraction glitch after glyph repair +
STYLE_GUIDE conversion, reference length 4-25 chars per second of audio. Training speakers (spk01 spk02 spk05 spk06
spk07) also lose every conversation of any locked test set. Held-out speakers (spk03, spk04) are labelled the same way
but go to a separate candidate file for test_new_speakers only (never to training).
Each kept clip: data/work/audio/q4/tel8k16k/<id>.wav (+ clean16k for spk03/spk04) and audio_sha256 = the audit's
hash of the decoded original (scripts/audit_batch.audio_hash), so the leakage guard checks it against every test set.

--verify: sv1_A (fp32, batched) on the telephone copy. Keep a clip only if romanised similarity(draft, own line) >=
threshold (C 0.65 / A 0.70, scripts/data/match_transcripts.py) AND own - best other line (TF-IDF top-40, same side,
different text) >= margin 0.05. Report kept vs dropped hours per speaker + 10 dropped examples (digits masked).
Outputs (git-ignored): data/work/manifests/q4/{candidates,verified}_{train,heldout}_tel.jsonl,
experiments/<date>_q4_labels/report.json.
"""
import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from datetime import date
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _d in ("run", "bench", "data", "train", "ops", "tools"):   # scripts import each other across folders
    sys.path.insert(0, str(ROOT / "scripts" / _d))
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.manifest import read_manifest  # noqa: E402
from kanglish_stt.dryrun import Out  # noqa: E402

SRC = Path("E:/RAW VOICE RECORDINGS")  # only used to rebuild the copy's file name; E: is never read or written here
WORK = ROOT / "data/work/q4_audit"
PRIVATE = ROOT / "data/private"     # classes.jsonl (paths name people), git-ignored
OUT = ROOT / "data/work/manifests/q4"
AUDIO = ROOT / "data/work/audio/q4"
HELD_OUT = {"spk03", "spk04"}
MIN_CPS, MAX_CPS = 4.0, 25.0
THRESH = {"C": 0.65, "A": 0.70}
MARGIN = 0.05
TOP_K = 40
DIGITS = re.compile(r"[0-9೦-೯]{4,}")
EXP = ROOT / "experiments" / f"{date.today().isoformat()}_q4_labels"


def copy_path(r) -> Path:
    """The D: copy written by scripts/data/audit_q4.py --copy (same naming)."""
    rel = Path(r["path"]).relative_to(SRC)
    sub = "_".join("d" + hashlib.md5(p.encode()).hexdigest()[:6] for p in rel.parts[1:-1])
    return ROOT / "data/raw/q4_2026-11" / r["speaker"] / ((f"{sub}__" if sub else "") + rel.name)


def vocab():
    latin = Counter()
    for split in ("train", "dev"):
        for l in open(ROOT / f"data/work/drafts/sravaani/{split}.jsonl", encoding="utf-8"):
            latin.update(w for w in json.loads(l)["text"].split() if w.isascii() and w.isalpha() and w.islower())
    return {w for w, n in latin.items() if n >= 3}


def audio_job(args):
    src, rid, both, write = args
    from audit_batch import audio_hash
    from kanglish_stt.audio import load_mono, to_clean16k, to_tel8k_16k
    out = Out(write)                       # a worker process: its own Out (dry run: lists, writes nothing)
    try:
        h = audio_hash(Path(src))
        s, sr = load_mono(src)
        tel = AUDIO / "tel8k16k" / f"{rid}.wav"
        if not tel.exists():
            out.wav(tel, to_tel8k_16k(s, sr))
        if both:
            cl = AUDIO / "clean16k" / f"{rid}.wav"
            if not cl.exists():
                out.wav(cl, to_clean16k(s, sr))
        return rid, h, round(len(s) / sr, 3)
    except Exception as e:  # noqa: BLE001
        return rid, None, str(e)[:80]


def prepare(workers: int, out: Out) -> int:
    from audit_q4 import low_priority
    from kanglish_stt.split_guard import load_locks
    from kanglish_stt.transcripts import repair_kannada, to_style
    from kanglish_stt.translit import comparable
    low_priority()
    lines = [json.loads(l) for l in open(ROOT / "data/work/transcripts/lines.jsonl", encoding="utf-8")]
    blocks, prev = defaultdict(int), None
    for l in lines:
        k = (l["doc"], l["conversation"])
        if k != prev:
            blocks[str(l["conversation"])] += 1
            prev = k
    at = defaultdict(list)
    for l in lines:
        at[(str(l["conversation"]), str(l["turn"]), l["side"])].append(l)
    locked_convs = set()
    for name, lk in load_locks().items():
        if name != "test_new_speakers":
            locked_convs |= set(lk["conversations"])
    voc = vocab()

    rows, why, ids = [], Counter(), Counter()
    for l in open(PRIVATE / "classes.jsonl", encoding="utf-8"):
        r = json.loads(l)
        if r["class"] != "new":
            continue
        if r["b_series"]:
            why["b_series"] += 1
            continue
        if not r["key"] or not r["key"][2]:
            why["no_side_in_name"] += 1
            continue
        conv, turn, side = r["key"]
        if blocks.get(conv, 0) != 1:
            why["conversation_missing_or_repeated"] += 1
            continue
        cand = at.get((conv, turn, side), [])
        if len(cand) != 1:
            why["no_or_several_lines"] += 1
            continue
        line = cand[0]
        if r["speaker"] not in HELD_OUT and conv in locked_convs:
            why["conversation_in_locked_test"] += 1
            continue
        text, issues = to_style(repair_kannada(line["text"]), voc)
        issues = [i for i in issues if i != "digits"] + (["lost_glyphs"] if line["damaged"] else [])
        if issues:
            why["damaged_or_glitch"] += 1
            continue
        cps = len(comparable(text).replace(" ", "")) / max(r["duration"], 0.1)
        if not MIN_CPS <= cps <= MAX_CPS:
            why["implausible_length"] += 1
            continue
        base = f"q4_{r['speaker']}_c{conv}_t{turn}_{side}"
        ids[base] += 1
        rid = base if ids[base] == 1 else f"{base}_v{ids[base]}"
        src = copy_path(r)
        rows.append({"id": rid, "duration": r["duration"], "text": text, "text_original": line["text"],
                     "conversation": conv, "turn": turn, "side": side, "speaker": r["speaker"],
                     "gender": r["gender"], "batch": "Q4", "loan_type": r.get("loan_type"),
                     "loan_purpose": r.get("loan_purpose"), "role": r.get("role"),
                     "source_file": "q4_2026-11/" + src.relative_to(ROOT / "data/raw/q4_2026-11").as_posix(),
                     "source_audio": src.relative_to(ROOT).as_posix(), "label_source": "q4_metadata",
                     "script_line_id": line["line_id"], "selection": "metadata_only"})
    print(f"metadata labels: {len(rows)} clips, {sum(r['duration'] for r in rows) / 3600:.2f} h; excluded {dict(why)}",
          flush=True)

    jobs = [(str(ROOT / r["source_audio"]), r["id"], r["speaker"] in HELD_OUT, out.write) for r in rows]
    res = {}
    with Pool(workers, initializer=low_priority) as pool:
        for i, (rid, h, d) in enumerate(pool.imap_unordered(audio_job, jobs, chunksize=8)):
            res[rid] = (h, d)
            if i % 2000 == 0:
                print(f"  audio {i}/{len(jobs)}", flush=True)
    keep, bad = [], 0
    for r in rows:
        h, d = res[r["id"]]
        if not h:
            bad += 1
            continue
        r.update(audio_sha256=h, duration=d, audio_filepath=f"data/work/audio/q4/tel8k16k/{r['id']}.wav")
        keep.append(r)
    out.manifest(OUT / "candidates_train_tel.jsonl", [r for r in keep if r["speaker"] not in HELD_OUT])
    out.manifest(OUT / "candidates_heldout_tel.jsonl", [r for r in keep if r["speaker"] in HELD_OUT])
    per = defaultdict(float)
    for r in keep:
        per[r["speaker"]] += r["duration"] / 3600
    rep = {"excluded": dict(why), "undecodable": bad, "candidates_hours": {k: round(v, 2) for k, v in sorted(per.items())},
           "candidates_clips": len(keep)}
    out.mkdir(EXP)
    out.text(EXP / "prepare.json", json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))
    out.done()
    return 0


def verify(batch_size: int, single: bool, out: Out) -> int:
    import numpy as np
    import torch
    from sklearn.feature_extraction.text import TfidfVectorizer

    from kanglish_stt.audio import load_mono, to_clean16k
    from kanglish_stt.models.sravaani1_nemo import load
    from kanglish_stt.numbers import normalise_numbers
    from kanglish_stt.translit import comparable, similarity as _sim

    def sim(a, b):
        return _sim(normalise_numbers(a), normalise_numbers(b))
    drafts_path = OUT / "drafts_sv1_A.jsonl"
    done = {}
    if drafts_path.exists():
        done = {json.loads(l)["id"]: json.loads(l)["text"] for l in open(drafts_path, encoding="utf-8") if l.strip()}
    rows = read_manifest(OUT / "candidates_train_tel.jsonl") + read_manifest(OUT / "candidates_heldout_tel.jsonl")
    todo = [r for r in rows if r["id"] not in done]
    if todo and not out.write:     # a dry run does not spend GPU time on drafts it could not keep
        print(f"DRY RUN: would draft {len(todo)} clips with sv1_A (GPU) into {drafts_path}, then write the verified "
              "manifests; nothing was run or written. Run again with --write.")
        return 0
    if todo and single:  # the service's proven one-clip path (batched TDT decoding crashed on the longest clips)
        from kanglish_stt.models.sravaani1_nemo import SraVaani1Nemo
        torch.cuda.set_per_process_memory_fraction(0.88)
        m1 = SraVaani1Nemo(ROOT / "models/finetuned/sv1_A.nemo", dtype="float32")
        with out.open(drafts_path, "a", newline="\n") as f:
            for i, r in enumerate(todo):
                s, sr = load_mono(ROOT / r["audio_filepath"])
                t = m1.transcribe_detailed(to_clean16k(s, sr))[0].strip()
                done[r["id"]] = t
                f.write(json.dumps({"id": r["id"], "text": t}, ensure_ascii=False) + "\n")
                if i % 200 == 0:
                    print(f"  drafts (single) {i}/{len(todo)}", flush=True)
        del m1
        torch.cuda.empty_cache()
        todo = []
    if todo:
        torch.cuda.set_per_process_memory_fraction(0.88)
        model = load(ROOT / "models/finetuned/sv1_A.nemo", "cuda")
        model.eval()
        todo.sort(key=lambda r: r["duration"])  # similar lengths per batch: less padding
        with out.open(drafts_path, "a", newline="\n") as f:
            for i in range(0, len(todo), batch_size * 20):
                chunk = todo[i:i + batch_size * 20]
                hyps = []
                for j in range(0, len(chunk), batch_size):  # model.transcribe() needs a validation_ds config the
                    xs = [load_mono(ROOT / r["audio_filepath"]) for r in chunk[j:j + batch_size]]  # rebuild lacks
                    xs = [to_clean16k(s, sr).astype(np.float32) for s, sr in xs]
                    n = max(len(x) for x in xs)
                    x = torch.zeros(len(xs), n)
                    for k_, s in enumerate(xs):
                        x[k_, :len(s)] = torch.from_numpy(s)
                    with torch.no_grad():
                        feats, fl = model.preprocessor(input_signal=x.cuda(),
                                                       length=torch.tensor([len(s) for s in xs], device="cuda"))
                        e, el = model.encoder(audio_signal=feats, length=fl)
                        hs = []  # batched TDT greedy decoding crashed (CUDA illegal address): one clip at a time
                        for k_ in range(e.shape[0]):
                            h1 = model.decoding.rnnt_decoder_predictions_tensor(
                                encoder_output=e[k_:k_ + 1, :, :el[k_]], encoded_lengths=el[k_:k_ + 1],
                                return_hypotheses=True)
                            h1 = h1[0] if isinstance(h1, tuple) else h1
                            hs.append(h1[0])
                    for h in hs:
                        h = h[0] if isinstance(h, list) else h
                        hyps.append(h.text if isinstance(h.text, str) else model.tokenizer.ids_to_text(h.y_sequence.tolist()))
                for r, t in zip(chunk, hyps):
                    t = t.strip()
                    done[r["id"]] = t
                    f.write(json.dumps({"id": r["id"], "text": t}, ensure_ascii=False) + "\n")
                print(f"  drafts {min(i + len(chunk), len(todo))}/{len(todo)}", flush=True)
        del model
        torch.cuda.empty_cache()

    lines = [json.loads(l) for l in open(ROOT / "data/work/transcripts/lines.jsonl", encoding="utf-8")]
    comp = [comparable(normalise_numbers(l["text"])) for l in lines]
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True).fit(comp)
    L = vec.transform(comp)
    side_idx = {s: np.array([i for i, l in enumerate(lines) if l["side"] == s]) for s in ("A", "C")}
    kept, dropped = [], []
    for side in ("A", "C"):
        cs = [r for r in rows if r["side"] == side]
        sims = (vec.transform([comparable(normalise_numbers(done[r["id"]])) for r in cs]) @ L[side_idx[side]].T).tocsr()
        for k, r in enumerate(cs):
            d = done[r["id"]]
            own_c = comp[r["script_line_id"]]
            s_own = sim(d, lines[r["script_line_id"]]["text"]) if comparable(d) else 0.0
            top = side_idx[side][np.argsort(-sims.getrow(k).toarray().ravel())[:TOP_K]]
            s_alt = max((sim(d, lines[i]["text"]) for i in top if comp[i] != own_c), default=0.0)
            r = {**r, "verify_score": round(s_own, 3), "verify_alt": round(s_alt, 3), "verify_model": "sv1_A"}
            if s_own >= THRESH[side] and s_own - s_alt >= MARGIN:
                kept.append(r)
            else:
                r["verify_why"] = "below_threshold" if s_own < THRESH[side] else "margin"
                r["_draft"] = d
                dropped.append(r)
    for r in kept:
        r["label_source"] = "q4_verified"
    out.manifest(OUT / "verified_train_tel.jsonl", sorted((r for r in kept if r["speaker"] not in HELD_OUT), key=lambda r: r["id"]))
    out.manifest(OUT / "verified_heldout_tel.jsonl", sorted((r for r in kept if r["speaker"] in HELD_OUT), key=lambda r: r["id"]))

    def h(rs):
        return round(sum(r["duration"] for r in rs) / 3600, 2)
    per = {}
    for spk in sorted({r["speaker"] for r in rows}):
        k = [r for r in kept if r["speaker"] == spk]
        dr = [r for r in dropped if r["speaker"] == spk]
        per[spk] = {"kept_h": h(k), "dropped_h": h(dr), "kept_clips": len(k), "dropped_clips": len(dr),
                    "kept_share": round(len(k) / max(len(k) + len(dr), 1), 3)}
    rep = {"rule": {"threshold": THRESH, "margin": MARGIN, "model": "sv1_A fp32"}, "per_speaker": per,
           "dropped_why": dict(Counter(r["verify_why"] for r in dropped)),
           "total": {"kept_h": h(kept), "dropped_h": h(dropped)}}
    out.mkdir(EXP)
    out.text(EXP / "verify.json", json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))
    print("\n10 dropped examples (digits masked):")
    for r in random.Random(7).sample(dropped, min(10, len(dropped))):
        print(f"  {r['id']:<26} {r['verify_why']:<15} own {r['verify_score']:.2f} alt {r['verify_alt']:.2f}\n"
              f"     line : {DIGITS.sub('####', r['text'])}\n     draft: {DIGITS.sub('####', r['_draft'])}")
    out.done()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--single", action="store_true", help="one clip at a time (service path)")
    Out.add_flag(ap)
    a = ap.parse_args()
    out = Out(a.write)
    if a.prepare:
        return prepare(a.workers, out)
    if a.verify:
        return verify(a.batch_size, a.single, out)
    return 1


if __name__ == "__main__":
    sys.exit(main())
