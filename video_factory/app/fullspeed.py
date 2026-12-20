"""The app's programs run at full speed on Windows, never parked on the efficiency cores.

Windows 11 treats a program with no window of its own as background work and runs it under EcoQoS: on a hybrid CPU
(the 4090 laptop's i9-14900HX, 8 performance + 16 efficiency cores) it is kept on the efficiency cores at low clocks.
The app runs windowless (pythonw), so every FFmpeg, VoxCPM, ComfyUI-side or browser it started was throttled: one
scene's 10-second clip took 22 s there against 9 s on the 1660's i7-10700, and 1.6 s once out of EcoQoS (measured
2026-12-20, when JP #133 rendered at half the 1660's speed on the 4090 and VoxCPM2 read a line in 38 s).

The setting is per process and not inherited: each program the app starts is opted out as it starts (Popen), and a
watch opts out the programs those start in turn (the browser HyperFrames opens, its FFmpeg, a worker's children).
"""
from __future__ import annotations

import subprocess
import sys
import threading
import time

_done: set[int] = set()
_installed = False


def _api():
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class State(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]

    k32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k32.SetProcessInformation.restype = wintypes.BOOL
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    return ctypes, k32, State


_API = None


def opt_out(handle) -> bool:
    """This process runs at full speed (PROCESS_POWER_THROTTLING_EXECUTION_SPEED controlled, and off)."""
    global _API
    if sys.platform != "win32":
        return False
    try:
        _API = _API or _api()
        ctypes, k32, State = _API
        s = State(1, 1, 0)
        return bool(k32.SetProcessInformation(handle, 4, ctypes.byref(s), ctypes.sizeof(s)))   # 4: ProcessPowerThrottling
    except Exception:  # noqa: BLE001 - an older Windows: nothing to do
        return False


def opt_out_pid(pid: int) -> bool:
    global _API
    if sys.platform != "win32" or pid in _done:
        return False
    try:
        _API = _API or _api()
        _, k32, _ = _API
        h = k32.OpenProcess(0x0200, False, int(pid))   # PROCESS_SET_INFORMATION
        if not h:
            return False
        try:
            ok = opt_out(h)
        finally:
            k32.CloseHandle(h)
        if ok:
            _done.add(pid)
        return ok
    except Exception:  # noqa: BLE001
        return False


def _watch(every: float = 2.0) -> None:
    try:
        import psutil
    except ImportError:
        return
    me = psutil.Process()
    while True:
        try:
            kids = me.children(recursive=True)
            alive = {k.pid for k in kids}
            for k in kids:
                if k.pid not in _done:
                    opt_out_pid(k.pid)
            _done.intersection_update(alive)
        except Exception:  # noqa: BLE001 - a program that ended between the list and the call
            pass
        time.sleep(every)


def install() -> None:
    """Called once at start: every program started from here on runs at full speed."""
    global _installed
    if _installed or sys.platform != "win32":
        return
    _installed = True
    original = subprocess.Popen._execute_child

    def _execute_child(self, *a, **k):
        original(self, *a, **k)
        try:
            if opt_out(int(self._handle)):
                _done.add(self.pid)
        except Exception:  # noqa: BLE001
            pass

    subprocess.Popen._execute_child = _execute_child
    threading.Thread(target=_watch, daemon=True, name="fullspeed").start()
