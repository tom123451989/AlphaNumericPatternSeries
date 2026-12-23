"""
Cross-platform live hardware telemetry sampler (CPU, RAM, GPU, Disk usage & temperatures)
with zero mandatory external dependencies and graceful fallbacks (--% / --°C).
"""

import ctypes
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from typing import Dict, Optional, Tuple


@dataclass
class HardwareSnapshot:
    cpu_pct: Optional[int] = None
    cpu_temp_c: Optional[int] = None
    ram_pct: Optional[int] = None
    ram_used_gb: float = 0.0
    ram_total_gb: float = 0.0
    ram_temp_c: Optional[int] = None
    gpu_pct: Optional[int] = None
    gpu_temp_c: Optional[int] = None
    hdd_pct: Optional[int] = None
    hdd_temp_c: Optional[int] = None

    @staticmethod
    def _fmt_pct(val: Optional[int]) -> str:
        return f"{val}%" if val is not None else "--%"

    @staticmethod
    def _fmt_temp(val: Optional[int]) -> str:
        return f"{val}°C" if val is not None else "--°C"

    def format_pill_text(self) -> str:
        """Render exact pill text: 'CPU 33% 47°C • RAM 73% --°C • GPU 5% 49°C • HDD 3% 33°C'."""
        return (
            f"CPU {self._fmt_pct(self.cpu_pct)} {self._fmt_temp(self.cpu_temp_c)}  •  "
            f"RAM {self._fmt_pct(self.ram_pct)} {self._fmt_temp(self.ram_temp_c)}  •  "
            f"GPU {self._fmt_pct(self.gpu_pct)} {self._fmt_temp(self.gpu_temp_c)}  •  "
            f"HDD {self._fmt_pct(self.hdd_pct)} {self._fmt_temp(self.hdd_temp_c)}"
        )

    def format_tooltip(self) -> str:
        ram_detail = (
            f"{self.ram_used_gb:.1f} / {self.ram_total_gb:.1f} GB ({self.ram_pct}%)"
            if self.ram_total_gb > 0
            else self._fmt_pct(self.ram_pct)
        )
        return (
            "Live System Hardware Telemetry\n"
            f"• CPU: {self._fmt_pct(self.cpu_pct)} load | Temp: {self._fmt_temp(self.cpu_temp_c)}\n"
            f"• RAM: {ram_detail} | Temp: {self._fmt_temp(self.ram_temp_c)}\n"
            f"• GPU: {self._fmt_pct(self.gpu_pct)} load | Temp: {self._fmt_temp(self.gpu_temp_c)}\n"
            f"• HDD/SSD: {self._fmt_pct(self.hdd_pct)} active | Temp: {self._fmt_temp(self.hdd_temp_c)}"
        )


class _Win32PdhSampler:
    """Persistent lightweight PDH query wrapper for Disk %, GPU Engine %, and ACPI Thermal Zone."""

    def __init__(self) -> None:
        self._available = False
        self._hq = None
        self._pdh = None
        self._counters: Dict[str, object] = {}
        self._FMT_DOUBLE = 0x00000200
        self._NO_MORE_DATA = 0x800007D2

        if sys.platform != "win32":
            return
        try:
            from ctypes import wintypes

            pdh = ctypes.windll.pdh
            HQUERY = wintypes.HANDLE
            HCOUNTER = wintypes.HANDLE

            pdh.PdhOpenQueryW.argtypes = [wintypes.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(HQUERY)]
            pdh.PdhOpenQueryW.restype = ctypes.c_long
            pdh.PdhAddCounterW.argtypes = [HQUERY, wintypes.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(HCOUNTER)]
            pdh.PdhAddCounterW.restype = ctypes.c_long
            pdh.PdhCollectQueryData.argtypes = [HQUERY]
            pdh.PdhCollectQueryData.restype = ctypes.c_long
            pdh.PdhCloseQuery.argtypes = [HQUERY]

            class PDH_FMT_COUNTERVALUE(ctypes.Structure):
                class _U(ctypes.Union):
                    _fields_ = [
                        ("longValue", ctypes.c_long),
                        ("doubleValue", ctypes.c_double),
                        ("largeValue", ctypes.c_int64),
                    ]

                _anonymous_ = ("u",)
                _fields_ = [("CStatus", wintypes.DWORD), ("u", _U)]

            class PDH_FMT_COUNTERVALUE_ITEM_W(ctypes.Structure):
                _fields_ = [("szName", wintypes.LPWSTR), ("FmtValue", PDH_FMT_COUNTERVALUE)]

            self._VAL_STRUCT = PDH_FMT_COUNTERVALUE
            self._ITEM_STRUCT = PDH_FMT_COUNTERVALUE_ITEM_W

            pdh.PdhGetFormattedCounterValue.argtypes = [
                HCOUNTER,
                ctypes.c_ulong,
                ctypes.POINTER(ctypes.c_ulong),
                ctypes.POINTER(PDH_FMT_COUNTERVALUE),
            ]
            pdh.PdhGetFormattedCounterValue.restype = ctypes.c_long
            pdh.PdhGetFormattedCounterArrayW.argtypes = [
                HCOUNTER,
                ctypes.c_ulong,
                ctypes.POINTER(ctypes.c_ulong),
                ctypes.POINTER(ctypes.c_ulong),
                ctypes.c_void_p,
            ]
            pdh.PdhGetFormattedCounterArrayW.restype = ctypes.c_long

            hq = HQUERY()
            if pdh.PdhOpenQueryW(None, 0, ctypes.byref(hq)) != 0:
                return

            specs = {
                "disk": r"\PhysicalDisk(_Total)\% Disk Time",
                "gpu": r"\GPU Engine(*engtype_3D)\Utilization Percentage",
                "temp": r"\Thermal Zone Information(*)\Temperature",
            }
            for key, path in specs.items():
                hc = HCOUNTER()
                if pdh.PdhAddCounterW(hq, path, 0, ctypes.byref(hc)) == 0:
                    self._counters[key] = hc

            if self._counters:
                pdh.PdhCollectQueryData(hq)
                self._pdh = pdh
                self._hq = hq
                self._available = True
            else:
                pdh.PdhCloseQuery(hq)
        except Exception:
            self._available = False

    def collect(self) -> Tuple[Optional[int], Optional[int], Optional[int]]:
        """Return (gpu_pct, disk_pct, thermal_zone_celsius)."""
        if not self._available or self._pdh is None or self._hq is None:
            return None, None, None
        try:
            rc = self._pdh.PdhCollectQueryData(self._hq)
            if rc != 0:
                return None, None, None

            disk_pct: Optional[int] = None
            gpu_pct: Optional[int] = None
            temp_c: Optional[int] = None

            if "disk" in self._counters:
                val = self._VAL_STRUCT()
                if (
                    self._pdh.PdhGetFormattedCounterValue(
                        self._counters["disk"], self._FMT_DOUBLE, None, ctypes.byref(val)
                    )
                    == 0
                ):
                    disk_pct = max(0, min(100, int(round(val.doubleValue))))

            if "gpu" in self._counters:
                vals = self._read_array(self._counters["gpu"])
                if vals:
                    gpu_pct = max(0, min(100, int(round(sum(vals)))))

            if "temp" in self._counters:
                vals = self._read_array(self._counters["temp"])
                celsius_list = []
                for v in vals:
                    # Windows Thermal Zone Temperature is reported in Kelvin (or tenths of Kelvin if > 2000)
                    c = (v / 10.0 - 273.15) if v > 1500 else (v - 273.15 if v > 200 else v)
                    if 5.0 <= c <= 125.0:
                        celsius_list.append(c)
                if celsius_list:
                    temp_c = int(round(max(celsius_list)))

            return gpu_pct, disk_pct, temp_c
        except Exception:
            return None, None, None

    def _read_array(self, h_counter: object) -> list:
        bsz = ctypes.c_ulong(0)
        cnt = ctypes.c_ulong(0)
        r = self._pdh.PdhGetFormattedCounterArrayW(
            h_counter, self._FMT_DOUBLE, ctypes.byref(bsz), ctypes.byref(cnt), None
        )
        if (r & 0xFFFFFFFF) != self._NO_MORE_DATA or bsz.value == 0:
            return []
        buf = (ctypes.c_byte * bsz.value)()
        r2 = self._pdh.PdhGetFormattedCounterArrayW(
            h_counter, self._FMT_DOUBLE, ctypes.byref(bsz), ctypes.byref(cnt), ctypes.byref(buf)
        )
        if r2 != 0:
            return []
        items = ctypes.cast(buf, ctypes.POINTER(self._ITEM_STRUCT))
        return [float(items[i].FmtValue.doubleValue) for i in range(cnt.value)]

    def close(self) -> None:
        if self._available and self._pdh is not None and self._hq is not None:
            try:
                self._pdh.PdhCloseQuery(self._hq)
            except Exception:
                pass
            self._hq = None
            self._available = False


class HardwareMonitor:
    """
    Stateful non-blocking hardware telemetry sampler.
    Uses Win32 kernel32/pdh APIs on Windows, /proc + /sys on Linux, and vm_stat on macOS,
    plus nvidia-smi when an NVIDIA driver CLI is present.
    """

    def __init__(self) -> None:
        self._prev_cpu: Optional[Tuple[int, int]] = None  # (idle, total)
        self._prev_disk_bytes: Optional[int] = None
        self._nvidia_smi = shutil.which("nvidia-smi")
        self._pdh = _Win32PdhSampler() if sys.platform == "win32" else None

    def close(self) -> None:
        if self._pdh is not None:
            self._pdh.close()

    def sample(self) -> HardwareSnapshot:
        snap = HardwareSnapshot()
        snap.cpu_pct = self._sample_cpu_pct()
        snap.ram_pct, snap.ram_used_gb, snap.ram_total_gb = self._sample_ram()

        if sys.platform == "win32":
            gpu_pdh, disk_pdh, temp_pdh = self._pdh.collect() if self._pdh else (None, None, None)
            snap.gpu_pct = gpu_pdh
            snap.hdd_pct = disk_pdh
            snap.cpu_temp_c = temp_pdh
        elif sys.platform.startswith("linux"):
            snap.cpu_temp_c, snap.hdd_temp_c = self._sample_linux_temps()
            snap.hdd_pct = self._sample_linux_disk_pct()

        if self._nvidia_smi:
            nv_pct, nv_temp = self._sample_nvidia_smi()
            if nv_pct is not None:
                snap.gpu_pct = nv_pct
            if nv_temp is not None:
                snap.gpu_temp_c = nv_temp

        return snap

    def _sample_cpu_pct(self) -> Optional[int]:
        try:
            if sys.platform == "win32":
                from ctypes import wintypes

                idle, kern, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
                if not ctypes.windll.kernel32.GetSystemTimes(
                    ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user)
                ):
                    return None
                idle_t = (idle.dwHighDateTime << 32) | idle.dwLowDateTime
                tot_t = ((kern.dwHighDateTime << 32) | kern.dwLowDateTime) + (
                    (user.dwHighDateTime << 32) | user.dwLowDateTime
                )
                if self._prev_cpu is None:
                    self._prev_cpu = (idle_t, tot_t)
                    return 0
                prev_idle, prev_tot = self._prev_cpu
                self._prev_cpu = (idle_t, tot_t)
                d_tot = tot_t - prev_tot
                d_idle = idle_t - prev_idle
                if d_tot <= 0:
                    return 0
                return max(0, min(100, int(round(((d_tot - d_idle) / d_tot) * 100.0))))

            if sys.platform.startswith("linux") and os.path.isfile("/proc/stat"):
                with open("/proc/stat", "r", encoding="utf-8") as f:
                    parts = [int(x) for x in f.readline().split()[1:9]]
                idle_t = parts[3] + (parts[4] if len(parts) > 4 else 0)
                tot_t = sum(parts)
                if self._prev_cpu is None:
                    self._prev_cpu = (idle_t, tot_t)
                    return 0
                prev_idle, prev_tot = self._prev_cpu
                self._prev_cpu = (idle_t, tot_t)
                d_tot = tot_t - prev_tot
                d_idle = idle_t - prev_idle
                return max(0, min(100, int(round(((d_tot - d_idle) / d_tot) * 100.0)))) if d_tot > 0 else 0

            if hasattr(os, "getloadavg"):
                load1 = os.getloadavg()[0]
                cores = max(1, os.cpu_count() or 1)
                return max(0, min(100, int(round((load1 / cores) * 100.0))))
        except Exception:
            pass
        return None

    def _sample_ram(self) -> Tuple[Optional[int], float, float]:
        try:
            if sys.platform == "win32":
                from ctypes import wintypes

                class MEMORYSTATUSEX(ctypes.Structure):
                    _fields_ = [
                        ("dwLength", wintypes.DWORD),
                        ("dwMemoryLoad", wintypes.DWORD),
                        ("ullTotalPhys", ctypes.c_uint64),
                        ("ullAvailPhys", ctypes.c_uint64),
                        ("ullTotalPageFile", ctypes.c_uint64),
                        ("ullAvailPageFile", ctypes.c_uint64),
                        ("ullTotalVirtual", ctypes.c_uint64),
                        ("ullAvailVirtual", ctypes.c_uint64),
                        ("ullAvailExtendedVirtual", ctypes.c_uint64),
                    ]

                ms = MEMORYSTATUSEX()
                ms.dwLength = ctypes.sizeof(ms)
                if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
                    tot_gb = ms.ullTotalPhys / (1024 ** 3)
                    used_gb = (ms.ullTotalPhys - ms.ullAvailPhys) / (1024 ** 3)
                    return int(ms.dwMemoryLoad), used_gb, tot_gb

            if sys.platform.startswith("linux") and os.path.isfile("/proc/meminfo"):
                info: Dict[str, int] = {}
                with open("/proc/meminfo", "r", encoding="utf-8") as f:
                    for line in f:
                        k, rest = line.split(":", 1)
                        info[k] = int(rest.strip().split()[0])
                tot_kb = info.get("MemTotal", 0)
                avail_kb = info.get("MemAvailable", info.get("MemFree", 0))
                if tot_kb > 0:
                    used_kb = max(0, tot_kb - avail_kb)
                    return (
                        max(0, min(100, int(round((used_kb / tot_kb) * 100.0)))),
                        used_kb / (1024 ** 2),
                        tot_kb / (1024 ** 2),
                    )
        except Exception:
            pass
        return None, 0.0, 0.0

    def _sample_nvidia_smi(self) -> Tuple[Optional[int], Optional[int]]:
        try:
            creationflags = 0x08000000 if sys.platform == "win32" else 0
            out = subprocess.check_output(
                [
                    self._nvidia_smi,
                    "--query-gpu=utilization.gpu,temperature.gpu",
                    "--format=csv,noheader,nounits",
                ],
                timeout=1.5,
                text=True,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
            )
            first_line = (out or "").strip().splitlines()[0]
            pct_s, tmp_s = [x.strip() for x in first_line.split(",")[:2]]
            gpu_pct = int(float(pct_s)) if pct_s.replace(".", "", 1).isdigit() else None
            gpu_tmp = int(float(tmp_s)) if tmp_s.replace(".", "", 1).isdigit() else None
            return gpu_pct, gpu_tmp
        except (FileNotFoundError, OSError, subprocess.CalledProcessError, IndexError):
            # Disable repeated probing when CLI is absent, mocked, or returns no GPU
            self._nvidia_smi = None
            return None, None
        except Exception:
            return None, None

    @staticmethod
    def _sample_linux_temps() -> Tuple[Optional[int], Optional[int]]:
        cpu_temp: Optional[int] = None
        hdd_temp: Optional[int] = None
        try:
            t_root = "/sys/class/thermal"
            if os.path.isdir(t_root):
                for name in sorted(os.listdir(t_root)):
                    if not name.startswith("thermal_zone"):
                        continue
                    tfile = os.path.join(t_root, name, "temp")
                    if os.path.isfile(tfile):
                        with open(tfile, "r", encoding="utf-8") as f:
                            val = int(f.read().strip())
                        c = val // 1000 if val > 1000 else val
                        if 5 <= c <= 125:
                            cpu_temp = c
                            break
        except Exception:
            pass
        return cpu_temp, hdd_temp

    def _sample_linux_disk_pct(self) -> Optional[int]:
        try:
            if not os.path.isfile("/proc/diskstats"):
                return None
            total_io_ms = 0
            with open("/proc/diskstats", "r", encoding="utf-8") as f:
                for line in f:
                    cols = line.split()
                    if len(cols) >= 13 and not cols[2].startswith("loop"):
                        total_io_ms += int(cols[12])
            if self._prev_disk_bytes is None:
                self._prev_disk_bytes = total_io_ms
                return 0
            delta_ms = max(0, total_io_ms - self._prev_disk_bytes)
            self._prev_disk_bytes = total_io_ms
            return max(0, min(100, int(round(min(100.0, delta_ms / 20.0)))))
        except Exception:
            return None
