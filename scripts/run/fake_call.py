"""Fake phone call against the gateway: streams a test clip as 8 kHz G.711 in real time, with network jitter and
packet loss, waits for the agent's reply and reports the timings (docs/GATEWAY.md).

    .venv\\Scripts\\python.exe -X utf8 scripts\\run\\fake_call.py --transport ws|rtp|audiosocket
        [--clip x.wav | --manifest m.jsonl] [--codec ulaw|alaw] [--jitter-ms 30] [--loss 0.02] [--barge-in]

Call flow: the agent's first question plays -> the caller answers with the clip -> silence until the agent's reply
starts. Reported (milliseconds after the caller stops speaking, the clip's last speech frame as sent by the phone):
STT candidate, first (speculative) brain reply, STT final, committed reply, first agent audio at the phone; also the
STT's own candidate latency (from its endpointer's end of speech, the number the live demo shows) and how many
speculative replies were cancelled / used. --barge-in also speaks again during the
reply and reports how fast the agent's audio stops. Synthetic call: never recorded as a real call.
"""
import argparse
import asyncio
import base64
import json
import random
import sys
import time
import uuid
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

DEFAULT_MANIFEST = ROOT / "data/work/manifests/new_speakers/test_tel.jsonl"


def load_clip(path: Path) -> np.ndarray:
    import soundfile as sf
    from scipy.signal import resample_poly
    x, sr = sf.read(str(path), dtype="float32", always_2d=True)
    x = x.mean(axis=1)
    if sr != 8000:
        from math import gcd
        g = gcd(sr, 8000)
        x = resample_poly(x, 8000 // g, sr // g).astype(np.float32)
    return x


def pick_clip(manifest: Path) -> Path:
    rows = [json.loads(l) for l in open(manifest, encoding="utf-8") if l.strip()]
    good = [r for r in rows if "loan" in r.get("text", "").lower() and 2.0 <= r.get("duration", 0) <= 6.0]
    r = (good or rows)[0]
    p = Path(r["audio_filepath"])
    return p if p.is_absolute() else ROOT / p


def speech_end_frame(x: np.ndarray) -> int:
    f = x[: len(x) // 160 * 160].reshape(-1, 160)
    rms = np.sqrt((f ** 2).mean(axis=1))
    loud = np.where(rms > max(0.1 * rms.max(), 0.005))[0]
    return int(loud[-1]) if len(loud) else len(f) - 1


def vad_speech_end_s(x: np.ndarray, p_min: float = 0.5) -> float | None:
    """True end of speech: end of the last 32 ms Silero window with speech probability >= p_min, on the clean 8 kHz
    clip (before G.711 and the network). Independent of the gateway and the STT's endpointer."""
    try:
        from kanglish_stt.service.vad_models import SileroVAD
    except ImportError:
        return None
    if not SileroVAD.available():
        return None
    v = SileroVAD(8000)
    probs = v.feed(np.asarray(x, np.float32))
    hits = [i for i, p in enumerate(probs) if p >= p_min]
    return (hits[-1] + 1) * v.chunk / 8000 if hits else None


class Phone:
    """Sends 20 ms frames on a real-time schedule; each one is delayed by U(0, jitter) (so frames can arrive out of
    order) or lost; records when agent audio arrives."""

    def __init__(self, a, codec_name):
        from runamarga_gateway.codecs import get_codec
        self.a = a
        self.decode, self.encode = get_codec(codec_name)
        self.rng = random.Random(a.seed)
        self.audio_at: list[float] = []
        self.clear_at: list[float] = []
        self.sent = self.lost = 0
        self.hung_up = False           # the agent ended the call (AudioSocket hang-up / closed socket)

    def got_audio(self, payload: bytes):
        self.audio_at.append(time.time())

    async def stream(self, frames, send, t0: float, start_index: int):
        loop = asyncio.get_running_loop()
        pending = []
        for k, f in enumerate(frames):
            due = t0 + k * 0.02
            await asyncio.sleep(max(0.0, due - time.time()))
            if self.a.loss and self.rng.random() < self.a.loss:
                self.lost += 1
                continue
            delay = self.rng.uniform(0, self.a.jitter_ms / 1000.0)
            pending.append(loop.call_later(delay, lambda f=f, i=start_index + k: asyncio.ensure_future(send(i, f))))
            self.sent += 1
        await asyncio.sleep(self.a.jitter_ms / 1000.0 + 0.05)

    def agent_quiet_since(self, s: float) -> bool:
        return bool(self.audio_at) and time.time() - self.audio_at[-1] > s


async def run_call(a) -> dict:
    import httpx
    from runamarga_gateway.clips import MAX_S
    from runamarga_gateway.codecs import FRAME
    from runamarga_gateway.wire import AS_AUDIO, AS_HANGUP, RtpPacket, as_frame, as_uuid_frame, rtp_build

    clip_path = Path(a.clip) if a.clip else pick_clip(Path(a.manifest))
    clip = load_clip(clip_path)
    clip = np.concatenate([clip, np.zeros((-len(clip)) % FRAME, dtype=np.float32)])
    clip_frames = [clip[i:i + FRAME] for i in range(0, len(clip), FRAME)]
    end_k = speech_end_frame(clip)
    vad_end = vad_speech_end_s(clip)
    codec = "slin16" if a.transport == "audiosocket" else a.codec
    phone = Phone(a, codec)
    call_id = "SYNTH-" + uuid.uuid4().hex[:10]
    http = f"http://{a.gateway}"
    host, port = a.gateway.split(":")
    meta = {"call_id": call_id, "consent": "given", "ai_disclosed": True, "synthetic": True, "lang": "kn-en"}
    silence = np.zeros(FRAME, dtype=np.float32)
    frame_no = 0
    lock = asyncio.Lock()

    # ---------------------------------------------------------------- transports
    if a.transport == "ws":
        import websockets
        ws = await websockets.connect(f"ws://{a.gateway}/v1/media?dialect={a.dialect}", max_size=None)
        sid = "MZ" + uuid.uuid4().hex
        enc = {"ulaw": "audio/x-mulaw", "alaw": "audio/x-alaw"}[a.codec]
        await ws.send(json.dumps({"event": "connected", "protocol": "Call", "version": "1.0.0"}))
        await ws.send(json.dumps({"event": "start", "sequenceNumber": "1", "start": {
            "streamSid": sid, "callSid": call_id, "mediaFormat": {"encoding": enc, "sampleRate": 8000, "channels": 1},
            "customParameters": {k: str(v) for k, v in meta.items()}}}))

        async def send(i, f):
            await ws.send(json.dumps({"event": "media", "sequenceNumber": str(i + 2), "streamSid": sid, "media": {
                "track": "inbound", "chunk": str(i + 1), "timestamp": str(i * 20),
                "payload": base64.b64encode(phone.encode(f)).decode()}}))

        async def receive():
            async for msg in ws:
                m = json.loads(msg)
                if m.get("event") in ("media", "playAudio"):
                    phone.got_audio(base64.b64decode(m["media"]["payload"]))
                elif m.get("event") in ("clear", "clearAudio"):
                    phone.clear_at.append(time.time())

        async def close():
            await ws.send(json.dumps({"event": "stop", "streamSid": sid}))
            await ws.close()
    elif a.transport == "rtp":
        ssrc = random.Random(a.seed).getrandbits(32)
        async with httpx.AsyncClient() as h:
            (await h.post(f"{http}/v1/calls/meta", json={**meta, "rtp_ssrc": ssrc})).raise_for_status()
        loop = asyncio.get_running_loop()

        class Proto(asyncio.DatagramProtocol):
            def datagram_received(self, data, addr):
                phone.got_audio(data[12:])

        transport, _ = await loop.create_datagram_endpoint(Proto, remote_addr=(host, a.rtp_port))
        pt = {"ulaw": 0, "alaw": 8}[a.codec]

        async def send(i, f):
            transport.sendto(rtp_build(RtpPacket(i & 0xFFFF, i * FRAME, ssrc, pt, phone.encode(f), i == 0)))

        async def receive():
            await asyncio.Event().wait()

        async def close():
            transport.close()
    else:                                                          # audiosocket: TCP, in order, no loss
        call_id = str(uuid.uuid4())
        async with httpx.AsyncClient() as h:
            (await h.post(f"{http}/v1/calls/meta", json={**meta, "call_id": call_id})).raise_for_status()
        reader, writer = await asyncio.open_connection(host, a.audiosocket_port)
        writer.write(as_uuid_frame(call_id))
        a.loss = 0.0

        async def send(i, f):
            if phone.hung_up:
                return
            async with lock:
                try:
                    writer.write(as_frame(AS_AUDIO, phone.encode(f)))
                    await writer.drain()
                except ConnectionError:                            # the agent ended the call (hang-up action)
                    phone.hung_up = True

        async def receive():
            from runamarga_gateway.wire import as_read
            while True:
                kind, payload = await as_read(reader)
                if kind == AS_AUDIO:
                    phone.got_audio(payload)
                elif kind == AS_HANGUP:
                    phone.hung_up = True
                    return

        async def close():
            try:
                if not phone.hung_up:
                    writer.write(as_frame(AS_HANGUP))
                    await writer.drain()
                writer.close()
            except ConnectionError:
                pass

    rx = asyncio.create_task(receive())
    t0 = time.time()

    async def silence_until(cond, limit_s):
        nonlocal frame_no
        start = time.time()
        while not cond() and time.time() - start < limit_s:
            n = 5
            await phone.stream([silence] * n, send, time.time(), frame_no)
            frame_no += n

    # 1 the agent's first question, then quiet
    await silence_until(lambda: phone.agent_quiet_since(0.4), 20)
    # 2 the caller answers
    clip_t0 = time.time()
    clip_start_no = frame_no
    await phone.stream(clip_frames, send, clip_t0, frame_no)
    frame_no += len(clip_frames)
    customer_stop = clip_t0 + (end_k + 1) * 0.02
    speech_end = clip_t0 + vad_end if vad_end is not None else None
    n_audio_before = len([t for t in phone.audio_at if t <= customer_stop])
    # 3 silence until the full reply plays: more audio than one acknowledgement clip (the gateway's ack plays at the
    # STT candidate, the full reply only on commit; never two acks without a reply between them)
    ack_frames = round(MAX_S / 0.02)
    await silence_until(lambda: sum(t > customer_stop for t in phone.audio_at[n_audio_before:]) > ack_frames, 15)
    first_audio = time.time() if sum(t > customer_stop for t in phone.audio_at) > ack_frames else None
    barge = {}
    if a.barge_in and first_audio:
        await silence_until(lambda: time.time() - first_audio > 0.5, 2)
        b0 = time.time()
        await phone.stream(clip_frames[: end_k + 1], send, b0, frame_no)
        frame_no += end_k + 1
        later = [t for t in phone.audio_at if t > b0]
        barge = {"barge_in_at": b0, "clear_ms": round((phone.clear_at[-1] - b0) * 1000) if phone.clear_at else None,
                 "audio_stopped_ms": round((later[-1] - b0) * 1000) if later else 0}
        await silence_until(lambda: False, 1.5)
    else:
        await silence_until(lambda: False, 1.0)
    await close()
    rx.cancel()
    await asyncio.sleep(0.5)
    async with httpx.AsyncClient() as h:
        tl = (await h.get(f"{http}/v1/calls/{call_id}/timeline")).json()
    # at the phone: the first frame received after the gateway sent the turn's first ack / first reply frame
    turn = next((t for t in tl["turns"] if t.get("reply_at") and t["reply_at"] > customer_stop - 0.5), {})
    at_phone = lambda g: next((t for t in phone.audio_at if t >= g), None) if g else None
    first_audio = at_phone(turn.get("first_audio_at"))
    first_ack = at_phone(turn.get("ack_audio_at"))
    return {"clip": clip_path.name, "transport": a.transport, "codec": codec, "jitter_ms": a.jitter_ms,
            "loss": a.loss, "sent": phone.sent, "lost": phone.lost, "customer_stop": customer_stop, "speech_end": speech_end,
            "first_audio": first_audio, "first_ack_audio": first_ack, "timeline": tl, **barge}


def report(r: dict) -> dict:
    stop = r["customer_stop"]
    turns = [t for t in r["timeline"]["turns"] if t.get("reply_at") and t["reply_at"] > stop - 0.5]
    t = turns[0] if turns else {}

    def ms(x):
        return round((x - stop) * 1000) if x else None
    def ms_true(x):                     # from the true end of speech (Silero on the clean clip)
        return round((x - r["speech_end"]) * 1000) if x and r.get("speech_end") else None
    out = {"transport": r["transport"], "codec": r["codec"], "jitter_ms": r["jitter_ms"], "loss": r["loss"],
           "candidate_ms": ms(t.get("candidate_at")), "first_reply_ms": ms(t.get("speculative_reply_at")),
           "final_ms": ms(t.get("final_at")), "brain_reply_ms": ms(t.get("reply_at")),
           "first_tts_audio_ms": ms(r["first_audio"]), "stt_candidate_latency_ms": t.get("cand_stt_latency_ms"),
           "stt_latency_ms": t.get("stt_latency_ms"), "cancels": t.get("cancelled"), "spec_used": t.get("spec_used"),
           "speculative": r["timeline"].get("speculative"), "acks": r["timeline"].get("acks"),
           "early_commit": t.get("early_commit"), "early": r["timeline"].get("early"),
           "end_mark_vs_true_end_ms": ms_true(stop), "true_candidate_ms": ms_true(t.get("candidate_at")),
           "true_first_ack_audio_ms": ms_true(r.get("first_ack_audio")),
           "true_first_reply_audio_ms": ms_true(r["first_audio"]),
           "jitter_buffer": r["timeline"]["jitter"], "frames_sent": r["sent"], "frames_lost_on_network": r["lost"],
           "actions": [x.get("name") for x in r["timeline"]["actions"]]}
    if "barge_in_at" in r:
        out.update(barge_in_clear_ms=r["clear_ms"], barge_in_audio_stopped_ms=r["audio_stopped_ms"])
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--transport", choices=["ws", "rtp", "audiosocket"], default="ws")
    ap.add_argument("--gateway", default="127.0.0.1:8093")
    ap.add_argument("--rtp-port", type=int, default=8095)
    ap.add_argument("--audiosocket-port", type=int, default=8094)
    ap.add_argument("--dialect", default="twilio", choices=["twilio", "exotel", "plivo"])
    ap.add_argument("--codec", default="ulaw", choices=["ulaw", "alaw"])
    ap.add_argument("--clip")
    ap.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    ap.add_argument("--jitter-ms", type=float, default=30)
    ap.add_argument("--loss", type=float, default=0.02)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--barge-in", action="store_true")
    ap.add_argument("--json", action="store_true", help="print the full result as JSON")
    a = ap.parse_args()
    r = asyncio.run(run_call(a))
    rep = report(r)
    print(json.dumps(r if a.json else rep, indent=1, default=str))
    return 0 if rep["first_tts_audio_ms"] is not None else 1


if __name__ == "__main__":
    sys.exit(main())
