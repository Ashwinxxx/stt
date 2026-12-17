"""Kanglish streaming STT service (FastAPI). Model = configs/service.yaml `model` (STT v1: sv1_D).

  GET  /health                        model, version, device, config
  POST /v1/transcribe?filename=x.wav  a whole recording (any format load_mono reads) -> utterances
  WS   /v1/stream?sample_rate=8000    binary frames: PCM16 little-endian mono at sample_rate (8000 or 16000);
       [&slots=1]  every final also carries slots, review flags and slots_ms (live demo UI)
       [&call_id=..&side=customer|agent&consent=yes&ai_disclosed=yes&customer_ref=..]  real-call recording
                                      (configs/real_calls.yaml enabled; stored only with consent=yes; docs/REAL_CALL_TEST.md)
       [&ref=1]  binary frames are 2-channel interleaved PCM16: caller mic, agent playback (echo reference)
       [&resume=<token>]  continue a dropped connection's session (frontend.resume_s; token from "ready")
       [&partials=0]  no partial results on this stream, whatever partial_interval says (the call gateway: it never
                      uses them, and each one decodes the whole turn so far in the stream's path)
                                      text frame "end" (or closing) flushes the last utterance; text frame
                                      {"type": "agent_speaking", "on": true|false} (echo gate fallback); server sends
                                      JSON events (speech_start / partial / final, see kanglish_stt.service.pipeline)
Full contract: docs/STT_API.md.
One GPU: model calls are serialised by a lock; each call's audio is <= max_utterance seconds.
"""
import asyncio
import io
import json
import tempfile
import threading
from dataclasses import replace
from pathlib import Path

import numpy as np
from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect

from kanglish_stt.service.pipeline import Postprocessor, ServiceConfig, StreamSession, pcm16_to_float  # noqa: F401
from kanglish_stt.service.recognizers import load_recognizer

RATES = (8000, 16000)


def decode(body: bytes, filename: str) -> tuple[np.ndarray, int]:
    import soundfile as sf
    try:
        x, sr = sf.read(io.BytesIO(body), dtype="float32", always_2d=True)
        return x.mean(axis=1), sr
    except Exception:  # noqa: BLE001  (webm / m4a / mp3: through PyAV via load_mono)
        from kanglish_stt.audio import load_mono
        suffix = Path(filename).suffix or ".bin"
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / f"upload{suffix}"
            p.write_bytes(body)
            return load_mono(p)


def create_app(cfg: ServiceConfig, recognizer=None, real_calls=None, config_loader=None,
               debug_dir: Path | None = None) -> FastAPI:
    """config_loader: re-read the settings for every new stream (turn end, partials, endpointer, post-processing);
    the loaded model never changes without a restart. debug_dir: opt-in debug recording of every stream (audio +
    events + settings; kanglish_stt.service.debug_record), for diagnosing live sessions. Off by default."""
    from kanglish_stt.realcalls import CallRecorder, RealCallsConfig
    rc = real_calls if real_calls is not None else RealCallsConfig.load()
    rec = recognizer or load_recognizer(cfg.model, cfg.dtype)
    post = Postprocessor(cfg.postprocess, rec.writes_latin_english)
    lock = threading.Lock()

    def run(f, *a):
        with lock:
            return f(*a)

    for secs in cfg.warmup_seconds:  # first-call set-up cost paid before the first caller
        run(rec.transcribe, (0.01 * np.random.default_rng(0).standard_normal(int(16000 * secs))).astype(np.float32))
    post("warm up")
    # slot extractors build their tables on first use (place names ~0.3 s, amounts ~0.4 s): pay it here, not on a
    # caller's turn (the live demo showed a 1.1 s "slots" time on the second turn of the first session, 2026-11-18)
    ep = cfg.endpointer
    if ep.end_vad == "silero" or ep.vad in ("silero", "hybrid"):   # load Silero once, not on the first call
        from kanglish_stt.service.vad_models import SileroVAD
        SileroVAD(16000).feed(np.zeros(512, np.float32))
    from kanglish_stt.slots import SLOTS
    for fn in SLOTS.values():
        for text in ("ನಂಗೆ two lakh fifty thousand loan ಬೇಕು Hosur road house construction yes 5012345678",
                     "ಎರಡು ಕೋಟಿ ಐವತ್ತು ಸಾವಿರ ಬೇಡ"):
            try:
                fn(text)
            except Exception:  # noqa: BLE001  (warm-up only)
                pass
    from kanglish_stt.audio import to_clean16k  # the 8 kHz -> 16 kHz path: its first call loads the resampler (~0.8 s)
    to_clean16k((0.01 * np.random.default_rng(0).standard_normal(8000)).astype(np.float32), 8000)

    app = FastAPI(title="Kanglish STT")
    app.state.cfg, app.state.recognizer = cfg, rec
    # frontend.resume_s > 0 (2026-11-16): a connection that drops without "end" leaves its session here for resume_s
    # seconds; reconnecting with ?resume=<token> (from "ready") continues it, so the turn in progress is not lost
    parked: dict[str, tuple] = {}   # token -> (session, expires at, sample rate)
    open_tokens: set[str] = set()   # tokens whose first connection is still open (its drop not yet noticed)

    @app.get("/health")
    def health():
        return {"status": "ok", "model": rec.name, "version": rec.version,
                "device": getattr(rec, "device", "cpu"), "config": cfg.public()}

    @app.post("/v1/transcribe")
    async def transcribe(request: Request, filename: str = "upload.wav"):
        body = await request.body()
        if not body:
            raise HTTPException(400, "empty body")
        if len(body) > 50 * 2**20:
            raise HTTPException(413, "max 50 MB")
        try:
            x, sr = await asyncio.to_thread(decode, body, filename)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(400, f"cannot decode audio: {e}") from None
        s = StreamSession(replace(cfg, partial_interval=0.0, join_window=0.0), rec, post, sr, run)  # whole file: finals only
        events = await asyncio.to_thread(lambda: s.feed(x) + s.close())
        finals = [e for e in events if e["type"] == "final"]
        return {"seconds": round(len(x) / sr, 2), "sample_rate": sr, "utterances": finals,
                "text": " ".join(e["text"] for e in finals if e["text"])}

    @app.websocket("/v1/stream")
    async def stream(ws: WebSocket, sample_rate: int = Query(8000), call_id: str | None = None,
                     side: str = "customer", consent: str | None = None, ai_disclosed: str | None = None,
                     customer_ref: str | None = None, slots: int = 0, resume: str | None = None, ref: int = 0,
                     partials: int = 1):
        await ws.accept()
        if sample_rate not in RATES:
            await ws.send_json({"type": "error", "message": f"sample_rate must be one of {RATES}"})
            await ws.close(code=1003)
            return
        live = replace(config_loader(), model=cfg.model, dtype=cfg.dtype) if config_loader else cfg
        if not partials:
            # 2026-12-01: partials every 0.2 s decode the whole turn so far, inside this stream's feed; on a busy GPU a
            # 6.7 s turn fell 3.2 s behind real time and its end came 3.5 s late at the gateway, which never uses them
            live = replace(live, partial_interval=0.0)
        import time as _t
        import uuid
        for k in [k for k, v in parked.items() if v[1] < _t.monotonic()]:
            parked.pop(k)[0].release()                # expired: the turn is gone
        if resume and resume not in parked and resume in open_tokens:
            # the client reconnected before the server noticed the old socket closing (seen in the bench: 9 of 30):
            # wait briefly for the old connection to park its session instead of starting a new one
            for _ in range(50):
                await asyncio.sleep(0.02)
                if resume in parked:
                    break
        resumed = resume in parked and parked[resume][2] == sample_rate
        if resumed:
            s, _, _ = parked.pop(resume)
            token = resume
        else:
            s = StreamSession(live, rec, post, sample_rate, run, slots=bool(slots))  # slots=1: + slots, flags (demo UI)
            token = uuid.uuid4().hex if live.frontend.resume_s > 0 else None
        ended = False
        if token:
            open_tokens.add(token)
        recorder, stored = None, False
        if rc.enabled and call_id:  # real-call test: store only with consent (nothing at all otherwise)
            try:
                recorder = CallRecorder(rc, call_id, side, sample_rate, consent or "", ai_disclosed, customer_ref,
                                        f"{rec.name} {rec.version}")
                stored = True
            except (PermissionError, ValueError) as e:
                await ws.send_json({"type": "recording", "stored": False, "reason": str(e)})
        dbg = None
        if debug_dir is not None:
            from kanglish_stt.service.debug_record import DebugRecorder
            dbg = DebugRecorder(debug_dir, sample_rate, live.public())

        async def send(ev):
            if dbg:
                dbg.add_event(ev)
            await ws.send_json(ev)

        await send({"type": "ready", "model": f"{rec.name} {rec.version}", "sample_rate": sample_rate,
                    "recording": stored, **({"resume_token": token, "resumed": resumed} if token else {})})
        try:
            while True:
                msg = await ws.receive()
                if msg.get("type") == "websocket.disconnect":
                    return
                if msg.get("bytes") is not None:
                    try:
                        x = pcm16_to_float(msg["bytes"])
                        if ref and len(x) % 2:
                            raise ValueError("ref=1: frames must hold whole (mic, playback) sample pairs")
                    except ValueError as e:
                        await ws.send_json({"type": "error", "message": str(e)})
                        continue
                    x, agent = (x[0::2].copy(), x[1::2].copy()) if ref else (x, None)
                    if recorder:
                        recorder.add_audio(x)
                    if dbg:
                        dbg.add_audio(x)
                    for ev in await asyncio.to_thread(s.feed, x, agent):
                        if recorder:
                            recorder.add_event(ev)
                        await send(ev)
                elif (msg.get("text") or "").lstrip().startswith("{"):
                    try:
                        cmd = json.loads(msg["text"])
                    except ValueError:
                        cmd = {}
                    if cmd.get("type") == "agent_speaking":
                        s.set_agent_speaking(bool(cmd.get("on")))
                    else:
                        await ws.send_json({"type": "error", "message": "unknown control message"})
                elif (msg.get("text") or "").strip().lower() == "end":
                    for ev in await asyncio.to_thread(s.close):
                        if recorder:
                            recorder.add_event(ev)
                        await send(ev)
                    await send({"type": "end", "utterances": s.n})
                    ended = True
                    await ws.close()
                    return
        except WebSocketDisconnect:
            return
        finally:
            if token and not ended:  # dropped, not finished: keep the session (and its open turn) for a reconnect
                parked[token] = (s, _t.monotonic() + live.frontend.resume_s, sample_rate)
            if token:
                open_tokens.discard(token)
            if recorder:
                await asyncio.to_thread(recorder.close)
            if dbg:
                dbg.close()

    return app
