"""Phase 3: build the NeMo-format JSONL manifest for every usable clip under data/raw/ (all batches).

Input: data/work/audit_batch2/files.csv from scripts/data/audit_batch.py (decodability + content hashes).
Output:
  data/work/manifest_all.jsonl  one line per kept clip:
    {"id", "audio_filepath", "duration", "text", "conversation", "turn", "side", "speaker",
     "batch", "recorded_at", "source_file", "notes"}
  data/work/exclusions.csv      every audio file left out, with the reason (data/raw is never touched)

Rules (user decisions 2026-11-03):
  - conversation = the number in the name, whatever the prefix or folder: Q1 "5", Q3 "C5", "C 5" -> "5"
  - ".trashed-*" files are excluded; names without a conversation number (e.g. "Track-...") are excluded
  - exact duplicates (same decoded audio) keep one copy: plain name before "- Copy"/"Copy of", before "(1)"/"_",
    earlier batch first; the others are excluded
  - different takes of the same turn are all kept, numbered _v1, _v2... (Q1 ids are unchanged from the pilot)
  - a timestamp in the name is ignored for grouping but kept as recorded_at
  - speaker: A side = "agent_pool" (assumed the same small group of agents everywhere: seen speakers);
    C side = "<conversation>_C" (assumed one customer per conversation, not verified)
text is empty until Phase 5.
"""
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from kanglish_stt.manifest import parse_filename, validate_entry, write_manifest  # noqa: E402

RAW_DIR = Path("data/raw")
WORK_DIR = Path("data/work")
AUDIT = WORK_DIR / "audit_batch2" / "files.csv"
BATCH_ORDER = {"Q1": 0, "Q2": 1, "Q3": 2}
# Names with leftover text that the user has confirmed by hand: filename -> side
CONFIRMED_SIDE = {"C232 T6 Can .WAV": "C"}


def main() -> int:
    import argparse

    from kanglish_stt.dryrun import Out
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    Out.add_flag(ap)
    w = Out(ap.parse_args().write)
    rows = [r for r in csv.DictReader(open(AUDIT, encoding="utf-8")) if not r["path"].split("/")[-1].startswith("<non-audio")]
    excluded = []  # (path, reason, detail)
    candidates = []
    for r in rows:
        rel = r["path"]
        name = rel.split("/")[-1]
        if r["decodable"] != "True":
            excluded.append((rel, "not_decodable", r["error"]))
            continue
        if name.startswith(".trashed-"):
            excluded.append((rel, "trashed", "deleted on the recording device (user rule: exclude)"))
            continue
        p = parse_filename(name)
        if p is None:
            reason = "no_conversation_number" if name.lower().startswith("track-") else "unparsed_name"
            excluded.append((rel, reason, "user rule: exclude for now" if reason != "unparsed_name" else "needs review"))
            continue
        notes = []
        if p["extra"]:
            if name not in CONFIRMED_SIDE:
                excluded.append((rel, "unexplained_name_text", repr(p["extra"])))
                continue
            p["side"] = CONFIRMED_SIDE[name]
            notes.append("side_confirmed_by_user")
        if p["side"] not in ("A", "C"):
            excluded.append((rel, "bad_side", p["side"]))
            continue
        if p["variant"]:
            notes.append("variant_take")
        if p["copy"]:
            notes.append("copy_named")
        if int(r["channels"]) > 1:
            notes.append("stereo_mixed_to_mono")
        candidates.append({"rel": rel, "name": name, "batch": r["folder"], "sha": r["audio_sha256"],
                           "duration": round(int(r["n_samples"]) / int(r["sample_rate"]), 3), "p": p, "notes": notes})

    # Exact duplicates: keep one per decoded-audio hash
    def keep_order(c):
        return (c["p"]["copy"], c["p"]["variant"], BATCH_ORDER.get(c["batch"], 9), len(c["name"]), c["rel"])

    by_sha = defaultdict(list)
    for c in candidates:
        by_sha[c["sha"]].append(c)
    kept = []
    for group in by_sha.values():
        group.sort(key=keep_order)
        kept.append(group[0])
        for c in group[1:]:
            excluded.append((c["rel"], "exact_duplicate", f"same audio as {group[0]['rel']}"))

    # Stable ids per (conversation, turn, side): earlier batch first, so Q1 ids match the pilot manifest
    by_slot = defaultdict(list)
    for c in kept:
        by_slot[(c["p"]["conversation"], c["p"]["turn"], c["p"]["side"])].append(c)
    entries = []
    for (conv, turn, side), group in by_slot.items():
        group.sort(key=lambda c: (BATCH_ORDER.get(c["batch"], 9), c["p"]["variant"], c["p"]["copy"], c["rel"]))
        for i, c in enumerate(group):
            entries.append({
                "id": f"c{int(conv):03d}_t{turn}_{side}" + (f"_v{i}" if i else ""),
                "audio_filepath": (RAW_DIR / c["rel"]).as_posix(),
                "duration": c["duration"],
                "text": "",
                "conversation": conv,
                "turn": turn,
                "side": side,
                "speaker": "agent_pool" if side == "A" else f"{conv}_C",
                "batch": c["batch"],
                "recorded_at": c["p"]["recorded_at"],
                "source_file": c["rel"],
                "notes": ";".join(c["notes"]),
            })
    entries.sort(key=lambda e: e["id"])

    bad = [(e["id"], validate_entry(e)) for e in entries if validate_entry(e)]
    out = WORK_DIR / "manifest_all.jsonl"
    w.manifest(out, entries)
    with w.open(WORK_DIR / "exclusions.csv", "w", newline="") as f:
        cw = csv.writer(f)
        cw.writerow(["path", "reason", "detail"])
        cw.writerows(sorted(excluded))

    reasons = Counter(r for _, r, _ in excluded)
    sides = defaultdict(float)
    for e in entries:
        sides[e["side"]] += e["duration"]
    print(f"Audio files in audit: {len(rows)}  kept: {len(entries)}  excluded: {len(excluded)}")
    for reason, n in reasons.most_common():
        print(f"  excluded {reason}: {n}")
    print(f"Conversations: {len({e['conversation'] for e in entries})}")
    print(f"Total: {sum(sides.values())/60:.1f} min = {sum(sides.values())/3600:.2f} h   "
          f"Side A (agent): {sides['A']/60:.1f} min   Side C (customer): {sides['C']/60:.1f} min")
    for b in sorted({e["batch"] for e in entries}):
        be = [e for e in entries if e["batch"] == b]
        print(f"  {b}: {len(be)} clips, {sum(e['duration'] for e in be)/60:.1f} min, "
              f"{len({e['conversation'] for e in be})} conversations")
    print(f"Clips with notes: {dict(Counter(n for e in entries for n in e['notes'].split(';') if n))}")
    unparsed = [p for p, r, _ in excluded if r in ("unparsed_name", "unexplained_name_text", "bad_side")]
    print(f"Names needing review: {len(unparsed)} {unparsed[:10]}")
    print(f"Invalid entries: {len(bad)} {bad[:3]}")
    print(f"{'Saved' if w.write else 'Would save'} {out}, {WORK_DIR / 'exclusions.csv'}")
    w.done()
    return 1 if (unparsed or bad) else 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
