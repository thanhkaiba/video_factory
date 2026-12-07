"""This machine on the owner's Tailscale network: joined with an auth key the owner types in the portal (Máy → the
machine → Tailscale). The owner's machines then reach each other directly (a ComfyUI helper by its address, no
picture through Firebase). The key is used once here and kept nowhere: not in settings, not in a log, not in an
answer or an error."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess

_KEY = re.compile(r"^tskey-[A-Za-z0-9_-]{8,200}$")
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def exe() -> str:
    """tailscale's command on this machine ("" = not installed)."""
    for p in (os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Tailscale", "tailscale.exe"), shutil.which("tailscale") or ""):
        if p and os.path.exists(p):
            return p
    return ""


def _run(cmd: list[str], timeout: float) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=_NO_WINDOW, encoding="utf-8", errors="replace")


def status() -> dict:
    """{installed, online, ip, name}: is this machine on the Tailscale network, and under which address."""
    t = exe()
    if not t:
        return {"installed": False, "online": False, "ip": "", "name": ""}
    ip, name, on = "", "", False
    try:
        ip = (_run([t, "ip", "-4"], 15).stdout or "").strip().splitlines()[0].strip()
    except Exception:  # noqa: BLE001 - not signed in: no address
        ip = ""
    try:
        st = json.loads(_run([t, "status", "--json"], 15).stdout or "{}")
        on = st.get("BackendState") == "Running"
        name = str((st.get("Self") or {}).get("DNSName") or "").rstrip(".")
    except Exception:  # noqa: BLE001
        pass
    return {"installed": True, "online": bool(on and ip), "ip": ip if on else "", "name": name}


def join(key: str) -> dict:
    """Sign this machine in to the owner's Tailscale network with `key` (installed first, with winget, when it has
    none). Returns status(). ValueError says why not - never with the key in it."""
    key = str(key or "").strip()
    if not _KEY.match(key):
        raise ValueError("Đây không phải khoá Tailscale (khoá bắt đầu bằng tskey-, tạo ở trang quản trị Tailscale → Settings → Keys).")
    if not exe():
        _run(["winget", "install", "--id", "Tailscale.Tailscale", "-e", "--silent", "--accept-package-agreements", "--accept-source-agreements"], 600)
        if not exe():
            raise ValueError("Chưa cài được Tailscale trên máy này (winget không cài được). Cài tay rồi thử lại.")
    try:
        r = _run([exe(), "up", f"--auth-key={key}", "--unattended"], 120)
    except subprocess.TimeoutExpired:
        raise ValueError("Tailscale không trả lời sau 2 phút. Kiểm tra mạng của máy rồi thử lại.") from None
    if r.returncode != 0:
        why = " ".join(f"{r.stderr or ''} {r.stdout or ''}".split()).replace(key, "(khoá)")[:300]
        raise ValueError(f"Tailscale từ chối: {why or 'không rõ lý do'}")
    return status()


def around() -> list[dict]:
    """The other devices of the owner's Tailscale network that are on now: [{host, dns, ip, os}]. [] without Tailscale."""
    t = exe()
    if not t:
        return []
    try:
        st = json.loads(_run([t, "status", "--json"], 15).stdout or "{}")
    except Exception:  # noqa: BLE001
        return []
    out = []
    for p in (st.get("Peer") or {}).values():
        if not p.get("Online"):
            continue
        ip = next((a for a in p.get("TailscaleIPs") or [] if "." in a), "")
        dns = str(p.get("DNSName") or "").rstrip(".")
        if ip and dns:
            out.append({"host": str(p.get("HostName") or dns.split(".")[0]), "dns": dns, "ip": ip, "os": str(p.get("OS") or "")})
    return out


APP_PORT = 8765   # where every machine's app is found on the tailnet, whatever port it runs on locally


def share(app_port: int, comfy_port: int = 8188) -> None:
    """Open this machine's app page and its ComfyUI to the owner's Tailscale network, and to nothing else (tailscale
    serve: no firewall rule, nothing on the internet). The other machines find this one and may draw on it; the owner
    opens its page from any of his devices. Asked again at every start: it costs nothing when already set."""
    t = exe()
    if not t:
        return
    for args in (["serve", "--bg", f"--https={APP_PORT}", f"http://127.0.0.1:{app_port}"],
                 ["serve", "--bg", "--tcp", str(comfy_port), f"tcp://127.0.0.1:{comfy_port}"]):
        try:
            _run([t, *args], 30)
        except Exception:  # noqa: BLE001 - not signed in, or serve not allowed: the machine works alone
            pass
