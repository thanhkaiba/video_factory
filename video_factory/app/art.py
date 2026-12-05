"""A channel's profile picture or banner, drawn on this machine from the adviser's prompt.

The portal starts a drawing and asks for its state; the finished picture is kept in memory and handed over as a
data: address, small for looking at and full size for downloading or sending to YouTube.

YouTube takes a banner from an application (channelBanners.insert) but not a profile picture: that one is only
downloaded here, and put on the channel in YouTube Studio by hand.
"""
from __future__ import annotations

import base64
import io
import threading
import time
import uuid
from pathlib import Path

from . import config, llm

# what is drawn (the image model's size) and what is handed over (YouTube asks for a banner of at least 2048 x 1152
# and recommends 2560 x 1440; whatever is drawn is shown from its middle band on phones)
KINDS = {
    "avatar": {"draw": (1024, 1024), "give": (800, 800),
               "tail": "square composition, one bold centred subject filling the frame, strong contrast, readable at very small size, no text, no letters"},
    "thumb": {"draw": (1280, 720), "give": (1280, 720),
              "tail": "YouTube thumbnail background, one strong emotional subject large on one side, empty calm area on the other side for big text, high contrast, vivid, no text, no letters"},
    "banner": {"draw": (1280, 720), "give": (2560, 1440),
               "tail": "wide panoramic composition, the main subject kept inside the horizontal middle band, calm edges, no text, no letters, no logo"},
}
NEGATIVE = "text, letters, words, watermark, logo, signature, frame, border, blurry, low quality"
FULL_MAX = 850_000  # the full picture travels inside one answer through the server: kept under this many bytes
KEEP = 3600  # a finished picture is forgotten after this long

_tasks: dict[str, dict] = {}
_lock = threading.Lock()


def _english(idea: str) -> str:
    """An image prompt in English for an idea written in another language (older advice has no banner prompt)."""
    try:
        r = llm.ask_as("visual", "You write prompts for image models.", "Turn this description of a picture into ONE English prompt for an image model, at most 70 words, "
                    "describing only what is seen (subject, setting, light, style). Leave out any lettering it asks for.\n\n" + idea,
                    {"type": "object", "properties": {"prompt": {"type": "string"}}, "required": ["prompt"]}, max_tokens=600)
        return str(r.get("prompt") or "").strip() or idea
    except Exception:  # noqa: BLE001 - the idea as it is still draws something
        return idea


def _jpeg(src: Path, size: tuple[int, int], limit: int) -> bytes:
    from PIL import Image

    im = Image.open(src).convert("RGB")
    w, h = size
    scale = max(w / im.width, h / im.height)  # fill the wanted shape, cut what sticks out evenly
    im = im.resize((max(w, round(im.width * scale)), max(h, round(im.height * scale))), Image.LANCZOS)
    left, top = (im.width - w) // 2, (im.height - h) // 2
    im = im.crop((left, top, left + w, top + h))
    for q in (90, 84, 78, 70, 62, 54):
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=q, optimize=True)
        if buf.tell() <= limit:
            break
    return buf.getvalue()


def _run(tid: str, p: dict) -> None:
    from .pipeline import images

    t = _tasks[tid]
    out = config.DATA / "art" / f"{tid}.png"
    try:
        kind = KINDS[t["kind"]]
        prompt = " ".join(str(p.get("prompt") or "").split())[:1500]
        if not prompt:
            prompt = _english(" ".join(str(p.get("idea") or "").split())[:1200])
        if len(prompt) < 5:
            raise ValueError("Chưa có mô tả để vẽ. Bấm Xin tư vấn lại để Claude viết câu lệnh vẽ ảnh.")
        backend = str(p.get("provider") or "") or config.get("image_backend")
        if backend == "placeholder":
            raise ValueError("Máy này đang đặt nguồn ảnh là “ảnh giữ chỗ”: chọn nguồn ảnh thật ở Thiết lập kênh hoặc Cài đặt của máy.")
        out.parent.mkdir(parents=True, exist_ok=True)
        place = str(p.get("place") or "")
        if backend == "comfyui" and place == "rent":   # on the rented GPU: one is rented (or the one up is used)
            from . import rent

            config._run.vals = {**(config.channel_overrides(p["cfg"]) if p.get("cfg") else {}), "gpu_rent": True}
            rent.ensure(lambda *_: None, {"images"})
        elif backend == "comfyui":  # as before a video: ComfyUI is started when it is not running
            from .setup import comfy

            config._run.vals = {**(config.channel_overrides(p["cfg"]) if p.get("cfg") else {}), "gpu_rent": False}
            comfy.ensure_running(lambda *_: None)
        images.generate(f"{prompt}, {kind['tail']}", NEGATIVE, *kind["draw"], out, backend=backend)
        t["full"] = _jpeg(out, kind["give"], FULL_MAX)
        t["small"] = _jpeg(out, (480, 480) if t["kind"] == "avatar" else (640, 360), 60_000)
        t["by"], t["status"] = ("GPU thuê" if place == "rent" else backend), "done"
    except Exception as e:  # noqa: BLE001 - shown to the person who asked
        t["status"], t["error"] = "error", str(e)[:500]
    finally:
        t["ended"] = time.time()
        out.unlink(missing_ok=True)


def start(body: dict) -> dict:
    kind = str(body.get("kind") or "")
    if kind not in KINDS:
        raise ValueError("Chỉ vẽ được ảnh đại diện, ảnh bìa hoặc nền thumbnail.")
    with _lock:
        now = time.time()
        for k in [k for k, v in _tasks.items() if v["status"] != "running" and now - v.get("ended", now) > KEEP]:
            del _tasks[k]
        if any(v["status"] == "running" for v in _tasks.values()):
            raise ValueError("Máy đang vẽ một ảnh khác. Đợi ảnh đó xong rồi bấm lại.")
        tid = uuid.uuid4().hex[:12]
        _tasks[tid] = {"kind": kind, "status": "running", "started": now}
    threading.Thread(target=_run, args=(tid, dict(body)), daemon=True, name=f"art-{tid}").start()
    return {"id": tid}


def _data(raw: bytes) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode()


def full(tid: str) -> bytes | None:
    """The finished picture at full size (None when it is gone or not done)."""
    t = _tasks.get(tid)
    return t.get("full") if t and t["status"] == "done" else None


def state(tid: str, full: bool = False) -> dict:
    t = _tasks.get(tid)
    if not t:
        return {"status": "missing"}
    out = {"status": t["status"], "kind": t["kind"], "elapsed": int((t.get("ended") or time.time()) - t["started"]), "error": t.get("error", ""), "by": t.get("by", "")}
    if t["status"] == "done":
        out["image"] = _data(t["full"] if full else t["small"])
    return out
