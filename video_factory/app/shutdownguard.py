"""Windows: someone choosing Shut down or Restart while a video is being made sees why first.

While a video is being made (or uploaded), the app answers Windows' "may the session end?" with no and gives its
reason, so Windows shows its own screen: "Video Factory đang làm video..." with Cancel and "Shut down anyway". The
person can still shut down; they are only told first. A machine shut down by mistake in the middle of a video
(02/12/2026: from the Start menu, half-way through the pictures) lost hours.

Sleep from the Start menu cannot be refused by an application on Windows; the app already keeps the machine from
falling asleep by itself while it runs (remote.py, SetThreadExecutionState).
"""

from __future__ import annotations

import sys
import threading

WM_QUERYENDSESSION = 0x0011
WM_ENDSESSION = 0x0016

_started = False
_keep: list = []  # the window procedure must outlive the window


def _busy() -> str:
    """Why shutting down now would hurt ("" = it would not)."""
    try:
        from . import db, jobs

        vid = jobs.working()
        if vid:
            v = db.get_video(vid) or {}
            name = (v.get("title") or v.get("topic") or "").strip()
            return f"Video Factory đang làm video{f' “{name[:60]}”' if name else ''}. Tắt máy bây giờ sẽ dừng video giữa chừng."
        if any(v["status"] == "uploading" for v in db.list_videos()):
            return "Video Factory đang đăng video lên YouTube. Tắt máy bây giờ sẽ làm hỏng lượt đăng."
    except Exception:  # noqa: BLE001 - never stand in the way because of an error of its own
        return ""
    return ""


def _run() -> None:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.DefWindowProcW.restype = LRESULT
    user32.ShutdownBlockReasonCreate.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
    user32.ShutdownBlockReasonDestroy.argtypes = [wintypes.HWND]

    def proc(hwnd, msg, wparam, lparam):
        if msg == WM_QUERYENDSESSION:
            why = _busy()
            if why:
                user32.ShutdownBlockReasonCreate(hwnd, why)
                return 0  # not now: Windows shows the reason, with "Shut down anyway"
            user32.ShutdownBlockReasonDestroy(hwnd)
            return 1
        if msg == WM_ENDSESSION:
            user32.ShutdownBlockReasonDestroy(hwnd)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    wndproc = WNDPROC(proc)
    _keep.append(wndproc)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]

    hinst = kernel32.GetModuleHandleW(None)
    wc = WNDCLASSW(lpfnWndProc=wndproc, hInstance=hinst, lpszClassName="VideoFactoryShutdownGuard")
    if not user32.RegisterClassW(ctypes.byref(wc)):
        return
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int,
                                       ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
    # a hidden top-level window (a message-only one is not asked about shutdown)
    hwnd = user32.CreateWindowExW(0, "VideoFactoryShutdownGuard", "Video Factory", 0, 0, 0, 0, 0, None, None, hinst, None)
    if not hwnd:
        return
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))


def start() -> None:
    global _started
    if _started or sys.platform != "win32":
        return
    _started = True
    threading.Thread(target=_run, daemon=True, name="shutdown-guard").start()
