"""The timeline page's API: /timeline/<video> (the page) and /api/timeline/<video>/... (app/timeline.py's data, its files,
the picture tools, Flow, export and publishing). Kept apart from main.py so the page can be tried on its own server
(tests/test_timeline_api.py) without the app's background work starting."""
from __future__ import annotations

import json
import zlib
import shutil
import tempfile
import time
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from pydantic import BaseModel

from . import config, picfix, tltasks
from . import timeline as T

router = APIRouter()
STATIC = Path(__file__).parent / "static"
PIC = {".png", ".jpg", ".jpeg", ".webp"}
VID = {".mp4", ".mov", ".webm", ".m4v"}


def _doc(vid: int) -> dict:
    try:
        doc = T.get(vid)
    except FileNotFoundError as e:
        raise HTTPException(404, f"Video {vid} chưa có kịch bản") from e
    return doc


def _url(vid: int, f: str) -> str:
    import urllib.parse

    return f"/api/timeline/{vid}/file?p={urllib.parse.quote(str(Path(f)))}"


def _view(vid: int, doc: dict) -> dict:
    """The timeline as the page needs it: start times, each shot's media and its file addresses."""
    total = T.layout(doc)
    out = json.loads(json.dumps(doc))
    for s in out["shots"]:
        kind, m = T.media(s)
        s["media"] = kind
        s["thumb"] = f"/api/timeline/{vid}/thumb/{s['id']}?k={int(time.time() // 60)}"
        if kind == "clip":
            s["play"] = [{"src": _url(vid, p.get("file") or p.get("image")), "image": bool(p.get("image")), "dur": p["dur"], "gain": p.get("gain", 1.0),
                          "asrc": _url(vid, p["asrc"]) if p.get("asrc") else "", "ass": p.get("ass") or 0} for p in (m.get("parts") or [])] \
                or [{"src": _url(vid, m["file"]), "image": False, "dur": s["dur"], "gain": (s.get("sound") or {}).get("gain", 1.0), "asrc": "", "ass": 0}]
        elif kind in ("picture", "sketch"):
            s["play"] = [{"src": _url(vid, m), "image": True, "dur": s["dur"]}]
        else:
            s["play"] = []
        if s.get("sketch"):
            s["sketch_url"] = _url(vid, s["sketch"])
        for k in ("picture", "clip"):
            for v in (s.get(k) or {}).get("versions") or []:
                v["url"] = _url(vid, v["file"]) if v.get("file") else ""
        for l in s.get("lines") or []:
            l["url"] = _url(vid, l["wav"]) if l.get("wav") else ""
    from .pipeline import tlrender

    heard = tlrender.lines_heard(doc)
    out["voice"] = [{"at": l["at"], "url": _url(vid, l["wav"]), "dur": T.seconds(l["wav"]), "shot": l["shot"]} for l in heard]
    out["total"] = total
    out["summary"] = T.summary(doc)
    mu = out.get("music") or {}
    mu["url"] = _url(vid, mu["file"]) if mu.get("file") else ""
    for e in out.get("sfx") or []:
        e["url"] = _url(vid, e["file"])
    mark = tlrender.badge(doc) if doc["finish"]["watermark"].get("on") else None
    out["finish"]["watermark"]["url"] = _url(vid, str(mark)) if mark else ""
    exp = T.work(vid) / "out"
    out["exports"] = {k: (_url(vid, str(exp / f)) if (exp / f).exists() else "") for k, f in
                      (("video", "video.mp4"), ("srt", "video.srt"), ("fcpxml", "video.fcpxml"), ("preview", "preview.mp4"))}
    out["tasks"] = tltasks.running(vid)
    return out


@router.get("/timeline/{vid}", response_class=HTMLResponse)
def page(vid: int):
    return HTMLResponse((STATIC / "timeline.html").read_text(encoding="utf-8"), headers={"Cache-Control": "no-cache"})


@router.get("/api/timeline/{vid}")
def timeline(vid: int):
    return _view(vid, _doc(vid))


@router.get("/api/timeline/{vid}/file")
def file(vid: int, p: str):
    """Only a file the timeline itself names (or one it made) is served: never any path asked for."""
    doc = _doc(vid)
    f = Path(p)
    allowed = T.files_of(doc)
    from .pipeline import tlrender

    mark = tlrender.badge(doc) if doc["finish"]["watermark"].get("on") else None
    if mark:
        allowed.add(str(mark))
    inside = str(f.resolve()).startswith(str(T.work(vid).resolve()))
    if str(f) not in allowed and not inside:
        raise HTTPException(403, "Không phải file của timeline này")
    if not f.is_file():
        raise HTTPException(404, "Không thấy file")
    return FileResponse(f, headers={"Cache-Control": "no-cache"})


@router.get("/api/timeline/{vid}/thumb/{sid}")
def thumb(vid: int, sid: str, w: int = 320):
    """A small picture of what the shot shows now (a clip's frame at 0.5 s), kept until the media changes."""
    from PIL import Image

    doc = _doc(vid)
    s = T.shot(doc, sid)
    kind, m = T.media(s)
    if kind == "none":
        return Response(status_code=204)
    src = Path((m.get("parts") or [m])[0].get("file") or (m.get("parts") or [m])[0].get("image")) if kind == "clip" else Path(m)
    w = max(80, min(960, w))
    d = T.work(vid) / "thumbs"
    d.mkdir(exist_ok=True)
    st = src.stat() if src.exists() else None
    key = zlib.crc32(f"{src}|{st.st_mtime_ns if st else 0}".encode())
    dst = d / f"{sid}_{w}_{key}.jpg"
    if not dst.exists():
        for old in d.glob(f"{sid}_{w}_*.jpg"):
            old.unlink(missing_ok=True)
        if src.suffix.lower() in VID:
            import subprocess

            subprocess.run([config.find_tool("ffmpeg") or "ffmpeg", "-v", "error", "-y", "-ss", "0.5", "-i", str(src), "-frames:v", "1", "-vf", f"scale={w}:-2", str(dst)],
                           capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            im = Image.open(src).convert("RGB")
            im.thumbnail((w, w * 2))
            im.save(dst, quality=82)
    if not dst.exists():
        return Response(status_code=204)
    return FileResponse(dst, headers={"Cache-Control": "max-age=3600"})


class Change(BaseModel):
    ok: dict | None = None
    note: str | None = None
    cur: dict | None = None
    dur: float | None = None
    sound: dict | None = None


@router.post("/api/timeline/{vid}/shot/{sid}")
def change(vid: int, sid: str, body: Change):
    what = {k: v for k, v in body.model_dump().items() if v is not None}
    try:
        T.change(vid, sid, what)
    except KeyError as e:
        raise HTTPException(404, "Không có cảnh này") from e
    return _view(vid, T.get(vid))


@router.post("/api/timeline/{vid}/shot/{sid}/upload")
async def upload(vid: int, sid: str, kind: str = Form("picture"), file: UploadFile = File(...)):
    """A picture (made on Flow by hand, or anywhere) or a clip, put on its slot as a new version."""
    ext = Path(file.filename or "").suffix.lower()
    if kind not in ("picture", "clip") or (kind == "picture" and ext not in PIC) or (kind == "clip" and ext not in VID):
        raise HTTPException(400, "Ảnh phải là png/jpg/webp, clip phải là mp4/mov/webm")
    tmp = Path(tempfile.mkdtemp()) / f"up{ext}"
    with tmp.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    try:
        if kind == "picture":   # every picture the size the export uses, so tools and masks line up
            from PIL import Image

            im = Image.open(tmp).convert("RGB")
            if ext != ".png":
                tmp2 = tmp.with_suffix(".png"); im.save(tmp2); tmp = tmp2
        T.add_version(vid, sid, kind, tmp, "upload", note=file.filename or "")
    finally:
        shutil.rmtree(tmp.parent, ignore_errors=True)
    return _view(vid, T.get(vid))


def _cur_picture(vid: int, sid: str) -> Path:
    s = T.shot(T.get(vid), sid)
    p = T.current(s, "picture")
    if not p:
        raise HTTPException(400, "Cảnh này chưa có ảnh để sửa")
    return Path(p["file"])


async def _mask_file(mask: UploadFile | None) -> Path | None:
    if not mask:
        return None
    tmp = Path(tempfile.mkdtemp()) / "mask.png"
    tmp.write_bytes(await mask.read())
    return tmp


@router.post("/api/timeline/{vid}/shot/{sid}/fix")
async def fix(vid: int, sid: str, tool: str = Form(...), params: str = Form("{}"), mask: UploadFile | None = File(None)):
    """The quick picture tools, done here: tone (whole picture), recolor (marked region), erase (marked object)."""
    src = _cur_picture(vid, sid)
    pr = json.loads(params or "{}")
    m = await _mask_file(mask)
    out = Path(tempfile.mkdtemp()) / "fix.png"
    try:
        if tool == "tone":
            picfix.tone(src, out, float(pr.get("bright", 0)), float(pr.get("contrast", 1)), float(pr.get("sat", 1)), float(pr.get("warm", 0)))
        elif tool == "recolor":
            if not m:
                raise HTTPException(400, "Tô vùng cần đổi màu trước")
            picfix.recolor(src, m, out, float(pr.get("hue", 0)), float(pr.get("sat", 1)), float(pr.get("light", 1)), str(pr.get("to") or ""))
        elif tool == "erase":
            if not m:
                raise HTTPException(400, "Tô lên vật cần xoá trước")
            picfix.erase(src, m, out)
        else:
            raise HTTPException(400, "Không biết công cụ này")
        T.add_version(vid, sid, "picture", out, tool, note=json.dumps(pr, ensure_ascii=False) if pr else "")
    finally:
        shutil.rmtree(out.parent, ignore_errors=True)
        if m:
            shutil.rmtree(m.parent, ignore_errors=True)
    return _view(vid, T.get(vid))


@router.post("/api/timeline/{vid}/shot/{sid}/flow_edit")
async def flow_edit(vid: int, sid: str, words: str = Form(...), mask: UploadFile | None = File(None)):
    """Flow's free picture Edit with the owner's words (add a thing, change clothes or hair...). With marks, only the
    marked region of Flow's result is kept; without, the whole result, its corner mark rubbed out."""
    doc = T.get(vid)
    url = (doc.get("flow") or {}).get("url") or config.get("flow_project_url") or ""
    if not url:
        raise HTTPException(400, "Timeline chưa có địa chỉ project Flow (flow.url)")
    src = _cur_picture(vid, sid)
    m = await _mask_file(mask)
    if not words.strip():
        raise HTTPException(400, "Viết cần sửa gì")

    def run(log, tick):
        d = T.work(vid) / "flow"
        d.mkdir(exist_ok=True)
        stamp = time.strftime("%H%M%S")
        got = d / f"{sid}_{stamp}_flow.png"
        log("Gửi ảnh lên Flow Edit (0 credit)...")
        tltasks.flow_run("edit_image.py", [url, str(src), words, "--out", str(got)], log, timeout=600)
        if not got.exists():
            raise RuntimeError("Flow không trả ảnh")
        from PIL import Image

        size = Image.open(src).size
        out = d / f"{sid}_{stamp}_kept.png"
        if m:
            picfix.blend(src, got, out, m)
        else:
            picfix.unmark(got, out, size)
        T.add_version(vid, sid, "picture", out, "flow_edit", note=words)
        if m:
            shutil.rmtree(m.parent, ignore_errors=True)
        return {"file": str(out)}

    return tltasks.start("flow_edit", vid, run, sid=sid, flow=True)


@router.post("/api/timeline/{vid}/shot/{sid}/flow_clip")
def flow_clip(vid: int, sid: str, body: dict):
    """The shot's clip made on Flow from its prompt (prompts/<id>.txt): costs credits, so only with the owner's
    confirm and under the cap he saw (seconds x 3 credits, plus 20 % as gen.py allows)."""
    doc = T.get(vid)
    s = T.shot(doc, sid)
    fd, url = Path((doc.get("flow") or {}).get("dir") or ""), (doc.get("flow") or {}).get("url") or ""
    pf = fd / "prompts" / f"{sid}.txt"
    if not url or not pf.exists():
        raise HTTPException(400, "Cảnh này chưa có prompt Flow (prompts/<cảnh>.txt) hoặc chưa có project Flow")
    cap = int(body.get("max_credits") or 0)
    if not body.get("confirm") or cap <= 0:
        raise HTTPException(400, "Cần xác nhận số credit tối đa")

    def run(log, tick):
        out = T.work(vid) / "clips" / f"{sid}_{time.strftime('%H%M%S')}_flow.mp4"
        out.parent.mkdir(exist_ok=True)
        tltasks.flow_run("gen.py", [url, str(pf), "--out", str(out), "--max-credits", str(cap)], log, timeout=1800)
        if not out.exists():
            raise RuntimeError("Flow không trả clip")
        T.add_version(vid, sid, "clip", out, "flow", copy=False)
        doc2 = T.get(vid)
        T.shot(doc2, sid)["sound"]["own"] = True
        T.save(vid, doc2)
        return {"file": str(out)}

    return tltasks.start("flow_clip", vid, run, sid=sid, flow=True)


@router.post("/api/timeline/{vid}/finish")
def finish(vid: int, body: dict):
    T.set_finish(vid, body)
    return _view(vid, T.get(vid))


@router.post("/api/timeline/{vid}/watermark")
async def watermark(vid: int, file: UploadFile = File(...)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in (".png", ".webp"):
        raise HTTPException(400, "Logo phải là png (có nền trong suốt)")
    dst = T.work(vid) / f"watermark_{int(time.time())}{ext}"
    dst.write_bytes(await file.read())
    T.set_finish(vid, {"finish": {"watermark": {"file": str(dst), "on": True}}})
    return _view(vid, T.get(vid))


@router.post("/api/timeline/{vid}/export")
def export(vid: int, body: dict | None = None):
    """The whole video, or (start, end) a stretch of it to check the real output."""
    from .pipeline import tlrender

    body = body or {}
    a = body.get("start")
    kind = "preview" if a is not None else "export"
    return tltasks.start(kind, vid, lambda log, tick: tlrender.export(vid, log, tick, start=float(a) if a is not None else None,
                                                                     end=float(body["end"]) if body.get("end") is not None else None))


@router.get("/api/timeline/{vid}/task/{tid}")
def task(vid: int, tid: str):
    t = tltasks.get(tid)
    if not t:
        raise HTTPException(404, "Không có việc này")
    return t


@router.post("/api/timeline/{vid}/publish")
def publish(vid: int, body: dict):
    """The exported video to YouTube (private unless the owner picks otherwise) or to the channel's Facebook Page."""
    to = body.get("to")
    doc = T.get(vid)
    out = T.work(vid) / "out" / "video.mp4"
    if not out.exists():
        raise HTTPException(400, "Chưa xuất video: bấm Xuất video trước")
    from . import db

    v = db.get_video(vid)
    if not v:
        raise HTTPException(404, "Không có video này")
    ch = db.get_channel(v["channel_id"]) or {}
    pub = doc["publish"]

    def run(log, tick):
        if to == "youtube":
            from .pipeline import youtube

            cfg = dict(ch.get("config") or {}, privacy=body.get("privacy") or pub.get("privacy") or "private")
            cfg.setdefault("language", "vi")
            srt = T.work(vid) / "out" / "video.srt"
            yid = youtube.upload(v["channel_id"], out, pub["title"], pub["description"], pub["tags"], cfg, None, None, srt if srt.exists() else None, log=log, tick=tick)
            d = T.get(vid); d["publish"]["youtube_id"] = yid; T.save(vid, d)
            log(f"Đã đăng: https://youtu.be/{yid}")
            return {"youtube_id": yid, "url": f"https://youtu.be/{yid}"}
        if to == "facebook":
            from .pipeline import facebook

            r = facebook.upload(v["channel_id"], out, pub["title"], pub["description"], log=log, tick=tick)
            d = T.get(vid); d["publish"]["facebook_id"] = r.get("video_id", ""); T.save(vid, d)
            return r
        raise RuntimeError("Đăng lên đâu?")

    if to not in ("youtube", "facebook"):
        raise HTTPException(400, "Chỉ đăng YouTube hoặc Facebook; đăng thủ công thì tải file về")
    return tltasks.start(f"publish_{to}", vid, run)


@router.post("/api/timeline/{vid}/rebuild")
def rebuild(vid: int, body: dict | None = None):
    """A new timeline from the script (and a Flow folder), the old one moved aside first: nothing is lost."""
    f = T._file(vid)
    if f.exists():
        f.replace(f.with_name(f"timeline.before_rebuild_{time.strftime('%Y%m%d_%H%M%S')}.json"))
    doc = T.build(vid, (body or {}).get("flow_dir") or None)
    T.save(vid, doc)
    return _view(vid, T.get(vid))
