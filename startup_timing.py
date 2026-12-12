"""Measure process creation to the first ready frontend, including onefile extraction."""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import sys
import time


def startup_seconds():
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return None
    onefile = Path(getattr(sys, "_MEIPASS", "")).name.startswith("_MEI")
    pid = os.getppid() if onefile else os.getpid()
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    kernel.GetProcessTimes.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        created, exited, system, user = (wintypes.FILETIME() for _ in range(4))
        if not kernel.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(system), ctypes.byref(user)):
            raise ctypes.WinError(ctypes.get_last_error())
        ticks = (created.dwHighDateTime << 32) | created.dwLowDateTime
        return (time.time_ns() - (ticks - 116444736000000000) * 100) / 1_000_000_000
    finally:
        kernel.CloseHandle(handle)
