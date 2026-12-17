"""NeMo JSONL manifest reading and validation."""
import json
import re
from pathlib import Path

REQUIRED = {"audio_filepath": str, "duration": (int, float), "text": str}
OPTIONAL = {"speaker": str, "side": str, "turn": str, "conversation": str, "notes": str,
            "batch": str, "recorded_at": str}

# '[Copy of ][C][ ]<conversation> T<turn> <side><rest>.<wav|WAV_|m4a>'
# The "C" prefix is part of the id style, not the side: C5, "C 5" and 5 are all conversation 5.
FILENAME = re.compile(
    r"^(?P<copy_of>Copy of\s+)?C?\s*(?P<conv>\d+)\s*T\s*(?P<turn>\d+)\s*(?P<side>[A-Z])(?P<rest>.*?)\.(?:wav_?|m4a)$",
    re.IGNORECASE,
)
TIMESTAMP = re.compile(r"\s*(\d{8})-(\d{6})")
COPY = re.compile(r"\s*-\s*Copy\b", re.IGNORECASE)
INNER_EXT = re.compile(r"\.wav", re.IGNORECASE)  # "C484 T2 A.WAV (1).wav"
VARIANT_SUFFIX = re.compile(r"^(?:_|\s|\(\d+\))*$")  # "(1)", "(1)(1)", "_", "_(1)"


def parse_filename(name: str) -> dict | None:
    """Return {conversation, turn, side, variant, copy, recorded_at, extra} or None if no match.

    conversation/turn are normalised ("C005" -> "5"). variant = suffix like "(1)" or "_".
    copy = "- Copy" / "Copy of". recorded_at = "YYYY-MM-DDTHH:MM:SS" from a trailing timestamp.
    extra = any leftover text the pattern doesn't explain (caller decides; "" when clean).
    """
    m = FILENAME.match(name.strip())
    if not m:
        return None
    rest = m["rest"]
    recorded_at = ""
    ts = TIMESTAMP.search(rest)
    if ts:
        d, t = ts.groups()
        recorded_at = f"{d[:4]}-{d[4:6]}-{d[6:]}T{t[:2]}:{t[2:4]}:{t[4:]}"
        rest = rest[: ts.start()] + rest[ts.end():]
    copy = bool(m["copy_of"]) or bool(COPY.search(rest))
    rest = INNER_EXT.sub("", COPY.sub("", rest))
    variant, extra = bool(rest.strip()), ""
    if not VARIANT_SUFFIX.match(rest):
        variant, extra = False, rest.strip()
    return {
        "conversation": str(int(m["conv"])),
        "turn": str(int(m["turn"])),
        "side": m["side"].upper(),
        "variant": variant,
        "copy": copy,
        "recorded_at": recorded_at,
        "extra": extra,
    }


def validate_entry(entry: dict) -> list[str]:
    """Return a list of problems with one manifest entry (empty list = valid)."""
    problems = []
    for key, typ in REQUIRED.items():
        if key not in entry:
            problems.append(f"missing {key}")
        elif not isinstance(entry[key], typ):
            problems.append(f"{key} has type {type(entry[key]).__name__}")
    for key, typ in OPTIONAL.items():
        if key in entry and not isinstance(entry[key], typ):
            problems.append(f"{key} has type {type(entry[key]).__name__}")
    dur = entry.get("duration")
    if isinstance(dur, (int, float)) and dur <= 0:
        problems.append("duration <= 0")
    if "side" in entry and entry["side"] not in ("A", "C", ""):
        problems.append(f"side {entry['side']!r} not A/C")
    if "\\" in entry.get("audio_filepath", ""):
        problems.append("audio_filepath uses backslashes")
    return problems


def read_manifest(path: str | Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_manifest(path: str | Path, entries: list[dict]) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for e in entries:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
