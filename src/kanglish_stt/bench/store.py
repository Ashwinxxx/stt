"""Benchmark rows in PostgreSQL (db/migrations/0002_bench.sql). Inserts only; a run is closed by setting its status.
The database refuses edits and deletes itself (append-only triggers)."""
import hashlib
import subprocess
from pathlib import Path

from kanglish_stt import db
from kanglish_stt.bench import ROOT

RESPONSE_COLS = (
    "clip_id", "test_set", "sets", "condition", "family", "audio_path", "sample_rate", "variant", "noise_type",
    "snr_db", "codec", "pitch_band", "pitch_hz", "pitch_shift", "gain_db", "dropout", "speaker", "gender", "side",
    "duration_s", "reference", "raw_output", "cleaned_output", "confidence", "low_conf_words", "turns",
    "n_words", "hits", "subs", "dels", "ins", "kn_n", "kn_hits", "kn_subs", "kn_dels", "kn_ins",
    "en_n", "en_hits", "en_subs", "en_dels", "en_ins", "n_chars", "c_hits", "c_subs", "c_dels", "c_ins",
    "cer_ne_err", "cer_ne_n", "kn_ref", "kn_kept", "kn_latinised", "en_ref", "en_latin", "alignment", "slots",
    "hallucination", "flags", "rtf", "model_calls", "model_ms_total", "frontend")
JSON_COLS = {"variant", "dropout", "low_conf_words", "alignment", "slots", "flags", "frontend"}
TIMING_COLS = ("turn_idx", "speech_start_s", "speech_end_s", "final_candidate_ms", "end_of_turn_ms", "vad_ms",
               "model_ms", "cleanup_ms", "slots_ms", "endpoint_wait_ms", "first_turn", "run_cold", "streams",
               "realtime", "candidate_cancelled", "forced_cut", "reason")
RESOURCE_COLS = ("phase", "streams", "vram_used_mib", "vram_proc_mib", "gpu_util", "cpu_pct", "ram_used_mib",
                 "proc_rss_mib")


def git_state() -> tuple[str | None, bool | None]:
    try:
        c = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                                    capture_output=True, text=True).stdout.strip())
        return c or None, dirty
    except Exception:  # noqa: BLE001
        return None, None


def _j(v):
    from psycopg.types.json import Jsonb
    return Jsonb(v)


class Store:
    def __init__(self, test: bool = False):
        self.test = test
        self.conn = db.connect(test=test)

    def start_run(self, type_: str, model: str, *, label: str = "", model_sha256: str | None = None,
                  model_version: str | None = None, hardware: dict | None = None, config: dict | None = None) -> int:
        commit, dirty = git_state()
        with self.conn.transaction():
            return self.conn.execute(
                "INSERT INTO bench_runs (type, label, model, model_sha256, model_version, git_commit, git_dirty, "
                "hardware, config) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                (type_, label, model, model_sha256, model_version, commit, dirty, _j(hardware or {}),
                 _j(config or {}))).fetchone()["id"]

    def progress(self, run_id: int, progress: dict) -> None:
        with self.conn.transaction():
            self.conn.execute("UPDATE bench_runs SET progress = %s WHERE id = %s AND status = 'running'",
                              (_j(progress), run_id))

    def close_run(self, run_id: int, status: str = "done") -> None:
        with self.conn.transaction():
            self.conn.execute("UPDATE bench_runs SET status = %s, finished_at = now() WHERE id = %s AND "
                              "status = 'running'", (status, run_id))

    def add_response(self, run_id: int, row: dict, timings: list[dict] = (), events: list[dict] = ()) -> int:
        cols = [c for c in RESPONSE_COLS if c in row]
        vals = [_j(row[c]) if c in JSON_COLS and row[c] is not None else row[c] for c in cols]
        with self.conn.transaction():
            rid = self.conn.execute(
                f"INSERT INTO bench_responses (run_id, {', '.join(cols)}) VALUES (%s, {', '.join(['%s'] * len(cols))})"
                " RETURNING id", (run_id, *vals)).fetchone()["id"]
            for t in timings:
                tc = [c for c in TIMING_COLS if c in t]
                self.conn.execute(
                    f"INSERT INTO bench_timings (response_id, run_id, {', '.join(tc)}) VALUES (%s, %s, "
                    f"{', '.join(['%s'] * len(tc))})", (rid, run_id, *[t[c] for c in tc]))
            for e in events:
                self.conn.execute(
                    "INSERT INTO bench_events (run_id, response_id, kind, at_s, duration_ms, recovery_ms, detail) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    (run_id, rid, e["kind"], e.get("at_s"), e.get("duration_ms"), e.get("recovery_ms"),
                     _j(e.get("detail") or {})))
        return rid

    def add_event(self, run_id: int, e: dict, response_id: int | None = None) -> None:
        with self.conn.transaction():
            self.conn.execute(
                "INSERT INTO bench_events (run_id, response_id, kind, at_s, duration_ms, recovery_ms, detail) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)", (run_id, response_id, e["kind"], e.get("at_s"),
                                                  e.get("duration_ms"), e.get("recovery_ms"), _j(e.get("detail") or {})))

    def add_resource(self, run_id: int, row: dict) -> None:
        cols = [c for c in RESOURCE_COLS if c in row]
        with self.conn.transaction():
            self.conn.execute(f"INSERT INTO bench_resources (run_id, {', '.join(cols)}) VALUES (%s, "
                              f"{', '.join(['%s'] * len(cols))})", (run_id, *[row[c] for c in cols]))

    def add_audio(self, response_id: int, path: Path, reason: str) -> None:
        b = Path(path).read_bytes()
        rel = Path(path).resolve().relative_to(ROOT).as_posix()
        with self.conn.transaction():
            self.conn.execute("INSERT INTO bench_audio (response_id, path, reason, sha256, bytes) VALUES (%s,%s,%s,%s,%s)",
                              (response_id, rel, reason, hashlib.sha256(b).hexdigest(), len(b)))

    def close(self):
        self.conn.close()
