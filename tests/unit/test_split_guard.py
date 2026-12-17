import csv
import json

import pytest

from kanglish_stt.manifest import write_manifest
from kanglish_stt.split_guard import LeakageError, check_no_leakage, hash_list_digest, manifest_digest


def entry(id_, conv, src, side="C", speaker=None):
    return {"id": id_, "audio_filepath": f"data/work/audio/clean16k/{id_}.wav", "duration": 2.0, "text": "",
            "conversation": conv, "turn": "1", "side": side, "speaker": speaker or f"{conv}_{side}", "source_file": src}


@pytest.fixture
def setup(tmp_path):
    """Locked test = conversation 1 (audio hash h1). Audit knows h1, h2 (train), h3."""
    split = tmp_path / "split"
    test = [entry("c001_t1_C", "1", "Q1/1 T1 C.wav")]
    write_manifest(split / "test_clean.jsonl", test)
    write_manifest(split / "test_tel.jsonl", test)
    audit = tmp_path / "files.csv"
    with open(audit, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["path", "audio_sha256"])
        w.writerows([["Q1/1 T1 C.wav", "h1"], ["Q3/C2 T1 C.WAV", "h2"], ["Q3/C9 T1 C.WAV", "h1"]])
    lock_data = tmp_path / "locks"
    lock_data.mkdir()
    (lock_data / "t_audio_hashes.txt").write_text("h1\n", encoding="utf-8")
    locks = tmp_path / "test_locks.json"

    def write_lock(**over):
        lock = {"split_dir": split.as_posix(), "manifest_sha256": manifest_digest(split), "conversations": ["1"],
                "audio_hashes_sha256": hash_list_digest(["h1"]), "speakers": []}
        lock.update(over)
        locks.write_text(json.dumps({"t": lock}), encoding="utf-8")

    write_lock()

    def run(train_entries):
        m = tmp_path / "train.jsonl"
        write_manifest(m, train_entries)
        return check_no_leakage([m], locks_path=locks, lock_data=lock_data, audit_csv=audit)

    return {"run": run, "split": split, "lock_data": lock_data, "write_lock": write_lock, "locks": locks}


def test_clean_train_passes(setup):
    assert setup["run"]([entry("c002_t1_C", "2", "Q3/C2 T1 C.WAV")])["train_entries"] == 1


def test_test_conversation_in_train_is_refused(setup):
    with pytest.raises(LeakageError, match="share conversation"):
        setup["run"]([entry("c001_t1_C_v1", "1", "Q3/C2 T1 C.WAV")])


def test_same_audio_under_another_name_is_refused(setup):
    # conversation 9, different file name, but identical decoded audio to the test clip
    with pytest.raises(LeakageError, match="share audio"):
        setup["run"]([entry("c009_t1_C", "9", "Q3/C9 T1 C.WAV")])


def test_edited_test_manifest_is_refused(setup):
    write_manifest(setup["split"] / "test_clean.jsonl", [entry("c001_t1_C", "1", "Q1/1 T1 C.wav", side="A")])
    with pytest.raises(LeakageError, match="changed since lock"):
        setup["run"]([entry("c002_t1_C", "2", "Q3/C2 T1 C.WAV")])


def test_tampered_hash_list_is_refused(setup):
    (setup["lock_data"] / "t_audio_hashes.txt").write_text("hX\n", encoding="utf-8")
    with pytest.raises(LeakageError, match="doesn't match the lock digest"):
        setup["run"]([entry("c002_t1_C", "2", "Q3/C2 T1 C.WAV")])


def test_no_lock_is_refused(setup):
    setup["locks"].unlink()
    with pytest.raises(LeakageError, match="no locked test set"):
        setup["run"]([entry("c002_t1_C", "2", "Q3/C2 T1 C.WAV")])


def test_locked_speaker_in_train_is_refused(setup):
    setup["write_lock"](speakers=["R07"])
    with pytest.raises(LeakageError, match="share speaker"):
        setup["run"]([entry("c002_t1_C", "2", "Q3/C2 T1 C.WAV", speaker="R07")])


def external(id_, h=None):
    e = entry(id_, f"ivkn_{id_}", f"external/indicvoices_kn/{id_}", speaker=f"ivkn_spk_{id_}")
    if h is not None:
        e["audio_sha256"] = h
    return e


def test_external_clip_with_its_own_hash_passes(setup):
    assert setup["run"]([external("x1", "h9")])["train_entries"] == 1


def test_external_clip_without_hash_is_refused(setup):
    with pytest.raises(LeakageError, match="no audio hash"):
        setup["run"]([external("x2")])


def test_external_clip_with_test_audio_is_refused(setup):
    with pytest.raises(LeakageError, match="share audio"):
        setup["run"]([external("x3", "h1")])


def test_audio_sha256_field_is_ignored_for_our_own_clips(setup):
    # only external/ entries may supply their own hash: our clips always use the audit
    e = entry("c009_t1_C", "9", "Q3/C9 T1 C.WAV")
    e["audio_sha256"] = "h9"
    with pytest.raises(LeakageError, match="share audio"):
        setup["run"]([e])


def test_benchmark_audio_in_training_is_refused(setup):
    (setup["lock_data"] / "benchmark_audio_hashes.txt").write_text("hb\n", encoding="utf-8")
    with pytest.raises(LeakageError, match="public benchmark"):
        setup["run"]([external("x4", "hb")])
    assert setup["run"]([external("x5", "h9")])["benchmark_audio_hashes"] == 1


def test_heldout_speaker_audio_in_training_is_refused(setup):
    (setup["lock_data"] / "heldout_speaker_hashes.txt").write_text("hs\n", encoding="utf-8")
    with pytest.raises(LeakageError, match="held-out test speaker"):
        setup["run"]([external("x6", "hs")])


def test_empty_exclusion_list_is_refused(setup):
    """2026-11-19: a run with E: disconnected wrote an empty held-out list; the guard then passed everything."""
    (setup["lock_data"] / "heldout_speaker_hashes.txt").write_text("\n", encoding="utf-8")
    with pytest.raises(LeakageError, match="heldout_speakers: .* is empty"):
        setup["run"]([external("x7", "h9")])


def test_data_builds_and_llm_training_refuse_an_empty_or_missing_lock_list(tmp_path):
    """2026-11-21: the Stage-1 corpus, the Stage-2 miner and the LLM trainer read the locks through lock_hashes():
    an empty or missing list stops them loudly instead of letting everything through."""
    from kanglish_stt.split_guard import EXCLUSION_LISTS, lock_hashes
    d = tmp_path / "locks"
    d.mkdir()
    with pytest.raises(LeakageError, match="missing"):
        lock_hashes(d)
    for name in EXCLUSION_LISTS.values():
        (d / name).write_text("a1\n", encoding="utf-8")
    assert lock_hashes(d) == {"a1"}
    (d / "heldout_speaker_hashes.txt").write_text("\n", encoding="utf-8")
    with pytest.raises(LeakageError, match="empty"):
        lock_hashes(d)
