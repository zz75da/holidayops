"""Host memory guard for heavy runs (benchmark): stop before Windows runs out of commit.

Same limits as ``tasks.ps1 mem``: free RAM >= 2 GB and commit <= 80 % of the commit limit.
Uses the Win32 ``GlobalMemoryStatusEx`` call through ctypes (no extra dependency); on other
systems it reports nothing and never blocks.
"""

import ctypes
import sys
from dataclasses import dataclass

MIN_FREE_GB = 2.0
MAX_COMMIT_SHARE = 0.80


class MemoryLimitError(RuntimeError):
    """A safety limit was crossed: the run must stop."""


@dataclass(frozen=True)
class MemorySnapshot:
    free_ram_gb: float
    total_ram_gb: float
    commit_used_gb: float
    commit_limit_gb: float

    @property
    def commit_share(self) -> float:
        return self.commit_used_gb / self.commit_limit_gb if self.commit_limit_gb else 0.0

    def problems(self) -> list[str]:
        issues = []
        if self.free_ram_gb < MIN_FREE_GB:
            issues.append(f"free RAM {self.free_ram_gb:.1f} GB < {MIN_FREE_GB} GB")
        if self.commit_share > MAX_COMMIT_SHARE:
            issues.append(f"commit {self.commit_share:.0%} > {MAX_COMMIT_SHARE:.0%} of the limit")
        return issues

    def text(self) -> str:
        return (
            f"RAM {self.free_ram_gb:.1f}/{self.total_ram_gb:.1f} GB free, "
            f"commit {self.commit_used_gb:.1f}/{self.commit_limit_gb:.1f} GB "
            f"({self.commit_share:.0%})"
        )


class _MemoryStatusEx(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def snapshot() -> MemorySnapshot | None:
    if sys.platform != "win32":  # pragma: no cover - CI runs on Linux
        return None
    status = _MemoryStatusEx()
    status.dwLength = ctypes.sizeof(_MemoryStatusEx)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return None
    gb = 1024**3
    return MemorySnapshot(
        free_ram_gb=status.ullAvailPhys / gb,
        total_ram_gb=status.ullTotalPhys / gb,
        commit_used_gb=(status.ullTotalPageFile - status.ullAvailPageFile) / gb,
        commit_limit_gb=status.ullTotalPageFile / gb,
    )


def check(reading: MemorySnapshot | None) -> None:
    if reading is not None and (issues := reading.problems()):
        raise MemoryLimitError("; ".join(issues) + ". Run `.\\tasks.ps1 mem` to see who uses it.")
