from __future__ import annotations

import ctypes
import platform
from dataclasses import dataclass


class SystemInfoError(RuntimeError):
    pass


@dataclass
class SystemInfo:
    os: str
    os_version: str
    machine: str
    processor: str
    cpu_percent: float
    ram_total_gb: float
    ram_available_gb: float

    def to_text(self) -> str:
        return (
            f"OS: {self.os} {self.os_version} ({self.machine})\n"
            f"Processor: {self.processor}\n"
            f"CPU usage: {self.cpu_percent:.1f}%\n"
            f"RAM: {self.ram_available_gb:.2f} GB available / {self.ram_total_gb:.2f} GB total"
        )


class SystemInfoAutomation:
    def get_basic_info(self) -> SystemInfo:
        try:
            import psutil  # type: ignore
        except Exception:
            return self._basic_info_without_psutil()
        try:
            vm = psutil.virtual_memory()
            return SystemInfo(
                os=platform.system(),
                os_version=platform.version(),
                machine=platform.machine(),
                processor=platform.processor() or platform.uname().processor,
                cpu_percent=float(psutil.cpu_percent(interval=0.1)),
                ram_total_gb=round(vm.total / (1024 ** 3), 2),
                ram_available_gb=round(vm.available / (1024 ** 3), 2),
            )
        except Exception as e:
            raise SystemInfoError(f"Failed to read system information: {e}") from e

    def _basic_info_without_psutil(self) -> SystemInfo:
        class MEMORYSTATUSEX(ctypes.Structure):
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

        try:
            mem = MEMORYSTATUSEX()
            mem.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem))
            if not ok:
                raise SystemInfoError("Failed to query memory information.")
            uname = platform.uname()
            return SystemInfo(
                os=platform.system(),
                os_version=platform.version(),
                machine=platform.machine(),
                processor=platform.processor() or uname.processor,
                cpu_percent=0.0,
                ram_total_gb=round(mem.ullTotalPhys / (1024 ** 3), 2),
                ram_available_gb=round(mem.ullAvailPhys / (1024 ** 3), 2),
            )
        except SystemInfoError:
            raise
        except Exception as e:
            raise SystemInfoError(f"Failed to read system information: {e}") from e
