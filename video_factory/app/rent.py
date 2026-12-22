""""GPU thuê": the GPU work of a batch runs on a GPU rented by the hour (Vast.ai first, RunPod as the fallback), then
the machine is destroyed (never only stopped: a stopped machine still bills its disk). This machine keeps the scripts (Claude), the edit and render (ffmpeg) and the
uploads; the rented one runs gpubox (ComfyUI on 127.0.0.1 behind vf-gpu, port 8000) and keeps nothing.

  ensure()    a machine up and ready (rented if none): its models pulled from R2, ComfyUI answering. Every ComfyUI call
              then goes to <base>/comfy with the rental's token (http.set_auth), VoxCPM2 / MMAudio / Whisper to vf-gpu
  destroy()   the machine deleted (always, in finally blocks and when the queue has no more GPU work)
  reattach()  at start: the machine recorded in data/rent.json (base, token) is taken up again when it still answers
              (this PC lost power or the app was closed mid-batch: the machine went on with its work)
  cleanup()   machines of ours (named vf-gpu-...) that are not the recorded one, deleted
  idle_check  called by the queue: no video wants the GPU for a few minutes -> destroy

The app closed while videos still wait leaves the machine running: it finishes what it was given, copies every result
to R2 (app/r2.py) and deletes itself once it has nothing left to do and nobody asked anything for gpu_idle_minutes,
or after gpu_max_hours whatever happens (vf-gpu's own watch). Nothing here reads or writes Firebase: the mode is
refused while the portal (cloud) is on.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time

from . import config, http

PREFIX = "vf-gpu-"
STATE = config.DATA / "rent.json"        # the machine rented now: its address and token (to take it up again after a crash)
HISTORY = config.DATA / "rent_log.jsonl"  # every rental: price, boot and pull time, seconds per picture / clip, RTF
RUNPOD_REST = os.environ.get("VF_RUNPOD_REST") or "https://rest.runpod.io/v1"
RUNPOD_GRAPHQL = os.environ.get("VF_RUNPOD_GRAPHQL") or "https://api.runpod.io/graphql"
VAST_API = os.environ.get("VF_VAST_API") or "https://console.vast.ai/api/v0"
GRACE = 180            # seconds without GPU work before the machine is given back
COMFY = {"images", "clips", "music", "lipsync"}
ALL = ("images", "clips", "music", "tts", "sfx", "align")


class RentError(RuntimeError):
    pass


class RentStopped(RentError):
    """Trả máy was pressed (by the owner, or by a watch of his) while the machine was still starting: not a fault."""


class NoOffer(RentError):
    """No card of that type at that price on this provider right now (the other one may have one)."""


def enabled() -> bool:
    return config.rented()


def _secret(setting: str, env: str) -> str:
    return str(config.get(setting) or os.environ.get(env) or "").strip()


def check_cloud_off() -> None:
    """The rented-GPU mode runs with the portal off: nothing in it may read or write Firebase."""
    if config.get("cloud_enabled") or config.get("cloud_pairing") or config.get("worker_locked"):
        raise RentError("GPU thuê chỉ chạy khi Portal trên cloud đang tắt (máy không ghép nối với portal). Tắt kết nối portal ở Cài đặt rồi thử lại.")


# ---------------------------------------------------------------------------------------------------- providers
class Provider:
    name = ""

    def __init__(self, key: str):
        if not key:
            raise RentError(f"Chưa có API key {self.name} (Cài đặt → GPU thuê).")
        self.key = key

    def _req(self, method: str, url: str, body=None, timeout: float = 60):
        raw = http.request(url, method=method, body=body, headers={"Authorization": f"Bearer {self.key}"}, timeout=timeout)
        return json.loads(raw) if raw.strip() else {}

    # interface
    def price(self, gpu_type: str) -> float | None: ...
    def create(self, *, name: str, image: str, env: dict, gpu_type: str, max_price: float, disk_gb: int, need: dict | None = None) -> dict: ...
    def info(self, pod_id: str) -> dict: ...
    def url(self, pod_id: str) -> str | None: ...
    def destroy(self, pod_id: str) -> None: ...
    def list(self) -> list[dict]: ...


class RunPod(Provider):
    """RunPod's REST API (rest.runpod.io/v1), the price from its GraphQL API. Community Cloud, on demand, port 8000 over
    RunPod's HTTPS proxy: https://<pod>-8000.proxy.runpod.net."""

    name = "runpod"

    def price(self, gpu_type: str) -> float | None:
        q = {"query": "query($id: String!) { gpuTypes(input: {id: $id}) { id displayName communityPrice securePrice } }", "variables": {"id": gpu_type}}
        try:
            d = self._req("POST", RUNPOD_GRAPHQL, q, timeout=30)
            rows = ((d.get("data") or {}).get("gpuTypes") or [])
            p = rows[0].get("communityPrice") if rows else None
            return float(p) if p else None
        except (http.HttpError, ValueError, KeyError, IndexError):
            return None   # unknown: the pod's own price is checked once it exists

    @staticmethod
    def type_id(gpu: str) -> str:
        return gpu if gpu.upper().startswith("NVIDIA") else "NVIDIA GeForce " + re.sub(r"^(GeForce\s+)", "", gpu).strip()

    def create(self, *, name, image, env, gpu_type, max_price, disk_gb, need: dict | None = None) -> dict:
        ids = [self.type_id(g) for g in gpu_types(gpu_type)]
        prices = {i: self.price(i) for i in ids}
        ok = [i for i in ids if prices[i] is None or prices[i] <= max_price]
        if not ok:
            raise NoOffer(f"RunPod: {', '.join(f'{i} ${prices[i]:.2f}' for i in ids)}/giờ, quá mức tối đa ${max_price:.2f}/giờ.")
        gpu_type = ok[0]
        p = prices[gpu_type]
        body = {"name": name, "imageName": image, "gpuTypeIds": ok, "gpuCount": 1, "cloudType": "COMMUNITY",
                "containerDiskInGb": int(disk_gb), "volumeInGb": 0, "ports": ["8000/http"], "env": env, "interruptible": False}
        if config.get("gpu_registry_auth"):
            body["containerRegistryAuthId"] = str(config.get("gpu_registry_auth"))
        try:
            d = self._req("POST", f"{RUNPOD_REST}/pods", body, timeout=120)
        except http.HttpError as e:
            if re.search(r"no (gpu|instances?|machines?)|not available|unavailable|insufficient|capacity", str(e), re.I):
                raise NoOffer(f"RunPod hết {gpu_type} ở Community Cloud: {str(e)[-200:]}") from e
            raise RentError(f"RunPod không tạo được máy: {e}") from e
        if not d.get("id"):
            raise RentError(f"RunPod không trả về mã máy: {str(d)[:200]}")
        return {"id": str(d["id"]), "price": float(d.get("costPerHr") or d.get("adjustedCostPerHr") or p or 0) or None}

    def info(self, pod_id: str) -> dict:
        try:
            d = self._req("GET", f"{RUNPOD_REST}/pods/{pod_id}", timeout=30)
        except http.HttpError as e:
            if "HTTP 404" in str(e):
                return {"status": "gone"}
            raise
        st = str(d.get("desiredStatus") or "").upper()
        return {"status": {"RUNNING": "running", "EXITED": "exited", "TERMINATED": "gone"}.get(st, "starting"),
                "price": float(d.get("costPerHr") or 0) or None, "name": d.get("name")}

    def url(self, pod_id: str) -> str | None:
        return f"https://{pod_id}-8000.proxy.runpod.net"

    def destroy(self, pod_id: str) -> None:
        try:
            self._req("DELETE", f"{RUNPOD_REST}/pods/{pod_id}", timeout=60)
        except http.HttpError as e:
            if "HTTP 404" not in str(e):
                raise

    def list(self) -> list[dict]:
        d = self._req("GET", f"{RUNPOD_REST}/pods", timeout=60)
        rows = d if isinstance(d, list) else d.get("pods") or d.get("data") or []
        return [{"id": str(r.get("id")), "name": str(r.get("name") or ""), "price": r.get("costPerHr"), "status": r.get("desiredStatus")} for r in rows]


class Vast(Provider):
    """Vast.ai's API (console.vast.ai/api/v0). Plain IP and port, no TLS: the image opens a cloudflared quick tunnel and
    prints VF_GPU_URL=https://....trycloudflare.com, read here from the instance's logs."""

    name = "vast"

    @staticmethod
    def gpu_name(gpu_type: str) -> str:
        return re.sub(r"^(NVIDIA\s+)?(GeForce\s+)?", "", gpu_type).strip()

    @staticmethod
    def query(gpu: str, max_price: float, disk_gb: int) -> dict:
        """The offers searched: one card, on demand, a verified host with a good record, enough RAM (Wan 2.2 goes through
        it), a fast line (the models come from R2 at every boot) and a driver for CUDA 12.8 (the image's torch)."""
        return {"gpu_name": {"eq": gpu}, "num_gpus": {"eq": 1}, "rentable": {"eq": True}, "rented": {"eq": False},
                "verified": {"eq": True}, "dph_total": {"lte": max_price}, "disk_space": {"gte": disk_gb},
                "cpu_ram": {"gte": int(float(config.get("gpu_min_ram_gb") or 64) * 1000)},   # MB
                "reliability2": {"gte": float(config.get("gpu_min_reliability") or 0.98)},
                "inet_down": {"gte": float(config.get("gpu_min_inet_mbps") or 500)},
                # the models (30-50 GB) and the image come down at every boot, and some hosts bill $0.03-0.05 a GB for it:
                # $1-2 a rental on top of the hourly price, more than the GPU hours of a short job
                "inet_down_cost": {"lte": float(config.get("gpu_max_gb_price") or 0.005)},
                "inet_up_cost": {"lte": float(config.get("gpu_max_gb_price_up") or 0.02)},   # pictures and clips come back up
                "cuda_max_good": {"gte": 12.8}, "order": [["dph_total", "asc"]], "type": "on-demand", "limit": 20}

    def offers(self, gpu_type: str, max_price: float, disk_gb: int, need: dict | None = None) -> list[dict]:
        """Offers for every card in `gpu_type` ("RTX 4090, RTX 5090"), cheapest first: by what the whole rental would
        cost (`need`: hours, GB down, GB up - see rental_cost) when given, else by the hourly price."""
        out: list[dict] = []
        for gpu in gpu_types(gpu_type):
            d = self._req("POST", f"{VAST_API}/bundles/", self.query(self.gpu_name(gpu), max_price, disk_gb), timeout=60)
            bad = _bad_hosts()
            out += [o for o in d.get("offers") or [] if float(o.get("dph_total") or 99) <= max_price and str(o.get("machine_id")) not in bad]
        if need:
            return sorted(out, key=lambda o: rental_cost(o, need))
        return sorted(out, key=lambda o: float(o.get("dph_total") or 99))

    def price(self, gpu_type: str) -> float | None:
        try:
            o = self.offers(gpu_type, 99.0, 50)
            return float(o[0]["dph_total"]) if o else None
        except (http.HttpError, ValueError, KeyError):
            return None

    def create(self, *, name, image, env, gpu_type, max_price, disk_gb, need: dict | None = None) -> dict:
        offers = self.offers(gpu_type, max_price, disk_gb, need)
        if not offers:
            raise NoOffer(f"Vast.ai không có {', '.join(self.gpu_name(g) for g in gpu_types(gpu_type))} nào dưới ${max_price:.2f}/giờ "
                          f"(RAM ≥{config.get('gpu_min_ram_gb') or 64} GB, mạng ≥{config.get('gpu_min_inet_mbps') or 500} Mbit/s) lúc này.")
        last = None
        for o in offers[:3]:   # the cheapest may be taken a second before us
            body = {"client_id": "me", "image": image, "env": {"-p 8000:8000": "1", **env}, "disk": int(disk_gb), "label": name, "runtype": "args"}
            try:
                d = self._req("PUT", f"{VAST_API}/asks/{o['id']}/", body, timeout=120)
            except http.HttpError as e:
                last = e
                continue
            if d.get("success") and d.get("new_contract"):
                return {"id": str(d["new_contract"]), "price": float(o.get("dph_total") or 0) or None, "gpu": str(o.get("gpu_name") or ""),
                        "host": str(o.get("machine_id") or ""), "where": str(o.get("geolocation") or ""),
                        "gb_down": float(o.get("inet_down_cost") or 0), "gb_up": float(o.get("inet_up_cost") or 0),
                        "est": rental_cost(o, need) if need else None}
            last = d
        raise RentError(f"Vast.ai không tạo được máy: {str(last)[:300]}")

    def info(self, pod_id: str) -> dict:
        try:
            d = self._req("GET", f"{VAST_API}/instances/{pod_id}/", timeout=30)
        except http.HttpError as e:
            if "HTTP 404" in str(e):
                return {"status": "gone"}
            raise
        inst = d.get("instances") or {}
        if isinstance(inst, list):
            inst = inst[0] if inst else {}
        if not inst:
            return {"status": "gone"}
        st = str(inst.get("actual_status") or inst.get("cur_state") or "")
        return {"status": "running" if st == "running" else "exited" if st in ("exited", "offline") else "starting",
                "price": float(inst.get("dph_total") or 0) or None, "name": inst.get("label"),
                "msg": _boot_words(str(inst.get("status_msg") or "")), "phase": st}

    def logs(self, pod_id: str, tail: int = 400) -> str:
        """The last lines the instance printed ("" when Vast has none yet)."""
        try:
            d = self._req("PUT", f"{VAST_API}/instances/request_logs/{pod_id}/", {"tail": str(tail)}, timeout=30)
            link = d.get("result_url")
            if not link:
                return ""
            # The host uploads the log file only after Vast has given the link: Vast's own CLI polls it for ~9 s. Read
            # once at once (as before 2026-12-06), a far host (Korea, Greece, Denmark) answered 404 every time - the
            # tunnel's address was never seen and a machine that booted fine was dropped as stalled after 12 minutes.
            for _ in range(20):
                time.sleep(1)
                try:
                    return http.request(link, timeout=30).decode("utf-8", "replace")
                except http.HttpError:
                    pass
        except http.HttpError:
            pass
        return ""

    def url(self, pod_id: str) -> str | None:
        """The tunnel's address, from the instance's logs (None until boot.sh printed it)."""
        text = self.logs(pod_id)
        if not text:
            return None
        m = re.findall(r"VF_GPU_URL=(https://[A-Za-z0-9.-]+|http://127\.0\.0\.1:\d+)", text)   # (plain http only for a local test)
        if m:
            return m[-1]
        if "cloudflared gave no address" in text:   # the quick tunnel failed on this host (Ontario, 2026-12-06): the
            return self.direct(pod_id)               # machine was ready and dropped as stalled; its own port instead
        return None

    def direct(self, pod_id: str) -> str | None:
        """The machine's own address, http://<ip>:<port mapped to 8000> (the "-p 8000:8000" of create). Plain http:
        the token and the files cross the internet unencrypted - used only when the tunnel gave no address."""
        try:
            d = self._req("GET", f"{VAST_API}/instances/{pod_id}/", timeout=30)
        except http.HttpError:
            return None
        inst = d.get("instances") or {}
        if isinstance(inst, list):
            inst = inst[0] if inst else {}
        ip = str(inst.get("public_ipaddr") or "").strip()
        ports = (inst.get("ports") or {}).get("8000/tcp") or []
        port = str((ports[0] or {}).get("HostPort") or "") if ports else ""
        return f"http://{ip}:{port}" if ip and port.isdigit() else None

    def destroy(self, pod_id: str) -> None:
        try:
            self._req("DELETE", f"{VAST_API}/instances/{pod_id}/", timeout=60)
        except http.HttpError as e:
            if "HTTP 404" not in str(e):
                raise

    def list(self) -> list[dict]:
        # the list moved to v1 (v0 answers 410 "deprecated_endpoint"); the other calls are still served on v0
        d = self._req("GET", f"{VAST_API.replace('/api/v0', '/api/v1')}/instances/", timeout=60)
        return [{"id": str(r.get("id")), "name": str(r.get("label") or ""), "price": r.get("dph_total"), "status": r.get("actual_status")} for r in d.get("instances") or []]


def gpu_types(raw: str) -> list[str]:
    return [g.strip() for g in str(raw or "RTX 4090").replace(";", ",").split(",") if g.strip()]


def provider(name: str | None = None) -> Provider:
    name = name or str(config.get("gpu_provider") or "vast")
    if name == "vast":
        return Vast(_secret("gpu_vast_key", "VF_VAST_API_KEY"))
    if name == "runpod":
        return RunPod(_secret("gpu_runpod_key", "VF_RUNPOD_API_KEY"))
    raise RentError(f"Không biết nhà cung cấp GPU '{name}'.")


def _order() -> list[str]:
    first = str(config.get("gpu_provider") or "vast")
    other = "vast" if first == "runpod" else "runpod"
    has_other = bool(_secret("gpu_vast_key", "VF_VAST_API_KEY") if other == "vast" else _secret("gpu_runpod_key", "VF_RUNPOD_API_KEY"))
    return [first] + ([other] if config.get("gpu_fallback") and has_other else [])


# ---------------------------------------------------------------------------------------------------- the rental
_lock = threading.RLock()
_stop = threading.Event()   # "Trả máy ngay" while a machine boots: the boot wait gives up at once (it holds _lock)
BAD_HOSTS = config.DATA / "rent_bad_hosts.json"   # Vast machines whose boot stalled (the image pull kept retrying): not rented again


def _boot_words(msg: str) -> str:
    """Vast's boot line in a few words: docker's last line, with its layer ids taken out ("Retrying in 2 seconds")."""
    lines = [re.sub(r"^[0-9a-f]{12}:\s*", "", x).strip() for x in msg.splitlines()]
    last = next((x for x in reversed(lines) if x), "")
    words = {"Downloading": "đang tải bộ cài", "Verifying Checksum": "đang kiểm bộ cài", "Download complete": "đang tải bộ cài",
             "Pull complete": "đang giải nén bộ cài", "Extracting": "đang giải nén bộ cài"}
    for k, v in words.items():
        if last.startswith(k):
            return v
    if last.startswith("Retrying"):
        return "tải bộ cài lỗi, đang thử lại"
    return last[:80]


class Stalled(RentError):
    """The machine got no further for minutes (Vast: the image pull kept saying Retrying): another host is tried."""


# What the models of each feature weigh as they come down from R2 at every boot (GB, rounded up), and the image itself:
# a host that bills bandwidth adds GB x its price to the hours.
FEATURE_GB = {"images": 40, "clips": 35, "lipsync": 25, "music": 10, "music_turbo": 6, "sfx": 8, "tts": 5, "align": 2}
IMAGE_GB = 20


def rental_need(feats: set[str]) -> dict:
    """What a rental is expected to use, to compare offers by their whole cost: hours (setting gpu_rank_hours, ~a
    full episode), GB down (the image + every feature's models) and GB up (pictures, clips and voices coming back)."""
    return {"hours": float(config.get("gpu_rank_hours") or 6.5),
            "down_gb": IMAGE_GB + sum(FEATURE_GB.get(f, 5) for f in feats),
            "up_gb": float(config.get("gpu_rank_up_gb") or 3)}


def rental_cost(offer: dict, need: dict) -> float:
    """An offer's whole cost for that use: hourly price x hours + bandwidth both ways."""
    return (float(offer.get("dph_total") or 99) * need["hours"] + float(offer.get("inet_down_cost") or 0) * need["down_gb"]
            + float(offer.get("inet_up_cost") or 0) * need["up_gb"])


def _bad_hosts() -> dict:
    try:
        d = json.loads(BAD_HOSTS.read_text(encoding="utf-8"))
        return {k: v for k, v in d.items() if time.time() - float(v) < 7 * 86400}   # forgiven after a week
    except (OSError, ValueError):
        return {}


def _mark_bad(host: str) -> None:
    if host:
        d = _bad_hosts()
        d[str(host)] = time.time()
        try:
            BAD_HOSTS.write_text(json.dumps(d), encoding="utf-8")
        except OSError:
            pass


def stop_now() -> None:
    _stop.set()
_s: dict = {"pod": "", "provider": "", "base": "", "token": "", "since": 0.0, "ready_at": 0.0, "price": None, "features": [],
            "idle_since": 0.0, "stats": {}, "gpu": "", "pull": {}}
_box = None


def live() -> bool:
    return bool(_s["pod"] and _s["base"] and _s["token"])


# What the rented machine is doing right now, for the screen: one entry per piece of GPU work in flight.
LABELS = {"image": "Vẽ ảnh", "clip": "Làm clip AI", "music": "Làm nhạc nền", "tts": "Đọc giọng", "sfx": "Làm tiếng động", "align": "Canh lời với giọng"}
_doing: dict[int, dict] = {}


class doing:
    """with rent.doing("image"): ... - marks a piece of work as running on the rented machine while it runs."""

    def __init__(self, kind: str):
        self.kind = kind

    def __enter__(self):
        _doing[id(self)] = {"kind": self.kind, "label": LABELS.get(self.kind, self.kind), "since": time.time()}
        return self

    def __exit__(self, *exc):
        _doing.pop(id(self), None)
        return False


def totals(now: float | None = None) -> dict:
    """Hours and money of every rental so far (the log), this month and in all, the one running now included."""
    now = now or time.time()
    month = time.strftime("%Y-%m", time.localtime(now))
    out = {"all": {"n": 0, "hours": 0.0, "cost": 0.0}, "month": {"n": 0, "hours": 0.0, "cost": 0.0}}
    rows = []
    try:
        rows = [json.loads(x) for x in HISTORY.read_text(encoding="utf-8").splitlines() if x.strip()]
    except (OSError, ValueError):
        pass
    if _s["pod"] and _s["since"]:
        h = (now - _s["since"]) / 3600
        rows.append({"since": _s["since"], "hours": h, "cost": h * float(_s["price"] or 0)})
    for r in rows:
        if not r.get("pod", True) or not r.get("since"):
            continue
        for k in ("all",) + (("month",) if time.strftime("%Y-%m", time.localtime(float(r["since"]))) == month else ()):
            out[k]["n"] += 1
            out[k]["hours"] += float(r.get("hours") or 0)
            out[k]["cost"] += float(r.get("cost") or 0)
    for v in out.values():
        v["hours"], v["cost"] = round(v["hours"], 2), round(v["cost"], 2)
    return out


_bal: dict = {"at": 0.0, "v": None}


def balance() -> float | None:
    """The credit left on the Vast.ai account (asked at most every 2 minutes); None without a key or for RunPod."""
    if time.time() - _bal["at"] < 120:
        return _bal["v"]
    _bal["at"] = time.time()
    try:
        key = config.get("gpu_vast_key")
        if not key:
            _bal["v"] = None
        else:
            d = json.loads(http.request(f"{VAST_API}/users/current/", headers={"Authorization": f"Bearer {key}"}, timeout=20) or "{}")
            _bal["v"] = round(float(d.get("credit") if d.get("credit") is not None else d.get("balance")), 2)
    except Exception:  # noqa: BLE001 - shown as unknown
        _bal["v"] = None
    return _bal["v"]


def status() -> dict:
    out = {k: _s[k] for k in ("pod", "provider", "base", "since", "ready_at", "price", "features", "gpu", "pull", "stats", "idle_since")}
    out["doing"] = sorted(_doing.values(), key=lambda d: d["since"])
    out["phase"] = "off" if not _s["pod"] else "boot" if not live() or not _s["ready_at"] else "work" if _doing else "idle"
    out["grace_s"] = GRACE
    out["enabled"] = enabled()
    out["live"] = live()
    out["cost_so_far"] = round((time.time() - _s["since"]) / 3600 * float(_s["price"] or 0), 3) if _s["pod"] and _s["price"] else 0
    left = _read_state() if not _s["pod"] else None
    out["leftover"] = {k: left.get(k) for k in ("pod", "provider", "since")} if left else None
    return out


def _read_state() -> dict | None:
    try:
        d = json.loads(STATE.read_text(encoding="utf-8"))
        return d if d.get("pod") else None
    except (OSError, ValueError):
        return None


def _write_state() -> None:
    """The rental, all of it needed to take the machine up again after this PC lost power (written whole or not at
    all: a cut mid-write never leaves half a file). Kept on this PC only: the token opens the machine."""
    row = {k: _s[k] for k in ("pod", "provider", "base", "token", "since", "ready_at", "price", "features", "gpu")}
    tmp = STATE.with_name(STATE.name + ".tmp")
    tmp.write_text(json.dumps(row), encoding="utf-8")
    tmp.replace(STATE)


def _history(row: dict) -> None:
    try:
        with HISTORY.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass


def note(kind: str, seconds: float, extra: dict | None = None) -> None:
    """One piece of GPU work done on the rented machine (for the rental's record: seconds per picture, per clip...)."""
    with _lock:
        st = _s["stats"].setdefault(kind, {"n": 0, "seconds": 0.0})
        st["n"] += 1
        st["seconds"] = round(st["seconds"] + float(seconds), 1)
        for k, v in (extra or {}).items():
            if isinstance(v, (int, float)) and v is not None:
                st[k] = round(st.get(k, 0) + v, 2)


def box():
    """The rented machine's client (renting one first when there is none)."""
    from . import gpu_remote

    if not live():
        ensure()
    with _lock:
        global _box
        if _box is None or _box.base != _s["base"]:
            _box = gpu_remote.Box(_s["base"], _s["token"])
        return _box


def _attach(base: str, token: str) -> None:
    http.set_auth(base, {"Authorization": f"Bearer {token}"})
    config.REMOTE["comfy_url"] = base.rstrip("/") + "/comfy"


def _detach() -> None:
    global _box
    if _s["base"]:
        http.set_auth(_s["base"], None)
    config.REMOTE.pop("comfy_url", None)
    _box = None


def has_now(feature: str) -> bool:
    """True when what `feature` needs is on the rented machine already (no wait for a pull), or no machine is rented
    (this machine's own card). Work done ahead (while the owner reviews) asks this instead of waiting."""
    if not live():
        return True
    try:
        return feature in set(_health(_s["base"], _s["token"], timeout=15).get("features") or [])
    except Exception:  # noqa: BLE001
        return False


def ensure(log=print, features: set[str] | None = None) -> None:
    """A rented machine up, ready and able to do `features` (default: what the waiting videos need)."""
    if not enabled():
        raise RentError("GPU thuê đang tắt.")
    check_cloud_off()
    # a new machine is rented for the whole batch (plus what was asked); a live one is checked for what was asked
    feats = (set(features) | set(needed_features() or ())) if features else set(needed_features() or ALL)
    with _lock:
        if not live() and _read_state():
            reattach(log)   # the machine of before the restart, still working for us
        if live():
            try:
                h = _health(_s["base"], _s["token"], timeout=20)
            except Exception as e:  # noqa: BLE001 - gone (its own idle watch, the provider): a new one is rented
                log(f"Máy GPU thuê {_s['pod']} không còn trả lời ({str(e)[:120]}): trả máy và thuê máy khác.")
                destroy("không trả lời", log)
            else:
                missing = (set(features) if features else feats) - set(h.get("features") or [])
                if not features:
                    # a general "is it up?": what is still being pulled in the background since the boot is not waited
                    # for here; each step asks for its own features by name (pictures, music, clips) and waits then
                    missing -= {f for j in _later() for f in j["features"]}
                # tried and failed (sounds are optional): done without
                missing -= set(((h.get("pull") or {}).get("failed")) or []) | set(((h.get("pull_more") or {}).get("failed")) or [])
                if missing and not features:
                    # a general "is it up?" (a machine taken up again after a restart lost its background list): the
                    # rest is pulled in the background, never waited for here (each step waits for its own by name)
                    _pull_later([missing], log)
                elif missing:
                    _pull_more(missing, log)
                _s["idle_since"] = 0.0
                return
        last: Exception | None = None
        for name in _order():
            try:
                try:
                    _rent(name, feats, log)
                except Stalled:
                    _rent(name, feats, log)   # one more host on the same provider (the stalled one is left out)
                return
            except NoOffer as e:
                last = e
                log(str(e) + (" Thử nhà cung cấp khác." if name != _order()[-1] else ""))
        raise RentError(str(last) if last else "Không thuê được GPU.")


def restart_comfy(log=print, wait: float = 300) -> bool:
    """A fresh ComfyUI on the rented machine (its CUDA state went bad): True once the new one answers."""
    if not live():
        return False
    base, token = _s["base"].rstrip("/"), _s["token"]
    try:
        http.post_json(base + "/comfy/restart", body={}, headers={"Authorization": f"Bearer {token}"}, timeout=30)
    except Exception as e:  # noqa: BLE001 - an older image without it: the error stands
        log(f"Không khởi động lại được ComfyUI trên máy thuê: {e}")
        return False
    log("ComfyUI trên máy thuê báo lỗi CUDA: khởi động lại ComfyUI và chạy lại.")
    time.sleep(8)   # the old process gone, boot.sh's loop starts the new one after 5 s
    end = time.time() + wait
    while time.time() < end:
        try:
            if _health(base, token, timeout=10).get("comfy"):
                return True
        except Exception:  # noqa: BLE001 - still starting
            pass
        time.sleep(5)
    log("ComfyUI trên máy thuê chưa lên lại sau 5 phút.")
    return False


def wait_back(wait: float = 300, every: float = 10, log=print) -> bool:
    """The rented machine stopped answering mid-work (its tunnel dropped, Cloudflare's "error 1033"): True once it
    answers its health check again within `wait` seconds. The machine keeps working meanwhile; only the way to it
    was gone."""
    if not live():
        return False
    log(f"Mất kết nối với máy GPU thuê: chờ tối đa {int(wait // 60)} phút để nó trả lời lại.")
    end = time.time() + wait
    while time.time() < end and live():
        try:
            _health(_s["base"], _s["token"], timeout=15)
            log("Máy GPU thuê trả lời lại: làm tiếp.")
            return True
        except Exception:  # noqa: BLE001 - still gone
            time.sleep(every)
    return False


def _health(base: str, token: str, timeout: float = 15) -> dict:
    return http.get_json(base.rstrip("/") + "/health", headers={"Authorization": f"Bearer {token}"}, timeout=timeout)


# only the app rents (app.main sets it at start). 2026-12-22: a script of mine that only had a voice transcribed found
# "GPU thuê" on in the settings and rented a 4090; a trial, a check or a test never spends the owner's money by itself
THE_APP = False


def _rent(name: str, feats: set[str], log) -> None:
    if not THE_APP and os.environ.get("VF_MAY_RENT") != "1":
        raise RentError("Chỉ chương trình VideoFactory mới được thuê GPU; script chạy riêng thì không.")
    prov = provider(name)
    r2 = {"R2_ENDPOINT": _secret("gpu_r2_endpoint", "R2_ENDPOINT"), "R2_ACCESS_KEY_ID": _secret("gpu_r2_key_id", "R2_ACCESS_KEY_ID"),
          "R2_SECRET_ACCESS_KEY": _secret("gpu_r2_secret", "R2_SECRET_ACCESS_KEY")}
    if feats & (COMFY | {"tts", "sfx", "align"}) and not all(r2.values()):
        raise RentError("Chưa có địa chỉ và khoá R2 (chỉ đọc) để máy thuê tải model (Cài đặt → GPU thuê).")
    _stop.clear()
    token = secrets.token_urlsafe(32)
    boot_feats, groups = boot_plan(feats)
    later = {f for g in groups for f in g}
    env = {"VF_GPU_TOKEN": token, "VF_FEATURES": ",".join(sorted(boot_feats)), "VF_LATER_FEATURES": ",".join(sorted(later)), "VF_IDLE_MINUTES": str(int(config.get("gpu_idle_minutes") or 20)),
           "VF_MAX_HOURS": str(float(config.get("gpu_max_hours") or 8)), "VF_PROVIDER": name, "R2_BUCKET": "vf-models",
           "VF_IMAGE_MODEL": config.rented_image_model(), **r2}
    from . import r2 as work

    env.update(work.pod_env(float(config.get("gpu_max_hours") or 8) + 2, log))
    if not env.get("VF_WORK_KEY_ID"):
        log("Chưa có khoá R2 cho bucket vf-work: kết quả không được sao lưu lên R2 (máy này mất điện giữa chừng thì phần đang làm phải làm lại).")
    destroy_key = _secret("gpu_destroy_key", "VF_DESTROY_KEY")
    if destroy_key:
        env["VF_DESTROY_KEY"] = destroy_key
    max_price = float(config.get("gpu_max_price") or 0.7)
    gpu_type = str(config.get("gpu_type") or "RTX 4090")
    pod_name = f"{PREFIX}{time.strftime('%Y%m%d-%H%M%S')}"
    log(f"Thuê GPU {gpu_type} trên {name} (tối đa ${max_price:.2f}/giờ) cho: {', '.join(sorted(feats))}...")
    made = prov.create(name=pod_name, image=str(config.get("gpu_image")), env=env, gpu_type=gpu_type, max_price=max_price,
                       disk_gb=int(config.get("gpu_disk_gb") or 150), need=rental_need(feats))
    if made.get("est") is not None:
        log(f"Chọn máy rẻ nhất tính cả băng thông: ${float(made.get('price') or 0):.3f}/giờ, tải xuống ${made['gb_down']:.4f}/GB, "
            f"tải lên ${made['gb_up']:.4f}/GB · ước tính ~${made['est']:.2f} cho {rental_need(feats)['hours']:g} giờ ({made.get('where') or ''}).")
    _s.update(pod=made["id"], provider=name, base="", token=token, since=time.time(), ready_at=0.0, price=made.get("price"),
              features=sorted(boot_feats), later=[], idle_since=0.0, stats={}, gpu=str(made.get("gpu") or ""), pull={})
    _write_state()   # from here, a crash leaves a trace: reattach() or cleanup() at the next start
    try:
        if made.get("price") and made["price"] > max_price + 1e-6:
            raise RentError(f"Máy {name} có giá ${made['price']:.2f}/giờ, quá mức tối đa ${max_price:.2f}/giờ.")
        _wait_ready(prov, made["id"], token, log)
        if groups:
            _pull_later(groups, log)
    except Stalled:
        _keep_logs(prov, made["id"], log)
        _mark_bad(made.get("host", ""))
        log(f"Máy thuê {made['id']} ({made.get('where') or name}) đứng yên lúc khởi động: xoá máy, không thuê lại máy đó.")
        destroy("khởi động bị kẹt", log)
        raise
    except BaseException as e:
        log(f"Máy thuê không sẵn sàng ({str(e)[:200]}): xoá máy.")
        destroy("không sẵn sàng", log)
        raise


def _keep_logs(prov: Provider, pod_id: str, log) -> None:
    """A machine that stalled at boot: what it printed, kept before it is deleted (data/rent_stalled/<id>.log), and
    its last lines in the video's log - the reason is gone with the machine otherwise."""
    try:
        text = prov.logs(pod_id) if hasattr(prov, "logs") else ""
    except Exception:  # noqa: BLE001
        text = ""
    if not text:
        log(f"Máy {pod_id}: không lấy được log khởi động.")
        return
    folder = config.DATA / "rent_stalled"
    folder.mkdir(exist_ok=True)
    (folder / f"{pod_id}.log").write_text(text, encoding="utf-8")
    last = [ln for ln in text.splitlines() if ln.strip()][-6:]
    log(f"Máy {pod_id} in ra lúc kẹt: " + " | ".join(x.strip()[:160] for x in last))


API_QUIET = 5          # minutes of the provider's API not answering before a booting machine is given up
BOOT_MORE = 3          # minutes more for a machine past the stall time that is still moving
COMFY_START_MAX = 10   # how long ComfyUI may take to start before a machine is given up (minutes, from its first wait line)


def _still_booting(prov, pod_id: str, seen: dict) -> str:
    """Why a machine past the stall time is still worth waiting for ('' = it is not): it printed new lines since the
    last check (the waiter's own "curl ... 8188" lines do not count), it says it is ready, or ComfyUI has been starting
    for less than COMFY_START_MAX minutes."""
    get = getattr(prov, "logs", None)
    if not get:
        return ""
    try:
        text = get(pod_id) or ""
    except Exception:  # noqa: BLE001
        return ""
    lines = [x for x in text.splitlines() if x.strip() and not x.startswith("curl:")]
    if not lines:
        return ""
    if any(x.startswith("[boot] ready") for x in lines):
        return "đã báo sẵn sàng, chờ địa chỉ"
    last = lines[-1]
    now = time.time()
    if last.startswith("[boot] comfyui"):
        since = seen.setdefault("comfy", now)
        if now - since < 60 * COMFY_START_MAX:
            return "ComfyUI đang khởi động"
        return ""
    if seen.get("last") != (len(lines), last):
        seen["last"] = (len(lines), last)
        return f"mới in: {last[:80]}"
    return ""


def _wait_ready(prov: Provider, pod_id: str, token: str, log) -> None:
    from . import proc

    start = time.time()
    limit = start + 60 * float(config.get("gpu_boot_minutes") or 45)
    stall = 60 * float(config.get("gpu_stall_minutes") or 12)   # no answer from the machine for this long: another host
    base, said, shown, quiet = None, 0.0, "", 0.0
    seen: dict = {}   # _still_booting's memory of what the machine printed at the last check
    step = getattr(log, "step", None) or (lambda t: None)   # the waiting video's row says how the boot goes
    while time.time() < limit:
        proc.check()
        if _stop.is_set():
            raise RentStopped("Máy GPU thuê được trả ngay lúc đang khởi động vì đã bấm Trả máy: không tốn thêm tiền, video chờ trong hàng đợi.")
        try:
            info = prov.info(pod_id)
            quiet = 0.0
        except http.HttpError as e:
            # the provider's API not answering for a moment is not the machine failing: two machines that were pulling
            # fine were both deleted in the same second on one timed-out status call (Vast, 2026-12-12, twice) -
            # asked again in 10 s, given up only after API_QUIET minutes without an answer
            if not quiet:
                quiet = time.time()
                log(f"{prov.name} chưa trả lời về máy {pod_id} ({str(e)[:120]}): hỏi lại, chờ tối đa {API_QUIET} phút.")
            if time.time() - quiet > 60 * API_QUIET:
                raise
            _stop.wait(10)
            continue
        mins = (time.time() - start) / 60
        msg = info.get("msg") or ""
        if not base and time.time() - start > stall:
            # still moving (new lines in what it prints, or ComfyUI starting up): a few more minutes, up to the boot
            # limit - two machines on 2026-12-06 were dropped as stalled at 12 minutes while ComfyUI was starting,
            # one of them printing "[boot] ready" as it was deleted
            more = _still_booting(prov, pod_id, seen)
            if not more:
                raise Stalled(f"Máy {pod_id} chưa trả lời sau {mins:.0f} phút ({msg or info.get('phase') or 'đang tải'}).")
            stall += 60 * BOOT_MORE
            log(f"Máy thuê {pod_id} khởi động chậm nhưng vẫn đang chạy ({more}): chờ thêm {BOOT_MORE} phút.")
        if not shown:
            try:
                step(f"GPU thuê: đang khởi động {mins:.0f} phút" + (f" · {msg}" if msg else ""))
            except Exception:  # noqa: BLE001
                pass
        if info.get("status") in ("gone", "exited"):
            raise RentError(f"Máy {pod_id} đã dừng trên {prov.name} trước khi sẵn sàng.")
        if info.get("price"):
            _s["price"] = info["price"]
        if not base:
            base = prov.url(pod_id)
        if base:
            try:
                h = _health(base, token, timeout=15)
            except http.HttpError:
                h = None
            if h and h.get("ok"):
                p = h.get("pull") or {}
                stage = f"{h.get('stage')}: {(p.get('bytes_done') or 0) / 1e9:.1f}/{(p.get('bytes_total') or 0) / 1e9:.1f} GB"
                if p.get("errors"):
                    raise RentError("Máy thuê không tải được model: " + "; ".join(p["errors"])[:400])
                if h.get("ready"):
                    _s.update(base=base, ready_at=time.time(), gpu=str((h.get("gpu") or {}).get("name") or _s["gpu"] or ""), pull=p)
                    _attach(base, token)
                    _write_state()
                    boot = _s["ready_at"] - _s["since"]
                    drv = (h.get("gpu") or {}).get("driver")
                    log(f"GPU thuê sẵn sàng: {_s['gpu'] or 'GPU'}{f' (driver {drv})' if drv else ''} ({prov.name}, ${float(_s['price'] or 0):.2f}/giờ) sau {boot / 60:.1f} phút; "
                        f"kéo {(p.get('bytes_done') or 0) / 1e9:.1f} GB model trong {float(p.get('seconds') or 0) / 60:.1f} phút ({p.get('mbps') or 0} Mbit/s).")
                    if p.get("failed"):   # only optional ones (sounds): the machine works without them
                        log(f"Máy thuê không tải được model cho {', '.join(p['failed'])} (đã thử lại): video làm tiếp, không có phần đó. "
                            + "; ".join(p.get("warnings") or [])[:300])
                    if not h.get("self_destruct_ready"):
                        log(f"Lưu ý: máy thuê báo không tự xoá được ({h.get('self_destruct')}); app vẫn xoá máy khi xong việc.")
                    return
                try:
                    step(f"GPU thuê: tải model {stage} · {mins:.0f} phút")
                except Exception:  # noqa: BLE001
                    pass
                if stage != shown and time.time() - said > 60:
                    log(f"Máy thuê đang khởi động ({stage}).")
                    said, shown = time.time(), stage
        _stop.wait(10)
    raise RentError(f"Máy thuê chưa sẵn sàng sau {config.get('gpu_boot_minutes') or 45} phút.")


# What a machine boots with, and what it pulls after, in the order the video needs it: the voice is read first (VoxCPM,
# a few GB: the machine is ready in minutes instead of a quarter of an hour of 40 GB), the pictures' models come while
# it reads, then Wan and InfiniteTalk while the pictures are drawn and reviewed, the sounds' and the music's last: the
# music is made at the render, after the clips. With the music first, the clips waited 15 minutes for their models after
# 17 minutes of pulling in the background (Tập 4, 2026-12-07)
LATER_ORDER = ({"images"}, {"clips"}, {"lipsync"}, {"sfx", "align"}, {"music", "music_turbo"})


def boot_plan(feats: set[str]) -> tuple[set[str], list[set[str]]]:
    if config.get("gpu_boot_lean") is False:   # the old way: everything but Wan at boot
        boot = feats - {"clips"} if feats - {"clips"} else set(feats)
    else:
        boot = {"tts"} & feats or {"images"} & feats or set(feats)
    groups = [g & (feats - boot) for g in LATER_ORDER]
    rest = feats - boot - {f for g in groups for f in g}
    return boot | rest, [g for g in groups if g]


def _later() -> list[dict]:
    later = _s.get("later") or []
    return later if isinstance(later, list) else [later] if later.get("job") else []


def _pull_later(groups: list[set[str]], log) -> None:
    """Start pulling these features' models on the machine now, without waiting: one job per group, run one after the
    other on the machine's io lane, beside the GPU work."""
    from . import gpu_remote

    box = gpu_remote.Box(_s["base"], _s["token"], poll=5)
    for g in groups:
        try:
            jid = box.submit("pull", {"features": sorted(g)})
            _s["later"] = _later() + [{"job": jid, "features": sorted(g), "at": time.time()}]
        except Exception as e:  # noqa: BLE001 - pulled when first needed instead (_pull_more)
            log(f"Chưa tải ngầm được model {', '.join(sorted(g))}: {str(e)[:160]}; sẽ tải khi cần.")
    if _later():
        log("Máy thuê tải ngầm model, lần lượt: " + " → ".join(", ".join(j["features"]) for j in _later()) + " (trong lúc máy làm việc khác).")


def _pull_more(missing: set[str], log) -> None:
    from . import gpu_remote

    b = gpu_remote.Box(_s["base"], _s["token"], poll=5)
    for j in list(_later()):
        if not missing & set(j["features"]):
            continue
        # being pulled in the background since the boot: waited for, not asked again
        log(f"Chờ máy thuê tải xong model cho: {', '.join(j['features'])} (đã tải ngầm {(time.time() - j['at']) / 60:.0f} phút)...")
        try:
            res = (b.wait(j["job"], timeout=3600) or {}).get("result") or {}
            got = set(j["features"]) - set(res.get("failed") or [])
            _s["features"] = sorted(set(_s["features"]) | got)
            missing -= set(j["features"])   # a failed optional one (sounds) is done without
        except Exception as e:  # noqa: BLE001 - that pull failed: asked again below
            log(f"Tải ngầm không xong ({str(e)[:160]}): tải lại.")
        _s["later"] = [x for x in _later() if x["job"] != j["job"]]
    if not missing:
        return
    log(f"Máy thuê tải thêm model cho: {', '.join(sorted(missing))}...")
    b.wait(b.submit("pull", {"features": sorted(missing)}), timeout=3600)
    _s["features"] = sorted(set(_s["features"]) | missing)


def destroy(reason: str = "", log=print) -> bool:
    """Delete the rented machine (retried; on failure it stays recorded for cleanup and deletes itself when idle)."""
    with _lock:
        pod, name = _s["pod"], _s["provider"]
        if not pod:
            return True
        ok, err = False, ""
        for k in range(3):
            try:
                provider(name).destroy(pod)
                ok = True
                break
            except Exception as e:  # noqa: BLE001
                err = str(e)[:200]
                time.sleep(2 * (k + 1))
        hours = (time.time() - _s["since"]) / 3600
        row = {"pod": pod, "provider": name, "gpu": _s["gpu"], "price": _s["price"], "since": _s["since"], "ready_at": _s["ready_at"],
               "ended": time.time(), "hours": round(hours, 3), "cost": round(hours * float(_s["price"] or 0), 3), "features": _s["features"],
               "boot_s": round(_s["ready_at"] - _s["since"], 1) if _s["ready_at"] else None, "pull": {k: _s["pull"].get(k) for k in ("seconds", "bytes_done", "mbps")},
               "stats": _s["stats"], "reason": reason, "destroyed": ok, "error": err}
        _history(row)
        _detach()
        summary = ", ".join(f"{k}: {v['n']} lần, {v['seconds'] / max(1, v['n']):.1f} s/lần" for k, v in _s["stats"].items())
        if ok:
            log(f"Đã trả máy GPU thuê {pod} ({reason or 'xong việc'}): {hours * 60:.0f} phút, khoảng ${row['cost']:.2f}." + (f" {summary}." if summary else ""))
            STATE.unlink(missing_ok=True)
        else:
            log(f"KHÔNG xoá được máy GPU thuê {pod} trên {name}: {err}. Máy sẽ tự xoá sau {config.get('gpu_idle_minutes') or 20} phút không dùng; "
                f"kiểm tra trang {name} và bấm \"Dọn máy thuê còn sót\".")
            try:
                from . import db

                db.notify(None, "error", f"Không xoá được máy GPU thuê {pod} ({name}): kiểm tra trên trang {name}.")
            except Exception:  # noqa: BLE001
                pass
        # (a machine that could not be deleted stays recorded in STATE for cleanup(); this session stops using it)
        _s.update(pod="", base="", token="", ready_at=0.0, idle_since=0.0, stats={}, later=[])
        return ok


def reattach(log=print) -> bool:
    """At start: the machine recorded in STATE is taken up again when its provider still runs it and it answers with
    the recorded token (this PC lost power, or the app was closed, mid-batch). One that is gone is forgotten; one that
    runs but does not answer is deleted (it can no longer be used, it would only bill). True when it was taken up."""
    rec = _read_state()
    if not rec or not enabled():
        return False
    with _lock:
        if _s["pod"]:
            return _s["pod"] == rec.get("pod")
        name, pod = str(rec.get("provider") or ""), str(rec.get("pod") or "")
        try:
            prov = provider(name)
            info = prov.info(pod)
        except Exception as e:  # noqa: BLE001 - cannot tell now: kept recorded, the machine deletes itself when idle
            log(f"Không hỏi được {name} về máy thuê {pod}: {str(e)[:160]}")
            return False
        if info.get("status") == "gone":
            log(f"Máy GPU thuê {pod} trên {name} đã tự xoá (xong việc hoặc hết giờ).")
            # gone without our destroy() (deleted on the provider's page, the PC off): its time still goes in the
            # log, up to when it was last known alive, so Mức dùng does not say $0 for money that was spent
            since = float(rec.get("since") or 0)
            try:
                end = max(since, STATE.stat().st_mtime)
            except OSError:
                end = since
            if since:
                hours = (end - since) / 3600
                _history({"pod": pod, "provider": name, "gpu": rec.get("gpu"), "price": rec.get("price"), "since": since, "ready_at": rec.get("ready_at"),
                          "ended": end, "hours": round(hours, 3), "cost": round(hours * float(rec.get("price") or 0), 3), "features": rec.get("features"),
                          "reason": "máy đã mất khi app không chạy (ước tính)", "destroyed": True, "error": ""})
            STATE.unlink(missing_ok=True)
            return False
        base = str(rec.get("base") or "") or (prov.url(pod) or "")
        h = None
        if base and rec.get("token") and info.get("status") != "exited":
            try:
                h = _health(base, str(rec["token"]), timeout=20)
            except Exception:  # noqa: BLE001
                h = None
        if not (h and h.get("ok")):
            _s.update(pod=pod, provider=name, base="", token="", since=float(rec.get("since") or time.time()), price=rec.get("price"),
                      features=list(rec.get("features") or []), gpu=str(rec.get("gpu") or ""))
            destroy("không trả lời sau khi app khởi động lại", log)
            return False
        _s.update(pod=pod, provider=name, base=base, token=str(rec["token"]), since=float(rec.get("since") or time.time()),
                  ready_at=float(rec.get("ready_at") or 0) or time.time(), price=rec.get("price") or info.get("price"),
                  features=sorted(set(h.get("features") or rec.get("features") or [])), idle_since=0.0, stats={},
                  gpu=str((h.get("gpu") or {}).get("name") or rec.get("gpu") or ""), pull=h.get("pull") or {})
        _attach(base, _s["token"])
        _write_state()
        jobs = h.get("jobs") or {}
        log(f"Nối lại máy GPU thuê {pod} ({name}, chạy từ {time.strftime('%H:%M %d/%m', time.localtime(_s['since']))}): "
            f"{jobs.get('running', 0)} việc đang chạy, {jobs.get('done', 0)} việc xong chờ lấy về.")
        return True


def cleanup(log=print) -> list[str]:
    """Delete machines of ours left over (a crash, a destroy that failed): every vf-gpu-... on each provider with a key
    that is neither the machine in use now nor the one recorded in STATE (reattach() decides about that one)."""
    gone: list[str] = []
    rec = _read_state()
    for name in ("runpod", "vast"):
        try:
            prov = provider(name)
        except RentError:
            continue
        try:
            rows = prov.list()
        except Exception as e:  # noqa: BLE001
            log(f"Không đọc được danh sách máy trên {name}: {str(e)[:160]}")
            continue
        for r in rows:
            recorded = bool(rec and rec.get("provider") == name and str(rec.get("pod")) == r["id"])
            if r["name"].startswith(PREFIX) and r["id"] != _s["pod"] and not recorded:
                try:
                    prov.destroy(r["id"])
                    gone.append(f"{name}:{r['id']}")
                    log(f"Đã xoá máy còn sót {r['id']} ({r['name']}) trên {name}.")
                except Exception as e:  # noqa: BLE001
                    log(f"Không xoá được {r['id']} trên {name}: {str(e)[:160]}")
    return gone


# ---------------------------------------------------------------------------------------------------- the batch
def features_for(cfg: dict) -> set[str]:
    """What a channel's video needs from the rented GPU."""
    on = lambda step: config.step_rented(cfg, step)   # noqa: E731 - Xưởng: only the steps given to the rented GPU
    out: set[str] = set()
    if cfg.get("content_type") == "vietsub":
        return {"align"} if on("voice") else set()
    img = cfg.get("image_provider") or config.get("image_backend")
    if img == "comfyui":
        if on("image"):
            out.add("images")
        if int(cfg.get("ai_clips") or 0) > 0 and on("clip"):
            out.add("clips")
            if cfg.get("lip_sync"):   # the characters' lines as speaking clips (InfiniteTalk)
                out.add("lipsync")
    if (cfg.get("music_provider") or cfg.get("music_backend") or config.get("music_backend")) == "comfyui" and on("music"):
        out.add("music")
    try:
        from .pipeline import tts

        if tts.engine_for(cfg) == "voxcpm" and on("voice"):
            out.add("tts")
    except Exception:  # noqa: BLE001
        pass
    if cfg.get("sfx", True) and on("music"):
        out.add("sfx")
    return out


def needed_features(videos: list[dict] | None = None) -> set[str]:
    """What the waiting and running videos need, together."""
    from . import db

    if videos is None:
        videos = [v for v in db.list_videos() if v["status"] in ("queued", "running")]
    from . import steps

    out: set[str] = set()
    for v in videos:
        ch = db.get_channel(v["channel_id"])
        if ch:   # with the machines this video's steps were given (app/steps.py), else the channel's
            got = features_for(steps.effective(ch["config"], v.get("meta") or {}))
            if (v.get("meta") or {}).get("pictures_first"):   # a picture batch: only what draws (picbatch.py)
                got = got & {"images"}
            out |= got
    return out


def idle_check(wanted: bool, log=print, now: float | None = None) -> bool:
    """Called by the queue every few seconds. A machine nobody needs for GRACE seconds is given back. True when it was."""
    now = now or time.time()
    with _lock:
        if not _s["pod"]:
            return False
        if wanted:
            _s["idle_since"] = 0.0
            return False
        if not _s["idle_since"]:
            _s["idle_since"] = now
            return False
        if now - _s["idle_since"] < GRACE:
            return False
        try:   # something outside the queue may be using it (a portrait, a picture redrawn from the video's page)
            h = _health(_s["base"], _s["token"], timeout=15) if _s["base"] else {}
            jobs = h.get("jobs") or {}
            if float(h.get("idle_s") if h.get("idle_s") is not None else 1e9) < 90 or jobs.get("running") or jobs.get("queued"):
                _s["idle_since"] = now
                return False
        except Exception:  # noqa: BLE001 - not answering: given back all the same
            pass
    destroy("hết việc cần GPU", log)
    return True


def batch_in_flight() -> bool:
    """Videos still wait for the GPU or are being made: the machine is worth keeping across an app restart."""
    try:
        from . import db

        return any(v["status"] in ("queued", "running") for v in db.list_videos())
    except Exception:  # noqa: BLE001
        return False


def stop_all(log=print) -> None:
    """At exit: the machine is given back, unless videos still wait for it. Then it stays (recorded in STATE): it
    finishes what it was given, copies the results to R2, and is either taken up again at the next start or deletes
    itself when it has nothing left to do (gpu_idle_minutes, at most gpu_max_hours)."""
    if not _s["pod"]:
        return
    if batch_in_flight():
        log(f"App tắt giữa chừng: máy GPU thuê {_s['pod']} chạy tiếp việc đang làm và tự xoá khi xong (hoặc được nối lại khi app mở).")
        _write_state()
        return
    destroy("app tắt", log)


# ---------------------------------------------------------------------------------------------------- trial
def benchmark(log=print, only: str = "") -> dict:
    """The first trial rental (Cài đặt → GPU thuê → Thử thuê): rent, draw three pictures, make one clip, one track of
    music, read a few sentences with the owner's first voice, make one sound, recognise that speech; time each step;
    give the machine back. Every number goes to data/rent_log.jsonl."""
    from .pipeline import images, music

    out: dict = {}
    work = config.DATA / "tmp" / "rent_bench"
    work.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    try:
        if only == "music":   # one engine tried alone (its models only): what fails and where, for little money
            ensure(log, {"music"})
            out["boot_s"] = round(_s["ready_at"] - _s["since"], 1)
            t = time.time()
            try:
                music.generate("calm cinematic background music, soft piano and strings", "calm", 60, work / "music.mp3", seed=1)
                out["music_60s_s"] = round(time.time() - t, 1)
                log(f"Nhạc 60 giây: {out['music_60s_s']:.0f} s")
            except Exception as e:  # noqa: BLE001 - the whole message (node and traceback) is what this trial is for
                out["music_error"] = str(e)
                log(f"Thử nhạc lỗi: {e}")
            return out
        ensure(log, set(ALL))
        out["boot_s"] = round(_s["ready_at"] - _s["since"], 1)
        out["pull"] = dict(_s["pull"])
        w, h = 1344, 768
        times = []
        for k in range(3):
            t = time.time()
            images.generate(f"A quiet village street at dawn, test picture {k + 1}, cinematic light", "", w, h, work / f"img{k}.png", seed=k + 1, backend="comfyui")
            times.append(time.time() - t)
            log(f"Ảnh {k + 1}: {times[-1]:.1f} s")
        out["image_s"] = [round(x, 1) for x in times]
        t = time.time()
        images.animate(work / "img0.png", "A gentle breeze moves the trees", "long", work / "clip.mp4", seed=1)
        out["clip_s"] = round(time.time() - t, 1)
        log(f"Clip AI 5 giây: {out['clip_s']:.0f} s")
        t = time.time()
        music.generate("calm cinematic background music, soft piano and strings", "calm", 60, work / "music.mp3", seed=1)
        out["music_60s_s"] = round(time.time() - t, 1)
        log(f"Nhạc 60 giây: {out['music_60s_s']:.0f} s")
        try:
            from . import gpu_remote, myvoice

            names = myvoice.names()
            if names:
                refs = myvoice.job_refs(names[0])
                emo = next(iter(refs))
                items = [{"out": str(work / f"tts{k}.wav"), "ref": f"{names[0]}/{emo}", "parts": [txt]} for k, txt in enumerate(
                    ["Ngày xưa, ở một ngôi làng nhỏ ven sông, có một cậu bé rất thích nghe kể chuyện.",
                     "Mỗi tối, cậu ngồi bên bếp lửa, chờ ông nội bắt đầu câu chuyện mới.",
                     "Và đêm ấy, ông kể về một con thuyền không bao giờ cập bến."])]
                st = gpu_remote.tts({"refs": {f"{names[0]}/{emo}": refs[emo]}, "items": items, "cfg_value": 2.0, "steps": 10}, lambda n: None, log)
                out["tts"] = st
                speech = work / "speech16k.wav"
                from .proc import run

                run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", items[0]["out"], "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(speech)])
                t = time.time()
                got = gpu_remote.align(speech, "vi")
                out["align_s"] = round(time.time() - t, 1)
                log(f"Whisper nghe lại câu đầu ({out['align_s']:.0f} s): {' '.join(s['text'] for s in got.get('segments') or [])[:120]}")
            else:
                log("Chưa có giọng của tôi trên máy này: bỏ qua thử VoxCPM2 và Whisper.")
        except Exception as e:  # noqa: BLE001
            log(f"Thử giọng đọc lỗi: {str(e)[:300]}")
        try:
            from . import gpu_remote
            from .pipeline import sfx

            t = time.time()
            res = gpu_remote.sfx([{"key": "b", "prompt": "birds singing at dawn in a village", "negative": sfx.MM_NEG, "seconds": 8, "seed": 1,
                                   "image": str(work / "img0.png"), "video": "", "out": str(work / "sfx.wav")}], sfx.MM_VARIANT)
            out["sfx_s"] = round(time.time() - t, 1)
            log(f"Tiếng động MMAudio 8 giây: {out['sfx_s']:.0f} s ({'được' if (res.get('b') or {}).get('ok') else res.get('b')})")
        except Exception as e:  # noqa: BLE001
            log(f"Thử tiếng động lỗi: {str(e)[:300]}")
    finally:
        out["total_s"] = round(time.time() - t0, 1)
        out["cost"] = round((time.time() - (_s["since"] or t0)) / 3600 * float(_s["price"] or 0), 3)
        destroy("chạy thử xong", log)
        _history({"benchmark": out, "at": time.time()})
    log("Kết quả: " + json.dumps(out, ensure_ascii=False))
    return out
