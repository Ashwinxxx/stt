"""Benchmark dashboard: a local web UI over the bench_* tables (docs/BENCHMARK.md). scripts/bench/bench.py serve.

Bound to 127.0.0.1; Host header limited to localhost; strict Content-Security-Policy (same origin only; nothing from
the internet; fonts are the live demo's bundled fonts). Every number is computed here from the single-response rows
(bench_responses / bench_timings / bench_events / bench_resources) at request time; nothing aggregate is stored.

  GET  /                          the page
  GET  /api/runs                  runs (newest first)
  GET  /api/agg?run=..&<filters>  sums + rates for the matching responses (+ group_by=<column> for breakdowns)
  GET  /api/responses?..          the matching single responses (sortable), for drill-down lists
  GET  /api/response/<id>         one full response: row, timings, events, saved audio
  GET  /api/audio/<id>            its audio (saved file, else re-created from source + variant seed)
  GET  /api/latency?..            p50 / p90 / p99 per timing part; first turn (cold) vs warm; per stream level
  GET  /api/resources?run=..      samples over time + per-phase summary
  GET  /api/events?..             reliability events (dropouts, gaps, barge-ins, reconnects) with recovery
  GET  /api/targets               configs/bench.yaml targets
  GET  /api/disk                  disk used by benchmark files and tables
  GET  /api/export.csv?kind=..    responses | timings | events | resources (CSV)
  POST /api/single                one uploaded / recorded clip (+ optional reference) -> a 'single' run
  POST /api/live                  one live-demo turn (audio + the demo's own final event) -> a 'live' run row
  GET  /api/engine                which model this dashboard has loaded for single responses (if any)
"""
import csv
import io
import json
import threading
import time
from pathlib import Path

import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from kanglish_stt import db
from kanglish_stt.bench import BENCH_DIR, ROOT
from kanglish_stt.bench.metrics import BENCH_SLOTS

STATIC = Path(__file__).parent / "static"
DEMO_STATIC = ROOT / "src/kanglish_stt/demo/static"
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; media-src 'self' blob:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
MAX_UPLOAD = 30 * 2**20

FILTERS = {  # query parameter -> SQL (always parameterised)
    "family": "r.family = %s", "condition": "r.condition = %s", "test_set": "(%s = ANY(r.sets) OR r.test_set = %s)",
    "speaker": "r.speaker = %s", "side": "r.side = %s", "gender": "r.gender = %s", "noise_type": "r.noise_type = %s",
    "snr_db": "r.snr_db = %s", "codec": "r.codec = %s", "pitch_band": "r.pitch_band = %s", "clip_id": "r.clip_id = %s",
}
GROUPS = {"test_set": "unnest(CASE WHEN cardinality(r.sets) > 0 THEN r.sets ELSE ARRAY[r.test_set] END)",
          "speaker": "r.speaker", "side": "r.side", "gender": "r.gender", "condition": "r.condition",
          "family": "r.family", "noise_type": "r.noise_type", "snr_db": "r.snr_db", "codec": "r.codec",
          "pitch_band": "r.pitch_band", "run": "r.run_id"}
SUMS = ["n_words", "hits", "subs", "dels", "ins", "kn_n", "kn_hits", "kn_subs", "kn_dels", "kn_ins", "en_n", "en_hits",
        "en_subs", "en_dels", "en_ins", "n_chars", "c_hits", "c_subs", "c_dels", "c_ins", "cer_ne_err", "cer_ne_n",
        "kn_ref", "kn_kept", "kn_latinised", "en_ref", "en_latin"]
SORTS = {"wer": "(r.subs + r.dels + r.ins)::float / NULLIF(r.n_words, 0)",
         "cer": "(r.c_subs + r.c_dels + r.c_ins)::float / NULLIF(r.n_chars, 0)",
         "ins": "r.ins", "subs": "r.subs", "dels": "r.dels", "id": "r.id", "rtf": "r.rtf", "duration": "r.duration_s",
         "kn_wer": "(r.kn_subs + r.kn_dels)::float / NULLIF(r.kn_n, 0)",
         "en_wer": "(r.en_subs + r.en_dels)::float / NULLIF(r.en_n, 0)",
         "stt": "(SELECT max(final_candidate_ms) FROM bench_timings t WHERE t.response_id = r.id)"}


def agg_sql() -> str:
    parts = ["count(*) AS responses", "count(*) FILTER (WHERE r.reference IS NOT NULL) AS scored"]
    parts += [f"coalesce(sum(r.{c}), 0) AS {c}" for c in SUMS]
    parts += ["count(*) FILTER (WHERE r.hallucination) AS halluc_n",
              "count(*) FILTER (WHERE r.hallucination IS NOT NULL) AS nospeech_n",
              "avg(r.rtf) AS rtf", "sum(r.duration_s) AS audio_s"]
    for s in BENCH_SLOTS:
        for o in ("correct", "wrong", "missed", "extra"):
            parts.append(f"count(*) FILTER (WHERE r.slots->'{s}'->>'outcome' = '{o}') AS {s}__{o}")
    return ", ".join(parts)


def rates(a: dict) -> dict:
    """Rates from sums. WER=(S+D+I)/N, MER=(S+D+I)/(H+S+D+I), CER on characters."""
    def r(num, den):
        return round(num / den, 5) if den else None
    e = a["subs"] + a["dels"] + a["ins"]
    out = {"wer": r(e, a["n_words"]), "mer": r(e, a["hits"] + e), "cer": r(a["c_subs"] + a["c_dels"] + a["c_ins"], a["n_chars"]),
           "cer_names_either": r(a["cer_ne_err"], a["cer_ne_n"]),
           "kn_wer": r(a["kn_subs"] + a["kn_dels"] + a["kn_ins"], a["kn_n"]),
           "en_wer": r(a["en_subs"] + a["en_dels"] + a["en_ins"], a["en_n"]),
           "kannada_kept": r(a["kn_kept"], a["kn_ref"]), "english_latin": r(a["en_latin"], a["en_ref"]),
           "hallucination": r(a["halluc_n"], a["nospeech_n"]),
           "rtf": round(float(a["rtf"]), 4) if a.get("rtf") is not None else None}
    for s in BENCH_SLOTS:
        c, w, m = a[f"{s}__correct"], a[f"{s}__wrong"], a[f"{s}__missed"]
        out[f"slot_{s}"] = r(c, c + w + m)
    return out


def where(q: dict, alias_run: str = "r.run_id") -> tuple[str, list]:
    conds, params = [], []
    runs = [int(x) for x in str(q.get("run", "")).split(",") if x.strip().isdigit()]
    if runs:
        conds.append(f"{alias_run} = ANY(%s)")
        params.append(runs)
    for k, sql in FILTERS.items():
        v = q.get(k)
        if v in (None, ""):
            continue
        if k == "snr_db":
            v = float(v)
        conds.append(sql)
        params += [v, v] if sql.count("%s") == 2 else [v]
    if q.get("scored") == "1":
        conds.append("r.reference IS NOT NULL")
    if q.get("headline_nospeech") == "1":
        from kanglish_stt.bench.runner import bench_config
        kinds = [f"nospeech:{k}" for k in bench_config()["nospeech"]["headline"]]
        conds.append("r.condition = ANY(%s)")
        params.append(kinds)
    if q.get("realtime") in ("0", "1"):
        conds.append("EXISTS (SELECT 1 FROM bench_timings t2 WHERE t2.response_id = r.id AND t2.realtime = %s)")
        params.append(q["realtime"] == "1")
    return ("WHERE " + " AND ".join(conds)) if conds else "", params


def disk_usage(test_db: bool) -> dict:
    def size(p: Path) -> int:
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.exists() else 0
    files = {d.name: size(d) for d in sorted(BENCH_DIR.iterdir()) if d.is_dir()} if BENCH_DIR.exists() else {}
    tables = {}
    try:
        with db.connect(test=test_db) as c:
            for t in ("bench_runs", "bench_responses", "bench_timings", "bench_resources", "bench_events", "bench_audio"):
                tables[t] = c.execute("SELECT pg_total_relation_size(%s) AS b", (t,)).fetchone()["b"]
    except Exception:  # noqa: BLE001
        pass
    return {"files_bytes": files, "files_total": sum(files.values()), "tables_bytes": tables,
            "tables_total": sum(tables.values()), "total": sum(files.values()) + sum(tables.values()),
            "folder": "data/bench"}


def pct(v: list[float], q: float):
    return round(float(np.percentile(v, q)), 1) if v else None


class SingleEngine:
    """The model the dashboard loads (on first use) for 'Benchmark one response'."""

    def __init__(self):
        self.engines = {}
        self.lock = threading.Lock()

    def get(self, name: str):
        from kanglish_stt.bench import engines
        from kanglish_stt.bench.runner import Engine
        with self.lock:
            if name not in self.engines:
                for other in list(self.engines):  # one model at a time on the GPU
                    e = self.engines.pop(other)
                    if hasattr(e.rec.rec, "close"):
                        e.rec.rec.close()
                rec, load_s, cold = engines.load(name)
                e = Engine(rec, offline=True)
                for s in e.service_cfg.warmup_seconds:
                    e.rec.transcribe((0.01 * np.random.default_rng(0).standard_normal(int(16000 * s))).astype(np.float32))
                e.post("warm up")
                e.meta = {"load_s": round(load_s, 1), "first_decode_no_warmup_ms": round(cold, 1),
                          "sha256": engines.sha256_file(engines.model_file(name))}
                self.engines[name] = e
            return self.engines[name]

    def loaded(self) -> list[str]:
        return list(self.engines)


def decode_upload(body: bytes, filename: str) -> tuple[np.ndarray, int]:
    from kanglish_stt.service.app import decode
    return decode(body, filename)


def create_dashboard(test_db: bool = False) -> FastAPI:
    app = FastAPI(title="Benchmark dashboard")
    single = SingleEngine()
    run_lock = threading.Lock()

    def conn():
        return db.connect(test=test_db)

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        host = (request.headers.get("host") or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost", "testserver"):
            return JSONResponse({"error": "local only"}, status_code=403)
        resp = await call_next(request)
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Cache-Control"] = "no-store"
        return resp

    app.mount("/static/fonts", StaticFiles(directory=DEMO_STATIC / "fonts"), name="fonts")
    app.mount("/static/brand", StaticFiles(directory=DEMO_STATIC / "brand"), name="brand")
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html", media_type="text/html")

    @app.get("/api/runs")
    def runs():
        with conn() as c:
            rows = c.execute(
                "SELECT b.id, b.created_at, b.finished_at, b.type, b.label, b.model, b.model_sha256, b.model_version, "
                "b.git_commit, b.git_dirty, b.hardware, b.status, b.progress, b.config->'parts' AS parts, "
                "b.config->'first_decode_no_warmup_ms' AS cold_ms, b.config->'load_s' AS load_s, "
                "(SELECT count(*) FROM bench_responses r WHERE r.run_id = b.id) AS responses "
                "FROM bench_runs b ORDER BY b.id DESC").fetchall()
        return {"runs": rows}

    @app.get("/api/run/{rid}")
    def run(rid: int):
        with conn() as c:
            r = c.execute("SELECT * FROM bench_runs WHERE id = %s", (rid,)).fetchone()
        if not r:
            raise HTTPException(404)
        return r

    @app.get("/api/agg")
    def agg(request: Request):
        q = dict(request.query_params)
        w, p = where(q)
        group = q.get("group_by")
        with conn() as c:
            if group:
                if group not in GROUPS:
                    raise HTTPException(400, "bad group_by")
                g = GROUPS[group]
                rows = c.execute(f"SELECT {g} AS key, {agg_sql()} FROM bench_responses r {w} GROUP BY 1 ORDER BY 1",
                                 p).fetchall()
                return {"groups": [{"key": r["key"], "sums": {k: v for k, v in r.items() if k != "key"},
                                    "rates": rates(r)} for r in rows]}
            r = c.execute(f"SELECT {agg_sql()} FROM bench_responses r {w}", p).fetchone()
        return {"sums": r, "rates": rates(r)}

    @app.get("/api/responses")
    def responses(request: Request):
        q = dict(request.query_params)
        w, p = where(q)
        sort = SORTS.get(q.get("sort", "wer"), SORTS["wer"])
        order = "ASC" if q.get("order") == "asc" else "DESC"
        extra = []
        if q.get("min_words"):
            extra.append("r.n_words >= %s")
            p.append(int(q["min_words"]))
        if q.get("only") == "errors":
            extra.append("(r.subs + r.dels + r.ins) > 0")
        if q.get("only") == "hallucination":
            extra.append("r.hallucination")
        if q.get("slot") and q["slot"] in BENCH_SLOTS and q.get("outcome") in ("correct", "wrong", "missed", "extra"):
            extra.append(f"r.slots->'{q['slot']}'->>'outcome' = %s")
            p.append(q["outcome"])
        if extra:
            w = (w + " AND " if w else "WHERE ") + " AND ".join(extra)
        limit = min(int(q.get("limit", 100)), 1000)
        offset = int(q.get("offset", 0))
        with conn() as c:
            total = c.execute(f"SELECT count(*) AS n FROM bench_responses r {w}", p).fetchone()["n"]
            rows = c.execute(
                f"SELECT r.id, r.run_id, r.clip_id, r.test_set, r.condition, r.family, r.speaker, r.side, r.duration_s, "
                f"r.reference, r.cleaned_output, r.n_words, r.subs, r.dels, r.ins, r.hits, r.n_chars, r.c_subs, "
                f"r.c_dels, r.c_ins, r.hallucination, r.slots, r.confidence, r.rtf, "
                f"(SELECT min(final_candidate_ms) FROM bench_timings t WHERE t.response_id = r.id) AS stt_ms "
                f"FROM bench_responses r {w} ORDER BY {sort} {order} NULLS LAST, r.id LIMIT %s OFFSET %s",
                [*p, limit, offset]).fetchall()
        return {"total": total, "rows": rows}

    @app.get("/api/response/{rid}")
    def response(rid: int):
        with conn() as c:
            r = c.execute("SELECT r.*, b.model, b.model_version, b.type AS run_type FROM bench_responses r "
                          "JOIN bench_runs b ON b.id = r.run_id WHERE r.id = %s", (rid,)).fetchone()
            if not r:
                raise HTTPException(404)
            r["timings"] = c.execute("SELECT * FROM bench_timings WHERE response_id = %s ORDER BY turn_idx", (rid,)).fetchall()
            r["events"] = c.execute("SELECT * FROM bench_events WHERE response_id = %s ORDER BY at_s NULLS LAST, id",
                                    (rid,)).fetchall()
            r["audio"] = c.execute("SELECT path, reason, bytes FROM bench_audio WHERE response_id = %s", (rid,)).fetchall()
            r["same_clip"] = c.execute(
                "SELECT r2.id, r2.run_id, b.model, r2.condition FROM bench_responses r2 JOIN bench_runs b ON b.id = r2.run_id "
                "WHERE r2.clip_id = %s AND r2.condition = %s AND r2.id <> %s ORDER BY r2.run_id DESC LIMIT 20",
                (r["clip_id"], r["condition"], rid)).fetchall()
        return r

    @app.get("/api/audio/{rid}")
    def audio(rid: int):
        from kanglish_stt.bench.suite import regenerate
        with conn() as c:
            r = c.execute("SELECT id, clip_id, audio_path, variant, condition FROM bench_responses WHERE id = %s",
                          (rid,)).fetchone()
            saved = c.execute("SELECT path FROM bench_audio WHERE response_id = %s ORDER BY id LIMIT 1", (rid,)).fetchone()
        if not r:
            raise HTTPException(404)
        if saved:
            p = (ROOT / saved["path"]).resolve()
            if not str(p).startswith(str((ROOT / "data").resolve())) or not p.exists():
                raise HTTPException(404, "saved audio missing")
            return FileResponse(p, media_type="audio/wav")
        if r["audio_path"]:
            src = (ROOT / r["audio_path"]).resolve()
            if not str(src).startswith(str((ROOT / "data").resolve())):
                raise HTTPException(403)
        try:
            y, sr = regenerate(r)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(404, f"cannot re-create audio: {type(e).__name__}") from None
        import soundfile as sf
        buf = io.BytesIO()
        sf.write(buf, np.asarray(y, np.float32), sr, format="WAV", subtype="PCM_16")
        return Response(buf.getvalue(), media_type="audio/wav")

    @app.get("/api/latency")
    def latency(request: Request):
        q = dict(request.query_params)
        w, p = where(q)
        parts = ["final_candidate_ms", "end_of_turn_ms", "endpoint_wait_ms", "vad_ms", "model_ms", "cleanup_ms", "slots_ms"]
        with conn() as c:
            rows = c.execute(f"SELECT t.*, r.condition, r.family FROM bench_timings t JOIN bench_responses r ON "
                             f"r.id = t.response_id {w}", p).fetchall()

        def summ(sel):
            out = {"turns": len(sel)}
            for k in parts:
                v = [float(t[k]) for t in sel if t[k] is not None]
                out[k] = {"p50": pct(v, 50), "p90": pct(v, 90), "p99": pct(v, 99), "mean": round(float(np.mean(v)), 1) if v else None,
                          "n": len(v)}
            return out
        offline = [t for t in rows if not t["realtime"]]
        res = {"all": summ(offline), "cold": summ([t for t in offline if t["first_turn"]]),
               "warm": summ([t for t in offline if not t["first_turn"]]),
               "run_cold": summ([t for t in offline if t["run_cold"]])}
        for n in sorted({t["streams"] for t in rows if t["realtime"]}):
            sel = [t for t in rows if t["realtime"] and t["streams"] == n and (t.get("condition") or "").startswith("streams")]
            if sel:
                res[f"streams_{n}"] = summ(sel)
                res[f"streams_{n}_cold"] = summ([t for t in sel if t["first_turn"]])
        hist = [float(t["final_candidate_ms"]) for t in offline if t["final_candidate_ms"] is not None]
        if hist:
            edges = list(range(0, 400, 20)) + [10**9]
            counts = np.histogram(np.clip(hist, 0, 399.9), bins=edges[:-1] + [400])[0].tolist()
            res["histogram"] = {"edges": edges[:-1] + [400], "counts": counts}
        return res

    @app.get("/api/resources")
    def resources_(run: int):
        with conn() as c:
            rows = c.execute("SELECT t, phase, streams, vram_used_mib, vram_proc_mib, gpu_util, cpu_pct, ram_used_mib, "
                             "proc_rss_mib FROM bench_resources WHERE run_id = %s ORDER BY t", (run,)).fetchall()
            rtf = c.execute("SELECT family, avg(rtf) AS rtf, percentile_cont(0.9) WITHIN GROUP (ORDER BY rtf) AS rtf_p90, "
                            "count(*) AS n FROM bench_responses WHERE run_id = %s AND rtf IS NOT NULL GROUP BY 1",
                            (run,)).fetchall()
            hw = c.execute("SELECT hardware, config->'load_s' AS load_s, config->'first_decode_no_warmup_ms' AS cold_ms "
                           "FROM bench_runs WHERE id = %s", (run,)).fetchone()
        phases = {}
        for r in rows:
            phases.setdefault(r["phase"], []).append(r)

        def s(v):
            v = [float(x) for x in v if x is not None]
            return {"mean": round(float(np.mean(v)), 1), "max": round(max(v), 1)} if v else None
        summary = {ph: {k: s([r[k] for r in rs]) for k in ("vram_used_mib", "vram_proc_mib", "gpu_util", "cpu_pct",
                                                            "ram_used_mib", "proc_rss_mib")} | {"samples": len(rs)}
                   for ph, rs in phases.items()}
        return {"samples": rows, "summary": summary, "rtf": rtf, "hardware": hw}

    @app.get("/api/events")
    def events(request: Request):
        q = dict(request.query_params)
        w, p = where(q)
        with conn() as c:
            rows = c.execute(
                f"SELECT e.kind, r.condition, count(*) AS n, avg(e.duration_ms) AS duration_ms, "
                f"percentile_cont(0.5) WITHIN GROUP (ORDER BY e.recovery_ms) AS recovery_p50, "
                f"percentile_cont(0.9) WITHIN GROUP (ORDER BY e.recovery_ms) AS recovery_p90, "
                f"count(*) FILTER (WHERE e.recovery_ms IS NULL AND e.kind IN ('gap', 'barge_in', 'reconnect')) AS not_recovered, "
                f"count(*) FILTER (WHERE (e.detail->>'merged_with_echo')::boolean) AS merged_with_echo, "
                f"count(*) FILTER (WHERE (e.detail->>'turn_lost_at_drop')::boolean) AS turn_lost_at_drop "
                f"FROM bench_events e JOIN bench_responses r ON r.id = e.response_id {w} GROUP BY 1, 2 ORDER BY 1, 2",
                p).fetchall()
        return {"events": rows}

    @app.get("/api/targets")
    def targets():
        from kanglish_stt.bench.runner import bench_config
        return bench_config()["targets"]

    @app.get("/api/disk")
    def disk():
        return disk_usage(test_db)

    @app.get("/api/export.csv")
    def export(request: Request, kind: str = "responses"):
        q = dict(request.query_params)
        w, p = where(q)
        sql = {"responses": f"SELECT r.* FROM bench_responses r {w} ORDER BY r.id",
               "timings": f"SELECT t.* FROM bench_timings t JOIN bench_responses r ON r.id = t.response_id {w} ORDER BY t.id",
               "events": f"SELECT e.* FROM bench_events e JOIN bench_responses r ON r.id = e.response_id {w} ORDER BY e.id",
               "resources": "SELECT * FROM bench_resources WHERE run_id = ANY(%s) ORDER BY id"}.get(kind)
        if not sql:
            raise HTTPException(400, "kind: responses | timings | events | resources")
        if kind == "resources":
            p = [[int(x) for x in str(q.get("run", "")).split(",") if x.strip().isdigit()]]
        with conn() as c:
            rows = c.execute(sql, p).fetchall()
        buf = io.StringIO()
        if rows:
            wr = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
            wr.writeheader()
            for r in rows:
                wr.writerow({k: json.dumps(v, ensure_ascii=False, default=str) if isinstance(v, (dict, list)) else v
                             for k, v in r.items()})
        name = f"bench_{kind}_run{q.get('run', 'all').replace(',', '-')}.csv"
        return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/api/engine")
    def engine():
        return {"loaded": single.loaded()}

    @app.post("/api/single")
    async def single_response(request: Request, model: str = "sv1_D", filename: str = "recording.webm"):
        """Body: the audio file. Optional reference text in the X-Reference header (URL-encoded)."""
        from urllib.parse import unquote

        from kanglish_stt.bench import resources
        from kanglish_stt.bench.runner import response_row, save_wav, stream_clip
        from kanglish_stt.bench.store import Store
        from kanglish_stt.service.pipeline import ServiceConfig
        body = await request.body()
        if not body:
            raise HTTPException(400, "empty body")
        if len(body) > MAX_UPLOAD:
            raise HTTPException(413, "max 30 MB")
        if model not in ("sv1_D", "sravaani1"):
            raise HTTPException(400, "model must be sv1_D or sravaani1 (the untouched reference)")
        ref = unquote(request.headers.get("x-reference", "")).strip() or None
        try:
            x, sr = decode_upload(body, filename)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(400, f"cannot decode audio: {e}") from None
        from kanglish_stt.audio import resample
        x8 = resample(x, sr, 8000).astype(np.float32) if sr != 8000 else x.astype(np.float32)
        import asyncio

        def work():
            with run_lock:
                e = single.get(model)
                out = stream_clip(e, x8)
                store = Store(test=test_db)
                try:
                    rid_run = store.start_run("single", model, label=f"one response: {filename[:80]}",
                                              model_sha256=e.meta["sha256"], model_version=e.rec.version,
                                              hardware=resources.hardware(),
                                              config={"service": ServiceConfig.load(ROOT / "configs/service.yaml").public(),
                                                      "offline_overrides": {"partial_interval": 0.0, "join_window": 0.0},
                                                      "source": "upload", "filename": filename[:200],
                                                      "original_sample_rate": sr})
                    stamp = time.strftime("%Y%m%d_%H%M%S")
                    p = save_wav(BENCH_DIR / ("audio_testdb" if test_db else "audio") / "single" / f"run_{rid_run}_{stamp}.wav", x8)
                    meta = {"clip_id": f"upload_{rid_run}", "test_set": "upload", "sets": [], "condition": "upload",
                            "family": "upload", "audio_path": p.resolve().relative_to(ROOT).as_posix(), "sample_rate": 8000,
                            "variant": {"kind": "upload"}, "duration_s": round(len(x8) / 8000, 3)}
                    from kanglish_stt.bench import variants as V
                    f0 = V.median_f0(x8)
                    meta.update(pitch_hz=round(f0, 1) if f0 else None, pitch_band=V.pitch_band(f0))
                    row = response_row(out, ref, meta)
                    resp_id = store.add_response(rid_run, row, out["timings"])
                    store.add_audio(resp_id, p, "upload")
                    store.close_run(rid_run, "done")
                    return resp_id
                except Exception:
                    store.close_run(rid_run, "failed")
                    raise
                finally:
                    store.close()
        rid = await asyncio.to_thread(work)
        return {"response_id": rid}

    @app.post("/api/live")
    async def live(request: Request):
        return await save_live_turn(request, test_db)

    return app


async def save_live_turn(request: Request, test_db: bool = False) -> dict:
    """One live-demo turn -> bench: one 'live' run per demo session (X-Session header), one response per turn with the
    demo's own output and timings (not re-transcribed) and the turn's audio (PCM16 body; X-Sample-Rate). The final
    event comes URL-encoded JSON in X-Event. Only the owner's own test speech (the demo page says so on the button)."""
    from urllib.parse import unquote

    from kanglish_stt.bench import resources
    from kanglish_stt.bench.runner import response_row, save_wav
    from kanglish_stt.bench.store import Store
    from kanglish_stt.service.pipeline import ServiceConfig
    body = await request.body()
    if not body or len(body) > MAX_UPLOAD or len(body) % 2:
        raise HTTPException(400, "expected PCM16 audio (max 30 MB)")
    try:
        ev = json.loads(unquote(request.headers.get("x-event", "")))
        sr = int(request.headers.get("x-sample-rate", "16000"))
        session = (request.headers.get("x-session") or "")[:64]
        ref = unquote(request.headers.get("x-reference", "")).strip() or None
    except (ValueError, TypeError):
        raise HTTPException(400, "bad X-Event / X-Sample-Rate") from None
    if ev.get("type") != "final" or sr not in (8000, 16000, 48000):
        raise HTTPException(400, "expected a final event and a sample rate of 8000 / 16000 / 48000")
    x = np.frombuffer(body, "<i2").astype(np.float32) / 32768
    model = (ev.get("model") or "unknown").split()[0]
    with db.connect(test=test_db) as c:
        row = c.execute("SELECT id FROM bench_runs WHERE type = 'live' AND label = %s AND status = 'running' "
                        "ORDER BY id DESC LIMIT 1", (f"live demo session {session}",)).fetchone()
    store = Store(test=test_db)
    try:
        if row:
            run_id = row["id"]
        else:
            run_id = store.start_run("live", model, label=f"live demo session {session}",
                                     model_version=(ev.get("model") or "").split(" ", 1)[-1], hardware=resources.hardware(),
                                     config={"service": ServiceConfig.load(ROOT / "configs/service.yaml").public(),
                                             "source": "live demo", "sample_rate": sr})
        stamp = time.strftime("%Y%m%d_%H%M%S")
        p = save_wav(BENCH_DIR / ("audio_testdb" if test_db else "audio") / "live" / f"run_{run_id}" /
                     f"turn_{stamp}_{int(ev.get('utterance', 0))}.wav", x, sr)
        out = {"finals": [ev], "raw": ev.get("raw") or "", "text": ev.get("text") or "",
               "confidence": ev.get("confidence"), "low_conf_words": ev.get("low_confidence_words") or [],
               "flags": ev.get("flags") or [], "rtf": None, "model_calls": None, "model_ms_total": ev.get("model_ms")}
        meta = {"clip_id": f"live_{run_id}_{ev.get('utterance', 0)}", "test_set": "live", "sets": [], "condition": "live",
                "family": "live", "audio_path": p.resolve().relative_to(ROOT).as_posix(), "sample_rate": sr,
                "variant": {"kind": "live"}, "duration_s": round(len(x) / sr, 3)}
        r = response_row(out, ref, meta)
        t = {"turn_idx": 0, "speech_start_s": ev.get("start"), "speech_end_s": ev.get("end"),
             "final_candidate_ms": ev.get("stt_latency_ms"), "end_of_turn_ms": ev.get("eot_latency_ms"),
             "model_ms": ev.get("model_ms"), "cleanup_ms": ev.get("post_ms"), "slots_ms": ev.get("slots_ms"),
             "endpoint_wait_ms": ev.get("endpoint_wait_ms"), "first_turn": int(ev.get("utterance", 0)) == 0,
             "realtime": True, "forced_cut": bool(ev.get("forced_cut")),
             "reason": (ev.get("end_of_turn") or {}).get("reason")}
        rid = store.add_response(run_id, r, [t])
        store.add_audio(rid, p, "live")
        return {"saved": True, "run_id": run_id, "response_id": rid}
    finally:
        store.close()
