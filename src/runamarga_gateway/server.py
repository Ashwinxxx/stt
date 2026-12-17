"""Gateway server: HTTP + telephony WebSocket media streams, Asterisk AudioSocket (TCP), ExternalMedia RTP (UDP).

    app = create_app(GatewayConfig())        # uvicorn serves it; AudioSocket and RTP start with the app

HTTP / WebSocket (default 127.0.0.1:8093)
  WS   /v1/media?dialect=twilio|exotel|plivo    telephony media stream (JSON + base64 G.711, 8 kHz)
  POST /v1/calls/meta                           details of a call that arrives over AudioSocket / RTP (no metadata
                                                in those protocols): {call_id | rtp_ssrc, consent, ai_disclosed, ...}
  GET  /v1/calls/{call_id}/timeline             per-turn timings, jitter stats, actions
  GET  /health
AudioSocket (default 127.0.0.1:8094), RTP (default 127.0.0.1:8095).
"""
from __future__ import annotations

import asyncio
import base64
import json
import socket
import sys
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

import yaml
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect

from runamarga_gateway.brain import BrainPool, make_brain, warm_up
from runamarga_gateway.call import ACK_WAIT_S, REFUSAL_SILENCE_S, CallMeta, CallSession
from runamarga_gateway.clips import ClipBank
from runamarga_gateway.codecs import FRAME, RATE, ALIASES
from runamarga_gateway.mock_tts import MockTTS
from runamarga_gateway.stt import ScriptedStt, ServiceStt
from runamarga_gateway.suppression import Suppression, SuppressionError, load_key, safe_call_id
from runamarga_gateway.wire import (AS_AUDIO, AS_DTMF, AS_ERROR, AS_HANGUP, AS_UUID, CODEC_PT, PT_CODEC, RtpPacket,
                                    SeqUnwrap, as_frame, as_read, rtp_build, rtp_parse)

CONFIG = Path(__file__).resolve().parents[2] / "configs/gateway.yaml"


@dataclass
class GatewayConfig:
    host: str = "127.0.0.1"           # local only by default; a LAN address only when given explicitly
    http_port: int = 8093
    audiosocket_port: int = 8094       # 0 = off
    rtp_port: int = 8095               # 0 = off
    stt_url: str = "ws://127.0.0.1:8091/v1/stream"
    stt: str = "service"               # service | scripted (tests)
    scripted_texts: tuple = ()
    brain: str = "auto"                # auto | dialog | echo
    jitter_frames: int = 3
    tick_s: float = 0.02
    rtp_idle_s: float = 3.0
    refusal_silence_s: float = REFUSAL_SILENCE_S   # silence after a refusal confirmation, then the call ends
    ack_wait_ms: float = ACK_WAIT_S * 1000         # after the candidate, before an acknowledgement clip
    ack_skip_prepared: bool = False                # no clip when the reply is prepared, although it waits for the turn's end
    ack_clips: str | None = None                   # folder of the recorded clips (clips.py); None: PLACEHOLDER tones
    brain_abort: str | None = None                 # the brain's message that stops a running turn; None: it has none
    actions_log: str | None = None                 # file for do-not-call / deletion requests / missing voices (JSON lines)
    suppression: bool = False                      # the suppression list (PostgreSQL): checked before a call, filled after

    @classmethod
    def load(cls, path: Path | None = None, **over) -> "GatewayConfig":
        """The settings of configs/gateway.yaml (a missing file or key: the defaults); `over` (flags) wins."""
        path = path or CONFIG
        doc = (yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None) or {}
        kw = {}
        for key, low in (("refusal_silence_s", False), ("ack_wait_ms", True)):      # low: 0 is allowed
            if key in doc:
                v = doc[key]
                if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v < float("inf") or not (v or low):
                    raise ValueError(f"{path.name}: {key} must be a number {'from' if low else 'above'} 0, not {v!r}")
                kw[key] = float(v)
        for key, kind in (("ack_skip_prepared", bool), ("ack_clips", str), ("brain_abort", str), ("actions_log", str), ("suppression", bool)):
            if doc.get(key) is not None:
                if not isinstance(doc[key], kind):
                    raise ValueError(f"{path.name}: {key} must be {'true or false' if kind is bool else 'text'}, not {doc[key]!r}")
                kw[key] = doc[key]
        return cls(**{**kw, **over})


OUT_DIALECT = {
    "twilio": (lambda sid, b64: {"event": "media", "streamSid": sid, "media": {"payload": b64}},
               lambda sid: {"event": "clear", "streamSid": sid}),
    "exotel": (lambda sid, b64: {"event": "media", "stream_sid": sid, "media": {"payload": b64}},
               lambda sid: {"event": "clear", "stream_sid": sid}),
    "plivo": (lambda sid, b64: {"event": "playAudio", "media": {"contentType": "audio/x-mulaw", "sampleRate": RATE,
                                                                 "payload": b64}},
              lambda sid: {"event": "clearAudio", "streamId": sid}),
}


def _udp_ignore_resets(sock: socket.socket) -> None:
    """Windows: a send to a phone that has hung up comes back as ICMP "port unreachable", and the next receive fails
    with WinError 10054; the asyncio Proactor UDP endpoint then stops receiving for every later call. Turn those
    resets off (SIO_UDP_CONNRESET; Python 3.11 has no constant for it, so WSAIoctl via ctypes). No-op elsewhere."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes
    sio_udp_connreset = 0x9800000C
    flag, returned = wintypes.BOOL(False), wintypes.DWORD()
    rc = ctypes.windll.ws2_32.WSAIoctl(ctypes.c_size_t(sock.fileno()), wintypes.DWORD(sio_udp_connreset),
                                       ctypes.byref(flag), ctypes.sizeof(flag), None, 0, ctypes.byref(returned),
                                       None, None)
    if rc != 0:
        print("rtp: could not turn off UDP connection resets; RTP may stop after a hang-up", file=sys.stderr)


def _truthy(v) -> bool:
    return str(v).lower() in ("1", "true", "yes", "given")


class Gateway:
    def __init__(self, cfg: GatewayConfig):
        self.cfg = cfg
        self.calls: OrderedDict[str, CallSession] = OrderedDict()
        self.meta: dict[str, dict] = {}            # call_id or "ssrc:<n>" -> details posted before the audio
        self.servers = []
        self.brains = BrainPool(cfg.brain)          # built off the event loop (2026-12-01)
        self._log_lock = threading.Lock()
        self.suppression: Suppression | None = None
        if cfg.suppression:
            if not cfg.actions_log:
                raise ValueError("suppression needs actions_log: a request is written there first")
            try:
                key = load_key()
            except SuppressionError as e:
                key = None
                print(f"gateway: {e}. No outbound call will be allowed.", file=sys.stderr, flush=True)
            self.suppression = Suppression(key)
        folder = Path(cfg.ack_clips) if cfg.ack_clips else None     # relative: to this repo
        self.clips = ClipBank.load(folder if folder is None or folder.is_absolute() else CONFIG.parents[1] / folder)
        if self.clips.placeholder:
            print("gateway: acknowledgement clips are PLACEHOLDER tones (configs/gateway.yaml ack_clips is not set)",
                  file=sys.stderr, flush=True)

    def _log_action(self, row: dict) -> None:
        """One line per do-not-call, deletion request or missing voice: call id, action, no words of the call. Kept on disk:
        the timelines are only in memory."""
        row = {**row, "call_id": safe_call_id(row["call_id"])}
        if self.suppression is not None:
            row["key_id"] = self.suppression.kid if row.get("number_hash") else None
        try:
            self._spool(row)
        finally:                                        # a full disk must not keep the number off the list
            if self.suppression is not None:
                self.suppression.record(row)

    def _spool_path(self) -> Path:
        p = Path(self.cfg.actions_log)
        return p if p.is_absolute() else CONFIG.parents[1] / p         # relative: to this repo

    def _spool(self, row: dict) -> None:
        p = self._spool_path()
        line = json.dumps({**row, "time": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(row["at"]))}, ensure_ascii=False)
        with self._log_lock:
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8", newline="\n") as f:
                f.write(line + "\n")

    def number_hash(self, p: dict) -> str | None:
        """The hash of the customer's number in call metadata (`number`, or `number_hash` made with the same key). The number
        itself is not kept anywhere."""
        if self.suppression is None:
            return None
        h = p.get("number_hash")
        return h if isinstance(h, str) and len(h) == 64 else self.suppression.hash(p.get("number"))

    async def refused(self, meta: CallMeta) -> str | None:
        """Why this call may not go on (None: it may). Checked before anything is said: an outbound call, and any call whose
        number is known unless it is inbound. The dialler asks before it dials: POST /v1/outbound/check."""
        if self.suppression is None or meta.direction == "inbound" or (meta.direction != "outbound" and not meta.has_number):
            return None
        d = await asyncio.to_thread(self.suppression.check, None, meta.number_hash)
        return None if d.allowed else d.why

    async def open_call(self, meta: CallMeta, send_audio, send_clear=None, hangup=None) -> CallSession:
        """A new call with a brain from the pool (built off the event loop). The transports use this."""
        return self.new_call(meta, send_audio, send_clear, hangup, brain=await self.brains.get())

    def new_call(self, meta: CallMeta, send_audio, send_clear=None, hangup=None, brain=None,
                 defer_brain: bool = False) -> CallSession:
        """brain: a ready brain (open_call); defer_brain: none yet, set call.brain before call.start() (RTP opens a call
        inside a datagram callback). Neither (tests, tools): a ready pool brain, else one built here, ON the caller's
        thread: never do that on the event loop of a gateway with calls."""
        if brain is None and not defer_brain:
            brain = self.brains.ready.pop() if self.brains.ready else make_brain(self.cfg.brain)
        stt = ScriptedStt(list(self.cfg.scripted_texts)) if self.cfg.stt == "scripted" else ServiceStt(self.cfg.stt_url)
        call = CallSession(meta, stt, brain, send_audio, send_clear, hangup, MockTTS(),
                           self.cfg.jitter_frames, self.cfg.tick_s, self.cfg.refusal_silence_s, self.clips,
                           self.cfg.ack_wait_ms / 1000, self.cfg.ack_skip_prepared, self.cfg.brain_abort,
                           self._log_action if self.cfg.actions_log else None)
        self.calls[meta.call_id] = call
        while len(self.calls) > 200:                 # keep the latest calls' timelines
            self.calls.popitem(last=False)
        return call

    def meta_for(self, key: str, default_id: str, codec: str, transport: str) -> CallMeta:
        m = self.meta.pop(key, None) or self.meta.pop(default_id, None) or {}
        return CallMeta(call_id=m.get("call_id") or default_id, codec=codec, consent=m.get("consent", "unknown"),
                        ai_disclosed=_truthy(m.get("ai_disclosed", False)), synthetic=_truthy(m.get("synthetic", False)),
                        lang=m.get("lang"), transport=transport, honorific=m.get("honorific"),
                        direction=m.get("direction") or "", number_hash=m.get("number_hash"),
                        has_number=bool(m.get("has_number")))

    # ------------------------------------------------------------------ (a) telephony WebSocket media streams
    async def media_stream(self, ws: WebSocket, dialect: str) -> None:
        await ws.accept()
        out_media, out_clear = OUT_DIALECT.get(dialect, OUT_DIALECT["twilio"])
        call: CallSession | None = None
        sid, counter = "", 0
        try:
            while True:
                m = json.loads(await ws.receive_text())
                ev = m.get("event")
                if ev == "start":
                    info = m.get("start") or {}
                    fmt = info.get("mediaFormat") or info.get("media_format") or {}
                    enc = (fmt.get("encoding") or "audio/x-mulaw").lower()
                    rate = int(fmt.get("sampleRate") or fmt.get("sample_rate") or RATE)
                    codec = ALIASES.get(enc, enc)
                    if rate != RATE or codec not in ("ulaw", "alaw", "slin16"):
                        await ws.send_text(json.dumps({"event": "error", "message": f"need 8 kHz G.711, got {enc} {rate}"}))
                        break
                    sid = info.get("streamSid") or info.get("stream_sid") or m.get("streamSid") or m.get("stream_sid") \
                        or uuid.uuid4().hex
                    p = info.get("customParameters") or info.get("custom_parameters") or {}
                    cid = p.get("call_id") or info.get("callSid") or info.get("call_sid") or sid
                    meta = CallMeta(call_id=cid, codec=codec, consent=p.get("consent", "unknown"),
                                    ai_disclosed=_truthy(p.get("ai_disclosed", False)),
                                    synthetic=_truthy(p.get("synthetic", False)), lang=p.get("lang"),
                                    transport=f"ws-{dialect}", honorific=p.get("honorific"),
                                    direction=str(p.get("direction") or ""), number_hash=self.number_hash(p),
                                    has_number=bool(p.get("number") or p.get("number_hash")))

                    async def send_audio(payload: bytes, _sid=sid):
                        await ws.send_text(json.dumps(out_media(_sid, base64.b64encode(payload).decode())))

                    async def send_clear(_sid=sid):
                        await ws.send_text(json.dumps(out_clear(_sid)))

                    async def hangup(_sid=sid):
                        await ws.send_text(json.dumps({"event": "mark", "streamSid": _sid,
                                                       "mark": {"name": "runamarga_hangup"}}))

                    call = await self.open_call(meta, send_audio, send_clear, hangup)
                    call.refused = await self.refused(meta)
                    if call.refused:                # nothing is said: hang up
                        await hangup()
                        break
                    await call.start()
                elif ev == "media" and call is not None:
                    media = m.get("media") or {}
                    payload = base64.b64decode(media.get("payload", ""))
                    if "timestamp" in media:              # ms from stream start: robust to reordering and loss
                        seq = int(media["timestamp"]) // 20
                    elif m.get("sequenceNumber") or m.get("sequence_number") or media.get("chunk"):
                        seq = int(m.get("sequenceNumber") or m.get("sequence_number") or media.get("chunk"))
                    else:
                        seq = counter
                    counter = seq + max(1, len(payload) // FRAME)
                    call.push(seq, payload)
                elif ev == "stop":
                    break
        except WebSocketDisconnect:
            pass
        finally:
            if call is not None:
                await call.stop("caller_hung_up")

    # ------------------------------------------------------------------ (b1) Asterisk AudioSocket
    async def audiosocket(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        call: CallSession | None = None
        seq = 0
        rest = b""
        try:
            while True:
                kind, payload = await as_read(reader)
                if kind == AS_UUID and call is None:
                    cid = str(uuid.UUID(bytes=payload))
                    meta = self.meta_for(cid, cid, "slin16", "audiosocket")

                    async def send_audio(data: bytes):
                        writer.write(as_frame(AS_AUDIO, data))
                        await writer.drain()

                    async def hangup():
                        writer.write(as_frame(AS_HANGUP))
                        await writer.drain()

                    call = await self.open_call(meta, send_audio, None, hangup)
                    call.refused = await self.refused(meta)
                    if call.refused:
                        await hangup()
                        break
                    await call.start()
                elif kind == AS_AUDIO and call is not None:
                    data = rest + payload
                    n = len(data) // (2 * FRAME) * 2 * FRAME
                    if n:
                        call.push(seq, data[:n])
                        seq += n // (2 * FRAME)
                    rest = data[n:]
                elif kind in (AS_HANGUP, AS_ERROR):
                    break
                elif kind == AS_DTMF and call is not None:
                    call.log.append({"at": time.time(), "kind": "dtmf", "digit": payload.decode(errors="replace")})
                if call is not None and call.done.is_set():
                    break
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            if call is not None:
                await call.stop("caller_hung_up")
            writer.close()

    # ------------------------------------------------------------------ (b2) Asterisk ExternalMedia RTP
    def rtp_protocol(self):
        gw = self

        class Rtp(asyncio.DatagramProtocol):
            def __init__(self):
                self.calls: dict[tuple, dict] = {}

            def connection_made(self, transport):
                self.transport = transport

            def error_received(self, exc):
                print(f"rtp: socket error ignored: {exc!r}", file=sys.stderr, flush=True)

            def connection_lost(self, exc):
                print(f"rtp: endpoint closed: {exc!r}", file=sys.stderr, flush=True)

            def datagram_received(self, data, addr):
                p = rtp_parse(data)
                if p is None or p.payload_type not in PT_CODEC:
                    return
                key = (addr, p.ssrc)
                c = self.calls.get(key)
                if c is None:
                    c = self._open(key, p)
                c["last"] = time.time()
                c["call"].push(c["unwrap"](p.seq), p.payload)

            def _open(self, key, p):
                addr, ssrc = key
                codec = PT_CODEC[p.payload_type]
                meta = gw.meta_for(f"ssrc:{ssrc}", f"rtp-{ssrc}", codec, "rtp")
                out = {"seq": 0, "ts": 0, "ssrc": uuid.uuid4().int & 0xFFFFFFFF}
                transport = self.transport

                async def send_audio(payload: bytes):
                    pkt = RtpPacket(out["seq"], out["ts"], out["ssrc"], CODEC_PT[codec], payload, out["seq"] == 0)
                    transport.sendto(rtp_build(pkt), addr)
                    out["seq"] += 1
                    out["ts"] += FRAME

                c = {"call": gw.new_call(meta, send_audio, defer_brain=True), "unwrap": SeqUnwrap(), "last": time.time()}
                self.calls[key] = c
                asyncio.ensure_future(self._run(key, c))
                return c

            async def _run(self, key, c):
                c["call"].brain = await gw.brains.get()          # off the event loop; audio buffers meanwhile
                c["call"].refused = await gw.refused(c["call"].meta)
                if not c["call"].refused:               # else silence: RTP cannot hang up, and nothing is said
                    await c["call"].start()
                while not c["call"].done.is_set():
                    await asyncio.sleep(0.25)
                    if time.time() - c["last"] > gw.cfg.rtp_idle_s:        # no caller audio: the call is over
                        await c["call"].stop("rtp_idle")
                self.calls.pop(key, None)

        return Rtp

    def health(self) -> dict:
        """Cheap: no brain is built here (it was, 2026-12-01: 1.1-4.2 s on the event loop per request). `brain` is the
        kind of the brains the pool built ("pending" before the first one is ready)."""
        cfg = self.cfg
        return {"ok": True, "brain": self.brains.kind_name or ("echo" if cfg.brain == "echo" else "pending"),
                "brains_ready": len(self.brains.ready), "stt": cfg.stt, "calls": len(self.calls),
                "ack_clips": self.clips.summary(),
                "suppression": None if self.suppression is None else {"key": self.suppression.key is not None, "waiting": self.suppression.waiting},
                "ports": {"http": cfg.http_port, "audiosocket": cfg.audiosocket_port, "rtp": cfg.rtp_port}}

    # ------------------------------------------------------------------ servers
    async def start_servers(self) -> None:
        loop = asyncio.get_running_loop()
        if self.cfg.audiosocket_port:
            self.servers.append(await asyncio.start_server(self.audiosocket, self.cfg.host, self.cfg.audiosocket_port))
        if self.cfg.rtp_port:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.bind((self.cfg.host, self.cfg.rtp_port))
            _udp_ignore_resets(sock)
            transport, _ = await loop.create_datagram_endpoint(self.rtp_protocol(), sock=sock)
            self.servers.append(transport)

    async def stop_servers(self) -> None:
        for s in self.servers:
            s.close()
        for c in list(self.calls.values()):
            await c.stop("gateway_shutdown")


def create_app(cfg: GatewayConfig | None = None) -> FastAPI:
    cfg = cfg or GatewayConfig()
    gw = Gateway(cfg)
    app = FastAPI(title="Runamarga gateway")
    app.state.gateway = gw

    @app.on_event("startup")
    async def _up():
        if gw.suppression is not None:
            gw.suppression.sync(gw._spool_path())      # requests that had not reached the table
        # the brain's cold first turn (~385 ms) would stall the first call's audio clock; then one ready brain
        await asyncio.to_thread(warm_up, cfg.brain)
        await gw.brains.fill()
        await gw.start_servers()

    @app.on_event("shutdown")
    async def _down():
        await gw.stop_servers()
        if gw.suppression is not None:
            await asyncio.to_thread(gw.suppression.close)

    @app.get("/health")
    def health():
        return gw.health()

    @app.post("/v1/calls/meta")
    def call_meta(body: dict):
        key = f"ssrc:{body['rtp_ssrc']}" if body.get("rtp_ssrc") is not None else body.get("call_id")
        if not key:
            raise HTTPException(400, "call_id or rtp_ssrc needed")
        kept = {k: v for k, v in body.items() if k != "number"}      # the number is hashed here and not kept
        gw.meta[str(key)] = {**kept, "number_hash": gw.number_hash(body), "has_number": bool(body.get("number") or body.get("number_hash"))}
        return {"ok": True, "key": key}

    @app.post("/v1/outbound/check")
    def outbound_check(body: dict):
        """The dialler asks before it dials. Anything but allowed: true means: do not call."""
        if gw.suppression is None:
            return {"allowed": False, "why": "off"}
        d = gw.suppression.check(body.get("number"), body.get("number_hash"))
        return {"allowed": d.allowed, "why": d.why}

    @app.get("/v1/calls/{call_id}/timeline")
    def timeline(call_id: str):
        c = gw.calls.get(call_id)
        if c is None:
            raise HTTPException(404, "unknown call")
        return c.timeline()

    @app.websocket("/v1/media")
    async def media(ws: WebSocket, dialect: str = "twilio"):
        await gw.media_stream(ws, dialect)

    return app
