"""Streaming call gateway (docs/GATEWAY.md): telephony audio in -> STT stream -> brain (Dialog API) -> mock TTS out.

Adapters: telephony WebSocket media streams (Twilio / Exotel / Plivo style), Asterisk AudioSocket (TCP) and
ExternalMedia RTP (UDP). Local / LAN only. The browser path stays the STT service's own /v1/stream.
"""
