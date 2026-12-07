"""The owner's machines find each other. No machine is the centre: each has its own queue, channels and keys, and is
found by the others on the owner's Tailscale network while it is on (the owner, 2026-12-07: "mỗi máy là peer độc lập,
có hàng đợi riêng, các máy chỉ có thể nhờ nhau nếu máy kia online"). Nothing goes through a hub.

  card()     what this machine says about itself to another (GET /api/peer): name, version, busy or not, lends or not
  scan()     the machines around that run the app, each with its card and whether it may draw for this one now
  helpers()  their ComfyUIs, for images.helpers ("Dùng máy phụ")
"""
from __future__ import annotations

import json
import socket
import ssl
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from . import config, tailnet

PORT = tailnet.APP_PORT
_mem: dict = {"at": 0.0, "list": []}


def card() -> dict:
    from . import jobs, updater

    name = str(config.get("cloud_worker_name") or "").strip() or socket.gethostname()
    try:
        comfy = int(str(config.get("comfy_url") or "").rsplit(":", 1)[-1].strip("/") or 8188)
    except ValueError:
        comfy = 8188
    return {"app": "video-factory", "name": name, "version": updater.version(), "working": int(jobs.working() or 0),
            "lend": bool(config.get("lend_gpu")) and not config.rented(), "comfy": comfy, "commands": bool(config.get("peer_commands"))}


def _get(url: str, timeout: float = 4) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=timeout, context=ssl.create_default_context()) as r:
        return json.loads(r.read(200_000))


def _look(p: dict) -> dict | None:
    url = f"https://{p['dns']}:{PORT}"
    try:
        c = _get(f"{url}/api/peer")
    except Exception:  # noqa: BLE001 - no app there (a phone, a Mac), or it is closed
        return None
    if not isinstance(c, dict) or c.get("app") != "video-factory":
        return None
    why = "không cho mượn card" if not c.get("lend") else "đang làm video của nó" if c.get("working") else ""
    return {"name": str(c.get("name") or p["host"]), "host": p["host"], "url": url, "ip": p["ip"], "version": str(c.get("version") or ""),
            "commands": bool(c.get("commands", True)),
            "working": int(c.get("working") or 0), "lend": bool(c.get("lend")), "free": not why, "why": why,
            "comfy_url": f"http://{p['ip']}:{int(c.get('comfy') or 8188)}"}


def scan(force: bool = False) -> list[dict]:
    """The owner's other machines that are on and run the app (looked at most every 30 s)."""
    if force or time.time() - _mem["at"] > 30:
        around = tailnet.around()
        with ThreadPoolExecutor(max_workers=8) as ex:
            _mem["list"] = [c for c in ex.map(_look, around) if c] if around else []
        _mem["at"] = time.time()
    return list(_mem["list"])


def helpers() -> list[str]:
    """The ComfyUIs of the machines around that may draw for this one now ("Dùng máy phụ" on, pictures ticked)."""
    if not (config.get("helpers_on") and config.get("help_images")):
        return []
    return [p["comfy_url"] for p in scan() if p["free"]]


def _post(url: str, body: dict, headers: dict, timeout: float = 30) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r:
            return json.loads(r.read(500_000) or b"{}")
    except urllib.error.HTTPError as e:
        try:
            why = json.loads(e.read()).get("detail")
        except Exception:  # noqa: BLE001
            why = ""
        raise ValueError(str(why or f"Máy kia trả lời lỗi {e.code}.")) from None


def tell(url: str, prompt: str) -> dict:
    """Send a request to the AI on another of the owner's machines (it runs commands there: download a missing model,
    repair a broken file...). Only a machine found around, and only when it takes commands. Returns its task."""
    prompt = str(prompt or "").strip()
    peer = next((p for p in scan() if p["url"] == str(url or "").rstrip("/")), None)
    if not peer:
        raise ValueError("Không thấy máy này trong các máy xung quanh. Bấm Tìm lại rồi thử lại.")
    if not prompt:
        raise ValueError("Viết yêu cầu trước.")
    return _post(f"{peer['url']}/api/system/agent", {"prompt": prompt}, {"X-VF-Peer": card()["name"].encode("ascii", "replace").decode()})


def refused(method: str, path: str, headers) -> bool:
    """Another machine's request that changes something here, while this machine takes no commands ("Nhận lệnh từ máy
    khác" off). It is still found and seen (GET), and the owner's own browser is never another machine."""
    return bool(headers.get("x-vf-peer")) and method not in ("GET", "HEAD", "OPTIONS") and not config.get("peer_commands")
