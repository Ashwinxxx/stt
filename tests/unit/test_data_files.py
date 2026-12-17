"""Checks on the real generated data. Skipped when data/ isn't present (e.g. a fresh clone)."""
from pathlib import Path

import pytest
import soundfile as sf

from kanglish_stt.manifest import read_manifest, validate_entry

MANIFEST = Path("data/work/manifest_all.jsonl")
AUDIO = Path("data/work/audio")

pytestmark = pytest.mark.skipif(not MANIFEST.exists(), reason="data/work/manifest_all.jsonl not built")


@pytest.fixture(scope="module")
def entries():
    return read_manifest(MANIFEST)


def test_all_entries_valid(entries):
    bad = {e.get("id"): validate_entry(e) for e in entries if validate_entry(e)}
    assert bad == {}


def test_ids_unique(entries):
    ids = [e["id"] for e in entries]
    assert len(ids) == len(set(ids))


def test_source_audio_exists(entries):
    missing = [e["audio_filepath"] for e in entries if not Path(e["audio_filepath"]).exists()]
    assert missing == []


PILOT = Path("data/work/manifests/pilot")
SPLIT = Path("data/work/manifests/v2")


@pytest.mark.skipif(not (SPLIT / "split.json").exists(), reason="v2 split not built")
def test_split_has_no_conversation_overlap_and_covers_all(entries):
    import hashlib
    import json

    splits = json.loads((SPLIT / "split.json").read_text(encoding="utf-8"))["splits"]
    sets = {k: set(v["conversations"]) for k, v in splits.items()}
    assert not (sets["train"] & sets["test"])
    assert not (sets["train"] & sets["dev"])
    assert not (sets["dev"] & sets["test"])
    assert sets["train"] | sets["dev"] | sets["test"] == {e["conversation"] for e in entries}
    assert "1" in sets["test"]  # golden-clip conversation never trained on
    digest = hashlib.sha256((SPLIT / "test_clean.jsonl").read_bytes() + (SPLIT / "test_tel.jsonl").read_bytes()).hexdigest()
    assert (SPLIT / "test.sha256").read_text().strip() == digest  # test set unchanged since split


@pytest.mark.skipif(not (PILOT / "split.json").exists() or not (SPLIT / "split.json").exists(), reason="splits not built")
def test_pilot_test_conversations_stay_in_test():
    import json

    pilot = json.loads((PILOT / "split.json").read_text(encoding="utf-8"))["splits"]["test"]["conversations"]
    v2 = json.loads((SPLIT / "split.json").read_text(encoding="utf-8"))["splits"]["test"]["conversations"]
    assert set(pilot) <= set(v2)
    pilot_ids = {json.loads(line)["id"] for line in open(PILOT / "test_clean.jsonl", encoding="utf-8")}
    v2_ids = {json.loads(line)["id"] for line in open(SPLIT / "test_clean.jsonl", encoding="utf-8")}
    assert pilot_ids <= v2_ids


@pytest.mark.skipif(not Path("configs/test_locks.json").exists() or not (SPLIT / "split.json").exists(),
                    reason="no lock or split")
def test_real_train_dev_pass_leakage_guard():
    from kanglish_stt.split_guard import check_no_leakage

    manifests = [SPLIT / f"{s}_{v}.jsonl" for s in ("train", "dev") for v in ("clean", "tel")]
    assert check_no_leakage(manifests)["locks"]["test_v2"]["test_clips"] == 803


@pytest.mark.parametrize("variant", ["clean16k", "tel8k16k"])
def test_derived_copies_are_16k_mono(entries, variant):
    problems = []
    for e in entries:
        p = AUDIO / variant / f"{e['id']}.wav"
        if not p.exists():
            problems.append(f"missing {p.name}")
            continue
        info = sf.info(str(p))
        if (info.samplerate, info.channels) != (16000, 1):
            problems.append(f"{p.name}: {info.samplerate} Hz, {info.channels} ch")
        elif abs(info.duration - e["duration"]) > 0.01:
            problems.append(f"{p.name}: duration {info.duration:.3f} vs {e['duration']:.3f}")
    assert problems == []


def test_my_tests_never_in_manifests(entries):
    """data/my_tests (local voice tests) is never part of train/dev/test."""
    assert not [e["id"] for e in entries if "my_tests" in e["audio_filepath"] or "my_tests" in e.get("source_file", "")]
    for m in Path("data/work/manifests").rglob("*.jsonl"):
        assert "my_tests" not in m.read_text(encoding="utf-8"), m
