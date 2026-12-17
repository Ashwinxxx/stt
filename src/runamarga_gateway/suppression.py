"""The suppression list: numbers nobody may call again (do-not-call, data deletion requests). PostgreSQL table
`suppression_list` (db/migrations/0005_suppression.sql): number hash, reason, time. Never a number, never a word of a call.

    key = load_key()                      the secret key of the hashes (create it once: scripts/ops/suppression.py init)
    number_hash(number, key)              HMAC-SHA256 of the normalised number
    Suppression(key).check(number)        Decision(allowed, why): ask before EVERY outbound call
    Suppression(key).record(row)          from the gateway: file first (the spool), database in a thread, retried

Fails closed: no key, another key than the one in the table, no database, a number that cannot be read -> not allowed.
Nothing is lost when the database is away: a request is first a line in the spool file (configs/gateway.yaml `actions_log`),
blocks its number in this process at once, and goes to the table when the database is back (also after a restart: sync()).
Losing the key makes the list useless: back the key file up with the database.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import queue
import re
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KEY_FILE = ROOT / "data/private/suppression.key"        # git-ignored
REASONS = ("do_not_call", "data_deletion_request", "manual")
HASH = re.compile(r"^[0-9a-f]{64}$")


class SuppressionError(RuntimeError):
    pass


# ---------------------------------------------------------------------------------------------- key and hash
def load_key(path: Path | None = None) -> bytes:
    p = path or KEY_FILE
    try:
        key = bytes.fromhex(p.read_text(encoding="ascii").strip())
    except (OSError, ValueError) as e:
        raise SuppressionError(f"no suppression key ({type(e).__name__}): scripts/ops/suppression.py init") from None
    if len(key) < 32:
        raise SuppressionError("the suppression key is too short")
    return key


def create_key(path: Path | None = None) -> Path:
    """A new key. Refused when the file exists: a second key would not find the numbers of the first."""
    p = path or KEY_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "x", encoding="ascii") as f:
        f.write(secrets.token_hex(32))
    return p


def key_id(key: bytes) -> str:
    return hashlib.sha256(b"suppression key id:" + key).hexdigest()[:8]


def normalise(number) -> str:
    """One spelling per number, E.164 digits. Indian mobiles with or without +91 / 0091 / 0; other countries need their + or 00.
    Anything else raises: a number that cannot be read must not be called."""
    if not isinstance(number, str) or not re.fullmatch(r"\(?\+?[0-9()\-.\s]{6,30}", number.strip(), re.ASCII):
        raise ValueError("not a phone number")
    s = number.strip()
    plus = "+" in s
    d = re.sub(r"\D", "", s)
    if not plus and d.startswith("00"):        # the international prefix, written as 00
        plus, d = True, d[2:]
    if plus and 8 <= len(d) <= 15 and not d.startswith("0"):
        if d.startswith("91") and not re.fullmatch(r"91[1-9]\d{9}", d):
            raise ValueError("not a phone number")
        return d
    if not plus:
        for lead in ("", "0", "91", "091"):
            if re.fullmatch(lead + r"[6-9]\d{9}", d):
                return "91" + d[-10:]
        if re.fullmatch(r"0[1-9]\d{9}", d):                 # an Indian landline with its area code
            return "91" + d[1:]
    raise ValueError("not a phone number")


def number_hash(number: str, key: bytes) -> str:
    return hmac.new(key, normalise(number).encode("ascii"), hashlib.sha256).hexdigest()


def safe_call_id(cid) -> str | None:
    """A call id as it may be kept: its usual characters only, and never something that reads like a phone number."""
    cid = re.sub(r"[^A-Za-z0-9_.:-]", "_", str(cid))[:128] if cid else None
    if cid and re.fullmatch(r"[+_.:-]?\d[\d_.:-]{7,17}", cid):
        return "phone-like-id"
    return cid


@dataclass(frozen=True)
class Decision:
    allowed: bool
    why: str            # ok | suppressed:<reason> | number | key | database


# ---------------------------------------------------------------------------------------------- the list
def _connect(test: bool = False):
    from kanglish_stt import db
    return db.connect(test=test)


class Suppression:
    def __init__(self, key: bytes | None, connect=_connect, retry_s: float = 5.0):
        self.key, self._connect, self.retry_s = key, connect, retry_s
        self.kid = key_id(key) if key else None
        self._lock = threading.Lock()
        self._waiting: list[dict] = []                      # rows not in the table yet
        self._queue: queue.Queue = queue.Queue()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.written, self.errors = 0, 0

    # -------------------------------------------------------------- before a call
    def hash(self, number: str | None) -> str | None:
        """The hash of a call's number; None when there is no key or the number cannot be read."""
        try:
            return number_hash(number, self.key) if self.key and number else None
        except ValueError:
            return None

    def check(self, number: str | None = None, hashed: str | None = None) -> Decision:
        """May this number be called? Anything that cannot be checked: no."""
        if self.key is None:
            return Decision(False, "key")
        h = hashed if hashed and HASH.match(hashed) else self.hash(number)
        if h is None:
            return Decision(False, "number")
        with self._lock:
            if any(r["number_hash"] == h and not r["synthetic"] for r in self._waiting):
                return Decision(False, "suppressed:waiting")
        try:
            with self._connect() as c:
                other = c.execute("SELECT 1 FROM suppression_list WHERE key_id IS NOT NULL AND key_id <> %s LIMIT 1", (self.kid,)).fetchone()
                row = c.execute("SELECT reason FROM suppression_list WHERE number_hash = %s AND NOT synthetic ORDER BY id LIMIT 1", (h,)).fetchone()
        except Exception:  # noqa: BLE001  no database, no table, no credential: nobody is called
            return Decision(False, "database")
        if row:
            return Decision(False, f"suppressed:{row['reason']}")
        return Decision(False, "key") if other else Decision(True, "ok")

    # -------------------------------------------------------------- after a call
    @staticmethod
    def rows_of(a: dict, kid: str | None) -> list[dict]:
        """The table rows of one line of the actions log (call.py `on_action`); [] for other actions."""
        name, args = a.get("name"), a.get("args") or {}
        reason = "data_deletion_request" if name == "data_deletion_request" or args.get("reason") == "data_deletion_request" else \
            "do_not_call" if name == "end_call" and args.get("reason") == "do_not_call" else None
        if reason is None:
            return []
        h = a.get("number_hash") if isinstance(a.get("number_hash"), str) and HASH.match(a["number_hash"]) else None
        return [{"number_hash": h, "key_id": (a.get("key_id") or kid) if h else None, "reason": reason,
                 "confirmed": args.get("confirmed") is True if name == "data_deletion_request" else None,
                 "call_id": safe_call_id(a.get("call_id")) or "unknown", "source": a.get("source") or "gateway", "synthetic": bool(a.get("synthetic")),
                 "asked_at": datetime.fromtimestamp(a.get("at") or time.time(), timezone.utc)}]

    def record(self, a: dict) -> None:
        """One action of a call: blocks the number at once, writes the row in the background."""
        for r in self.rows_of(a, self.kid):
            with self._lock:
                self._waiting.append(r)
            self._queue.put(r)
            self._start()

    def sync(self, spool: Path) -> int:
        """Rows of the spool file that may not be in the table (a crash, no database): queued again; known ones are ignored."""
        n = 0
        try:
            lines = spool.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return 0
        for line in lines:
            try:
                a = json.loads(line)
            except ValueError:
                continue                                    # a cut last line
            if isinstance(a, dict) and self.rows_of(a, self.kid):
                self.record(a)
                n += 1
        return n

    def insert(self, r: dict) -> None:
        with self._connect() as c:
            c.execute("INSERT INTO suppression_list (number_hash, key_id, reason, confirmed, call_id, source, synthetic, asked_at) VALUES "
                      "(%(number_hash)s, %(key_id)s, %(reason)s, %(confirmed)s, %(call_id)s, %(source)s, %(synthetic)s, %(asked_at)s) "
                      "ON CONFLICT DO NOTHING", r)

    def _start(self) -> None:
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._work, name="suppression", daemon=True)
                self._thread.start()

    def _work(self) -> None:
        while not self._stop.is_set():
            try:
                r = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                self.insert(r)
                self.written += 1
                with self._lock:
                    self._waiting.remove(r)
            except Exception:  # noqa: BLE001  the spool has it; the number stays blocked here; the others go first
                self.errors += 1
                self._queue.put(r)
                self._stop.wait(self.retry_s)

    def wait(self, seconds: float = 10.0) -> bool:
        """True when everything recorded is in the table."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            with self._lock:
                if not self._waiting:
                    return True
            time.sleep(0.02)
        return False

    def close(self, seconds: float = 2.0) -> None:
        self.wait(seconds)
        self._stop.set()

    @property
    def waiting(self) -> int:
        with self._lock:
            return len(self._waiting)

    # -------------------------------------------------------------- for a person
    def status(self) -> dict:
        with self._connect() as c:
            r = c.execute("SELECT count(*) AS rows, count(DISTINCT number_hash) FILTER (WHERE NOT synthetic) AS numbers, "
                          "count(*) FILTER (WHERE synthetic) AS synthetic FROM suppression_list").fetchone()
            by = c.execute("SELECT reason, count(*) AS n FROM suppression_list WHERE NOT synthetic GROUP BY reason ORDER BY reason").fetchall()
            keys = c.execute("SELECT DISTINCT key_id FROM suppression_list WHERE key_id IS NOT NULL").fetchall()
        return {**r, "by_reason": {x["reason"]: x["n"] for x in by}, "key_matches": all(x["key_id"] == self.kid for x in keys)}

    def unresolved(self) -> list[dict]:
        """Requests without a number: a person has to find the number of the call and add it (resolve)."""
        with self._connect() as c:
            return c.execute("SELECT s.call_id, s.reason, s.confirmed, s.asked_at, s.synthetic FROM suppression_list s WHERE s.number_hash IS NULL AND NOT "
                             "EXISTS (SELECT 1 FROM suppression_list t WHERE t.call_id = s.call_id AND t.reason = s.reason AND "
                             "t.number_hash IS NOT NULL) ORDER BY s.id").fetchall()

    def add(self, number: str, reason: str = "manual", call_id: str | None = None) -> None:
        """By a person: a number to suppress, or the number of an unresolved request (its call_id and reason)."""
        if self.key is None:
            raise SuppressionError("no suppression key")
        if reason not in REASONS:
            raise ValueError(f"reason must be one of {REASONS}")
        self.insert({"number_hash": number_hash(number, self.key), "key_id": self.kid, "reason": reason, "confirmed": None, "call_id": call_id,
                     "source": "operator", "synthetic": False, "asked_at": datetime.now(timezone.utc)})
