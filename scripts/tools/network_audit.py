"""Run a Python script with all outbound network access blocked and recorded.

    python scripts/tools/network_audit.py scripts/tools/gpu_smoke_test.py [args...]

Blocks AF_INET / AF_INET6 connects and DNS lookups of non-local hosts (AF_UNIX sockets are allowed).
Every attempt is recorded, including ones the library catches and ignores.
Exits 1 if the script made any attempt, even if the script itself succeeded.
Run it inside a container started with --network none as well, so blocked calls
can't fall back to some other route.
"""
import runpy
import socket
import sys

LOCAL_HOSTS = {None, "", "localhost", "127.0.0.1", "::1", "0.0.0.0"}
attempts: list[str] = []

_connect = socket.socket.connect
_connect_ex = socket.socket.connect_ex
_getaddrinfo = socket.getaddrinfo


def _blocked(kind: str, detail: str):
    attempts.append(f"{kind} {detail}")
    # printed at once as well, so long-running servers show attempts while running
    print(f"network_audit: BLOCKED {kind} {detail}", file=sys.stderr, flush=True)
    raise OSError(f"network_audit: blocked {kind} {detail}")


def _guard_connect(orig, kind):
    def wrapper(self, address, *args, **kwargs):
        if self.family in (socket.AF_INET, socket.AF_INET6) and address[0] not in LOCAL_HOSTS:
            _blocked(kind, f"{address[0]}:{address[1]}")
        return orig(self, address, *args, **kwargs)
    return wrapper


def _guard_getaddrinfo(host, *args, **kwargs):
    h = host.decode() if isinstance(host, bytes) else host
    if h not in LOCAL_HOSTS:
        _blocked("getaddrinfo", str(h))
    return _getaddrinfo(host, *args, **kwargs)


socket.socket.connect = _guard_connect(_connect, "connect")
socket.socket.connect_ex = _guard_connect(_connect_ex, "connect_ex")
socket.getaddrinfo = _guard_getaddrinfo


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    target = sys.argv[1]
    sys.argv = sys.argv[1:]
    code = 0
    try:
        runpy.run_path(target, run_name="__main__")
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    print(f"network_audit: target exit code {code}")
    print(f"network_audit: outbound attempts {len(attempts)}")
    for a in attempts:
        print(f"network_audit:   {a}")
    if attempts:
        print("network_audit: FAIL")
        return 1
    print("network_audit: PASS" if code == 0 else "network_audit: target failed")
    return code


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
