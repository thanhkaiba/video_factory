"""Image generation through a local ComfyUI server.

A workflow is a ComfyUI "API format" JSON file in workflows/. Values written as
"%PROMPT%", "%NEGATIVE%", "%SEED%", "%WIDTH%", "%HEIGHT%" are filled
in per image. A workflow exported straight from ComfyUI with no placeholders
also works: the sampler's positive prompt, seed and latent size are found by
following the node links.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from PIL import Image, ImageDraw

from .. import config, http


class ImageError(RuntimeError):
    pass


def size_for(fmt: str) -> tuple[int, int]:
    long_edge = int(config.get("image_long_edge") or 1344)
    short_edge = -(-long_edge * 9 // 16 // 16) * 16  # rounded up to a multiple of 16: 1344 -> 768, 1920 -> 1088
    return (short_edge, long_edge) if fmt == "short" else (long_edge, short_edge)


def list_workflows(kind: str = "image") -> list[str]:
    """Workflows by kind: file names starting with music_, video_ or sfx_ are music / image-to-video / sound effects,
    the rest are images."""
    def kind_of(name: str) -> str:
        return "music" if name.startswith("music_") else "video" if name.startswith("video_") else "sfx" if name.startswith("sfx_") else "image"

    return sorted(p.name for p in config.WORKFLOWS.glob("*.json") if kind_of(p.name) == kind)


def _fill(node, values: dict):
    if isinstance(node, dict):
        return {k: _fill(v, values) for k, v in node.items()}
    if isinstance(node, list):
        return [_fill(v, values) for v in node]
    if isinstance(node, str):
        if node in values:  # whole-value placeholder keeps the native type (int for seed/size)
            return values[node]
        for k, v in values.items():
            node = node.replace(k, str(v))
    return node


def _patch_by_links(wf: dict, values: dict) -> None:
    """For workflows without placeholders: locate prompt/seed/size nodes via the sampler."""

    def text_node(ref):
        seen = set()
        while isinstance(ref, list) and ref and ref[0] in wf and ref[0] not in seen:
            seen.add(ref[0])
            inputs = wf[ref[0]].get("inputs", {})
            for key in ("text", "prompt", "text_g"):
                if isinstance(inputs.get(key), str):
                    return inputs, key
            ref = inputs.get("conditioning") or inputs.get("positive")
        return None

    for node in wf.values():
        inputs = node.get("inputs", {})
        ctype = node.get("class_type", "")
        for key in ("seed", "noise_seed"):
            if isinstance(inputs.get(key), int):
                inputs[key] = values["%SEED%"]
        if "positive" in inputs and "Sampler" in ctype or ctype in ("CFGGuider", "BasicGuider"):
            for slot, val in (("positive", "%PROMPT%"), ("conditioning", "%PROMPT%"), ("negative", "%NEGATIVE%")):
                found = text_node(inputs.get(slot))
                if found:
                    found[0][found[1]] = values[val]
        if ctype.startswith("Empty") and isinstance(inputs.get("width"), int) and isinstance(inputs.get("height"), int):
            inputs["width"], inputs["height"] = values["%WIDTH%"], values["%HEIGHT%"]


def build_workflow(name: str, values: dict) -> dict:
    """Load workflows/<name> and fill it. `values` maps placeholders such as %PROMPT% to their value."""
    path = config.WORKFLOWS / name
    if not path.exists():
        raise ImageError(f"Không tìm thấy workflow {name} trong thư mục workflows/.")
    raw = path.read_text(encoding="utf-8")
    wf = json.loads(raw)
    if "nodes" in wf and "links" in wf:
        raise ImageError(f"{name} là workflow dạng giao diện. Trong ComfyUI hãy chọn Export (API) rồi lưu lại.")
    if "%PROMPT%" in raw:
        return _fill(wf, values)
    _patch_by_links(wf, {"%NEGATIVE%": "", "%WIDTH%": 1024, "%HEIGHT%": 1024, **values})
    return wf


def comfy_alive() -> bool:
    return http.alive(config.get("comfy_url").rstrip("/") + "/system_stats")


_cool = {"said": 0.0}
_log_hook = None   # set by the job runner: where the rests are said


def gpu_temp() -> float | None:
    """The hottest NVIDIA card's temperature now (degrees C), or None when it cannot be read."""
    from .. import smi

    out = smi.query("temperature.gpu")
    if out is None:
        return None
    try:
        vals = [float(x) for x in out.split() if x.strip().replace(".", "", 1).isdigit()]
        return max(vals) if vals else None
    except Exception:  # noqa: BLE001
        return None


def keep_cool(log=None) -> None:
    """"Giữ mát": a card at keep_cool_hot degrees or more rests before its next job until it is down to keep_cool_ok
    (at most 10 minutes; a laptop drawing hundreds of pictures in a row runs at its limit for hours otherwise)."""
    if not config.get("keep_cool"):
        return
    hot, ok = float(config.get("keep_cool_hot") or 85), float(config.get("keep_cool_ok") or 78)
    t = gpu_temp()
    if t is None or t < hot:
        return
    start = time.time()
    if log and time.time() - _cool["said"] > 600:
        _cool["said"] = time.time()
        log(f"Giữ mát: card đồ hoạ {t:.0f}°C, nghỉ cho xuống {ok:.0f}°C rồi vẽ tiếp.")
    while time.time() - start < 600:
        time.sleep(10)
        t = gpu_temp()
        if t is None or t <= ok:
            break
    _cool["rested"] = _cool.get("rested", 0.0) + (time.time() - start)


# --- helper machines --------------------------------------------------------------------------------------------
# Another machine of the owner's on the same network can draw pictures too: its ComfyUI (started with --listen, the
# port open to the network) is named in `comfy_helpers`. A video's pictures and thumbnails are then drawn on both at
# once - each picture on whichever is free; the AI clips and sounds stay on this machine. A helper is used only while
# its ComfyUI has nothing else to do (it is making its own video otherwise), and one that fails is left alone for ten
# minutes: the picture is drawn here instead.
_tls = threading.local()
_lease_lock = threading.Condition()
_leased: set = set()
_helper_bad: dict = {}    # url -> until
_helper_idle: dict = {}   # url -> (when looked, idle)
_ours: set = set()        # prompt ids this machine sent to a helper
_drawn_by: dict = {}      # helper -> pictures it drew (since this app started)


def _base() -> str:
    return (getattr(_tls, "base", None) or config.get("comfy_url")).rstrip("/")


def helpers() -> list[str]:
    """The helpers that may draw now: ComfyUIs on this network (comfy_helpers, by address) and the owner's other
    machines through the hub ("hub:<machine>": "Dùng máy phụ", app/helper.py)."""
    if config.rented():   # "GPU thuê": the rented machine draws everything, no helper (and no hub)
        return []
    own = config.get("comfy_url").rstrip("/")
    out = []
    for u in re.split(r"[\s,;]+", str(config.get("comfy_helpers") or "")):
        u = u.strip().rstrip("/")
        if u and u != own:
            out.append(u if u.startswith("http") else "http://" + u)
    try:   # the owner's machines around, found on his Tailscale network (app/peers.py): asked directly, no hub
        from .. import peers

        out += [u for u in peers.helpers() if u not in out and u != own]
    except Exception:  # noqa: BLE001
        pass
    try:
        from .. import helper

        out += [f"hub:{w}" for w in helper.machines("images")]
    except Exception:  # noqa: BLE001 - the hub is out of reach: this machine draws
        pass
    if config.get("help_hf_space") and config.get("hf_token"):   # the free Klein Space, with the owner's HF token
        out.append(SPACE)
    return out


# The owner, 2026-12-21: "Máy có token HF đấy, dùng token HF vẽ song song cho nhanh". FLUX 3 Klein on Black Forest
# Labs' public Space (app/trialspace.py) draws scene pictures beside the ComfyUIs: same words, same reference pictures,
# same check. Only plain scene pictures (no regions, no repairs); its daily quota spent, it rests until the next day.
SPACE = "hfspace:klein"


def on_space() -> bool:
    return getattr(_tls, "base", None) == SPACE


def _space_generate(prompt: str, width: int, height: int, out: Path, seed: int, refs: list[Path] | None) -> None:
    from io import BytesIO

    from PIL import Image

    from .. import trialspace

    try:
        raw = trialspace.generate(prompt, width, height, refs=list(refs or [])[:6], seed=seed)
    except trialspace.Spent as e:
        _helper_bad[SPACE] = time.time() + 20 * 3600
        if _log_hook:
            _log_hook("Hugging Face: hết lượt vẽ miễn phí hôm nay, các ảnh còn lại vẽ trên máy kia.")
        raise ImageError(f"Hugging Face Space: {e}") from e
    except Exception as e:  # noqa: BLE001 - the Space busy or down: rests ten minutes
        _helper_bad[SPACE] = time.time() + 600
        raise ImageError(f"Hugging Face Space: {str(e)[:200]}") from e
    im = Image.open(BytesIO(raw)).convert("RGB")
    if im.size != (width, height):
        im = im.resize((width, height), Image.LANCZOS)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "PNG")


def helper_name(url: str) -> str:
    if url == SPACE:
        return "Hugging Face Space"
    if url.startswith("hub:"):
        from .. import helper

        return helper.name_of(url[4:])
    return url.split("//")[-1]


# Borrowing politely (the owner, 2026-12-07): a lent machine under heavy load is given no picture until it eases, even
# with the lease granted. Its ComfyUI tells memory and graphics memory (any version); its app (a newer version) tells
# the card's temperature and the processor's load.
LOAD_RAM = 0.92        # share of the memory in use
LOAD_VRAM_FREE = 2.5   # GB of graphics memory left (protects 12 GB 5070 / 16 GB 4090 cards from spilling to shared RAM)
LOAD_TEMP = 85         # °C of the card
LOAD_CPU = 95          # % of the processor
_helper_load_at: dict = {}   # url -> (at, why)
# url -> when this machine last drew there. ComfyUI keeps the model it loaded for us in the card (FLUX Klein int8 leaves
# ~2 GB free on the 12 GB 5070, 2026-12-18), so its graphics memory says nothing about other programs while we use it.
_drew_at: dict = {}
OUR_VRAM_S = 600


def _ours_loaded(url: str) -> bool:
    """The model filling that ComfyUI's card was loaded for this machine: it drew for us lately (this run), or the last
    picture its ComfyUI drew was ours (after this app restarted) within the hour."""
    if time.time() - _drew_at.get(url, 0) <= OUR_VRAM_S:
        return True
    try:
        last = next(iter((http.get_json(url + "/history?max_items=1", timeout=5) or {}).values()), None)
        extra = last["prompt"][3] if last and len(last.get("prompt") or []) > 3 and isinstance(last["prompt"][3], dict) else {}
        mine = str(extra.get("client_id") or "").startswith(f"vfhelp|{_me()}|")
        return mine and time.time() - float(extra.get("create_time") or 0) / 1000 <= 6 * OUR_VRAM_S
    except Exception:  # noqa: BLE001
        return False


def _helper_load(url: str) -> str:
    """Why a lent machine is too loaded to be given a picture now ('' when it is not), asked at most every 15 s."""
    hit = _helper_load_at.get(url)
    if hit and time.time() - hit[0] < 15:
        return hit[1]
    why = []
    try:
        st = http.get_json(url + "/system_stats", timeout=5)
        sy, dev = st.get("system") or {}, (st.get("devices") or [{}])[0]
        if sy.get("ram_total") and 1 - float(sy.get("ram_free") or 0) / float(sy["ram_total"]) >= LOAD_RAM:
            why.append(f"RAM {round(100 * (1 - float(sy['ram_free']) / float(sy['ram_total'])))}%")
        if dev.get("vram_total") and float(dev.get("vram_free") or 0) / 1024 ** 3 < LOAD_VRAM_FREE and not _ours_loaded(url):
            why.append(f"VRAM còn {float(dev.get('vram_free') or 0) / 1024 ** 3:.1f} GB")
    except Exception:  # noqa: BLE001 - not answering is judged by _helper_free
        pass
    try:
        from .. import peers

        app = peers.stats_of(url) or {}
        t = max((g.get("temp") or 0 for g in app.get("gpus") or []), default=0)
        if t >= LOAD_TEMP:
            why.append(f"card {round(t)}°C")
        # (its processor busy with our own picture is no reason to wait: the 4090 paid by the hour stood idle for
        # "CPU 100%" while it drew for us, 2026-12-19)
        if float(app.get("cpu") or 0) >= LOAD_CPU and not _ours_loaded(url):
            why.append(f"CPU {round(float(app['cpu']))}%")
    except Exception:  # noqa: BLE001
        pass
    out = ", ".join(why)
    if out and not (hit and hit[1]):
        msg = f"Máy {helper_name(url)} đang tải cao ({out}): chưa giao ảnh, chờ máy dịu lại."
        print(msg, flush=True)
        if _log_hook:
            _log_hook(msg)
    _helper_load_at[url] = (time.time(), out)
    return out


def _helper_free(url: str) -> bool:
    """Up, and its ComfyUI has nothing queued that this machine did not send (asked at most every 15 s)."""
    if _helper_bad.get(url, 0) > time.time():
        return False
    if url == SPACE:   # (its quota or an error benches it in _helper_bad)
        return True
    if url.startswith("hub:"):   # the hub's list says which machines are free (helper.machines)
        from .. import helper

        return url[4:] in helper.machines("images")
    hit = _helper_idle.get(url)
    if hit and time.time() - hit[0] < 15:
        return hit[1]
    try:
        q = http.get_json(url + "/queue", timeout=5)
        ids = [x[1] for x in (q.get("queue_running") or []) + (q.get("queue_pending") or []) if isinstance(x, list) and len(x) > 1]
        idle = all(i in _ours for i in ids) and not _helper_load(url)
    except Exception:  # noqa: BLE001 - off, or not reachable from here
        idle = False
        _helper_bad[url] = time.time() + 120
    _helper_idle[url] = (time.time(), idle)
    return idle


def helper_slots() -> int:
    """How many pictures can be drawn at once now: this machine and each helper that is free."""
    return 1 + sum(1 for u in helpers() if _helper_free(u))


PEER_WAIT = 1800   # a picture for the peers waits this long for one to be free, then the step stops and says why


# Several videos drawing at once (a picture batch, picbatch.py) take the machine in turns: one picture of each video,
# then the next (owner, 2026-12-19: "video 1 gen 1 ảnh, ảnh đó vào review thì ảnh video 2 lại vào"). A video whose
# picture is being checked waits for nothing: the others draw meanwhile.
_waiting_by: dict = {}   # video -> threads of it waiting for a machine
_last_by: dict = {}      # video -> when it last got one


def _its_turn(who) -> bool:
    if who is None:
        return True
    mine = _last_by.get(who, 0.0)
    return all(_last_by.get(w, 0.0) >= mine for w in _waiting_by if w != who and w is not None)


@contextmanager
def drawing_on(prefer_helper: bool = False, cancel=None, who=None, space_ok: bool = False):
    """Lease a ComfyUI for one picture: this machine's, or a free helper's (first, with prefer_helper). Waits while
    every one is drawing. Inside, every ComfyUI call of this thread goes to the leased one. A channel whose pictures
    are drawn on Google Flow (config flow_images) leases none. `who` (the video): videos waiting together take turns."""
    if config.get("flow_images"):
        yield None
        return
    own = config.get("comfy_url").rstrip("/")
    peer_only, since = bool(config.get("peer_only")), time.time()
    with _lease_lock:
        _waiting_by[who] = _waiting_by.get(who, 0) + 1
        try:
            while True:
                lent = [u for u in helpers() if space_ok or u != SPACE]   # (the Space draws plain scene pictures only)
                free = [u for u in lent if u not in _leased and _helper_free(u)]
                order = free if peer_only else (free + [own]) if prefer_helper else ([own] + free)
                if free or any(u in _leased for u in lent):
                    # a machine busy with our own pictures (another video of the batch) is no machine missing: the
                    # wait counts only while none is there for us (#133, 2026-12-19: a JP picture waited its turn behind
                    # RO and PL for 30 minutes on the one lent 4090 and the step stopped, "no machine free")
                    since = time.time()
                if peer_only and not free and time.time() - since > PEER_WAIT:
                    raise RuntimeError("Bước vẽ ảnh chạy trên máy khác của bạn nhưng không có máy nào rảnh và cho mượn (Cài đặt → Máy xung quanh).")
                pick = next((u for u in order if u not in _leased), None)
                if pick and _its_turn(who):
                    _leased.add(pick)
                    if who is not None:
                        _last_by[who] = time.time()
                    break
                if cancel:   # the video cancelled while it waits for a free machine (it waited on, #129's scene 40)
                    cancel()
                _lease_lock.wait(timeout=2)
        finally:
            _waiting_by[who] -= 1
            if _waiting_by[who] <= 0:
                _waiting_by.pop(who, None)
            _lease_lock.notify_all()
    prev = getattr(_tls, "base", None)
    _tls.base = pick if pick != own else None
    if pick != own:
        _drew_at[pick] = time.time()
    try:
        yield pick
    finally:
        if pick != own:
            _drew_at[pick] = time.time()
        _tls.base = prev
        with _lease_lock:
            _leased.discard(pick)
            _lease_lock.notify_all()


def on_helper() -> bool:
    return bool(getattr(_tls, "base", None))


# Who a picture is drawn for, on a helper: sent as the prompt's client_id ("vfhelp|<worker>|<hub job>|<video>"), so that
# the helper machine sees in its own ComfyUI that it is drawing for another machine (serving): it then takes no video of
# its own, installs no update, and tells the portal what it does.
_help_tag = {"v": ""}


def help_as(worker: str, hub_job: str, vid: int) -> None:
    _help_tag["v"] = f"{worker}|{hub_job}|{vid}"


_serv: dict = {"at": 0.0, "v": None}


def _me() -> str:
    """This machine's name, for a helper on the network (comfy_helpers) to see who it draws for (serving)."""
    try:
        from .. import cloud

        return cloud.worker_id() or "lan"
    except Exception:  # noqa: BLE001
        return "lan"


def _cid(entry) -> str:
    x = entry[3] if isinstance(entry, list) and len(entry) > 3 and isinstance(entry[3], dict) else {}
    return str(x.get("client_id") or "")


def serving(within: float = 300) -> dict | None:
    """This machine's ComfyUI is drawing for another machine, or did within the last `within` seconds:
    {"worker", "hub", "vid", "at"} (asked at most every 20 s), else None."""
    try:   # drawing through the hub (app/helper.py): known at once, also while its ComfyUI starts
        from .. import helper

        h = helper._hint["v"]
        if h and time.time() * 1000 - h["at"] < within * 1000:
            return h
    except Exception:  # noqa: BLE001
        pass
    if time.time() - _serv["at"] < 20:
        return _serv["v"]
    _serv["at"] = time.time()
    out, now = None, time.time() * 1000
    try:
        base = config.get("comfy_url").rstrip("/")
        seen = []
        q = http.get_json(base + "/queue", timeout=3)
        for x in (q.get("queue_running") or []) + (q.get("queue_pending") or []):
            if _cid(x).startswith("vfhelp|"):
                seen.append((now, _cid(x)))
        h = http.get_json(base + "/history", params={"max_items": 8}, timeout=3) or {}
        for e in h.values():
            cid = _cid((e or {}).get("prompt"))
            if cid.startswith("vfhelp|"):
                msgs = ((e.get("status") or {}).get("messages") or [])
                ts = max([int(m[1].get("timestamp") or 0) for m in msgs if isinstance(m, list) and len(m) > 1 and isinstance(m[1], dict)] or [0])
                seen.append((ts or now, cid))
        if seen:
            ts, cid = max(seen)
            if now - ts < within * 1000:
                _, w, job, vid = (cid.split("|") + ["", "", ""])[:4]
                out = {"worker": w, "hub": job, "vid": int(vid) if vid.isdigit() else 0, "at": int(ts)}
    except Exception:  # noqa: BLE001 - no ComfyUI here, or it is starting: not drawing for anyone
        out = None
    _serv["v"] = out
    return out


_MODEL_FILE = re.compile(r"\.(safetensors|gguf|ckpt|pt|pth|bin|sft)$")
_fits: dict = {}   # (helper, model files) -> list of the model files it lacks


def _missing_models(base: str, workflow: dict) -> list[str]:
    """The model files this workflow names that the helper's ComfyUI does not have (each node's choices, as its
    /object_info lists them): drawn there without them, its picture would not be this machine's."""
    files = sorted({(n.get("class_type"), k, v) for n in workflow.values() if isinstance(n, dict)
                    for k, v in (n.get("inputs") or {}).items() if isinstance(v, str) and _MODEL_FILE.search(v)})
    key = (base, json.dumps(files))
    if key in _fits:
        return _fits[key]
    lacks, info = [], {}
    for cls, k, v in files:
        if cls not in info:
            info[cls] = (http.get_json(f"{base}/object_info/{cls}", timeout=10) or {}).get(cls) or {}
        spec = info[cls].get("input") or {}
        entry = (spec.get("required") or {}).get(k) or (spec.get("optional") or {}).get(k) or [None]
        choices = entry[0]
        if choices == "COMBO" and len(entry) > 1 and isinstance(entry[1], dict):   # newer ComfyUI: ["COMBO", {"options": [...]}]
            choices = entry[1].get("options")
        if not info[cls]:
            lacks.append(f"node {cls}")
        elif isinstance(choices, list) and v not in choices:
            lacks.append(v)
    _fits[key] = sorted(set(lacks))
    return _fits[key]


def _comfy_run(workflow: dict, kind: str = "images", timeout: float = 1800, client_id: str | None = None, known_pid: str | None = None) -> bytes:
    """_comfy_run_once; a picture drawn on another machine is shown on the home page's machines board (app/activity)."""
    base = _base()
    if base.startswith("hub:") or not on_helper():
        return _comfy_run_once(workflow, kind, timeout, client_id, known_pid)
    from .. import activity

    key = f"draw:{base}:{threading.get_ident()}"
    activity.begin(key, getattr(_tls, "label", None) or "Vẽ 1 ảnh", on=base)
    try:
        return _comfy_run_once(workflow, kind, timeout, client_id, known_pid)
    finally:
        activity.end(key)


def _comfy_run_once(workflow: dict, kind: str = "images", timeout: float = 1800, client_id: str | None = None, known_pid: str | None = None) -> bytes:
    """Queue a workflow and return the bytes of its first output file (`kind`: images | audio). `known_pid`: the run is
    already queued there (a rented machine that had it before this PC lost its answer): wait for it, send nothing."""
    base = _base()
    if base.startswith("hub:"):   # another machine of the owner's draws it (app/helper.py)
        from .. import helper

        try:
            return helper.draw(base[4:], workflow, list(getattr(_tls, "refs", None) or []), _help_tag["v"])
        finally:
            _tls.refs = []
    if not on_helper() and not known_pid:
        keep_cool(_log_hook)
    try:
        if known_pid:
            raise _Known(known_pid)
        helper = on_helper()
        if helper:
            lacks = _missing_models(base, workflow)
            if lacks:   # not drawn there: a picture made without this machine's model files would not match the others
                raise ImageError("máy phụ thiếu " + ", ".join(lacks[:4]))
        cid = client_id or (f"vfhelp|{_help_tag['v'] or _me() + '||0'}" if helper else uuid.uuid4().hex)
        pid = http.post_json(base + "/prompt", body={"prompt": workflow, "client_id": cid}, timeout=60)["prompt_id"]
        if helper:
            _ours.add(pid)
    except _Known as k:
        pid = k.pid
    except http.HttpError as e:
        hint = " (thiếu file model? Xem tab Hệ thống)" if "not in" in str(e) or "value_not_in_list" in str(e) else ""
        raise ImageError(f"ComfyUI từ chối workflow{hint}: {e}") from e
    deadline = time.time() + timeout
    lost = 0.0   # since when the machine has not answered (0: it answers)
    while time.time() < deadline:
        time.sleep(1.0)
        try:
            hist = http.get_json(f"{base}/history/{pid}", timeout=30).get(pid)
        except http.HttpError:
            # the picture goes on being drawn there: a network blip is waited out, not a failed picture. Tập 4 (2026-12-07):
            # one unanswered look at the 4090's history over a Tailscale relay stopped the whole drawing stage, twice
            lost = lost or time.time()
            if time.time() - lost > POLL_GRACE:
                raise
            time.sleep(5)
            continue
        lost = 0.0
        if not hist:
            continue
        status = hist.get("status", {})
        if status.get("status_str") == "error":
            errs = [m[1] for m in status.get("messages", []) if m and m[0] == "execution_error"]
            msgs = [e.get("exception_message", "") for e in errs]
            where = ""
            if errs:   # which node, and the last lines of its traceback: on a rented machine its log is gone with it
                tb = "".join(errs[0].get("traceback") or [])[-600:].strip()
                where = f" [node {errs[0].get('node_type') or errs[0].get('node_id') or '?'}]" + (" " + tb if tb else "")
            raise ImageError("ComfyUI báo lỗi khi chạy workflow: " + (msgs[0].strip()[:400] if msgs else "xem data/comfyui.log") + where)
        for node_out in hist.get("outputs", {}).values():
            items = node_out.get(kind) or []
            if not items:  # video/audio nodes vary (images|gifs|videos|audio); take any file output
                for val in node_out.values():
                    if isinstance(val, list) and val and isinstance(val[0], dict) and "filename" in val[0]:
                        items = val
                        break
            for item in items:
                return _fetch_view(base, item)
        if status.get("completed"):
            raise ImageError("Workflow chạy xong nhưng không có file đầu ra (thiếu node Save?).")
    raise ImageError("ComfyUI chạy quá lâu chưa trả kết quả.")


POLL_GRACE = 300   # seconds a machine drawing a picture may stay unreachable before the picture counts as failed


def _fetch_view(base: str, item: dict) -> bytes:
    """The finished file, fetched again after a dropped connection (it stays on that machine)."""
    for k in range(3):
        try:
            return http.request(base + "/view", params={"filename": item["filename"], "subfolder": item.get("subfolder", ""), "type": item.get("type", "output")}, timeout=300)
        except http.HttpError:
            if k == 2:
                raise
            time.sleep(10)
    raise AssertionError("unreachable")


class _Known(Exception):
    def __init__(self, pid: str):
        super().__init__(pid)
        self.pid = pid


def _first_output(outputs: dict, kind: str) -> str | None:
    """The file _comfy_run would have returned from these ComfyUI outputs, named as the rented machine saved it on R2
    (<node>_<file>)."""
    for node, node_out in outputs.items():
        items = node_out.get(kind) or []
        if not items:
            for val in node_out.values():
                if isinstance(val, list) and val and isinstance(val[0], dict) and "filename" in val[0]:
                    items = val
                    break
        for item in items:
            return f"{node}_{item['filename']}"
    return None


def _rented_saved(workflow: dict, kind: str) -> bytes | None:
    """"GPU thuê": this very workflow was run on a rented machine before this PC lost its answer (a power cut, the
    network): its output, from the work bucket on R2."""
    from .. import r2

    if not r2.enabled():
        return None
    key = r2.prompt_key(workflow)
    raw = r2.get(f"comfy/{key}/outputs.json")
    if raw is None:
        return None
    try:
        name = _first_output(json.loads(raw), kind)
    except ValueError:
        return None
    return r2.get(f"comfy/{key}/{name}") if name else None


def _rented_running(workflow: dict) -> str | None:
    """"GPU thuê": the prompt id of this very workflow when the rented machine has it queued, running or done already."""
    from .. import r2

    try:
        row = http.get_json(_base().rsplit("/comfy", 1)[0] + "/keys/comfy/" + r2.prompt_key(workflow), timeout=20)
    except http.HttpError:
        return None
    if row.get("error"):
        return None
    return str(row.get("prompt_id") or "") or None


def _comfy_run_back(workflow: dict, kind: str, timeout: float, tries: int = 3) -> bytes:
    """"GPU thuê": the workflow on the rented machine, taken up again when the way to it drops for a while (Tập 4,
    2026-12-09: the Cloudflare tunnel answered "error 1033" for a minute and the clip step gave up its last 4 clips
    while the machine itself kept working and finished the clip it had). When the machine answers again, its
    result comes from R2 or from the same prompt still running there; one that stays gone is the error it was."""
    from .. import rent

    for n in range(tries):
        try:
            return _comfy_run(workflow, kind, timeout, known_pid=_rented_running(workflow))
        except http.HttpError:
            if n + 1 >= tries or not rent.wait_back():
                raise
            saved = _rented_saved(workflow, kind)
            if saved is not None:
                return saved
    raise AssertionError("unreachable")


def _stat(what: str, workflow: dict) -> tuple[str, dict]:
    """How a piece of rented GPU work goes in the rental's record (rent_log.jsonl, read by app/estimate.py): a speaking
    clip apart from the motion clips, with its InfiniteTalk windows; a motion clip at 720p counted as such."""
    if what != "clip":
        return what, {}
    nodes = [n for n in workflow.values() if isinstance(n, dict)]
    talk = sum(1 for n in nodes if n.get("class_type") == "WanInfiniteTalkToVideo")
    if talk:
        return "lipsync", {"windows": talk}
    sides = [min(i["width"], i["height"]) for i in (n.get("inputs") or {} for n in nodes)
             if isinstance(i.get("width"), (int, float)) and isinstance(i.get("height"), (int, float))]
    return "clip", {"p720": 1 if sides and max(sides) >= 720 else 0}   # the short side: a vertical Short too


def comfy_run(workflow: dict, kind: str = "images", timeout: float = 1800) -> bytes:
    """Run a workflow on ComfyUI. Every failure, including ComfyUI going away mid-run, is an ImageError."""
    try:
        if config.rented():   # "GPU thuê": timed, for the rental's record (seconds per picture, per clip, per track)
            saved = _rented_saved(workflow, kind)
            if saved is not None:
                return saved
            from .. import rent

            classes = {str(n.get("class_type")) for n in workflow.values() if isinstance(n, dict)}
            what = "clip" if "SaveVideo" in classes else "music" if any("Audio" in c for c in classes) else "image"
            t0 = time.time()
            with rent.doing(what):
                try:
                    got = _comfy_run_back(workflow, kind, timeout)
                except ImageError as e:
                    # hours of clips can leave ComfyUI's CUDA state broken (the music after them failed with "CUDA
                    # driver version is insufficient" twice, where a fresh process makes it fine): a fresh ComfyUI on
                    # the same machine, and the workflow once more
                    if "CUDA" not in str(e) or not rent.restart_comfy():
                        raise
                    got = _comfy_run(workflow, kind, timeout)
            kind, extra = _stat(what, workflow)
            rent.note(kind, time.time() - t0, extra)
            return got
        return _comfy_run(workflow, kind, timeout)
    except http.HttpError as e:
        raise ImageError(f"Mất kết nối với ComfyUI tại {config.get('comfy_url')} ({e}). ComfyUI có thể đã tắt hoặc hết bộ nhớ.") from e


# Always added to the negative prompt: image models very often draw bad hands (extra fingers, extra
# arms). Listing these in the negative reduces — but does not eliminate — those artifacts.
ANATOMY_NEG = "extra fingers, missing fingers, fused fingers, too many fingers, extra hands, extra arms, extra limbs, malformed hands, deformed hands, mutated hands, bad anatomy, disfigured, extra legs"
# ...and stylised (3D cartoon) models like to give things a face: a marble, a cup, a stone with eyes
OBJECT_NEG = "eyes on objects, face on an object, cartoon eyes on a thing, googly eyes, anthropomorphic object, living object"


# Local image workflows whose model reads reference pictures through ComfyUI's ReferenceLatent (FLUX 2/3
# family): with them the characters' portraits keep faces the same on this machine, at no cost.
REF_WORKFLOWS = ("flux3_klein.json", "flux3_klein_base.json", "flux3_klein_int8.json",
                 # Qwen-Image 2.1 is one checkpoint for drawing and for drawing from pictures: its text encoder
                 # (TextEncodeQwenImage21) reads the references itself, as <image1>, <image2>... in the prompt
                 "qwen_image_2_1.json", "qwen_image_2_1_bf16.json", "qwen_image_2_1_turbo.json")


_vram_total_gb: dict[str, float] = {}


def _card_vram_gb(base_url: str | None = None) -> float:
    """Total VRAM in GB of the target ComfyUI's primary GPU (cached per endpoint; 16.0 when unknown)."""
    u = (base_url or _base()).rstrip("/")
    if u in _vram_total_gb:
        return _vram_total_gb[u]
    if u.startswith("hub:"):
        return 16.0
    gb = 16.0
    try:
        st = http.get_json(u + "/system_stats", timeout=3)
        tot = float(((st.get("devices") or [{}])[0]).get("vram_total") or 0)
        if tot > 0:
            gb = round(tot / 1024 ** 3, 1)
            _vram_total_gb[u] = gb
    except Exception:  # noqa: BLE001
        pass
    return gb


def comfy_takes_refs(name: str | None = None) -> bool:
    return (name or config.get("image_workflow") or "") in REF_WORKFLOWS


def add_references(wf: dict, image_names: list[str]) -> dict:
    """Chain each uploaded picture into the positive conditioning: LoadImage -> ~1 MP -> VAEEncode ->
    ReferenceLatent. Works on the sampler (KSampler...) or guider (CFGGuider / BasicGuider) of the workflow."""
    qwen = next((n for n in wf.values() if n.get("class_type") == "TextEncodeQwenImage21"), None)
    if qwen is not None:
        return _qwen_references(wf, qwen, image_names)
    target, key = None, None
    for node in wf.values():
        inputs = node.get("inputs", {})
        for k in ("positive", "conditioning"):
            if isinstance(inputs.get(k), list) and ("Sampler" in node.get("class_type", "") or "Guider" in node.get("class_type", "")):
                target, key = inputs, k
                break
        if target is not None:
            break
    vae = next((n["inputs"]["vae"] for n in wf.values() if n.get("class_type") == "VAEDecode" and isinstance(n.get("inputs", {}).get("vae"), list)), None)
    if target is None or vae is None:
        raise ImageError("Workflow ảnh không có chỗ gắn ảnh tham chiếu (cần một sampler và VAEDecode).")
    nxt = max((int(k) for k in wf if str(k).isdigit()), default=0) + 1
    cond = target[key]
    # every reference is read by the model next to the picture being drawn: four of them at 1 MP each make it work on
    # five pictures' worth at once (measured on a 16 GB card: 11 s a step, three minutes a picture). Scale total
    # reference budget down automatically on 12 GB cards (RTX 5070) so FLUX/Qwen never spills into shared system RAM.
    vram_gb = _card_vram_gb()
    default_budget = 1.0 if vram_gb <= 13.0 else 1.5
    default_max = 0.75 if vram_gb <= 13.0 else 1.0
    budget = float(config.get("ref_megapixels") or default_budget)
    if vram_gb <= 13.0:
        budget = min(budget, 1.0)
    mp = round(max(0.25, min(1.0, budget / max(1, len(image_names)))), 2)
    mp = min(mp, float(config.get("ref_megapixels_max") or default_max))
    for name in image_names:
        load, scale, enc, ref = (str(nxt + i) for i in range(4))
        wf[load] = {"class_type": "LoadImage", "inputs": {"image": name}}
        wf[scale] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": [load, 0], "upscale_method": "lanczos", "megapixels": mp, "resolution_steps": 16}}  # sides on the 16-px latent grid; older ComfyUI ignores the key
        wf[enc] = {"class_type": "VAEEncode", "inputs": {"pixels": [scale, 0], "vae": vae}}
        wf[ref] = {"class_type": "ReferenceLatent", "inputs": {"conditioning": cond, "latent": [enc, 0]}}
        cond, nxt = [ref, 0], nxt + 4
    target[key] = cond
    return wf


def add_regions(wf: dict, regions: list[dict], base_strength: float = 0.5) -> dict:
    """Regional conditioning with ComfyUI's own nodes (any model whose prompt is a CLIPTextEncode, the FLUX family):
    each region {"text", "mask" (an uploaded white-on-black picture), "refs" (uploaded pictures)} gets its own
    encoding of its own words, its own reference pictures only (ReferenceLatent) and is held to its mask
    (ConditioningSetMask); the whole picture's prompt stays over everything at `base_strength`. One face per region:
    the model has no other face there to copy onto that person (Tập 4: one face given, everyone wore it)."""
    sampler = next((n for n in wf.values() if "Sampler" in n.get("class_type", "") and isinstance(n.get("inputs", {}).get("positive"), list)), None)
    if sampler is None:
        raise ImageError("Workflow ảnh không có sampler để gắn vùng riêng.")
    pos = wf.get(str(sampler["inputs"]["positive"][0])) or {}
    clip = pos.get("inputs", {}).get("clip") if pos.get("class_type") == "CLIPTextEncode" else None
    if clip is None:   # the base may already be a reference chain: walk back to its text encoder
        node = pos
        while node and node.get("class_type") != "CLIPTextEncode" and isinstance(node.get("inputs", {}).get("conditioning"), list):
            node = wf.get(str(node["inputs"]["conditioning"][0]))
        clip = (node or {}).get("inputs", {}).get("clip")
    vae = next((n["inputs"]["vae"] for n in wf.values() if n.get("class_type") == "VAEDecode" and isinstance(n.get("inputs", {}).get("vae"), list)), None)
    if clip is None or vae is None:
        raise ImageError("Workflow ảnh không có bộ mã hoá chữ CLIPTextEncode / VAE: không gắn được vùng riêng.")
    nxt = max((int(k) for k in wf if str(k).isdigit()), default=0) + 1

    def new(cls: str, **inputs) -> list:
        nonlocal nxt
        wf[str(nxt)] = {"class_type": cls, "inputs": inputs}
        nxt += 1
        return [str(nxt - 1), 0]

    whole = new("ConditioningSetAreaStrength", conditioning=sampler["inputs"]["positive"], strength=float(base_strength))
    out = whole
    for r in regions:
        cond = new("CLIPTextEncode", clip=clip, text=str(r.get("text") or ""))
        for name in r.get("refs") or []:
            img = new("LoadImage", image=name)
            small = new("ImageScaleToTotalPixels", image=img, upscale_method="lanczos", megapixels=0.5, resolution_steps=16)
            cond = new("ReferenceLatent", conditioning=cond, latent=new("VAEEncode", pixels=small, vae=vae))
        mask = new("ImageToMask", image=new("LoadImage", image=r["mask"]), channel="red")
        cond = new("ConditioningSetMask", conditioning=cond, mask=mask, strength=1.0, set_cond_area="default")
        out = new("ConditioningCombine", conditioning_1=out, conditioning_2=cond)
    sampler["inputs"]["positive"] = out
    return wf


def _qwen_references(wf: dict, enc: dict, image_names: list[str]) -> dict:
    """Qwen-Image 2.1: each picture loaded and given to its text encoder as images.image_<k>; the prompt's "(k)" /
    "The reference image" become the <imagek> the model is trained to read. The picture keeps its own size (the
    scene's EmptyLatentImage), not the portrait's."""
    nxt = max((int(k) for k in wf if str(k).isdigit()), default=0) + 1
    for k, name in enumerate(image_names[:4], 1):
        wf[str(nxt)] = {"class_type": "LoadImage", "inputs": {"image": name}}
        enc["inputs"][f"images.image_{k}"] = [str(nxt), 0]
        nxt += 1
    p = str(enc["inputs"].get("prompt") or "")
    p = re.sub(r"\((\d)\) ", lambda m: f"<image{m.group(1)}> ", p)
    p = p.replace("The reference images show, in order,", "The reference images show").replace("The reference image shows", "<image1> shows")
    enc["inputs"]["prompt"] = p
    # each reference read at ~1 MP shared between them (more of them, each a little smaller)
    enc["inputs"]["resolution"] = 1024 if len(image_names) <= 1 else 768
    return wf


def _upload_refs(refs: list[Path]) -> list[str]:
    base = _base()   # (a helper gets its own copies)
    if base.startswith("hub:"):   # a machine drawing through the hub: the pictures go to Storage, once each
        from .. import helper

        _tls.refs = [helper.put_ref(p) for p in refs]
        return [n for n, _ in _tls.refs]
    names = []
    for p in refs:
        name = "vf_ref_" + hashlib.md5(p.read_bytes()).hexdigest()[:12] + ".png"  # same portrait, same name: uploaded once
        if (base, name) in _uploaded:   # sent to this ComfyUI already (a rented machine: once per rental, not per picture)
            names.append(name)
            continue
        try:
            up = http.upload_file(base + "/upload/image", "image", name, p.read_bytes(), {"overwrite": "true"})
        except http.HttpError as e:
            raise ImageError(f"Không gửi được ảnh chân dung sang ComfyUI: {e}") from e
        names.append(up.get("name", name))
        if config.rented():
            _uploaded.add((base, name))
    return names


_uploaded: set = set()   # (ComfyUI address, picture name) sent already


_STEPS: dict = {}   # {"n": steps} while a measurement run overrides the setting (golden.run)


def _comfy_generate(prompt: str, negative: str, width: int, height: int, out: Path, seed: int, refs: list[Path] | None = None,
                    regions: list[dict] | None = None) -> None:
    negative = f"{negative.rstrip(', ')}, {ANATOMY_NEG}, {OBJECT_NEG}" if negative.strip() else f"{ANATOMY_NEG}, {OBJECT_NEG}"
    wf = build_workflow(config.get("image_workflow"), {"%PROMPT%": prompt, "%NEGATIVE%": negative, "%SEED%": seed, "%WIDTH%": width, "%HEIGHT%": height})
    # the number of sampling steps is where a picture's time goes (measured: 16 steps x 2.7 s without a reference,
    # x 5.3 s with one). `image_steps` (settings, 0 = the workflow's own) sets it for every sampler of the workflow,
    # so a lower count can be measured on the golden set and then used, without another build.
    steps = int(_STEPS.get("n") or config.get("image_steps") or 0)
    if steps > 0:
        for node in wf.values():
            if "Sampler" in str(node.get("class_type")) and isinstance(node.get("inputs", {}).get("steps"), int):
                node["inputs"]["steps"] = steps
    regions = [r for r in regions or [] if r.get("mask")] if not any(n.get("class_type") == "TextEncodeQwenImage21" for n in wf.values()) else []
    if refs or regions:
        if not comfy_takes_refs():
            raise ImageError(f"Workflow {config.get('image_workflow')} không đọc được ảnh chân dung; chọn FLUX 3 Klein để giữ mặt nhân vật trên máy.")
        # every picture of this drawing uploaded in one go (a helper reads them all from one list)
        paths = list(refs or []) + [p for r in regions for p in [r["mask"], *(r.get("refs") or [])]]
        names = iter(_upload_refs(paths))
        base = [next(names) for _ in refs or []]
        mapped = [{"text": r.get("text", ""), "mask": next(names), "refs": [next(names) for _ in r.get("refs") or []]} for r in regions]
        if base:
            wf = add_references(wf, base)
        if mapped:
            wf = add_regions(wf, mapped, float(config.get("region_base_strength") or 0.5))
    tmp = out.with_name(out.stem + ".part.png")
    tmp.write_bytes(comfy_run(wf, "images"))
    try:
        Image.open(tmp).convert("RGB").save(tmp, "PNG")  # also proves the bytes are a real image
    except OSError as e:
        tmp.unlink(missing_ok=True)
        raise ImageError("ComfyUI trả về file không phải ảnh.") from e
    tmp.replace(out)


def clip_size(fmt: str, most: int = 720) -> tuple[int, int]:
    """The clip's frame: the channel's clip height, at most `most` (lip sync is a 480p model: run at 720 it took
    292 s a window instead of about a minute - Tập 4, clip_quality mid)."""
    h = 720 if min(int(config.get("clip_height") or 480), most) >= 720 else 480
    w = 1280 if h == 720 else 832
    return (h, w) if fmt == "short" else (w, h)


# What every clip prompt ends with. The 4-step Wan LoRA samples at CFG 1: its negative prompt does nothing, so what
# holds still is said positively. The movement the words name is asked for in full: "small natural movements" here
# shrank a flinch and a step back to a breath and Tập 4's clips stood still (owner, 2026-12-07)
CLIP_TAIL = ("The movement described is clear and full, as an animator would draw it; only the people already in the "
             "picture move; every object stays where it is unless the words move it; the same faces and the same number of "
             "people from the first frame to the last; the paths, doorways, fields and background stay quiet and empty as "
             "in the first frame; the camera stays still, like a camera on a tripod.")
# (the camera still in every clip and the view changed by the cut: the owner's choice 2026-12-10, from the animated
# channel "Hiên Nhà 199x" - 408 shots, none with a camera move)


def _clip_workflow(image_name: str, prompt: str, fmt: str, seed: int | None) -> dict:
    w, h = clip_size(fmt)
    prompt = positive(prompt)
    # The 4-step Wan LoRA samples at CFG 1: its negative prompt (people in the background, walking backwards) does
    # nothing. Said positively instead, what holds still: the model adds whatever a prompt leaves open.
    prompt = prompt.rstrip(". ") + ". " + CLIP_TAIL
    return build_workflow(config.get("video_workflow"), {"%PROMPT%": prompt, "%IMAGE%": image_name, "%SEED%": seed if seed is not None else random.randint(1, 2**31 - 1), "%WIDTH%": w, "%HEIGHT%": h, "%FRAMES%": 81})


def clips_here() -> bool:
    """Does this machine's ComfyUI have every model file of the clip workflow? (No: clips only on a helper.)"""
    try:
        return not _missing_models(config.get("comfy_url").rstrip("/"), _clip_workflow("x.png", "x", "long", 1))
    except Exception:  # noqa: BLE001 - ComfyUI not answering: try here as before
        return True


def animate_on_helper(wid: str, image: Path, prompt: str, fmt: str, out: Path, seed: int | None = None, check=None) -> None:
    """The clip made by helper machine `wid` (app/helper.py): the picture goes as its reference, the clip comes back."""
    from .. import helper

    name, path = helper.put_ref(image)
    try:
        raw = helper.draw(wid, _clip_workflow(name, prompt, fmt, seed), [(name, path)], _help_tag["v"], check=check, kind="clips", wait=2400)
    except RuntimeError as e:
        raise ImageError(f"máy phụ {helper.name_of(wid)}: {e}") from e
    out.write_bytes(raw)


def lan_clip_helpers() -> list[str]:
    """ComfyUIs on this network (comfy_helpers) that may make a clip now: free (nothing of their own queued) and with
    every model file of the clip workflow. Reached directly by address: no hub, no Storage."""
    out = []
    for u in helpers():
        if u.startswith("hub:") or u == SPACE or u in _leased or not _helper_free(u):
            continue
        try:
            if _missing_models(u, _clip_workflow("x.png", "x", "long", 1)):
                continue
        except Exception:  # noqa: BLE001 - not answering: left alone for ten minutes
            _helper_bad[u] = time.time() + 600
            continue
        out.append(u)
    return out


def animate(image: Path, prompt: str, fmt: str, out: Path, seed: int | None = None, base: str | None = None) -> None:
    prompt = positive(prompt)
    """Image -> ~5 second AI video clip (Wan 2.2 image-to-video by default). `base`: made by that ComfyUI on this
    network (a helper, comfy_helpers) instead of this machine's: the picture goes there, the clip comes back."""
    if base:
        with _lease_lock:   # no picture is sent to it meanwhile
            while base in _leased:
                _lease_lock.wait(timeout=2)
            _leased.add(base)
        prev = getattr(_tls, "base", None)
        _tls.base = base
        try:
            return animate(image, prompt, fmt, out, seed)
        except http.HttpError as e:
            _helper_bad[base] = time.time() + 600
            raise ImageError(f"máy phụ {helper_name(base)}: {e}") from e
        finally:
            _tls.base = prev
            with _lease_lock:
                _leased.discard(base)
                _lease_lock.notify_all()
    base = _base()
    name = f"vf_{image.parent.parent.name}_{image.stem}.png"
    try:
        uploaded = http.upload_file(base + "/upload/image", "image", name, image.read_bytes(), {"overwrite": "true"})
    except http.HttpError as e:
        raise ImageError(f"Không gửi được ảnh sang ComfyUI: {e}") from e
    w, h = clip_size(fmt)
    # The 4-step Wan LoRA samples at CFG 1: its negative prompt (people in the background, walking backwards) does
    # nothing. Said positively instead, what holds still: the model adds whatever a prompt leaves open.
    prompt = prompt.rstrip(". ") + ". " + CLIP_TAIL
    wf = build_workflow(config.get("video_workflow"), {"%PROMPT%": prompt, "%IMAGE%": uploaded.get("name", name), "%SEED%": seed if seed is not None else random.randint(1, 2**31 - 1), "%WIDTH%": w, "%HEIGHT%": h, "%FRAMES%": 81})
    out.write_bytes(comfy_run(wf, "images", timeout=3600))


def contact_sheets(paths: list[Path], out_dir: Path, cols: int = 6, rows: int = 5, tile_w: int = 320) -> list[Path]:
    """Numbered contact sheets (tile n = scene index n) so one look can compare every picture of a video."""
    from PIL import ImageFont

    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        font = ImageFont.truetype("arialbd.ttf", 30)
    except OSError:
        font = ImageFont.load_default()
    per = cols * rows
    sheets = []
    for start in range(0, len(paths), per):
        batch = paths[start:start + per]
        tiles = []
        for p in batch:
            im = Image.open(p).convert("RGB")
            im.thumbnail((tile_w, tile_w * 2))
            tiles.append(im)
        tile_h = max(t.height for t in tiles)
        sheet = Image.new("RGB", (cols * (tile_w + 4), ((len(batch) + cols - 1) // cols) * (tile_h + 4)), (20, 20, 20))
        d = ImageDraw.Draw(sheet)
        for k, t in enumerate(tiles):
            x, y = (k % cols) * (tile_w + 4), (k // cols) * (tile_h + 4)
            sheet.paste(t, (x, y))
            label = str(start + k)
            d.rectangle([x, y, x + 18 * len(label) + 10, y + 36], fill=(0, 0, 0))
            d.text((x + 5, y + 2), label, fill=(255, 230, 0), font=font)
        out = out_dir / f"sheet_{start // per + 1}.jpg"
        sheet.save(out, "JPEG", quality=85)
        sheets.append(out)
    return sheets


def _placeholder(prompt: str, width: int, height: int, out: Path, seed: int) -> None:
    """Gradient card with the prompt on it. Lets the pipeline run with no GPU."""
    rnd = random.Random(int(hashlib.md5(prompt.encode()).hexdigest(), 16) + seed)
    a = tuple(rnd.randint(20, 110) for _ in range(3))
    b = tuple(rnd.randint(110, 230) for _ in range(3))
    col = Image.new("RGB", (1, height))
    for y in range(height):
        col.putpixel((0, y), tuple(int(a[i] + (b[i] - a[i]) * y / height) for i in range(3)))
    img = col.resize((width, height))
    d = ImageDraw.Draw(img)
    for _ in range(14):
        r = rnd.randint(width // 20, width // 6)
        x, y = rnd.randint(0, width), rnd.randint(0, height)
        d.ellipse([x - r, y - r, x + r, y + r], outline=tuple(min(255, c + 40) for c in b), width=4)
    d.text((40, 40), prompt[:90], fill=(255, 255, 255))
    img.save(out, "PNG")


# The drawing and clip models sample at CFG 1 and draw whatever a prompt names, "no" or not: "No people." brought people
# into empty views and "nobody walks in" brought walkers (Tập 3 and 4, 2026-12-06). Whatever the director or a rule
# wrote, the last step before a model says it positively.
_EMPTY = "The place stands empty, quiet and deserted"
_NEG_RULES = [
    # "No people." / "No faces." / "No face in the picture." / "There are no people." / "Nobody is there." / "no one around"
    (re.compile(r"(?:(?<=^)|(?<=[.;]\s))(?:there (?:are|is) )?(?:no|without)\s+(?:people|persons?|one|faces?|figures?|humans?|villagers?|characters?|crowds?)\b[^.;]*[.;]?", re.I), _EMPTY + "."),
    (re.compile(r"(?:(?<=^)|(?<=[.;]\s))(?:nobody|no one)\b[^.;]*[.;]?", re.I), _EMPTY + "."),
    (re.compile(r",?\s*(?:with\s+)?(?:no|without)\s+(?:people|persons?|faces?|figures?|humans?|anyone|one)\b(?:\s+(?:in|around|about|nearby)\b[^,.;]*)?", re.I), ", empty and deserted"),
    (re.compile(r"\b(?:without|not)\s+looking\s+up\b", re.I), "with eyes lowered"),
    (re.compile(r"\bwithout\s+stopping\b", re.I), "steadily"),
    (re.compile(r"\s+with no [a-z]+(?: [a-z]+)?(?=[,.;])", re.I), ""),
]


def positive(prompt: str) -> str:
    """The prompt with its common negative phrases about people turned into what the picture shows instead."""
    out = prompt or ""
    for rx, to in _NEG_RULES:
        out = rx.sub(to, out)
    return re.sub(r"(?:\s*" + re.escape(_EMPTY) + r"\.){2,}", " " + _EMPTY + ".", out).replace(",,", ",").strip()


def generate(prompt: str, negative: str, width: int, height: int, out: Path, seed: int | None = None, backend: str | None = None, refs: list[Path] | None = None,
             regions: list[dict] | None = None) -> None:
    """`regions` (ComfyUI only, FLUX-family workflows): [{"text", "mask": Path, "refs": [Path]}] - see add_regions."""
    seed = seed if seed is not None else random.randint(1, 2**31 - 1)
    prompt = positive(prompt)
    backend = backend or config.get("image_backend")
    if backend == "placeholder":
        _placeholder(prompt, width, height, out, seed)
        return
    if backend == "comfyui":
        if on_space():
            _space_generate(prompt, width, height, out, seed, refs)
            n = _drawn_by[SPACE] = _drawn_by.get(SPACE, 0) + 1
            if n == 1 and _log_hook:
                _log_hook("Hugging Face Space (FLUX 3 Klein) vẽ ảnh song song.")
            return
        if on_helper():
            try:
                _comfy_generate(prompt, negative, width, height, out, seed, refs, regions)
                n = _drawn_by[_tls.base] = _drawn_by.get(_tls.base, 0) + 1
                if n == 1 and _log_hook:
                    _log_hook(f"Máy phụ {helper_name(_tls.base)} vẽ ảnh cùng máy này.")
                return
            except Exception as e:  # noqa: BLE001 - the helper failed (gone, a model missing): drawn here instead
                if config.get("peer_only"):   # ... unless pictures are never drawn here: the caller tries another machine
                    _helper_bad[_tls.base] = time.time() + 120
                    raise ImageError(f"máy {helper_name(_tls.base)} không vẽ được: {str(e)[:200]}") from e
                lacks, busy = "thiếu" in str(e), "đang làm video" in str(e)
                _helper_bad[_tls.base] = time.time() + (6 * 3600 if lacks else 120 if busy else 600)
                msg = f"Máy phụ {helper_name(_tls.base)} " + (f"{str(e).split('máy phụ ', 1)[-1][:200]}: ảnh vẽ trên máy này." if lacks
                                                               else "bắt đầu làm video của nó: không vẽ cùng nữa." if busy
                                                               else f"lỗi ({str(e)[:160]}): 10 phút tới ảnh vẽ trên máy này.")
                print("[helper] " + msg)
                if _log_hook:
                    _log_hook(msg)
                _tls.base = None
        for attempt in range(3):
            try:
                _comfy_generate(prompt, negative, width, height, out, seed, refs, regions)
                return
            except http.HttpError as e:
                raise ImageError(f"Không gọi được ComfyUI tại {config.get('comfy_url')}: {e}") from e
            except Exception as e:  # noqa: BLE001
                # the card in a bad state ("CUDA error: device not ready", "illegal memory access", out of memory after
                # a restart): ComfyUI is started again and the same picture drawn again, instead of failing the video
                gpu = re.search(r"cuda|cudnn|device not ready|out of memory|illegal memory", str(e), re.I)
                if not gpu or attempt == 2:
                    raise
                from ..setup import comfy

                comfy.stop()
                time.sleep(5)
                comfy.ensure_running(print)
        return
    # An API provider (providers.json): Replicate, fal.ai, OpenAI, Black Forest Labs...
    from .. import providers

    for attempt in range(1 + SAFETY_REWRITES):
        try:
            providers.generate_image(backend, prompt, negative, width, height, out, refs=refs)
            return
        except (providers.ProviderError, http.HttpError) as e:
            # A provider's safety filter can refuse a harmless scene (a child plus clothing detail, for
            # example): one refused picture must not fail the whole video, so reword it and try again.
            if attempt < SAFETY_REWRITES and _FILTERED.search(str(e)):
                prompt = safer_prompt(prompt)
                continue
            raise ImageError(f"Nhà cung cấp ảnh '{backend}' lỗi: {e}") from e


SAFETY_REWRITES = 2
# How providers say a prompt or picture was blocked by their content filter (Replicate: "User Input Error").
_FILTERED = re.compile(r"User Input Error|nsfw|safety|flagged|content[ _-]?(policy|moderation|filter)|moderation|"
                       r"sensitive|not allowed|violat", re.I)
# Sentences a strict filter misreads when the scene has a child in it.
_RISKY = re.compile(r"\b(pocket|shorts|underwear|pants|trousers|shirtless|bare|naked|nude|skin|body|chest|belly|lap|"
                    r"thigh|leg|bath|bathing|wet|towel|bed|undress|pajama|lips|kiss)\w*", re.I)


def safer_prompt(prompt: str) -> str:
    """The same scene, worded so a content filter accepts it: the writer AI rewrites it; without an AI,
    sentences with body or clothing detail are dropped and close-ups become medium shots."""
    from .. import llm

    try:
        ans = llm.ask_as("visual", 
            "You rewrite prompts for an image generator whose automated safety filter wrongly refused a harmless scene.",
            "Rewrite this prompt so a strict content filter accepts it. Keep the same scene, place, period, mood, the "
            "characters' roles and the main action. Leave out close-ups and any detail of a child's body, skin or clothing "
            "(pockets, shorts, bathing, bed and the like); describe the action from a medium distance instead. Keep the "
            "style words at the end. English, one paragraph.\n\nPrompt:\n" + prompt,
            {"type": "object", "additionalProperties": False, "required": ["prompt"], "properties": {"prompt": {"type": "string"}}},
            max_tokens=2000,
        )
        new = str(ans.get("prompt") or "").strip()
        if len(new) > 20:
            return new
    except Exception:  # noqa: BLE001  no AI available: fall back to plain rewording
        pass
    text = re.sub(r"(?i)\b(extreme )?close[- ]?up( shot)?\b", "Medium shot", prompt.strip())
    kept = []
    for s in re.split(r"(?<=[.!?])\s+", text):
        if not _RISKY.search(s):
            kept.append(s)
            continue
        # drop only the clauses with body/clothing detail; keep the rest of the sentence (who, where)
        parts = [p for p in re.split(r",\s*", s.rstrip(".!?")) if not _RISKY.search(p)]
        if len(" ".join(parts).split()) >= 4:
            kept.append(", ".join(parts) + ".")
    return " ".join(kept) or text
