"""What the portal can see and do on one machine from afar, beyond the app's own screens.

    metrics()        CPU / RAM / disk / GPU load and temperatures, sent with every heartbeat
    fetch(...)       download a model or file from a link into the right ComfyUI folder (a setup task)
    agent(prompt)    the owner's request in plain words, carried out by this machine's own AI (Claude Code or
                     Codex) with permission to run commands here; its steps stream into a setup task's log

Only the owner can ask (the database lets only them write a machine's inbox); everything runs as a setup task,
so the machine shows as "installing" and takes no new video meanwhile.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import config

# ------------------------------------------------------------------ starting with Windows, out of sight
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def background() -> bool:
    """Started by Windows at sign-in (or relaunched by an update) rather than by a double-click."""
    import sys

    return "--background" in sys.argv


def ensure_autostart() -> None:
    """A packaged worker starts with Windows, hidden: it takes its work from the portal, nobody needs its window."""
    import sys

    if not (getattr(sys, "frozen", False) and config.IS_WINDOWS and (config.get("worker_locked") or config.get("autostart"))):
        return   # (a sync-only machine is used by hand, unless the owner asked it to start with Windows: Cài đặt)
    try:
        import winreg

        want = f'"{sys.executable}" --background'
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            try:
                cur = winreg.QueryValueEx(k, "VideoFactory")[0]
            except OSError:
                cur = ""
            if cur != want:  # (the app folder may have moved)
                winreg.SetValueEx(k, "VideoFactory", 0, winreg.REG_SZ, want)
                audit("task", "Đặt Video Factory tự chạy ngầm khi bật máy", "done")
    except Exception:  # noqa: BLE001
        pass


def set_autostart(on: bool) -> None:
    """The owner's switch (Cài đặt → Tự chạy khi bật máy): on writes the Run entry, off removes it, except on a portal
    worker, which always starts with Windows."""
    import sys

    if on:
        ensure_autostart()
        return
    if not (getattr(sys, "frozen", False) and config.IS_WINDOWS) or config.get("worker_locked"):
        return
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, "VideoFactory")
            audit("task", "Bỏ tự chạy Video Factory khi bật máy", "done")
    except OSError:
        pass


def already_running_box(port: int) -> bool:
    """The exe was opened while the worker already runs in the background: say so in a Windows dialog, and open
    the machine's page only if asked. Returns True when it handled it (False: no dialog here, let the caller open)."""
    if not config.IS_WINDOWS:
        return False
    try:
        import ctypes
        import webbrowser

        hide_console()
        ans = ctypes.windll.user32.MessageBoxW(
            0, "Video Factory worker đang chạy ngầm trên máy này và nhận việc từ portal.\n\nMở trang trạng thái của máy?",
            "Video Factory — Worker đang chạy", 0x4 | 0x40 | 0x40000)  # Yes/No, information icon, on top
        if ans == 6:  # Yes
            webbrowser.open(f"http://127.0.0.1:{port}")
        return True
    except Exception:  # noqa: BLE001
        return False


def hide_console() -> None:
    if not config.IS_WINDOWS:
        return
    try:
        import ctypes

        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 0)  # SW_HIDE
    except Exception:  # noqa: BLE001
        pass


def stay_awake() -> None:
    """A machine that makes videos must not fall asleep by itself (Windows puts an idle laptop to sleep after a
    while, even mid-render, and the portal then sees it as gone). Asked for as long as the app runs; the screen
    may still turn off. Closing a laptop's lid follows its own setting in Windows."""
    if not config.IS_WINDOWS:
        return
    try:
        import ctypes

        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    except Exception:  # noqa: BLE001
        pass


def no_quick_edit() -> None:
    """Windows freezes a console program while text is being selected in its window ("Select" in the title bar):
    one click in the black window and every thread that writes a line waits, the heartbeat included, until Esc
    or Enter. A worker then looks dead and has to be killed. Selecting in this window is turned off."""
    if not config.IS_WINDOWS:
        return
    try:
        import ctypes

        k = ctypes.windll.kernel32
        h = k.GetStdHandle(-10)  # STD_INPUT_HANDLE
        mode = ctypes.c_uint32()
        if h and k.GetConsoleMode(h, ctypes.byref(mode)):
            k.SetConsoleMode(h, (mode.value & ~0x0040) | 0x0080)  # off: ENABLE_QUICK_EDIT_MODE; on: ENABLE_EXTENDED_FLAGS
    except Exception:  # noqa: BLE001
        pass


# ------------------------------------------------------------------ what happened on this machine
# Every command from the portal, every install / download / AI task (start and end), every video taken from
# the server: kept here (data/audit.jsonl, last 500) and the newest ones copied to the server for the portal.
AUDIT_KEEP = 500
_audit_rev = {"n": 0}
_recent: dict = {}


def _audit_file() -> Path:
    return config.DATA / "audit.jsonl"


def audit(kind: str, text: str, status: str = "", by: str = "") -> None:
    """kind: command | task | video. by: "portal" for what the owner asked from afar."""
    sig = (kind, str(text)[:300], status)
    if _recent.get(sig, 0) > time.time() - 1800 and by != "portal":
        return  # the same thing again within half an hour (a check that repeats by itself): once is enough
    _recent[sig] = time.time()
    try:
        f = _audit_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": int(time.time() * 1000), "kind": kind, "text": str(text)[:300], "status": status, "by": by}, ensure_ascii=False) + "\n")
        _audit_rev["n"] += 1
        if _audit_rev["n"] % 50 == 0:  # keep the file short
            lines = f.read_text(encoding="utf-8").splitlines()[-AUDIT_KEEP:]
            f.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except Exception:  # noqa: BLE001 - the log must never break what it records
        pass


def audit_tail(n: int = 50) -> list[dict]:
    try:
        lines = _audit_file().read_text(encoding="utf-8").splitlines()[-n:]
    except OSError:
        return []
    out = []
    for line in reversed(lines):
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def activity() -> dict:
    """What this machine is doing now and did lately, for its own screen."""
    from . import db, jobs
    from .setup import tasks

    vids = [v for v in db.list_videos() if v["status"] in ("queued", "running", "uploading")]
    now_ = set(jobs.busy())
    return {
        "videos": [{"id": v["id"], "title": v.get("title") or v.get("topic") or "(AI tự chọn chủ đề)", "status": v["status"], "stage": v.get("stage") or "",
                    "progress": round(float(v.get("progress") or 0), 2), "now": v["id"] in now_, "hub": bool(v["meta"].get("hub"))} for v in sorted(vids, key=lambda x: x["id"])],
        "tasks": [{"title": t["title"], "status": t["status"], "started": t["started"], "last": (t["log"] or [""])[-1][:200]} for t in tasks.all_tasks()],
        "audit": audit_tail(40),
        "m": metrics(),
    }


# ------------------------------------------------------------------ live load
_gpu_cache: dict = {"at": 0.0, "rows": []}


def _gpus() -> list[dict]:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return []
    if time.time() - _gpu_cache["at"] < 10:
        return _gpu_cache["rows"]
    rows = []
    try:
        out = subprocess.run([exe, "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw,fan.speed", "--format=csv,noheader,nounits"],
                             stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10).stdout
        for line in out.strip().splitlines():
            p = [x.strip() for x in line.split(",")]
            num = lambda s: float(s) if re.fullmatch(r"[\d.]+", s or "") else None  # noqa: E731 - "[N/A]" on some cards
            rows.append({"name": p[0], "util": num(p[1]), "mem_used_gb": round((num(p[2]) or 0) / 1024, 1), "mem_total_gb": round((num(p[3]) or 0) / 1024, 1),
                         "temp": num(p[4]), "power_w": num(p[5]), "fan": num(p[6]) if len(p) > 6 else None})
    except Exception:  # noqa: BLE001
        rows = []
    _gpu_cache.update(at=time.time(), rows=rows)
    return rows


def snapshot() -> dict:
    """This machine's numbers now, for a page that shows them (the home page's machines board): the graphics cards (load,
    temperature, memory), processor load, memory and disk. Nothing counted (metrics() adds the heartbeat's power)."""
    out: dict = {"gpus": _gpus()}
    try:
        d = shutil.disk_usage(config.DATA)
        out.update(disk_free_gb=round(d.free / 1e9, 1), disk_total_gb=round(d.total / 1e9, 1))
    except Exception:  # noqa: BLE001
        pass
    try:
        import psutil

        out["cpu"] = psutil.cpu_percent(interval=0.2)
        vm = psutil.virtual_memory()
        out.update(ram_used_gb=round((vm.total - vm.available) / 1e9, 1), ram_total_gb=round(vm.total / 1e9, 1))
        temps = getattr(psutil, "sensors_temperatures", lambda: {})() or {}
        cpu_t = [t.current for k, v in temps.items() if k in ("coretemp", "k10temp", "cpu_thermal", "zenpower") for t in v if t.current]
        if cpu_t:
            out["cpu_temp"] = round(max(cpu_t))
    except Exception:  # noqa: BLE001
        out.setdefault("ram_total_gb", None)
    return out


def metrics() -> dict:
    """{cpu, ram_used_gb, ram_total_gb, disk_free_gb, disk_total_gb, cpu_temp, gpus: [...]} - whatever this machine can tell."""
    out: dict = {"gpus": _gpus()}
    try:
        d = shutil.disk_usage(config.DATA)
        out.update(disk_free_gb=round(d.free / 1e9, 1), disk_total_gb=round(d.total / 1e9, 1))
    except Exception:  # noqa: BLE001
        pass
    try:
        import psutil

        out["cpu"] = psutil.cpu_percent(interval=None)  # since the last call (the heartbeat, 30 s ago)
        vm = psutil.virtual_memory()
        out.update(ram_used_gb=round((vm.total - vm.available) / 1e9, 1), ram_total_gb=round(vm.total / 1e9, 1))
        temps = getattr(psutil, "sensors_temperatures", lambda: {})() or {}  # Linux; Windows does not tell without admin tools
        cpu_t = [t.current for k, v in temps.items() if k in ("coretemp", "k10temp", "cpu_thermal", "zenpower") for t in v if t.current]
        if cpu_t:
            out["cpu_temp"] = round(max(cpu_t))
        io = psutil.net_io_counters()  # how much the machine is sending / receiving right now (since the last beat)
        t, last = time.time(), _net.get("io")
        if last and t > last[0]:
            out["net_down_mbps"] = round(max(0, io.bytes_recv - last[1]) * 8 / 1e6 / (t - last[0]), 2)
            out["net_up_mbps"] = round(max(0, io.bytes_sent - last[2]) * 8 / 1e6 / (t - last[0]), 2)
        _net["io"] = (t, io.bytes_recv, io.bytes_sent)
    except Exception:  # noqa: BLE001 - psutil missing: the rest still goes
        pass
    out.update(network())
    out.update(power())
    out.update(energy(out))
    return out


# ------------------------------------------------------------------ electricity used (an estimate)
# The graphics card reports its own draw (nvidia-smi); the rest of the machine does not, so it is estimated: a base for
# the board, memory, disk and screen, plus the processor by its load. Counted between two heartbeats and kept in
# data/energy.json, by day and by month (the machine's local time).
BASE_W, CPU_W = 25.0, 45.0
_en: dict = {}


def energy(m: dict) -> dict:
    import datetime as _dt

    gpu_w = sum(float(g.get("power_w") or 0) for g in (m.get("gpus") or []))
    watts = gpu_w + BASE_W + CPU_W * float(m.get("cpu") or 0) / 100
    f = config.DATA / "energy.json"
    if not _en:
        try:
            _en.update(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    now = time.time()
    day, month = _dt.datetime.now().strftime("%Y-%m-%d"), _dt.datetime.now().strftime("%Y-%m")
    last = float(_en.get("at") or 0)
    if last and 0 < now - last < 600:   # a gap longer than ten minutes (the app was closed) is not counted
        wh = (float(_en.get("w") or watts) + watts) / 2 * (now - last) / 3600
        _en["total_wh"] = float(_en.get("total_wh") or 0) + wh
        _en["month_wh"] = (float(_en.get("month_wh") or 0) if _en.get("month") == month else 0) + wh
        _en["day_wh"] = (float(_en.get("day_wh") or 0) if _en.get("day") == day else 0) + wh
    else:
        if _en.get("month") != month:
            _en["month_wh"] = 0.0
        if _en.get("day") != day:
            _en["day_wh"] = 0.0
    _en.update(at=now, w=watts, day=day, month=month)
    try:
        f.write_text(json.dumps(_en), encoding="utf-8")
    except OSError:
        pass
    return {"power_w": round(watts), "gpu_w": round(gpu_w), "kwh_day": round(float(_en.get("day_wh") or 0) / 1000, 3),
            "kwh_month": round(float(_en.get("month_wh") or 0) / 1000, 3), "kwh_total": round(float(_en.get("total_wh") or 0) / 1000, 1)}


# ------------------------------------------------------------------ battery, mains, and when Windows would put it to sleep
_pw: dict = {}


def _sleep_after() -> tuple:
    """(on mains, on battery) seconds of no use before Windows sleeps (0 = never), from the power plan; read at most every 10 min."""
    if time.time() - _pw.get("at", 0) < 600:
        return _pw.get("v", (None, None))
    v = (None, None)
    try:
        import re
        import subprocess

        r = subprocess.run(["powercfg", "/q", "SCHEME_CURRENT", "SUB_SLEEP", "STANDBYIDLE"], capture_output=True, text=True, timeout=10,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        hexes = re.findall(r":\s*0x([0-9a-fA-F]+)\s*$", r.stdout or "", re.M)
        if len(hexes) >= 2:   # the last two are the plan's own values: on mains, then on battery (labels are in the system's language)
            v = (int(hexes[-2], 16), int(hexes[-1], 16))
    except Exception:  # noqa: BLE001
        pass
    _pw.update(at=time.time(), v=v)
    return v


def _idle_s() -> float | None:
    """Seconds since the last key press or mouse move on this machine."""
    try:
        import ctypes

        class LII(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
        li = LII(); li.cbSize = ctypes.sizeof(LII)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
            return max(0.0, (ctypes.windll.kernel32.GetTickCount() - li.dwTime) / 1000)
    except Exception:  # noqa: BLE001
        pass
    return None


def power() -> dict:
    """{battery_pct, plugged, battery_left_s, sleep_s, idle_s, awake_hold}: a laptop's battery and whether it is on mains,
    how long Windows lets it sit unused before sleeping (for the source it is on now), how long it has been unused, and
    whether this app is holding it awake (it is, while it runs: see stay_awake)."""
    out: dict = {}
    if not config.IS_WINDOWS:
        return out
    plugged = None
    try:
        import psutil

        b = psutil.sensors_battery()
        if b is not None:
            plugged = bool(b.power_plugged)
            out.update(battery_pct=round(b.percent), plugged=plugged)
            if not plugged and b.secsleft not in (None, psutil.POWER_TIME_UNLIMITED, psutil.POWER_TIME_UNKNOWN) and b.secsleft > 0:
                out["battery_left_s"] = int(b.secsleft)
    except Exception:  # noqa: BLE001
        pass
    ac, dc = _sleep_after()
    t = dc if plugged is False else ac
    if t is not None:
        out["sleep_s"] = t
    idle = _idle_s()
    if idle is not None:
        out["idle_s"] = int(idle)
    out["awake_hold"] = True   # SetThreadExecutionState(ES_SYSTEM_REQUIRED) since the app started: no sleep from idling
    return out


# ------------------------------------------------------------------ where the machine is and how fast its line is
_net: dict = {}
NET_EVERY = 6 * 3600  # the public address and a real speed test, at most this often (a test moves ~35 MB)


def _lan_ip() -> str:
    import socket

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))  # no packet is sent: only picks the interface that reaches the internet
            return s.getsockname()[0]
    except OSError:
        return ""


def _geo() -> dict:
    for url, pick in (("https://ipinfo.io/json", lambda d: (d.get("ip"), d.get("city"), d.get("region"), d.get("country"), d.get("org"))),
                      ("https://ipapi.co/json/", lambda d: (d.get("ip"), d.get("city"), d.get("region"), d.get("country_name"), d.get("org")))):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "video-factory-worker", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=10) as r:
                ip, city, region, country, org = pick(json.loads(r.read()))
            if ip:
                return {"public_ip": ip, "location": ", ".join(x for x in (city, region, country) if x), "isp": org or ""}
        except Exception:  # noqa: BLE001 - try the next service
            continue
    return {}


def _speed() -> dict:
    """Download ~25 MB and upload ~10 MB to Cloudflare's speed test; Mbit/s each way and the round trip."""
    out, ua = {}, {"User-Agent": "Mozilla/5.0 (video-factory worker)"}  # the endpoint refuses requests without one
    get = lambda url: urllib.request.urlopen(urllib.request.Request(url, headers=ua), timeout=60)  # noqa: E731
    try:
        t = time.time()
        get("https://speed.cloudflare.com/__down?bytes=0").read()
        out["ping_ms"] = round((time.time() - t) * 1000)
        t, n = time.time(), 0
        with get("https://speed.cloudflare.com/__down?bytes=25000000") as r:
            while chunk := r.read(1 << 16):
                n += len(chunk)
        out["down_mbps"] = round(n * 8 / 1e6 / max(time.time() - t, 0.01), 1)
        body = os.urandom(10_000_000)
        t = time.time()
        urllib.request.urlopen(urllib.request.Request("https://speed.cloudflare.com/__up", data=body, method="POST", headers={**ua, "Content-Type": "application/octet-stream"}), timeout=60).read()
        out["up_mbps"] = round(len(body) * 8 / 1e6 / max(time.time() - t, 0.01), 1)
    except Exception:  # noqa: BLE001 - offline or blocked: keep what was measured
        pass
    return out


def _measure() -> None:
    try:
        found = {"lan_ip": _lan_ip(), **_geo()}
        found.update({f"speed_{k}": v for k, v in _speed().items()})
        _net["info"] = {**_net.get("info", {}), **{k: v for k, v in found.items() if v}, "net_at": int(time.time() * 1000)}
    finally:
        _net["busy"] = False


def network(force: bool = False) -> dict:
    """{lan_ip, public_ip, location, isp, speed_down_mbps, speed_up_mbps, speed_ping_ms, net_at}: measured in the
    background, at most every NET_EVERY seconds (or when asked)."""
    due = force or time.time() - _net.get("checked", 0) > NET_EVERY
    if due and not _net.get("busy"):
        _net["busy"], _net["checked"] = True, time.time()
        threading.Thread(target=_measure, daemon=True, name="net-check").start()
    return dict(_net.get("info", {}))


# ------------------------------------------------------------------ a model or file from a link
FOLDERS = ("checkpoints", "diffusion_models", "unet", "loras", "vae", "text_encoders", "clip", "clip_vision", "upscale_models", "controlnet", "embeddings", "workflows")


def fetch(url: str, folder: str, name: str = "") -> dict:
    """Download url into ComfyUI's models/<folder> (or the app's workflows folder). Returns the task."""
    from .setup import comfy, tasks

    url = str(url or "").strip()
    if not re.match(r"https?://", url):
        raise ValueError("Link phải bắt đầu bằng http:// hoặc https://")
    if folder not in FOLDERS:
        raise ValueError("Thư mục không hợp lệ.")
    name = Path(str(name or "").strip() or urllib.parse.unquote(urllib.parse.urlparse(url).path.rsplit("/", 1)[-1])).name
    name = re.sub(r"[^\w.\-+]", "_", name)
    if not name or name.startswith("."):
        raise ValueError("Không đoán được tên file: điền tên file.")
    dest = (config.WORKFLOWS if folder == "workflows" else comfy.models_dir() / folder) / name
    headers = {}
    if "huggingface.co" in url and config.get("hf_token"):
        headers["Authorization"] = f"Bearer {config.get('hf_token')}"
    return tasks.start(f"fetch_{name}", f"Tải {name} về {folder}", lambda log: tasks.download(url, dest, log, headers))


# ------------------------------------------------------------------ the owner's request, done by this machine's AI
AGENT_TIMEOUT = 60 * 60


def _context() -> str:
    from .setup import comfy, system

    facts = system.machine_facts()
    return (
        "You are the setup assistant running ON a Windows/Linux worker machine of a video-production app (Video Factory). "
        "The owner sends you a request from the web portal; carry it out on this machine, then say briefly in Vietnamese what you did.\n"
        f"Machine: {json.dumps(facts, ensure_ascii=False)}\n"
        f"App folder: {config.ROOT}\nApp data folder: {config.DATA}\nTools folder: {config.TOOLS}\n"
        f"ComfyUI folder: {config.comfy_dir()} (models in {comfy.models_dir()}, its Python: {comfy.python_exe() or 'not installed yet'})\n"
        f"App workflows folder: {config.WORKFLOWS}\n"
        "Rules: work only inside these folders unless the request says otherwise; never touch the app's settings.json pairing values "
        "(cloud_*), never print or send API keys or tokens; prefer resumable downloads; do not reboot the machine. "
        "If something needs the owner (a licence to accept, a login in a browser), stop and say exactly what they must do."
    )


def agent(prompt: str) -> dict:
    """Start the owner's request as a setup task carried out by Claude Code (or Codex). Returns the task."""
    from . import llm
    from .setup import tasks

    prompt = str(prompt or "").strip()
    if len(prompt) < 5:
        raise ValueError("Viết yêu cầu cho AI trên máy.")
    claude, codex = llm._exe("claude"), llm._exe("codex")
    if not claude and not codex:
        raise RuntimeError("Máy chưa có Claude Code hay Codex. Cài Claude Code ở trang Model & công cụ trước.")

    def work(log) -> None:
        full = f"{_context()}\n\nOWNER'S REQUEST:\n{prompt}"
        if claude:
            cmd = [claude, "-p", "--output-format", "stream-json", "--verbose", "--permission-mode", "bypassPermissions", "--no-session-persistence"]
            who = "Claude Code"
        else:
            cmd = [codex, "exec", "--skip-git-repo-check", "--dangerously-bypass-approvals-and-sandbox", "-"]
            who = "Codex"
        env, after = llm._cli_env(who)
        log(f"AI trên máy ({who}) bắt đầu: {prompt[:200]}")
        p = subprocess.Popen(cmd, cwd=str(config.ROOT), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                             env=env or dict(os.environ), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            p.stdin.write(full)
            p.stdin.close()
            start = time.time()
            for line in p.stdout:
                if time.time() - start > AGENT_TIMEOUT:
                    p.kill()
                    raise RuntimeError(f"Quá {AGENT_TIMEOUT // 60} phút, đã dừng.")
                line = line.strip()
                if not line:
                    continue
                if who == "Claude Code":
                    shown = _step(line)
                    if shown:  # tool results and bookkeeping lines are left out of the log
                        log(shown)
                else:
                    log(line[:300])
            if p.wait() != 0:
                raise RuntimeError(f"{who} dừng với mã {p.returncode}")
        finally:
            after()

    return tasks.start("agent", f"AI trên máy: {prompt[:60]}", work)


def _step(line: str) -> str:
    """One line of Claude Code's stream as something readable in the task log."""
    try:
        m = json.loads(line)
    except ValueError:
        return line[:300]
    if m.get("type") == "assistant":
        parts = []
        for c in (m.get("message") or {}).get("content") or []:
            if c.get("type") == "text" and c.get("text", "").strip():
                parts.append(c["text"].strip()[:600])
            elif c.get("type") == "tool_use":
                i = c.get("input") or {}
                parts.append(f"→ {c.get('name')}: " + str(i.get("command") or i.get("file_path") or i.get("url") or i.get("pattern") or "")[:200])
        return "\n".join(parts)
    if m.get("type") == "result":
        return f"== Xong: {str(m.get('result') or m.get('subtype') or '')[:800]}"
    return ""
