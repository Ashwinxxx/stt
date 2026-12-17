"""The brain behind a call, through the Dialog API messages (docs/DIALOG_API.md): start / turn / cancel / commit / end
in, ack / reply_delta / reply_end / action out.

`make_brain("auto")` uses runamarga_brain.dialog.DialogSession from the brain's own repo (Runamarga-LLM) when it can
be imported, else EchoBrain, a stand-in that says the caller's words back (tests, STT-only runs). Where the brain is
imported from: the environment variable RUNAMARGA_BRAIN_SRC, else configs/gateway.yaml `brain_src` (brain_src()).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class EchoBrain:
    """Same message shapes as DialogSession; replies 'You said: ...'. No actions."""

    def __init__(self):
        self.pending: dict[str, dict] = {}

    @staticmethod
    def _reply(tid: str, text: str, speculative: bool) -> list[dict]:
        rid = f"{tid}:echo"
        return [{"type": "reply_delta", "turn_id": tid, "reply_id": rid, "text": text, "speculative": speculative},
                {"type": "reply_end", "turn_id": tid, "reply_id": rid, "speculative": speculative, "segments": [],
                 "ack": True}]

    def handle(self, msg: dict) -> list[dict]:
        kind, tid = msg.get("type"), msg.get("turn_id", "start")
        if kind == "start":
            return [{"type": "ack", "turn_id": "start"}] + self._reply("start", "Hello, this is a test line.", False)
        if kind == "turn":
            self.pending[tid] = msg
            return [{"type": "ack", "turn_id": tid}] + self._reply(tid, f"You said: {msg.get('text', '')}", True)
        if kind == "ack_check":
            return [{"type": "ack_ok", "turn_id": tid, "ok": True, "reason": None,
                     "lang": "en" if msg.get("lang") == "en" else "kn"}]
        if kind == "cancel":
            self.pending.pop(tid, None)
            return [{"type": "ack", "turn_id": tid, "cancelled": True}]
        if kind == "commit":
            turn = self.pending.pop(tid, None)
            out = [{"type": "ack", "turn_id": tid, "committed": True}]
            if turn is None or (msg.get("text") is not None and msg["text"] != turn.get("text")):
                out += self._reply(tid, f"You said: {msg.get('text', '')}", False)
            return out
        return [{"type": "ack", "turn_id": tid}]


def brain_src() -> Path | None:
    """The folder holding the runamarga_brain package: env RUNAMARGA_BRAIN_SRC, else configs/gateway.yaml brain_src."""
    p = os.environ.get("RUNAMARGA_BRAIN_SRC")
    if p is None:
        cfg = ROOT / "configs/gateway.yaml"
        if cfg.exists():
            import yaml
            p = (yaml.safe_load(cfg.read_text(encoding="utf-8")) or {}).get("brain_src")
    if not p:
        return None
    p = Path(p)
    return p if p.is_absolute() else (ROOT / p).resolve()   # relative: to this repo


def _use_brain_src() -> None:
    src = brain_src()
    if src is not None and src.is_dir() and str(src) not in sys.path:
        sys.path.insert(0, str(src))


def make_brain(kind: str = "auto"):
    if kind in ("auto", "dialog"):
        _use_brain_src()
        try:
            from runamarga_brain.dialog import DialogSession
            from runamarga_brain.state import MemoryStore
            return DialogSession(store=MemoryStore())
        except ImportError:
            if kind == "dialog":
                raise
    return EchoBrain()


WARM_TEXTS = ("ನಂಗೆ personal loan ಬೇಕು", "five lakh", "I want a business loan",
              "name ಹಾಗೂ full location Mysore")   # place names: the first look-up imports wordfreq (~260 ms)


def warm_up(kind: str = "auto") -> float:
    """Load the brain's lazily loaded parts before the first call (cold first turn: ~385 ms, then 1-2 ms; 2026-11-19).
    A throwaway synthetic session; speculative turns only, each cancelled: nothing is committed or stored.
    Returns the milliseconds it took."""
    import time
    t0 = time.perf_counter()
    b = make_brain(kind)
    b.handle({"type": "start", "call_id": "WARMUP", "consent": "given", "ai_disclosed": True, "synthetic": True})
    for i, text in enumerate(WARM_TEXTS):
        b.handle({"type": "ack_check", "turn_id": f"w{i}", "text": text, "lang": "kn-en"})
        b.handle({"type": "turn", "turn_id": f"w{i}", "text": text, "lang": "kn-en"})
        b.handle({"type": "cancel", "turn_id": f"w{i}"})
    b.handle({"type": "end", "reason": "warm_up"})
    return 1000 * (time.perf_counter() - t0)


def brain_kind(brain) -> str:
    return "echo" if isinstance(brain, EchoBrain) else "dialog"


class BrainPool:
    """Brains for new calls, built on a worker thread, never on the event loop (2026-12-01: one build took 1.1-4.2 s,
    word lists plus the LLM warm-up request, and paused the 20 ms audio of every call in progress). `size` brains are
    kept ready; each one taken is replaced in the background.

        pool = BrainPool("auto"); await pool.fill()     # at start-up
        brain = await pool.get()                         # a new call: a ready one, or one built now off the loop
    """

    def __init__(self, kind: str = "auto", size: int = 1):
        self.kind, self.size = kind, size
        self.ready: list = []
        self.building = 0
        self.kind_name: str | None = None        # "dialog" / "echo" once one is built (/health shows it)
        self._tasks: set = set()

    def _build(self):
        b = make_brain(self.kind)
        self.kind_name = brain_kind(b)
        return b

    async def fill(self) -> None:
        import asyncio
        while len(self.ready) + self.building < self.size:
            self.building += 1
            try:
                self.ready.append(await asyncio.to_thread(self._build))
            except Exception as e:  # noqa: BLE001  the next call builds its own (and fails loudly there)
                print(f"gateway: could not prepare a brain: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                return
            finally:
                self.building -= 1

    def refill(self) -> None:
        import asyncio
        t = asyncio.get_running_loop().create_task(self.fill())
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)

    async def get(self):
        import asyncio
        b = self.ready.pop() if self.ready else await asyncio.to_thread(self._build)
        self.refill()
        return b
