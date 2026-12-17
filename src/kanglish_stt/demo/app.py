"""Runamarga Live STT: the live demo UI on top of the STT service (docs/LIVE_DEMO.md).

One process: the service app (kanglish_stt.service.app: WS /v1/stream with slots=1, the finalized pipeline: STT v1,
place names, amount-unit safety net, auto-lexicon back-translit, slots) plus
  GET  /                 the page (static, bundled fonts; nothing loaded from the internet)
  GET  /api/info         model, version and pipeline settings shown in the header
  POST /api/sessions     save one session to demo_sessions (PostgreSQL) - only when the user clicks "Save session"
  GET  /static/...       page assets; /static/tests.html runs the client-logic tests in the browser
Bound to 127.0.0.1 by scripts/run/live_demo.py; Host header limited to localhost / 127.0.0.1 (no DNS rebinding); a strict
Content-Security-Policy allows only this origin. The demo never records real calls (real-call storage is off here).
"""
import json
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from kanglish_stt.service.app import create_app
from kanglish_stt.service.pipeline import ServiceConfig

STATIC = Path(__file__).parent / "static"
MAX_SESSION_BYTES = 2 * 2**20
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; "
       "connect-src 'self' ws://127.0.0.1:* ws://localhost:*; media-src 'self' blob:; worker-src 'self'; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def save_session(payload: dict, test: bool = False) -> int:
    """One demo session -> demo_sessions (transcript and settings as jsonb). Audio is not saved."""
    from psycopg.types.json import Jsonb

    from kanglish_stt import db
    model = (payload.get("model") or "").strip()
    with db.connect(test=test) as c, c.transaction():
        mv = None
        if model:
            mv = c.execute("INSERT INTO model_versions (name, sha256) VALUES (%s, %s) ON CONFLICT (sha256) DO UPDATE "
                           "SET name = EXCLUDED.name RETURNING id", (model, model.split()[-1])).fetchone()["id"]
        return c.execute("INSERT INTO demo_sessions (saved_by, title, model_version_id, audio_path, transcript, settings)"
                         " VALUES (%s, %s, %s, NULL, %s, %s) RETURNING id",
                         ((payload.get("saved_by") or "demo")[:80], (payload.get("title") or "")[:200], mv,
                          Jsonb({"turns": payload.get("turns") or [], "summary": payload.get("summary") or {}}),
                          Jsonb(payload.get("settings") or {}))).fetchone()["id"]


def create_demo_app(cfg: ServiceConfig, recognizer=None, db_test: bool = False, config_path: Path | None = None,
                    debug_dir: Path | None = None):
    """config_path: configs/service.yaml, re-read for every stream and for /api/info (turn-end settings change live)."""
    from kanglish_stt.realcalls import RealCallsConfig
    loader = (lambda: ServiceConfig.load(config_path)) if config_path else None
    app = create_app(cfg, recognizer=recognizer, real_calls=RealCallsConfig(enabled=False), config_loader=loader,
                     debug_dir=debug_dir)
    rec = app.state.recognizer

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

    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html", media_type="text/html")

    @app.get("/api/info")
    def info():
        """The settings a new session will use, read from the files now (they may have changed since start-up)."""
        import yaml
        c = loader() if loader else cfg
        bt = yaml.safe_load((Path(__file__).resolve().parents[3] / "configs/backtranslit.yaml").read_text(encoding="utf-8"))
        mode = c.turn_mode
        return {"model": f"{rec.name} {rec.version}", "name": rec.name, "device": getattr(rec, "device", "cpu"),
                "configured_model": c.model, "restart_needed": c.model != cfg.model,
                "postprocess": c.postprocess, "backtranslit": bt.get("protection", "hand"),
                "partial_interval": c.partial_interval, "min_silence": c.endpointer.min_silence,
                "max_utterance": c.endpointer.max_utterance, "low_conf": c.low_conf, "turn_mode": mode,
                "candidate_silence_ms": c.candidate_silence_ms, "fallback_ms": c.eot_fallback_ms}

    @app.post("/api/sessions")
    async def sessions(request: Request):
        body = await request.body()
        if len(body) > MAX_SESSION_BYTES:
            raise HTTPException(413, "session too large")
        try:
            payload = json.loads(body)
        except ValueError:
            raise HTTPException(400, "not JSON") from None
        if not isinstance(payload, dict) or not isinstance(payload.get("turns"), list):
            raise HTTPException(400, "expected {turns: [...], summary, settings, title}")
        try:
            sid = save_session(payload, test=db_test)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(503, f"database not available ({type(e).__name__}); is PostgreSQL running?") from None
        return {"saved": True, "id": sid}

    @app.post("/api/bench/live")
    async def bench_live(request: Request):
        """One turn -> the benchmark (a 'live' run per demo session): audio + the service's own final event.
        Only when the user clicks "Save to benchmark" on that turn (docs/BENCHMARK.md)."""
        from kanglish_stt.bench.dashboard import save_live_turn
        try:
            return await save_live_turn(request, test_db=db_test)
        except HTTPException:
            raise
        except Exception as e:  # noqa: BLE001
            raise HTTPException(503, f"benchmark not saved ({type(e).__name__}); is PostgreSQL running?") from None

    return app
