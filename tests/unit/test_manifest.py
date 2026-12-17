import pytest

from kanglish_stt.manifest import parse_filename, read_manifest, validate_entry, write_manifest


@pytest.mark.parametrize(
    "name, expected",
    [
        ("1 T1 A.wav", ("1", "1", "A", False)),
        ("1 T 4 A.wav", ("1", "4", "A", False)),
        ("10 T3C.wav", ("10", "3", "C", False)),
        ("121 T2C_.wav", ("121", "2", "C", True)),
        ("13 T1 C (1).wav", ("13", "1", "C", True)),
        ("18 T2A (1)(1).wav", ("18", "2", "A", True)),
        ("209 T1C_(1).wav", ("209", "1", "C", True)),
    ],
)
def test_parse_filename(name, expected):
    p = parse_filename(name)
    assert (p["conversation"], p["turn"], p["side"], p["variant"]) == expected


# Batch-2 name styles (Q2/Q3): (conversation, turn, side, variant, copy, recorded_at, extra)
@pytest.mark.parametrize(
    "name, expected",
    [
        ("C5 T1 A.WAV", ("5", "1", "A", False, False, "", "")),
        ("C 586 T2 C.WAV", ("586", "2", "C", False, False, "", "")),
        ("C201 T1 A .WAV", ("201", "1", "A", False, False, "", "")),
        ("C 733 T1A_.wav", ("733", "1", "A", True, False, "", "")),
        ("C1131 T1A 20260825-111922.m4a", ("1131", "1", "A", False, False, "2026-08-25T11:19:22", "")),
        ("C 686 T1 C 20260908-095736.m4a", ("686", "1", "C", False, False, "2026-09-08T09:57:36", "")),
        ("C21 T1 C - Copy.WAV", ("21", "1", "C", False, True, "", "")),
        ("Copy of C38 T2 C.WAV", ("38", "2", "C", False, True, "", "")),
        ("C484 T2 A.WAV (1).wav", ("484", "2", "A", True, False, "", "")),
        ("C476 T1 C(1).WAV", ("476", "1", "C", True, False, "", "")),
        ("436 T2c.WAV", ("436", "2", "C", False, False, "", "")),
        ("C539 T6 C .WAV_", ("539", "6", "C", False, False, "", "")),
        ("C232 T6 Can .WAV", ("232", "6", "C", False, False, "", "an")),  # leftover reported, caller decides
    ],
)
def test_parse_filename_batch2(name, expected):
    p = parse_filename(name)
    assert (p["conversation"], p["turn"], p["side"], p["variant"], p["copy"], p["recorded_at"], p["extra"]) == expected


@pytest.mark.parametrize("name", ["notes.wav", "T1 A.wav", "1 T1.wav", "1 T1 A.mp3",
                                  "Track-4242 20260908-115332.m4a", ".trashed-1790154549-1.wav",
                                  ".trashed-1790233282-C27 T2 A.WAV"])
def test_parse_filename_rejects(name):
    assert parse_filename(name) is None


def good_entry(**over):
    e = {"audio_filepath": "data/raw/1 T1 A.wav", "duration": 3.2, "text": "", "side": "A", "conversation": "1"}
    e.update(over)
    return e


def test_validate_good_entry():
    assert validate_entry(good_entry()) == []


@pytest.mark.parametrize(
    "over, problem",
    [
        ({"duration": 0}, "duration <= 0"),
        ({"duration": "3.2"}, "duration has type str"),
        ({"side": "B"}, "side 'B' not A/C"),
        ({"audio_filepath": "data\\raw\\x.wav"}, "audio_filepath uses backslashes"),
    ],
)
def test_validate_bad_entry(over, problem):
    assert problem in validate_entry(good_entry(**over))


def test_validate_missing_text():
    e = good_entry()
    del e["text"]
    assert "missing text" in validate_entry(e)


def test_manifest_round_trip_keeps_kannada(tmp_path):
    entries = [good_entry(text="gold loan ಬೇಕು sir"), good_entry(text="Runamargaದಿಂದ message ಮಾಡ್ತೀನಿ")]
    path = tmp_path / "m.jsonl"
    write_manifest(path, entries)
    raw = path.read_text(encoding="utf-8")
    assert "ಬೇಕು" in raw  # stored as UTF-8, not \u escapes
    assert read_manifest(path) == entries
