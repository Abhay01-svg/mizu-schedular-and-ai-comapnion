from __future__ import annotations

import ctypes
import os
import re
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any


_IS_WINDOWS = os.name == "nt"
_KERNEL32 = ctypes.windll.kernel32 if _IS_WINDOWS else None
_USER32 = ctypes.windll.user32 if _IS_WINDOWS else None
_PSAPI = ctypes.windll.psapi if _IS_WINDOWS else None


class _MemoryStatusEx(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


class _SystemPowerStatus(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_byte),
        ("BatteryFlag", ctypes.c_byte),
        ("BatteryLifePercent", ctypes.c_byte),
        ("SystemStatusFlag", ctypes.c_byte),
        ("BatteryLifeTime", wintypes.DWORD),
        ("BatteryFullLifeTime", wintypes.DWORD),
    ]


class _ProcessEntry32(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


class _ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def _windows_available() -> bool:
    return _IS_WINDOWS and _KERNEL32 is not None and _PSAPI is not None


def _configure_windows_functions() -> None:
    if not _windows_available():
        return

    _KERNEL32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(_MemoryStatusEx)]
    _KERNEL32.GlobalMemoryStatusEx.restype = wintypes.BOOL
    _KERNEL32.GetSystemPowerStatus.argtypes = [ctypes.POINTER(_SystemPowerStatus)]
    _KERNEL32.GetSystemPowerStatus.restype = wintypes.BOOL
    _KERNEL32.GetSystemTimes.argtypes = [
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
    ]
    _KERNEL32.GetSystemTimes.restype = wintypes.BOOL
    _KERNEL32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _KERNEL32.OpenProcess.restype = wintypes.HANDLE
    _KERNEL32.CloseHandle.argtypes = [wintypes.HANDLE]
    _KERNEL32.CloseHandle.restype = wintypes.BOOL
    _KERNEL32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _KERNEL32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _KERNEL32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessEntry32)]
    _KERNEL32.Process32FirstW.restype = wintypes.BOOL
    _KERNEL32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessEntry32)]
    _KERNEL32.Process32NextW.restype = wintypes.BOOL
    _KERNEL32.GetCurrentProcessId.restype = wintypes.DWORD
    _KERNEL32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    _KERNEL32.QueryFullProcessImageNameW.restype = wintypes.BOOL

    _PSAPI.GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(_ProcessMemoryCounters),
        wintypes.DWORD,
    ]
    _PSAPI.GetProcessMemoryInfo.restype = wintypes.BOOL

    _USER32.GetForegroundWindow.restype = wintypes.HWND
    _USER32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _USER32.GetWindowTextW.restype = ctypes.c_int
    _USER32.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    ]
    _USER32.GetWindowThreadProcessId.restype = wintypes.DWORD


_configure_windows_functions()


def _bytes_to_mib(value: int) -> float:
    return round(value / (1024 * 1024), 1)


def get_memory_status() -> dict[str, Any]:
    if not _windows_available():
        return {"available": False, "error": "Windows system status unavailable."}

    status = _MemoryStatusEx()
    status.dwLength = ctypes.sizeof(status)
    if not _KERNEL32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return {"available": False, "error": "Could not read Windows memory status."}

    return {
        "available": True,
        "total_mib": _bytes_to_mib(status.ullTotalPhys),
        "available_mib": _bytes_to_mib(status.ullAvailPhys),
        "used_percent": int(status.dwMemoryLoad),
    }


def get_battery_status() -> dict[str, Any]:
    if not _windows_available():
        return {"available": False, "error": "Windows battery status unavailable."}

    status = _SystemPowerStatus()
    if not _KERNEL32.GetSystemPowerStatus(ctypes.byref(status)):
        return {"available": False, "error": "Could not read battery status."}

    ac_online = status.ACLineStatus == 1
    percent = None if status.BatteryLifePercent == 255 else int(status.BatteryLifePercent)
    remaining_seconds = None if status.BatteryLifeTime == 0xFFFFFFFF else int(status.BatteryLifeTime)
    return {
        "available": True,
        "ac_online": ac_online,
        "percent": percent,
        "remaining_seconds": remaining_seconds,
    }


def _filetime_value(filetime: wintypes.FILETIME) -> int:
    return int(filetime.dwLowDateTime) | (int(filetime.dwHighDateTime) << 32)


def get_cpu_usage(sample_seconds: float = 0.2) -> dict[str, Any]:
    if not _windows_available():
        return {"available": False, "error": "Windows CPU status unavailable."}

    idle1 = wintypes.FILETIME()
    kernel1 = wintypes.FILETIME()
    user1 = wintypes.FILETIME()
    idle2 = wintypes.FILETIME()
    kernel2 = wintypes.FILETIME()
    user2 = wintypes.FILETIME()

    if not _KERNEL32.GetSystemTimes(ctypes.byref(idle1), ctypes.byref(kernel1), ctypes.byref(user1)):
        return {"available": False, "error": "Could not read CPU times."}
    time.sleep(max(0.05, min(0.5, sample_seconds)))
    if not _KERNEL32.GetSystemTimes(ctypes.byref(idle2), ctypes.byref(kernel2), ctypes.byref(user2)):
        return {"available": False, "error": "Could not read CPU times."}

    idle_delta = _filetime_value(idle2) - _filetime_value(idle1)
    kernel_delta = _filetime_value(kernel2) - _filetime_value(kernel1)
    user_delta = _filetime_value(user2) - _filetime_value(user1)
    total_delta = max(1, kernel_delta + user_delta)
    used_percent = round(max(0.0, min(100.0, 100.0 * (1.0 - idle_delta / total_delta))), 1)
    return {"available": True, "used_percent": used_percent}


def _process_memory(pid: int) -> int:
    if not _windows_available() or pid <= 0:
        return 0

    process_query = 0x0400
    vm_read = 0x0010
    handle = _KERNEL32.OpenProcess(process_query | vm_read, False, pid)
    if not handle:
        return 0
    try:
        counters = _ProcessMemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        if _PSAPI.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            return int(counters.WorkingSetSize)
    finally:
        _KERNEL32.CloseHandle(handle)
    return 0


def get_process_list() -> list[dict[str, Any]]:
    if not _windows_available():
        return []

    snapshot = _KERNEL32.CreateToolhelp32Snapshot(0x00000002, 0)
    invalid_handle = ctypes.c_void_p(-1).value
    if snapshot == invalid_handle or not snapshot:
        return []

    processes: list[dict[str, Any]] = []
    entry = _ProcessEntry32()
    entry.dwSize = ctypes.sizeof(entry)
    try:
        if not _KERNEL32.Process32FirstW(snapshot, ctypes.byref(entry)):
            return processes
        while True:
            pid = int(entry.th32ProcessID)
            name = entry.szExeFile.strip() or f"PID {pid}"
            processes.append({"pid": pid, "name": name})
            if not _KERNEL32.Process32NextW(snapshot, ctypes.byref(entry)):
                break
    finally:
        _KERNEL32.CloseHandle(snapshot)
    return processes


def get_process_snapshot() -> list[dict[str, Any]]:
    processes = get_process_list()
    return [
        {
            "pid": process["pid"],
            "name": process["name"],
            "memory_mib": _bytes_to_mib(_process_memory(process["pid"])),
        }
        for process in processes
    ]


def get_top_memory_processes(limit: int = 5) -> list[dict[str, Any]]:
    processes = get_process_snapshot()
    return sorted(processes, key=lambda item: item["memory_mib"], reverse=True)[:max(1, limit)]


def get_foreground_app() -> dict[str, Any]:
    if not _windows_available():
        return {"available": False, "error": "Windows foreground app unavailable."}

    hwnd = _USER32.GetForegroundWindow()
    if not hwnd:
        return {"available": False, "error": "No foreground window detected."}

    title_buffer = ctypes.create_unicode_buffer(512)
    _USER32.GetWindowTextW(hwnd, title_buffer, len(title_buffer))
    pid = wintypes.DWORD()
    _USER32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))

    process_name = _process_name(int(pid.value))

    return {
        "available": True,
        "title": title_buffer.value.strip() or "Unknown window",
        "process": process_name or f"PID {pid.value}",
        "pid": int(pid.value),
    }


def _process_name(pid: int) -> str:
    if not _windows_available() or pid <= 0:
        return ""
    handle = _KERNEL32.OpenProcess(0x1000, False, pid)
    if not handle:
        return ""
    try:
        buffer = ctypes.create_unicode_buffer(260)
        size = wintypes.DWORD(len(buffer))
        if _KERNEL32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return Path(buffer.value).name
    finally:
        _KERNEL32.CloseHandle(handle)
    return ""


def get_mizu_memory() -> dict[str, Any]:
    pid = int(_KERNEL32.GetCurrentProcessId()) if _windows_available() else os.getpid()
    memory_bytes = _process_memory(pid)
    if memory_bytes <= 0:
        return {"available": False, "error": "Could not read Mizu memory usage."}
    return {"available": True, "working_set_mib": _bytes_to_mib(memory_bytes)}


def _format_remaining(seconds: int | None) -> str:
    if seconds is None:
        return "remaining time unavailable"
    hours, remainder = divmod(seconds, 3600)
    minutes = remainder // 60
    if hours:
        return f"about {hours}h {minutes}m remaining"
    return f"about {minutes}m remaining"


def try_local_system_status(text: str) -> str | None:
    """Return a local Windows system answer without any API/network call."""
    low = re.sub(r"[!?.,]+$", "", (text or "").lower()).strip()
    if not low:
        return None

    mizu = any(p in low for p in ("mizu ram", "mizu memory", "mizu ka ram", "mizu usage"))
    if mizu:
        data = get_mizu_memory()
        if not data["available"]:
            return data["error"]
        return f"Mizu is using {data['working_set_mib']} MB working-set RAM."

    battery = any(p in low for p in (
        "battery", "charge", "charging", "battery life", "power status",
    ))
    if battery:
        data = get_battery_status()
        if not data["available"]:
            return data["error"]
        if data["percent"] is None:
            return "Battery percentage is unavailable. " + ("AC is connected." if data["ac_online"] else "AC is not connected.")
        state = "charging" if data["ac_online"] else "discharging"
        return f"Battery is {data['percent']}% and {state}. {_format_remaining(data['remaining_seconds'])}."

    top_ram = any(p in low for p in (
        "top ram", "most ram", "highest ram", "heavy app", "memory heavy",
        "sabse jyada ram", "ram use kar raha",
    ))
    if top_ram:
        processes = get_top_memory_processes(5)
        if not processes:
            return "Could not read running process memory."
        details = ", ".join(f"{p['name']} ({p['memory_mib']} MB)" for p in processes)
        return "Highest RAM users: " + details + "."

    ram = any(p in low for p in (
        "ram", "memory", "system memory", "available memory", "ram usage",
    ))
    if ram:
        data = get_memory_status()
        if not data["available"]:
            return data["error"]
        return (
            f"System RAM is {data['used_percent']}% used. "
            f"{data['available_mib']} MB is available out of {data['total_mib']} MB."
        )

    cpu = any(p in low for p in ("cpu", "processor", "cpu usage"))
    if cpu:
        data = get_cpu_usage()
        if not data["available"]:
            return data["error"]
        return f"System CPU usage is {data['used_percent']}%."

    foreground = any(p in low for p in (
        "active app", "foreground app", "current app", "active window",
        "abhi konsa app", "kaunsa app active", "which app is active",
    ))
    if foreground:
        data = get_foreground_app()
        if not data["available"]:
            return data["error"]
        return f"Active app: {data['process']}. Window: {data['title']}."

    running = any(p in low for p in (
        "running apps", "background apps", "background me", "what is running",
        "chal rahe apps", "active processes",
    ))
    if running:
        processes = get_process_list()
        if not processes:
            return "Could not read running processes."
        names = sorted({p["name"] for p in processes}, key=str.lower)
        preview = ", ".join(names[:12])
        suffix = f" and {len(names) - 12} more" if len(names) > 12 else ""
        return f"Running apps/processes: {preview}{suffix}."

    if low in ("system status", "status", "desktop status"):
        memory = get_memory_status()
        battery = get_battery_status()
        cpu = get_cpu_usage()
        parts = []
        if memory["available"]:
            parts.append(f"RAM {memory['used_percent']}% used")
        if battery["available"] and battery["percent"] is not None:
            parts.append(f"battery {battery['percent']}% {'charging' if battery['ac_online'] else 'discharging'}")
        if cpu["available"]:
            parts.append(f"CPU {cpu['used_percent']}%")
        return "; ".join(parts) + "." if parts else "System status unavailable."

    return None
