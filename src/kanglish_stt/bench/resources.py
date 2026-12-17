"""Machine and process resources while a benchmark runs, with no extra packages (Windows):
GPU memory used and utilisation (nvidia-smi), each process's dedicated GPU memory (Windows "GPU Process Memory"
counters; nvidia-smi shows N/A per process on Windows), machine CPU % (GetSystemTimes), RAM (GlobalMemoryStatusEx)
and the benchmark process's working set (GetProcessMemoryInfo)."""
import ctypes
import os
import platform
import subprocess
import threading
import time
from ctypes import wintypes

IS_WIN = os.name == "nt"


class _FT(ctypes.Structure):
    _fields_ = [("lo", wintypes.DWORD), ("hi", wintypes.DWORD)]


def _ft(f) -> int:
    return (f.hi << 32) | f.lo


def _system_times():
    i, k, u = _FT(), _FT(), _FT()
    ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u))
    return _ft(i), _ft(k), _ft(u)


class _MEMSTAT(ctypes.Structure):
    _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD), ("ullTotalPhys", ctypes.c_uint64),
                ("ullAvailPhys", ctypes.c_uint64), ("ullTotalPageFile", ctypes.c_uint64),
                ("ullAvailPageFile", ctypes.c_uint64), ("ullTotalVirtual", ctypes.c_uint64),
                ("ullAvailVirtual", ctypes.c_uint64), ("ullAvailExtendedVirtual", ctypes.c_uint64)]


def ram_mib() -> tuple[float, float]:
    """(used, total) MiB of the machine."""
    m = _MEMSTAT()
    m.dwLength = ctypes.sizeof(m)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return (m.ullTotalPhys - m.ullAvailPhys) / 2**20, m.ullTotalPhys / 2**20


class _PMC(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t)]


def rss_mib(pid: int | None = None) -> float | None:
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PMC), wintypes.DWORD]
    k32.K32GetProcessMemoryInfo.restype = wintypes.BOOL
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    h = k32.GetCurrentProcess() if pid is None else k32.OpenProcess(0x1000 | 0x0010, False, pid)
    if not h:
        return None
    c = _PMC()
    c.cb = ctypes.sizeof(c)
    ok = k32.K32GetProcessMemoryInfo(h, ctypes.byref(c), c.cb)
    if pid is not None:
        k32.CloseHandle(h)
    return c.WorkingSetSize / 2**20 if ok else None


def gpu() -> dict:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.used,utilization.gpu,driver_version",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10).stdout
        name, total, used, util, drv = [s.strip() for s in out.strip().splitlines()[0].split(",")]
        return {"name": name, "vram_total_mib": float(total), "vram_used_mib": float(used), "gpu_util": float(util),
                "driver": drv}
    except Exception:  # noqa: BLE001
        return {}


def gpu_proc_mib(pids: list[int]) -> float | None:
    """Sum of the dedicated GPU memory of these processes (Windows performance counters)."""
    if not pids:
        return None
    paths = ",".join(f"'\\GPU Process Memory(pid_{p}_*)\\Dedicated Usage'" for p in pids)
    ps = f"(Get-Counter {paths} -ErrorAction SilentlyContinue).CounterSamples | Measure-Object CookedValue -Sum | % Sum"
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                             timeout=15).stdout.strip()
        return round(float(out) / 2**20, 1) if out else None
    except Exception:  # noqa: BLE001
        return None


def hardware() -> dict:
    g = gpu()
    used, total = ram_mib() if IS_WIN else (None, None)
    cpu = platform.processor()
    try:
        cpu = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor).Name"],
                             capture_output=True, text=True, timeout=15).stdout.strip() or cpu
    except Exception:  # noqa: BLE001
        pass
    return {"gpu": g.get("name"), "vram_total_mib": g.get("vram_total_mib"), "driver": g.get("driver"),
            "cpu": cpu, "cpu_threads": os.cpu_count(), "ram_total_mib": round(total) if total else None,
            "os": platform.platform()}


class Sampler:
    """Background sampler: one row per `every` seconds into `sink(row)`. The phase can change while it runs."""

    def __init__(self, sink, pids_fn=lambda: [os.getpid()], every: float = 2.0):
        self.sink, self.pids_fn, self.every = sink, pids_fn, every
        self.phase, self.streams = "idle", None
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._loop, daemon=True)

    def start(self):
        self._t.start()
        return self

    def stop(self):
        self._stop.set()
        self._t.join(30)

    def _loop(self):
        prev = _system_times() if IS_WIN else None
        while not self._stop.wait(self.every):
            cpu = None
            if IS_WIN:
                cur = _system_times()
                idle, kern, user = (c - p for c, p in zip(cur, prev))
                prev = cur
                busy = kern + user - idle
                cpu = round(100 * busy / (kern + user), 1) if kern + user else None
            g = gpu()
            used, _ = ram_mib() if IS_WIN else (None, None)
            pids = self.pids_fn()
            row = {"phase": self.phase, "streams": self.streams, "vram_used_mib": g.get("vram_used_mib"),
                   "vram_proc_mib": gpu_proc_mib(pids), "gpu_util": g.get("gpu_util"), "cpu_pct": cpu,
                   "ram_used_mib": round(used, 1) if used else None,
                   "proc_rss_mib": round(sum(filter(None, (rss_mib(None if p == os.getpid() else p) for p in pids))), 1)}
            try:
                self.sink(row)
            except Exception:  # noqa: BLE001  (a failed sample must never stop the benchmark)
                pass
            time.sleep(0)
