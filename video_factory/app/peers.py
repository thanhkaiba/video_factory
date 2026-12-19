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
# Borrowing is by the hour (the owner, 2026-12-07): a lender lends to one machine at a time, at most LEASE_MAX; while
# lent it keeps its own videos waiting; when the time is up a video of its own goes first, and with none waiting the
# borrower must ask again. A lease no picture has used for IDLE_END ends early (the borrower is done).
LEASE_MAX = 3600
MANUAL_LEASE_MAX = 24 * 3600
MANUAL_IDLE_END = 600   # s a hand-borrowed lease ends without its borrower's renewal (it renews every 4 minutes)
IDLE_END = 600
_lease: dict = {"who": "", "until": 0.0, "at": 0.0, "manual": False}     # this machine lent to `who` until `until`; `at` = last seen in use
_mine: dict = {}       # borrower: {peer url: until} the leases this machine holds
_refused: dict = {}    # borrower: {peer url: when to ask again}
_granted: dict = {}    # borrower: {peer url: when its lease was granted} (a scan older than that still says "not lent")


def card_name() -> str:
    return str(config.get("cloud_worker_name") or "").strip() or socket.gethostname()


def gpu_short() -> str:
    """The graphics card as the owner names the machine ("NVIDIA GeForce RTX 5070" -> "RTX 5070"); "" without one."""
    from . import remote

    try:
        name = str((remote._gpus() or [{}])[0].get("name") or "")
    except Exception:  # noqa: BLE001 - a card without its graphics card name still answers
        return ""
    return name.replace("NVIDIA", "").replace("GeForce", "").replace("Laptop GPU", "Laptop").strip()


def card() -> dict:
    from . import jobs, peerjob, updater

    name = card_name()
    try:
        comfy = int(str(config.get("comfy_url") or "").rsplit(":", 1)[-1].strip("/") or 8188)
    except ValueError:
        comfy = 8188
    return {"app": "video-factory", "name": name, "version": updater.version(), "working": int(jobs.working() or 0),
            "lend": bool(config.get("lend_gpu")) and not config.rented(), "comfy": comfy, "commands": bool(config.get("peer_commands")),
            "lent_to": lent(), "lent_until": _lease["until"] if lent() else 0, "comfy_up": _comfy_alive(),
            "jobs": peerjob.VERSION, "can": _can(), "gpu": gpu_short()}


def _can() -> dict:
    """What this machine can run for another (peerjob: the voice, the sounds, the music), for the step's machine list."""
    from . import peerjob

    try:
        return peerjob.can()
    except Exception:  # noqa: BLE001
        return {}


def _comfy_alive() -> bool:
    from .pipeline import images

    try:
        return bool(images.comfy_alive())
    except Exception:  # noqa: BLE001
        return False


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
    me = card()["name"]
    why = ("không cho mượn card" if not c.get("lend") else "đang làm video của nó" if c.get("working")
           else f"đang cho {c.get('lent_to')} mượn" if c.get("lent_to") and c.get("lent_to") != me else "")
    return {"name": str(c.get("name") or p["host"]), "host": p["host"], "url": url, "ip": p["ip"], "version": str(c.get("version") or ""),
            "commands": bool(c.get("commands", True)),
            "working": int(c.get("working") or 0), "lend": bool(c.get("lend")), "free": not why, "why": why,
            "lent_to": str(c.get("lent_to") or ""), "lent_until": float(c.get("lent_until") or 0), "comfy_up": bool(c.get("comfy_up", True)),
            "jobs": int(c.get("jobs") or 0), "can": dict(c.get("can") or {}), "gpu": str(c.get("gpu") or "")[:24],
            "comfy_url": f"http://{p['ip']}:{int(c.get('comfy') or 8188)}"}


def scan(force: bool = False) -> list[dict]:
    """The owner's other machines that are on and run the app (looked at most every 30 s)."""
    if force or time.time() - _mem["at"] > 30:
        around = tailnet.around()
        with ThreadPoolExecutor(max_workers=8) as ex:
            _mem["list"] = [c for c in ex.map(_look, around) if c] if around else []
        _mem["at"] = time.time()
    return list(_mem["list"])


def doing() -> list[dict]:
    """What this machine is doing now, for the machines board: the video being made (its step and how far, from the
    queue), the work of every process here (app/activity: a sheet drawn, a picture drawn on a lent machine), and the
    pictures it draws for another machine. Each {"what", "pct" (None when unknown), "on", "secs"}."""
    from . import activity, db, jobs

    out = []
    try:
        vid = jobs.working()
        v = db.get_video(vid) if vid else None
        if v:
            out.append({"what": f"Video #{vid} {(v.get('topic') or '')[:60]}: {v.get('step') or v.get('stage') or 'đang làm'}",
                        "pct": round(float(v.get("progress") or 0) * 100), "on": "", "secs": None})
    except Exception:  # noqa: BLE001
        pass
    out += [{k: e.get(k) for k in ("what", "pct", "on", "secs")} for e in activity.now()]
    try:
        from .pipeline import images

        s = images.serving(within=60)
        if s and s.get("worker"):
            out.append({"what": f"Đang vẽ ảnh cho {s['worker']}", "pct": None, "on": "", "secs": None})
    except Exception:  # noqa: BLE001
        pass
    return out


_stats_at: dict = {}   # comfy url -> (at, stats)


def stats_of(comfy_url: str) -> dict | None:
    """A lent machine's numbers (its app's /api/peer/stats) by its ComfyUI address, asked at most every 15 s; None
    when it is not one of the owner's machines around or runs a version without them."""
    hit = _stats_at.get(comfy_url)
    if hit and time.time() - hit[0] < 15:
        return hit[1]
    p = next((x for x in scan() if x.get("comfy_url") == comfy_url), None)
    st = None
    if p:
        try:
            st = (_get(f"{p['url']}/api/peer/stats", timeout=6) or {}).get("stats")
        except Exception:  # noqa: BLE001
            st = None
    _stats_at[comfy_url] = (time.time(), st)
    return st


def board() -> list[dict]:
    """The home page's machines board: this machine and every one around, each with its numbers (remote.snapshot; None
    when it does not answer), its state and its page."""
    from . import remote

    me = card()
    mine = doing()
    rows = [{**me, "me": True, "url": "", "stats": remote.snapshot(), "doing": [d for d in mine if not d.get("on")]}]

    def one(p: dict) -> dict:
        try:
            got = _get(f"{p['url']}/api/peer/stats", timeout=6) or {}
        except Exception:  # noqa: BLE001 - asleep, or an older version without the numbers
            got = {}
        # what this machine has it draw (known here even when it runs an older version), then its own word
        here = [{**d, "what": d["what"] + f" (cho {me['name']})"} for d in mine if d.get("on") and d["on"] == p.get("comfy_url")]
        theirs = [d for d in got.get("doing") or [] if me["name"] not in (d.get("what") or "")]
        held = ""
        if p.get("lent_to") == me["name"] and p.get("comfy_url"):
            from .pipeline import images

            held = images._helper_load(p["comfy_url"])
        return {**p, "me": False, "stats": got.get("stats"), "doing": here + theirs, "held": held}

    around = scan()
    if around:
        with ThreadPoolExecutor(max_workers=8) as ex:
            rows += list(ex.map(one, around))
    return rows


# The home page's board kept warm (owner, 2026-12-09: "lấy thông tin ngầm 5s/lần để lúc mở app k phải load"): read
# every BOARD_EVERY seconds in the background, the page served from it at once.
BOARD_EVERY = 5
_board: dict = {"at": 0.0, "rows": []}


def board_cached() -> list[dict]:
    if time.time() - _board["at"] > 30 or not _board["rows"]:   # the keeper not running (yet): read now
        _board.update(rows=board(), at=time.time())
    return _board["rows"]


def keep_board() -> None:
    """Started once with the app: the board read every few seconds, for as long as the app runs."""
    import threading

    def run() -> None:
        while True:
            t0 = time.time()
            try:
                _board.update(rows=board(), at=time.time())
            except Exception:  # noqa: BLE001 - a machine that fails to answer must not stop the keeper
                pass
            time.sleep(max(1.0, BOARD_EVERY - (time.time() - t0)))

    threading.Thread(target=run, daemon=True, name="board").start()


def helpers() -> list[str]:
    """The ComfyUIs of the machines around that lent themselves to this one now ("Dùng máy phụ" on, pictures ticked):
    a free one is asked for an hour (grant on its side), and asked again when the hour is nearly up."""
    if not (config.get("helpers_on") and config.get("help_images")):
        return []
    now, out, me = time.time(), [], card()["name"]
    pick = str(config.get("peer_pick") or "")   # the video's step runs on that machine only (app/steps.py)
    for p in scan():
        if pick and pick != "*" and p.get("name") != pick:
            continue
        url = p["url"]
        if url in _mine and p.get("lent_to") != me and _mem["at"] >= _granted.get(url, 0):   # the lender no longer counts it (unused, restarted)
            _mine.pop(url, None)
        if _mine.get(url, 0) - now > 90:
            if p.get("comfy_up", True):   # lent, its ComfyUI still starting: not drawn on yet
                out.append(p["comfy_url"])
            continue
        if not p["free"] or _refused.get(url, 0) > now:
            continue
        try:
            got = _post(f"{url}/api/peer/lease", {"who": card()["name"], "minutes": 60}, {"X-VF-Peer": card()["name"].encode("ascii", "replace").decode()}, timeout=10)
            _mine[url], _granted[url] = float(got.get("until") or 0), time.time()
            if p.get("comfy_up", True):
                out.append(p["comfy_url"])
        except Exception:  # noqa: BLE001 - refused (its own video first, lent to another) or gone: asked again in a minute
            _mine.pop(url, None)
            _refused[url] = now + 60
    return out


# ---- the lender's side ----

def _busy() -> int:
    from . import jobs

    return int(jobs.working() or 0)


def _own_waiting() -> bool:
    """A video of this machine's own waits in its queue (and the queue is not paused by hand)."""
    from . import db, jobs

    return not jobs.HOLD.exists() and bool(db.next_queued())


def _drawing_for_others() -> bool:
    from .pipeline import images

    try:
        return bool(images.serving(within=120))
    except Exception:  # noqa: BLE001
        return False


def _jobs_for_others() -> bool:
    from . import peerjob

    try:
        return peerjob.STORE.busy()
    except Exception:  # noqa: BLE001
        return False


def lent() -> str:
    """Who this machine is lent to now ("" = nobody): the lease runs, and was used lately (or borrowed explicitly)."""
    now = time.time()
    if not _lease["who"] or _lease["until"] <= now:
        if _lease.get("manual"):
            _lease["manual"] = False
        return ""
    if _drawing_for_others() or _jobs_for_others():
        _lease["at"] = now
    if not _lease.get("manual") and now - _lease["at"] > IDLE_END:
        _lease.update(who="", until=0.0, at=0.0, manual=False)
        return ""
    if _lease.get("manual"):
        # a lease borrowed by hand lives on its borrower's renewals (every few minutes, peer_studio's keeper): its app
        # gone or closed, the machine is free again in minutes, not at the lease's end (up to 24 h); and after an
        # hour this machine's own waiting video comes first (the owner: hourly borrowing, a GPU never waits)
        if now - _lease["at"] > MANUAL_IDLE_END or (now - _lease.get("since", now) > LEASE_MAX and _own_waiting()):
            _lease.update(who="", until=0.0, at=0.0, manual=False)
            return ""
    return _lease["who"]


def grant(who: str, minutes: float, manual: bool = False) -> dict:
    """Another machine asks to borrow this one for `minutes` (1 h auto, up to 24 h manual). Returns {"until"}; ValueError: refused."""
    who = str(who or "").strip()[:80]
    if not who:
        raise ValueError("Thiếu tên máy mượn.")
    if not config.get("lend_gpu") or config.rented():
        raise ValueError("Máy này không cho mượn card.")
    if _busy():
        raise ValueError("Máy này đang làm video của nó.")
    held = lent()
    if held and held != who:
        raise ValueError(f"Máy này đang cho {held} mượn.")
    if _own_waiting():
        raise ValueError("Máy này có video của nó đang chờ: video đó làm trước.")
    now = time.time()
    cap = MANUAL_LEASE_MAX if manual else LEASE_MAX
    since = _lease.get("since", now) if held == who else now
    _lease.update(who=who, until=now + min(max(float(minutes or 0), 1) * 60, cap), at=now, manual=bool(manual), since=since)
    _comfy_up()
    return {"until": _lease["until"], "who": who, "manual": bool(manual)}


def release_lender(who: str) -> dict:
    """The borrower returns this machine early so its card is free immediately."""
    who = str(who or "").strip()[:80]
    held = lent()
    if held and held != who:   # (only the borrower itself returns it)
        raise ValueError(f"Máy này đang cho {held} mượn.")
    _lease.update(who="", until=0.0, at=0.0, manual=False)
    return {"ok": True}


def lease(p: dict) -> float:
    """The borrower's side for a job (peerjob): the machine `p` around lent to this one for an hour (asked again when
    less than 90 s are left). Returns until when. ValueError: refused (its own video first, lent to another)."""
    url, now, me = p["url"], time.time(), card()["name"]
    if _mine.get(url, 0) - now > 90 and p.get("lent_to") in ("", me):
        return _mine[url]
    got = _post(f"{url}/api/peer/lease", {"who": me, "minutes": 60}, {"X-VF-Peer": me.encode("ascii", "replace").decode()}, timeout=20)
    _mine[url], _granted[url] = float(got.get("until") or 0), time.time()
    return _mine[url]


def _comfy_up() -> None:
    """Lent: its ComfyUI started if it is not running (after an update or a restart it is not), and shared on the
    tailnet again - in the background; the borrower draws on it once its card says comfy_up."""
    import threading

    def go() -> None:
        from .setup import comfy

        try:
            comfy.ensure_running(log=lambda m: print("[lend] " + str(m)))
            port = int(str(config.get("comfy_url") or "").rsplit(":", 1)[-1].strip("/") or 8188)
            tailnet.share(PORT, port)
        except Exception as e:  # noqa: BLE001 - the borrower sees comfy_up false and draws elsewhere
            print(f"[lend] ComfyUI không bật được: {e}")

    threading.Thread(target=go, daemon=True).start()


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


# ---- a channel sent to another of the owner's machines (the owner, 2026-12-07: "có option gửi kênh, bấm gửi cấu hình
# kênh cho máy peer"): its settings, characters and book plan. Never its videos, never its YouTube/Facebook logins.

def pack_channel(cid: int) -> dict:
    from . import db, handover

    ch = db.get_channel(cid)
    if not ch:
        raise ValueError("Không có kênh này.")
    files, skipped = handover._files(cid)
    cfg = {k: v for k, v in ch["config"].items() if k not in handover.LOCAL_KEYS}
    return {"name": ch["name"], "config": cfg, "files": files, "skipped": skipped, "from": card()["name"]}


def take_channel(pack: dict) -> dict:
    """A channel another machine sent: a new channel here, or the one of that name updated. Its steps run where this
    machine runs them: on its own card unless it rents GPUs. Returns {id, name, updated}."""
    import base64

    from . import db, handover
    from .pipeline import book

    name = str(pack.get("name") or "").strip()[:200]
    if not name:
        raise ValueError("Gói kênh không có tên.")
    cfg = {k: v for k, v in dict(pack.get("config") or {}).items() if k not in handover.LOCAL_KEYS}
    if not config.rented():   # a machine on its own card: every step here ("peer"/"rent" were the sender's places)
        cfg["where"] = {k: "local" for k in (cfg.get("where") or {})}
        cfg["factory"] = "local"
    same = next((c for c in db.list_channels() if c["name"] == name and not c["config"].get("hub_key")), None)
    cid = db.save_channel(same["id"] if same else None, name, {**(same["config"] if same else {}), **cfg})
    for rel, blob in dict(pack.get("files") or {}).items():
        kind, _, fname = base64.urlsafe_b64decode(rel + "=" * (-len(rel) % 4)).decode("utf-8", "replace").partition("/")
        if kind not in ("cast", "books") or not fname or "/" in fname or "\\" in fname or ".." in fname:
            continue
        folder = (config.DATA / "cast" / str(cid)) if kind == "cast" else book.folder(cid)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / fname).write_bytes(base64.b64decode(blob))
    return {"id": cid, "name": name, "updated": bool(same)}


def send_channel(cid: int, url: str) -> dict:
    """Send a channel to a machine found around (only those: never an address typed in)."""
    peer = next((p for p in scan() if p["url"] == str(url or "").rstrip("/")), None)
    if not peer:
        raise ValueError("Không thấy máy này trong các máy xung quanh. Bấm Tìm lại rồi thử lại.")
    got = _post(f"{peer['url']}/api/peers/channel", pack_channel(cid), {"X-VF-Peer": card()["name"].encode("ascii", "replace").decode()}, timeout=180)
    return {**got, "to": peer["name"]}
