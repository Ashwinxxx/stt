"""Real-call test: per-call storage (consent only), review flags, locked hold-out, retention. docs/REAL_CALL_TEST.md,
docs/DATABASE.md.

Audio is always a file on D: (configs/real_calls.yaml `root`, git-ignored): <root>/<call_id>/audio_<side>.wav.
Everything else goes to the configured store (`storage`):
  files     <root>/<call_id>/call.json + turns.jsonl (per turn: text, raw, confidence, slots, timings, flags, review)
  postgres  the project database (configs/database.yaml, db/migrations): calls, call_audio, turns, slots, flags,
            reviews, model_versions; audio paths stored relative to <root>
Nothing is stored unless consent is "yes" AND the drive of <root> is BitLocker-protected (require_bitlocker). The one
exception is SYNTHETIC test data: synthetic=True, call ids starting "SYNTH-", generated audio only; stored with
synthetic = true and never exported for training.
Hold-out: a salted hash of the customer reference (or of the call id) puts a fixed share of customers into the locked
real_calls test set, the same customer always on the same side. <root>/holdout.json lists hold-out call ids and audio
hashes for the leakage guard (kanglish_stt.split_guard), in both storage modes.
"""
import hashlib
import json
import re
import shutil
import time
import unicodedata
import wave
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "configs/real_calls.yaml"
CALL_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
SIDES = ("customer", "agent")
SYNTH_PREFIX = "SYNTH-"


@dataclass
class RealCallsConfig:
    enabled: bool = False
    root: str = "data/real_calls"
    storage: str = "files"            # files | postgres
    db_test: bool = False             # postgres: use the test database (integration tests)
    retention_days: int = 90
    holdout_share: float = 0.2
    flags: dict = field(default_factory=lambda: {"low_confidence": 0.6, "repeat_similarity": 0.8, "negation_window": 4})
    require_bitlocker: bool = True
    backup_dir: str | None = None
    backup_keep_dumps: int = 0

    @classmethod
    def load(cls, path: Path = CONFIG) -> "RealCallsConfig":
        import yaml
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else {}
        return cls(**(raw or {}))

    @property
    def dir(self) -> Path:
        p = Path(self.root)
        return p if p.is_absolute() else ROOT / p


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def bitlocker_on(path: Path) -> bool:
    """True when the drive holding `path` is BitLocker-protected (Windows shell property, no admin rights needed:
    System.Volume.BitLockerProtection 1 = on, 2 = off, 3 = encrypting, 6 = on and locked)."""
    import subprocess
    drive = Path(path).resolve().drive or str(Path(path).resolve())[:2]
    ps = (f"(New-Object -ComObject Shell.Application).NameSpace('{drive}').Self"
          f".ExtendedProperty('System.Volume.BitLockerProtection')")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=30)
        return out.stdout.strip() in ("1", "6")
    except (OSError, subprocess.SubprocessError):
        return False


def valid_call_id(call_id: str) -> str:
    if not call_id or not CALL_ID.match(call_id):
        raise ValueError("call_id: 1-64 characters of A-Z a-z 0-9 _ -")
    return call_id


# ------------------------------------------------------------------ hold-out
def _salt(cfg: RealCallsConfig) -> bytes:
    p = cfg.dir / ".salt"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(hashlib.sha256(np.random.default_rng().bytes(32)).hexdigest(), encoding="utf-8")
    return p.read_text(encoding="utf-8").strip().encode()


def customer_key(cfg: RealCallsConfig, customer_ref: str | None, call_id: str) -> str:
    """Salted hash: the raw customer reference is never stored."""
    return hashlib.sha256(_salt(cfg) + (customer_ref or f"call:{call_id}").encode()).hexdigest()[:24]


def split_for(cfg: RealCallsConfig, key: str) -> str:
    """Deterministic: the same customer is always hold-out or always pool."""
    return "holdout" if int(key[:8], 16) % 10_000 < cfg.holdout_share * 10_000 else "pool"


def _holdout_file(cfg: RealCallsConfig) -> Path:
    return cfg.dir / "holdout.json"


def load_holdout(cfg: RealCallsConfig | None = None) -> dict:
    cfg = cfg or RealCallsConfig.load()
    p = _holdout_file(cfg)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"calls": {}}


def _save_holdout(cfg: RealCallsConfig, h: dict) -> None:
    _holdout_file(cfg).write_text(json.dumps(h, indent=1), encoding="utf-8")


# ------------------------------------------------------------------ flags
def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text or "").lower().split())


def _amount_positions(words: list[str]) -> list[int]:
    from kanglish_stt.numbers import word_value
    from kanglish_stt.slots import MULT
    return [i for i, w in enumerate(words) if w in MULT or re.fullmatch(r"\d+([.,]\d+)?", w) or word_value(w)]


def flag_turns(turns: list[dict], cfg: RealCallsConfig) -> list[dict]:
    """Adds `flags` (list of reasons) to every turn, in call order. Reasons:
    low_confidence, empty_text, forced_cut, slot_conflict (amount / loan type differs from the same side's earlier
    value), repeated (customer said nearly the same as their previous turn), corrected (a negation opens a turn right
    after an amount turn), negation_near_amount (a negation word within negation_window words of an amount word),
    ambiguous_amount (two amounts back to back with the same multiplier: which one is meant is unknown)."""
    from kanglish_stt.slots import _NOT, NO, amount, amount_info, loan_type
    f = cfg.flags
    neg = {_norm(w) for w in _NOT | NO}
    last = {}  # side -> {"text", "amount", "loan_type"}
    for t in turns:
        reasons = []
        text = t.get("text") or ""
        words = [w.strip(".,?!;:") for w in _norm(text).split()]
        conf = t.get("confidence")
        if (conf is not None and conf < f["low_confidence"]) or t.get("low_confidence_words"):
            reasons.append("low_confidence")
        if not words:
            reasons.append("empty_text")
        if t.get("forced_cut"):
            reasons.append("forced_cut")
        side, prev = t.get("side", "customer"), last.get(t.get("side", "customer"), {})
        slots = t.get("slots") or {}
        for s, now in (("amount", slots.get("amount")), ("loan_type", slots.get("loan_type"))):
            if now is not None and prev.get(s) is not None and prev[s] != now:
                reasons.append("slot_conflict")
                break
        if side == "customer" and prev.get("text") and words and \
                SequenceMatcher(None, prev["text"], _norm(text)).ratio() >= f["repeat_similarity"]:
            reasons.append("repeated")
        amounts = _amount_positions(words)
        negs = [i for i, w in enumerate(words) if w in neg or any(w.endswith(x) for x in ("ಲ್ಲ", "ಲ್ಲಾ"))]
        if any(abs(i - j) <= f["negation_window"] for i in negs for j in amounts):
            reasons.append("negation_near_amount")
        if negs and negs[0] == 0 and prev.get("amount") is not None:
            reasons.append("corrected")
        if text and amount_info(text)["ambiguous"]:
            reasons.append("ambiguous_amount")
        t["flags"] = sorted(set(reasons))
        last[side] = {"text": _norm(text) or prev.get("text"),
                      "amount": amount(text) if text else None, "loan_type": loan_type(text) if text else None}
        last[side] = {k: v if v is not None else prev.get(k) for k, v in last[side].items()}
    return turns


# ------------------------------------------------------------------ stores
# A call is (meta, turns). meta: call_id, created, started, ended, consent, ai_disclosed, customer_key, split, model,
# sample_rate, retention_until, synthetic, audio {side: {path (relative to root), sha256, seconds}}.
# A turn: side, turn, start, end (s), text, raw, confidence, low_confidence_words, slots {name: value}, model_ms,
# received_s, forced_cut, flags [..], review_status (pending | approved | rejected), reviewed_text, reviewer.

class FileStore:
    def __init__(self, cfg: RealCallsConfig):
        self.cfg = cfg

    def _d(self, call_id):
        return self.cfg.dir / call_id

    def load(self, call_id):
        d = self._d(call_id)
        meta = json.loads((d / "call.json").read_text(encoding="utf-8")) if (d / "call.json").exists() else None
        tp = d / "turns.jsonl"
        return meta, [json.loads(l) for l in open(tp, encoding="utf-8")] if tp.exists() else []

    def save(self, meta, turns, side):
        d = self._d(meta["call_id"])
        d.mkdir(parents=True, exist_ok=True)
        (d / "call.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
        with open(d / "turns.jsonl", "w", encoding="utf-8", newline="\n") as f:
            for t in turns:
                f.write(json.dumps(t, ensure_ascii=False) + "\n")

    def calls(self):
        for meta_p in sorted(self.cfg.dir.glob("*/call.json")) if self.cfg.dir.exists() else []:
            yield self.load(meta_p.parent.name)

    def set_review(self, call_id, side, turn, status, text, reviewer):
        meta, turns = self.load(call_id)
        for t in turns:
            if t["side"] == side and t["turn"] == turn:
                t.update(review_status=status, reviewed_text=text, reviewer=reviewer, reviewed=_now())
        self.save(meta, turns, side)

    def delete(self, call_id) -> bool:
        return (self._d(call_id) / "call.json").exists()  # the folder itself is removed by delete_call

    def expired(self, now):
        return [m["call_id"] for m, _ in self.calls() if datetime.fromisoformat(m["retention_until"]) < now]


class PgStore:
    def __init__(self, cfg: RealCallsConfig):
        self.cfg = cfg

    def _conn(self):
        from kanglish_stt import db
        return db.connect(test=self.cfg.db_test)

    def load(self, call_id):
        with self._conn() as c:
            return self._load(c, call_id)

    def _load(self, c, call_id):
        r = c.execute("SELECT c.*, m.name AS model FROM calls c LEFT JOIN model_versions m ON m.id = c.model_version_id "
                      "WHERE c.id = %s", (call_id,)).fetchone()
        if not r:
            return None, []
        audio = {a["side"]: {"path": a["audio_path"], "sha256": a["sha256"], "seconds": a["seconds"]}
                 for a in c.execute("SELECT * FROM call_audio WHERE call_id = %s", (call_id,)).fetchall()}
        meta = {"call_id": r["id"], "created": r["created_at"].isoformat(), "started": r["started_at"].isoformat(),
                "ended": r["ended_at"].isoformat() if r["ended_at"] else None, "consent": "yes",
                "ai_disclosed": r["ai_disclosed"], "customer_key": r["customer_hash"],
                "split": "holdout" if r["holdout"] else "pool", "model": r["model"], "sample_rate": r["sample_rate"],
                "retention_until": r["retention_until"].isoformat(), "synthetic": r["synthetic"], "audio": audio,
                "sides": sorted(audio)}
        turns = []
        for t in c.execute("SELECT * FROM turns WHERE call_id = %s ORDER BY start_ms NULLS FIRST, side, idx",
                           (call_id,)).fetchall():
            slots = {s["name"]: s["value"] for s in c.execute("SELECT name, value FROM slots WHERE turn_id = %s",
                                                               (t["id"],)).fetchall()}
            flags = [f["reason"] for f in c.execute("SELECT reason FROM flags WHERE turn_id = %s ORDER BY reason",
                                                     (t["id"],)).fetchall()]
            rv = c.execute("SELECT * FROM reviews WHERE turn_id = %s ORDER BY reviewed_at DESC, id DESC LIMIT 1",
                           (t["id"],)).fetchone()
            lat = t["latency"] or {}
            turns.append({"id": t["id"], "call_id": call_id, "side": t["side"], "turn": t["idx"],
                          "start": t["start_ms"] / 1000 if t["start_ms"] is not None else None,
                          "end": t["end_ms"] / 1000 if t["end_ms"] is not None else None, "text": t["text"],
                          "raw": t["raw_text"], "confidence": t["confidence"],
                          "low_confidence_words": t["low_confidence_words"], "slots": slots,
                          "model_ms": lat.get("model_ms"), "received_s": lat.get("received_s"),
                          "forced_cut": t["forced_cut"], "flags": flags,
                          "review_status": rv["status"] if rv else "pending",
                          "reviewed_text": rv["corrected_text"] if rv else None, "reviewer": rv["reviewer"] if rv else None})
        return meta, turns

    def save(self, meta, turns, side):
        from psycopg.types.json import Jsonb
        ms = lambda s: None if s is None else int(round(s * 1000))  # noqa: E731
        with self._conn() as c, c.transaction():
            mv = None
            if meta.get("model"):
                version = meta["model"].split()[-1]
                mv = c.execute("INSERT INTO model_versions (name, sha256) VALUES (%s, %s) ON CONFLICT (sha256) "
                               "DO UPDATE SET name = EXCLUDED.name RETURNING id", (meta["model"], version)).fetchone()["id"]
            c.execute("""INSERT INTO calls (id, started_at, ended_at, consent, ai_disclosed, customer_hash, holdout,
                           model_version_id, sample_rate, retention_until, synthetic, created_at)
                         VALUES (%s, %s, %s, true, %s, %s, %s, %s, %s, %s, %s, %s)
                         ON CONFLICT (id) DO UPDATE SET ended_at = EXCLUDED.ended_at,
                           model_version_id = EXCLUDED.model_version_id""",
                      (meta["call_id"], meta["started"], meta.get("ended"), meta["ai_disclosed"], meta["customer_key"],
                       meta["split"] == "holdout", mv, meta["sample_rate"], meta["retention_until"], meta["synthetic"],
                       meta["created"]))
            for s, a in meta.get("audio", {}).items():
                c.execute("INSERT INTO call_audio (call_id, side, audio_path, sha256, seconds) VALUES (%s, %s, %s, %s, %s) "
                          "ON CONFLICT (call_id, side) DO UPDATE SET audio_path = EXCLUDED.audio_path, "
                          "sha256 = EXCLUDED.sha256, seconds = EXCLUDED.seconds",
                          (meta["call_id"], s, a["path"], a["sha256"], a["seconds"]))
            c.execute("DELETE FROM turns WHERE call_id = %s AND side = %s", (meta["call_id"], side))
            for t in turns:
                if t["side"] == side:
                    tid = c.execute("""INSERT INTO turns (call_id, side, idx, text, raw_text, confidence,
                                         low_confidence_words, start_ms, end_ms, latency, forced_cut, audio_path)
                                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                                    (meta["call_id"], side, t["turn"], t.get("text") or "", t.get("raw"),
                                     t.get("confidence"), Jsonb(t.get("low_confidence_words") or []), ms(t.get("start")),
                                     ms(t.get("end")), Jsonb({"model_ms": t.get("model_ms"),
                                                              "received_s": t.get("received_s")}),
                                     bool(t.get("forced_cut")), meta.get("audio", {}).get(side, {}).get("path"))
                                    ).fetchone()["id"]
                    for name, v in (t.get("slots") or {}).items():
                        c.execute("INSERT INTO slots (turn_id, name, value) VALUES (%s, %s, %s)", (tid, name, Jsonb(v)))
            # flags are recomputed over the whole call (both sides) at every save
            ids = {(r["side"], r["idx"]): r["id"] for r in
                   c.execute("SELECT id, side, idx FROM turns WHERE call_id = %s", (meta["call_id"],)).fetchall()}
            c.execute("DELETE FROM flags WHERE turn_id IN (SELECT id FROM turns WHERE call_id = %s)", (meta["call_id"],))
            for t in turns:
                for reason in t.get("flags") or []:
                    c.execute("INSERT INTO flags (turn_id, reason) VALUES (%s, %s)", (ids[(t["side"], t["turn"])], reason))

    def calls(self):
        with self._conn() as c:
            ids = [r["id"] for r in c.execute("SELECT id FROM calls ORDER BY id").fetchall()]
            for i in ids:
                yield self._load(c, i)

    def set_review(self, call_id, side, turn, status, text, reviewer):
        with self._conn() as c, c.transaction():
            tid = c.execute("SELECT id FROM turns WHERE call_id = %s AND side = %s AND idx = %s",
                            (call_id, side, turn)).fetchone()
            if tid:
                c.execute("INSERT INTO reviews (turn_id, status, corrected_text, reviewer) VALUES (%s, %s, %s, %s)",
                          (tid["id"], status, text, reviewer))

    def delete(self, call_id) -> bool:
        with self._conn() as c, c.transaction():
            return c.execute("DELETE FROM calls WHERE id = %s", (call_id,)).rowcount > 0  # cascades to every child

    def expired(self, now):
        with self._conn() as c:
            return [r["id"] for r in c.execute("SELECT id FROM calls WHERE retention_until < %s ORDER BY id", (now,))]


def store(cfg: RealCallsConfig):
    if cfg.storage not in ("files", "postgres"):
        raise ValueError("storage must be files or postgres")
    return PgStore(cfg) if cfg.storage == "postgres" else FileStore(cfg)


# ------------------------------------------------------------------ recording
class CallRecorder:
    """One call side (one service stream). Use only when consent == "yes"; otherwise create nothing.
    synthetic=True: generated test data only (call id must start "SYNTH-"); allowed without BitLocker, stored with
    synthetic = true, never exported for training."""

    def __init__(self, cfg: RealCallsConfig, call_id: str, side: str, sample_rate: int, consent: str,
                 ai_disclosed: str | None = None, customer_ref: str | None = None, model: str = "",
                 synthetic: bool = False):
        if (consent or "").lower() != "yes":
            raise PermissionError("no consent: nothing is stored")
        if side not in SIDES:
            raise ValueError(f"side must be one of {SIDES}")
        valid_call_id(call_id)
        if synthetic and not call_id.startswith(SYNTH_PREFIX):
            raise ValueError(f"synthetic test calls must have ids starting {SYNTH_PREFIX!r}")
        if not synthetic and call_id.startswith(SYNTH_PREFIX):
            raise ValueError(f"{SYNTH_PREFIX!r} ids are reserved for synthetic test calls")
        if cfg.require_bitlocker and not synthetic and \
                not bitlocker_on(cfg.dir.parent if not cfg.dir.exists() else cfg.dir):
            raise PermissionError("storage drive is not BitLocker-protected: nothing is stored (configs/real_calls.yaml)")
        self.cfg, self.call_id, self.side, self.sr, self.synthetic = cfg, call_id, side, sample_rate, synthetic
        self.store = store(cfg)
        meta, _ = self.store.load(call_id)
        meta = meta or {}
        key = meta.get("customer_key") or customer_key(cfg, customer_ref, call_id)
        now = _now()
        created = meta.get("created") or now
        meta.update({"call_id": call_id, "created": created, "started": meta.get("started") or now, "consent": "yes",
                     "ai_disclosed": (ai_disclosed or meta.get("ai_disclosed") or "unknown").lower(),
                     "customer_key": key, "split": meta.get("split") or split_for(cfg, key), "model": model,
                     "sample_rate": sample_rate, "synthetic": synthetic,
                     "retention_until": meta.get("retention_until") or
                     (datetime.fromisoformat(created) + timedelta(days=cfg.retention_days)).isoformat(timespec="seconds"),
                     "sides": sorted(set(meta.get("sides", [])) | {side}), "audio": meta.get("audio", {})})
        if meta["ai_disclosed"] not in ("yes", "no", "unknown"):
            meta["ai_disclosed"] = "unknown"
        self.meta = meta
        self.audio, self.turns, self.t0 = [], [], time.time()

    def add_audio(self, x: np.ndarray) -> None:
        self.audio.append(np.asarray(x, dtype=np.float32))

    def add_event(self, ev: dict) -> None:
        if ev.get("type") != "final" or ev.get("joined"):
            return
        from kanglish_stt.slots import SLOTS
        text = ev.get("text") or ""
        slots = {}
        for name, fn in SLOTS.items():
            try:
                v = fn(text) if text else None
            except Exception:  # noqa: BLE001  (a slot extractor must never break a call)
                v = None
            slots[name] = sorted(v) if isinstance(v, (set, frozenset)) else v
        self.turns.append({"call_id": self.call_id, "side": self.side, "turn": ev.get("utterance"),
                           "start": ev.get("start"), "end": ev.get("end"), "text": text, "raw": ev.get("raw"),
                           "confidence": ev.get("confidence"), "low_confidence_words": ev.get("low_confidence_words"),
                           "slots": slots, "model_ms": ev.get("model_ms"), "forced_cut": ev.get("forced_cut"),
                           "received_s": round(time.time() - self.t0, 2), "review_status": "pending"})

    def close(self) -> Path:
        d = self.cfg.dir / self.call_id
        d.mkdir(parents=True, exist_ok=True)
        pcm = (np.clip(np.concatenate(self.audio) if self.audio else np.zeros(0, np.float32), -1, 1) * 32767)
        wav_p = d / f"audio_{self.side}.wav"
        with wave.open(str(wav_p), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(self.sr)
            w.writeframes(pcm.astype("<i2").tobytes())
        sha = hashlib.sha256(wav_p.read_bytes()).hexdigest()
        self.meta["audio"][self.side] = {"path": wav_p.relative_to(self.cfg.dir).as_posix(), "sha256": sha,
                                         "seconds": round(len(pcm) / self.sr, 2)}
        self.meta["ended"] = _now()
        _, old = self.store.load(self.call_id)
        turns = sorted([t for t in old if t["side"] != self.side] + self.turns,
                       key=lambda t: (t.get("start") or 0, t["side"]))
        flag_turns(turns, self.cfg)
        self.store.save(self.meta, turns, self.side)
        if self.meta["split"] == "holdout":
            h = load_holdout(self.cfg)
            c = h["calls"].setdefault(self.call_id, {"audio_sha256": []})
            c["audio_sha256"] = sorted(set(c["audio_sha256"]) | {sha})
            c["locked"] = _now()
            _save_holdout(self.cfg, h)
        return d


# ------------------------------------------------------------------ review / export
def review_queue(cfg: RealCallsConfig, out: Path | None = None) -> tuple[Path, int]:
    """Every flagged, pending turn -> a JSONL file the reviewer edits (review_status, reviewed_text)."""
    out = out or cfg.dir / "review_queue.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        for meta, turns in store(cfg).calls():
            for t in turns:
                if t.get("flags") and t.get("review_status") == "pending":
                    f.write(json.dumps({k: t.get(k) for k in ("call_id", "side", "turn", "start", "end", "text", "flags",
                                                              "confidence", "slots")}
                                       | {"split": meta["split"], "review_status": "pending", "reviewed_text": None},
                                       ensure_ascii=False) + "\n")
                    n += 1
    return out, n


def apply_review(cfg: RealCallsConfig, queue: Path | None = None, reviewer: str = "reviewer") -> int:
    queue = queue or cfg.dir / "review_queue.jsonl"
    s, n = store(cfg), 0
    for r in map(json.loads, open(queue, encoding="utf-8")):
        if r.get("review_status") in ("approved", "rejected"):
            s.set_review(r["call_id"], r["side"], r["turn"], r["review_status"], r.get("reviewed_text"), reviewer)
            n += 1
    return n


def export(cfg: RealCallsConfig, audio_dir: Path | None = None, manifest_dir: Path | None = None,
           include_synthetic: bool = False) -> dict:
    """Approved turns -> cut turn clips + manifests: pool calls -> train_tel.jsonl, hold-out calls -> test_tel.jsonl.
    Synthetic calls only with include_synthetic (tests)."""
    import soundfile as sf
    adir = audio_dir or ROOT / "data/work/audio/real_calls"
    mdir = manifest_dir or ROOT / "data/work/manifests/real_calls"
    adir.mkdir(parents=True, exist_ok=True), mdir.mkdir(parents=True, exist_ok=True)
    rows = {"pool": [], "holdout": []}
    for meta, turns in store(cfg).calls():
        if meta.get("synthetic") and not include_synthetic:
            continue
        audio = {}
        for t in turns:
            if t.get("review_status") != "approved":
                continue
            side = t["side"]
            if side not in audio:
                audio[side] = sf.read(cfg.dir / meta["audio"][side]["path"], dtype="float32")
            x, sr = audio[side]
            seg = x[int(t["start"] * sr): int(t["end"] * sr)]
            name = f"{meta['call_id']}_{side}_{t['turn']}.wav"
            sf.write(adir / name, seg.astype(np.float32), sr, subtype="PCM_16")
            rows[meta["split"]].append({
                "id": f"rc_{meta['call_id']}_{side}_{t['turn']}", "real_call_id": meta["call_id"],
                "speaker": meta["customer_key"] if side == "customer" else "agent", "conversation": meta["call_id"],
                "side": side, "source_file": f"real_calls/{meta['call_id']}/audio_{side}.wav",
                "audio_filepath": (adir / name).relative_to(ROOT).as_posix() if adir.is_relative_to(ROOT) else str(adir / name),
                "audio_sha256": hashlib.sha256((adir / name).read_bytes()).hexdigest(),
                "duration": round(len(seg) / sr, 3), "text": t.get("reviewed_text") or t["text"],
                "label_source": "real_call_reviewed", "synthetic": bool(meta.get("synthetic"))})
    for split, fname in (("pool", "train_tel.jsonl"), ("holdout", "test_tel.jsonl")):
        with open(mdir / fname, "w", encoding="utf-8", newline="\n") as f:
            for r in rows[split]:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return {"train_turns": len(rows["pool"]), "test_turns_locked_set": len(rows["holdout"]), "manifests": str(mdir)}


# ------------------------------------------------------------------ retention / deletion
def delete_call(call_id: str, cfg: RealCallsConfig | None = None, audio_dir: Path | None = None,
                manifest_dir: Path | None = None) -> bool:
    """Deletes everything stored for one call, together: store rows (postgres: the call row, every child by cascade),
    the call's audio folder, its hold-out entry, and turn clips / manifest rows already exported. Logs id and time."""
    cfg = cfg or RealCallsConfig.load()
    valid_call_id(call_id)
    found = store(cfg).delete(call_id)
    d = cfg.dir / call_id
    if d.exists():
        shutil.rmtree(d)
        found = True
    h = load_holdout(cfg)
    if h["calls"].pop(call_id, None) is not None:
        _save_holdout(cfg, h)
    adir = audio_dir or ROOT / "data/work/audio/real_calls"
    mdir = manifest_dir or ROOT / "data/work/manifests/real_calls"
    for clip in adir.glob(f"{call_id}_*.wav"):  # exported turn clips
        clip.unlink()
        found = True
    for m in mdir.glob("*.jsonl"):  # and their manifest rows
        rows = [l for l in open(m, encoding="utf-8") if json.loads(l).get("real_call_id") != call_id]
        with open(m, "w", encoding="utf-8", newline="") as f:
            f.writelines(rows)
    cfg.dir.mkdir(parents=True, exist_ok=True)
    with open(cfg.dir / "deletions.log", "a", encoding="utf-8") as f:
        f.write(f"{_now()}\t{call_id}\t{'deleted' if found else 'not found'}\n")
    return found


def purge_expired(cfg: RealCallsConfig | None = None, now: datetime | None = None, **dirs) -> list[str]:
    """Deletes every call past its retention_until (rows and files together)."""
    cfg = cfg or RealCallsConfig.load()
    now = now or datetime.now(timezone.utc)
    gone = store(cfg).expired(now)
    for call_id in gone:
        delete_call(call_id, cfg, **dirs)
    return gone
