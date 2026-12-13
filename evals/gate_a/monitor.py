"""Samples GPU, CPU and RAM once a second while models run (Windows and NVIDIA only)."""

import ctypes
import statistics
import subprocess
import threading


class _Memory(ctypes.Structure):
    _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
        (n, ctypes.c_ulonglong) for n in ("total", "free", "pt", "pf", "vt", "vf", "ve")
    ]


def _ram_gb() -> tuple[float, float]:
    status = _Memory(length=ctypes.sizeof(_Memory))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return (status.total - status.free) / 2**30, status.free / 2**30


def _cpu_times() -> tuple[int, int]:
    idle, kernel, user = (ctypes.c_ulonglong() for _ in range(3))
    ctypes.windll.kernel32.GetSystemTimes(*(ctypes.byref(t) for t in (idle, kernel, user)))
    return idle.value, kernel.value + user.value  # kernel time includes idle time


class Monitor:
    def __enter__(self):
        self._stop = threading.Event()
        self._rows: list[tuple[float, ...]] = []
        self._thread = threading.Thread(target=self._sample, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *_):
        self._stop.set()
        self._thread.join()

    def _sample(self) -> None:
        before = _cpu_times()
        query = "--query-gpu=utilization.gpu,memory.used,temperature.gpu,power.draw"
        while not self._stop.wait(1):
            out = subprocess.run(
                ["nvidia-smi", query, "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
            ).stdout
            now = _cpu_times()
            cpu = 100 * (1 - (now[0] - before[0]) / max(1, now[1] - before[1]))
            before = now
            try:
                gpu = [float(x) for x in out.split(",")]
            except ValueError:
                continue
            self._rows.append((*gpu, cpu, *_ram_gb()))

    def summary(self) -> dict[str, dict[str, float]]:
        names = ["gpu_percent", "vram_mib", "gpu_c", "gpu_w", "cpu_percent", "ram_used_gb"]
        names.append("ram_free_gb")
        return {
            name: {
                "min": round(min(column), 1),
                "median": round(statistics.median(column), 1),
                "max": round(max(column), 1),
            }
            for name, column in zip(names, zip(*self._rows, strict=True), strict=False)
        }
