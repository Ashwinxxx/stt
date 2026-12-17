"""Dry run by default for scripts that change files (owner rule 2026-11-21, docs/STT_BACKLOG.md item 1).

    from kanglish_stt.dryrun import Out
    Out.add_flag(ap)                      # --write
    out = Out(args.write)
    out.text(path, s); out.manifest(path, rows); out.wav(path, x); out.mkdir(d) ...
    out.done()                            # dry run: "nothing written; run again with --write"

Without --write every change is listed (the first LIST_MAX one by one, then counted) and nothing on disk changes: no
file, no folder, no copy, no deletion. With --write the change is made. A script that changes files does so only
through an Out (tests/unit/test_script_write_flag.py checks that statically). Why: on 2026-11-19 a smoke run overwrote
the sv1_D training manifest and emptied the held-out speaker list.
"""
from __future__ import annotations

import io
import json
import shutil
from collections import Counter
from pathlib import Path

LIST_MAX = 20


class _Null(io.StringIO):
    """A dry-run file: takes what the script writes, counts it, keeps nothing on disk."""

    def __init__(self, out: "Out", path: Path, mode: str):
        super().__init__()
        self.out, self.path, self.mode = out, path, mode

    def close(self):
        if not self.closed:
            self.out._plan("append to" if "a" in self.mode else "write", self.path, f"{len(self.getvalue())} chars")
        super().close()


class Out:
    def __init__(self, write: bool):
        self.write = bool(write)
        self.planned: list[tuple[str, str]] = []

    @staticmethod
    def add_flag(ap) -> None:
        ap.add_argument("--write", action="store_true",
                        help="make the changes (default: a dry run that only lists what it would write or delete)")

    def _plan(self, what: str, path, detail: str = "") -> None:
        self.planned.append((what, str(path)))
        if not self.write and len(self.planned) <= LIST_MAX:
            print(f"DRY RUN: would {what} {path}" + (f" ({detail})" if detail else ""), flush=True)

    # ------------------------------------------------------------------ changes
    def text(self, path, s: str, encoding: str = "utf-8", newline: str | None = None) -> None:
        self._plan("write", path, f"{len(s)} chars")
        if self.write:
            Path(path).write_text(s, encoding=encoding, newline=newline)

    def bytes(self, path, b: bytes) -> None:
        self._plan("write", path, f"{len(b)} bytes")
        if self.write:
            Path(path).write_bytes(b)

    def json(self, path, obj, **kw) -> None:
        self.text(path, json.dumps(obj, **kw))

    def open(self, path, mode: str = "w", encoding: str | None = "utf-8", newline: str | None = None):
        """A file to write or append to: the real one with --write, else one that only counts."""
        if not any(c in mode for c in "wax+"):
            raise ValueError("Out.open is for writing; read with open()")
        if self.write:
            self._plan("append to" if "a" in mode else "write", path)
            return open(path, mode, **({} if "b" in mode else {"encoding": encoding, "newline": newline}))
        return _Null(self, Path(path), mode)

    def mkdir(self, path) -> None:
        if Path(path).is_dir():
            return
        self._plan("create folder", path)
        if self.write:
            Path(path).mkdir(parents=True, exist_ok=True)

    def copy(self, src, dst) -> None:
        self._plan("copy to", dst, f"from {src}")
        if self.write:
            shutil.copy2(src, dst)

    def replace(self, src, dst) -> None:
        """Move src onto dst (an atomic rename on one drive: write a temporary file, then this)."""
        self._plan("replace", dst, f"with {src}")
        if self.write:
            Path(src).replace(dst)

    def unlink(self, path) -> None:
        if not Path(path).exists():
            return
        self._plan("delete", path)
        if self.write:
            Path(path).unlink()

    def manifest(self, path, entries: list[dict]) -> None:
        self._plan("write", path, f"manifest, {len(entries)} rows")
        if self.write:
            from kanglish_stt.manifest import write_manifest
            write_manifest(path, entries)

    def wav(self, path, samples, sr: int | None = None) -> None:
        self._plan("write", path, "audio")
        if self.write:
            from kanglish_stt.audio import save_wav16
            save_wav16(path, samples, *(() if sr is None else (sr,)))

    def savez(self, path, **arrays) -> None:
        self._plan("write", path, f"{len(arrays)} arrays")
        if self.write:
            import numpy as np
            np.savez(path, **arrays)

    # ------------------------------------------------------------------ end
    def done(self) -> int:
        """Say what happened; returns the number of changes (listed or made)."""
        n = len(self.planned)
        if not self.write:
            more = n - LIST_MAX
            kinds = Counter(w for w, _ in self.planned)
            print(("DRY RUN: " + (f"... and {more} more; " if more > 0 else "")
                   + f"{n} changes ({', '.join(f'{k} {v}' for k, v in sorted(kinds.items())) or 'none'}); "
                   + "nothing was written. Run again with --write to make them."), flush=True)
        return n
