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


def _play(vid: int, s0: dict, kind: str, m) -> list[dict]:
    """What the player plays for one layer of a shot, from the head of its media (the trim is applied by the page)."""
    cut = float(s0.get("cut_in") or 0)
    if kind == "clip":
        return [{"src": _url(vid, p.get("file") or p.get("image")), "image": bool(p.get("image")), "dur": p["dur"], "gain": p.get("gain", 1.0),
                 "asrc": _url(vid, p["asrc"]) if p.get("asrc") else "", "ass": p.get("ass") or 0} for p in (m.get("parts") or [])] \
            or [{"src": _url(vid, m["file"]), "image": False, "dur": T.src_len(s0) or cut + float(s0["dur"]), "gain": (s0.get("sound") or {}).get("gain", 1.0), "asrc": "", "ass": 0}]
    if kind in ("picture", "sketch"):
        return [{"src": _url(vid, m), "image": True, "dur": cut + float(s0["dur"])}]
    return []


def _view(vid: int, doc: dict) -> dict:
    """The timeline as the page needs it: start times, each shot's media for the player (the Video row hidden: the
    picture), its picture and clip rows apart, its lines after its trim, every item's file address and length."""
    from .pipeline import tlrender

    total = T.layout(doc)
    out = json.loads(json.dumps(doc))
    k = int(time.time() // 60)
    for s, s0 in zip(out["shots"], doc["shots"]):
        kind, m = T.media(s0, doc)
        s["media"] = kind
        s["has_clip"] = bool(T.current(s0, "clip"))
        s["has_picture"] = bool(T.current(s0, "picture") or s0.get("sketch"))
        s["thumb"] = f"/api/timeline/{vid}/thumb/{s['id']}?k={k}"
        s["pic_thumb"] = f"/api/timeline/{vid}/thumb/{s['id']}?kind=picture&k={k}"
        s["clip_thumb"] = f"/api/timeline/{vid}/thumb/{s['id']}?kind=clip&k={k}"
        s["src_len"] = T.src_len(s0)
        s["play"] = _play(vid, s0, kind, m)
        s["layers"] = T.layers(s0, doc)
        s["layers_set"] = s0.get("layers")
        up = T.top(s0, doc)
        s["top"] = dict(T.TOP, **(s0.get("top") or {}))
        s["top_kind"] = up[0] if up else ""
        s["top_play"] = _play(vid, s0, up[0], up[1]) if up else []
        s["motion"] = s0.get("motion") or "push_in"
        s["long"] = float(s0["dur"]) > float(doc["finish"].get("pace_max") or 6)
        if s.get("sketch"):
            s["sketch_url"] = _url(vid, s["sketch"])
        for kk in ("picture", "clip"):
            for v in (s.get(kk) or {}).get("versions") or []:
                v["url"] = _url(vid, v["file"]) if v.get("file") else ""
        s["all_lines"] = s.get("lines") or []
        s["lines"] = T.visible_lines(s0)
        for l in s["lines"] + s["all_lines"]:
            l["url"] = _url(vid, l["wav"]) if l.get("wav") else ""
    heard = tlrender.lines_heard(doc)
    line_d, lufs = T.work(vid) / "lines", float(doc["finish"].get("narr_lufs") or -16)
    out["voice"], missing = [], 0
    for l in heard:   # the levelled line when it is made (it sounds as in the export), else the recording itself
        lv = tlrender.levelled(l["wav"], line_d, lufs)
        missing += lv is None
        out["voice"].append({"at": l["at"], "url": _url(vid, str(lv or l["wav"])), "dur": l["dur"], "skip": l["skip"], "shot": l["shot"], "levelled": bool(lv), "full": T.seconds(l["wav"]),
                             "narr": any(x.get("narr") and x.get("wav") == l["wav"] for x in T.shot(doc, l["shot"])["lines"])})
    if missing and not any(x["kind"] == "voices" and x["state"] == "running" for x in tltasks.running(vid)):
        def level_all(log, tick, heard=heard):
            line_d.mkdir(exist_ok=True)
            for i, l in enumerate(heard):
                tlrender._line(l["wav"], line_d, lufs)
                tick((i + 1) / len(heard))
            return {"lines": len(heard)}
        tltasks.start("voices", vid, level_all)
    out["voices_ready"] = not missing
    out["cues"] = tlrender.subtitles(doc)
    out["chapters"] = T.chapters(doc)
    th = (doc.get("publish") or {}).get("thumbnail")
    out["publish"]["thumbnail_url"] = _url(vid, th) if th and Path(th).exists() else ""
    out["total"] = total
    out["summary"] = T.summary(doc)
    for e in out["audio"]:
        e["url"] = _url(vid, e["file"])
        e["len"] = T.audio_len(e)
        e["full"] = T.seconds(e["file"])
    for o in out["overlays"]:
        o["url"] = _url(vid, o["file"])
    mark = tlrender.badge(doc) if doc["finish"]["watermark"].get("on") else None
    out["finish"]["watermark"]["url"] = _url(vid, str(mark)) if mark else ""
    exp = T.work(vid) / "out"
    out["exports"] = {kk: (_url(vid, str(exp / f)) if (exp / f).exists() else "") for kk, f in
                      (("video", "video.mp4"), ("srt", "video.srt"), ("fcpxml", "video.fcpxml"), ("preview", "preview.mp4"), ("short", "short.mp4"))}
    report = tlrender.report_for(doc, exp / "video.mp4")
    out["export_fresh"] = bool(report)
    out["warnings"] = report["warnings"] if report else []
    out["blockers"] = tlrender.filmqa.blockers(doc)
    out["tasks"] = tltasks.running(vid)
    out["can_undo"] = any(T._hist(vid, "undo").glob("*.json"))
    out["can_redo"] = any(T._hist(vid, "redo").glob("*.json"))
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
    from . import tllibrary

    if str(f) not in allowed and not tllibrary.allowed(doc, f):
        raise HTTPException(403, "Không phải file của timeline này")
    if not f.is_file():
        raise HTTPException(404, "Không thấy file")
    return FileResponse(f, headers={"Cache-Control": "no-cache"})


@router.get("/api/timeline/{vid}/thumb/{sid}")
def thumb(vid: int, sid: str, w: int = 320, kind: str = ""):
    """A small picture of what the shot shows now (a clip's frame at 0.5 s), or of its picture row or clip row alone
    (kind), kept until the media changes."""
    from PIL import Image

    doc = _doc(vid)
    s = T.shot(doc, sid)
    if kind == "clip":
        c = T.current(s, "clip")
        kind, m = ("clip", c) if c else ("none", None)
    elif kind == "picture":
        p = T.current(s, "picture")
        kind, m = ("picture", p["file"]) if p else (("sketch", s["sketch"]) if s.get("sketch") else ("none", None))
    else:
        kind, m = T.media(s, doc)
    if kind == "none":
        return Response(status_code=204)
    src = Path((m.get("parts") or [m])[0].get("file") or (m.get("parts") or [m])[0].get("image")) if kind == "clip" else Path(m)
    w = max(80, min(960, w))
    d = T.work(vid) / "thumbs"
    d.mkdir(exist_ok=True)
    st = src.stat() if src.exists() else None
    name = zlib.crc32(str(src).encode())
    key = zlib.crc32(f"{src}|{st.st_mtime_ns if st else 0}".encode())
    dst = d / f"{sid}_{w}_{name}x{key}.jpg"
    if not dst.exists():
        for old in d.glob(f"{sid}_{w}_{name}x*.jpg"):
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
    notes: dict | None = None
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


@router.post("/api/timeline/{vid}/shot/{sid}/check_clip")
def check_clip(vid: int, sid: str):
    """Review the selected Flow source, including imported clips. Never regenerate it."""
    from . import flow_check

    doc = T.get(vid)
    current = T.current(T.shot(doc, sid), "clip") or {}
    fd = Path((doc.get("flow") or {}).get("dir") or "")
    if current.get("from") != "flow" or not current.get("file") or not (fd / "clips.json").is_file():
        raise HTTPException(400, "Cần clip Flow và gói kịch bản gốc")
    src = Path(current["file"])
    clip = next((c for c in json.loads((fd / "clips.json").read_text(encoding="utf-8"))
                 if c["clip"] == sid or c["clip"] == src.stem), None)
    if not clip or not src.is_file():
        raise HTTPException(400, "Không tìm thấy clip trong gói Flow")

    def run(log, tick):
        log("Kiểm tra nhân vật, cơ thể, chuyển động và lời thoại...")
        report = flow_check.check_clip(vid, fd, clip["clip"], src)
        src.with_suffix(".check.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        if report["faults"]:
            for fault in report["faults"]:
                log(fault)
            if T.current(T.shot(T.get(vid), sid), "clip") == current:
                T.change(vid, sid, {"ok": {"clip": "bad"}})
            raise ValueError(" · ".join(report["faults"][:4]))
        log("Đã kiểm tra clip, không phát hiện lỗi.")
        return {"checked": sid}

    return tltasks.start("check_clip", vid, run, sid=sid)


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
    from . import prompt_check
    faults = prompt_check.check_dir(fd).get(sid, [])
    lint = fd / "lint.json"
    if lint.is_file():
        data = json.loads(lint.read_text(encoding="utf-8"))
        scenes = s.get("scenes") or []
        if scenes:
            faults += [f"Cảnh {x['scene']}: {err}" for x in data.get("staging", [])
                       if scenes[0] <= x["scene"] <= scenes[-1] for err in x["faults"]]
        if sid in (data.get("crowd_held") or []):
            faults.append("Cần duyệt lại ảnh đám đông")
    if faults:
        raise HTTPException(409, " · ".join(faults[:5]))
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
        updated = T.shot(doc2, sid)
        updated["sound"]["own"] = True
        if not updated.get("cut_in"):
            updated["dur"] = max(updated["dur"], T.seconds(out))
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


def _publish_short(vid: int, doc: dict, name: str, to: str, body: dict):
    """A Short (out/shorts/<name>.mp4) to YouTube as a Short or to the Page as a Reel, with its own title and a link to
    the full episode when it is on YouTube. Each post is kept in publish.shorts[name]."""
    from . import db

    f = T.work(vid) / "out" / "shorts" / f"{Path(name).name}.mp4"
    if not f.is_file():
        raise HTTPException(404, "Không có Short này: làm Short trước")
    if to not in ("youtube", "facebook"):
        raise HTTPException(400, "Chỉ đăng YouTube hoặc Facebook")
    v = db.get_video(vid)
    if not v:
        raise HTTPException(404, "Không có video này")
    ch = db.get_channel(v["channel_id"]) or {}
    pub = doc["publish"]
    title = str(body.get("title") or "").strip()[:95] or pub["title"][:80]
    full = f"https://youtu.be/{pub['youtube_id']}" if pub.get("youtube_id") else ""
    desc = "\n\n".join(x for x in (str(body.get("description") or "").strip(), f"Xem trọn tập: {full}" if full else "", "#Shorts") if x)
    if (pub.get("shorts") or {}).get(name, {}).get(f"{to}_id") and not body.get("again"):
        raise HTTPException(409, "Short này đã đăng ở đó. Muốn đăng thêm thì xác nhận đăng lại")

    def run(log, tick):
        if to == "youtube":
            from .pipeline import youtube

            cfg = dict(ch.get("config") or {}, privacy=body.get("privacy") or pub.get("privacy") or "private")
            cfg.setdefault("language", "vi")
            srt = f.with_suffix(".srt")
            pid = youtube.upload(v["channel_id"], f, title if "#shorts" in title.lower() else f"{title} #Shorts", desc, pub.get("tags") or [], cfg, None, None,
                                 srt if srt.exists() else None, log=log, tick=tick)
            url = f"https://youtube.com/shorts/{pid}"
        else:
            from .pipeline import facebook

            r = facebook.upload_reel(v["channel_id"], f, f"{title}\n\n{desc}", log=log, tick=tick)
            pid, url = r["video_id"], r["url"]
        d = T.get(vid)
        d["publish"].setdefault("shorts", {}).setdefault(name, {}).update({f"{to}_id": pid, "title": title})
        T.save(vid, d)
        log(f"Đã đăng: {url}")
        return {f"{to}_id": pid, "url": url}

    return tltasks.start(f"publish_short_{to}", vid, run)


@router.post("/api/timeline/{vid}/publish")
def publish(vid: int, body: dict):
    """The exported video to YouTube (private unless the owner picks otherwise) or to the channel's Facebook Page."""
    to = body.get("to")
    doc = T.get(vid)
    out = T.work(vid) / "out" / "video.mp4"
    if body.get("short"):   # one of the Shorts made from this timeline: a YouTube Short or a Facebook Reel
        return _publish_short(vid, doc, str(body["short"]), to, body)
    if not out.exists():
        raise HTTPException(400, "Chưa xuất video: bấm Xuất video trước")
    from . import db

    v = db.get_video(vid)
    if not v:
        raise HTTPException(404, "Không có video này")
    ch = db.get_channel(v["channel_id"]) or {}
    pub = doc["publish"]
    from .pipeline import tlrender

    issues = tlrender.filmqa.blockers(doc)
    if issues:
        raise HTTPException(409, " · ".join(issues[:8]))
    report = tlrender.report_for(doc, out)
    if not report:
        raise HTTPException(409, "Timeline hoặc file đã đổi, hãy xuất lại trước khi đăng")
    if report["warnings"] and not body.get("reviewed"):
        raise HTTPException(409, "Cần duyệt hình và lời trước khi đăng. " + " · ".join(report["warnings"][:6]))
    if to == "youtube" and pub.get("youtube_id") and not body.get("again"):
        raise HTTPException(409, f"Video này đã đăng YouTube (youtu.be/{pub['youtube_id']}). Muốn đăng thêm một video mới thì xác nhận đăng lại")
    if to == "facebook" and pub.get("facebook_id") and not body.get("again"):
        raise HTTPException(409, "Video này đã đăng Facebook. Muốn đăng thêm một bài mới thì xác nhận đăng lại")

    def run(log, tick):
        latest = T.get(vid)
        if tlrender.filmqa.blockers(latest) or tlrender.report_for(latest, out) != report:
            raise ValueError("Bản phim đã thay đổi, hãy kiểm tra lại")
        if to == "youtube":
            from .pipeline import youtube

            cfg = dict(ch.get("config") or {}, privacy=body.get("privacy") or pub.get("privacy") or "private")
            cfg.setdefault("language", "vi")
            srt = T.work(vid) / "out" / "video.srt"
            th = Path(pub["thumbnail"]) if pub.get("thumbnail") and Path(pub["thumbnail"]).exists() else None
            when = body.get("publish_at") or None   # RFC 3339 (UTC): the video stays private until then
            yid = youtube.upload(v["channel_id"], out, pub["title"], pub["description"], pub["tags"], cfg, when, th, srt if srt.exists() else None, log=log, tick=tick)
            d = T.get(vid); d["publish"]["youtube_id"] = yid; T.save(vid, d)
            log(f"Đã đăng: https://youtu.be/{yid}")
            return {"youtube_id": yid, "url": f"https://youtu.be/{yid}"}
        if to == "facebook":
            from .pipeline import facebook

            r = facebook.upload(v["channel_id"], out, pub["title"], pub["description"], log=log, tick=tick)
            d = T.get(vid); d["publish"]["facebook_id"] = r.get("video_id", ""); T.save(vid, d)
            if r.get("video_id"):   # the video's own record too: the channel's Facebook numbers and stats read it from there
                cur = db.get_video(vid)
                db.update_video(vid, meta={**cur["meta"], "fb": {**r, "at": time.time()}})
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


# ---------------------------------------------------------------- editing like an editor, the library, making new things

@router.post("/api/timeline/{vid}/edit")
def edit(vid: int, body: dict):
    """One editing step: trim, split, dup, delete, move (shots); audio_set/dup/del; fx_add/set/dup/del; ov_set/dup/del;
    track (lock, hide); undo, redo."""
    op = body.get("op") or ""
    try:
        if op in ("undo", "redo"):
            if not T.undo(vid, redo=op == "redo"):
                raise ValueError("Không còn bước nào để " + ("làm lại" if op == "redo" else "hoàn tác"))
        else:
            T.edit(vid, op, body)
    except KeyError as e:
        raise HTTPException(404, f"Không thấy {e}") from e
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return _view(vid, T.get(vid))


def _put(vid: int, src: Path, kind: str, track: str, at: float, sid: str, lane: int, name: str) -> None:
    """A file put where the owner asked: a shot's picture or clip, a sound on the music or effects row, or a layer."""
    ext = src.suffix.lower()
    try:
        if kind in ("picture", "clip"):
            if (kind == "picture" and ext not in PIC) or (kind == "clip" and ext not in VID):
                raise HTTPException(400, "File không hợp với ô này")
            T.add_version(vid, sid, kind, src, "library")
        elif kind == "audio":
            if ext not in (".mp3", ".wav", ".ogg", ".m4a", ".flac", ".opus"):
                raise HTTPException(400, "Không phải file âm thanh")
            T.add_audio(vid, src, "music" if track == "music" else "sfx", at, name)
        elif kind == "overlay":
            if ext not in PIC | VID:
                raise HTTPException(400, "Lớp chồng phải là ảnh hoặc video")
            T.add_overlay(vid, src, at, name, lane)
        else:
            raise HTTPException(400, "Đặt vào đâu?")
    except (ValueError, KeyError) as e:
        raise HTTPException(400, str(e)) from e


@router.post("/api/timeline/{vid}/put")
async def put(vid: int, kind: str = Form(...), track: str = Form("sfx"), at: float = Form(0.0), sid: str = Form(""), lane: int = Form(1),
              file: UploadFile = File(...)):
    """A file from the owner's computer onto the timeline (a sound, a layer, a shot's picture or clip)."""
    tmp = Path(tempfile.mkdtemp()) / Path(file.filename or "f").name
    with tmp.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    try:
        _put(vid, tmp, kind, track, at, sid, lane, file.filename or tmp.name)
    finally:
        shutil.rmtree(tmp.parent, ignore_errors=True)
    return _view(vid, T.get(vid))


@router.get("/api/timeline/{vid}/library")
def library(vid: int, kind: str = "image", q: str = ""):
    from . import tllibrary

    rows = tllibrary.items(vid, kind, q)
    for r in rows:
        r["url"] = _url(vid, r["path"])
        if kind == "image":
            r["thumb"] = f"/api/timeline/{vid}/lthumb?p=" + r["url"].split("p=", 1)[1]
    return {"items": rows}


@router.get("/api/timeline/{vid}/lthumb")
def lthumb(vid: int, p: str):
    """A small picture of a library picture (the page lists hundreds)."""
    from PIL import Image

    from . import tllibrary

    doc = _doc(vid)
    f = Path(p)
    if not tllibrary.allowed(doc, f) and str(f) not in T.files_of(doc):
        raise HTTPException(403, "Không phải file của thư viện")
    if not f.is_file():
        raise HTTPException(404, "Không thấy file")
    d = T.work(vid) / "thumbs" / "lib"
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"{zlib.crc32(f'{f}|{f.stat().st_mtime_ns}'.encode())}.jpg"
    if not dst.exists():
        im = Image.open(f).convert("RGB")
        im.thumbnail((240, 240))
        im.save(dst, quality=80)
    return FileResponse(dst, headers={"Cache-Control": "max-age=86400"})


@router.post("/api/timeline/{vid}/add")
def add(vid: int, body: dict):
    """Something from the library onto the timeline."""
    from . import tllibrary

    doc = _doc(vid)
    f = Path(body.get("path") or "")
    if not f.is_file() or not (tllibrary.allowed(doc, f) or str(f) in T.files_of(doc)):
        raise HTTPException(403, "Không phải file của thư viện")
    _put(vid, f, body.get("kind") or "", body.get("track") or "sfx", float(body.get("at") or 0), body.get("sid") or "", int(body.get("lane") or 1), f.name)
    return _view(vid, T.get(vid))


@router.get("/api/timeline/{vid}/library/web")
def library_web(vid: int, q: str):
    from . import tllibrary

    try:
        return {"items": tllibrary.web_sounds(q)}
    except Exception as e:  # noqa: BLE001 - the web is not always there
        raise HTTPException(502, f"Không tìm được trên mạng: {e}") from e


@router.post("/api/timeline/{vid}/add_web")
def add_web(vid: int, body: dict):
    """A public-domain sound found on the web, downloaded once into the sound library, then onto the timeline."""
    from . import tllibrary

    def run(log, tick):
        log("Tải tiếng động về...")
        f = tllibrary.fetch_web(body["cand"])
        T.add_audio(vid, f, "music" if body.get("track") == "music" else "sfx", float(body.get("at") or 0), (body["cand"].get("title") or f.stem)[:60] + f.suffix)
        return {"file": str(f)}

    return tltasks.start("add_web", vid, run)


@router.post("/api/timeline/{vid}/generate")
def generate(vid: int, body: dict):
    """A picture, a sound effect or music made from the owner's words (the app's picture backend: this machine, a
    borrowed one or an API as Settings say), then put where asked (a layer, a shot's picture, a sound row)."""
    from . import tllibrary

    what, prompt = body.get("what"), (body.get("prompt") or "").strip()
    if what not in ("image", "sfx", "music") or not prompt:
        raise HTTPException(400, "Chọn loại và viết mô tả")
    secs = float(body.get("seconds") or 3)

    def run(log, tick):
        f = tllibrary.generate(vid, what, prompt, secs, log)
        if what == "image":
            if body.get("sid"):
                T.add_version(vid, body["sid"], "picture", f, "made", note=prompt)
            else:
                T.add_overlay(vid, f, float(body.get("at") or 0), f.name, int(body.get("lane") or 1))
        else:
            T.add_audio(vid, f, "music" if what == "music" else "sfx", float(body.get("at") or 0), prompt[:40] + f.suffix)
        return {"file": str(f)}

    return tltasks.start(f"make_{what}", vid, run)


@router.post("/api/timeline/{vid}/short")
def make_short(vid: int, body: dict):
    """A 9:16 Short of the stretch start..end (crop around x, or the whole picture over a blur), with a hook line."""
    from .pipeline import tlrender

    a, b = float(body.get("start") or 0), float(body.get("end") or 0)
    if b - a < 3:
        raise HTTPException(400, "Đặt điểm I và O (dài ít nhất 3 giây) cho đoạn làm Short")
    if b - a > 180:
        raise HTTPException(400, "Short dài tối đa 3 phút")
    return tltasks.start("short", vid, lambda log, tick: tlrender.short(vid, a, b, body.get("mode") or "crop", float(body.get("x", 0.5)),
                                                                        str(body.get("hook") or "")[:80], log, tick))


@router.get("/api/timeline/{vid}/wave")
def wave(vid: int, p: str):
    """The waveform picture of a sound on the timeline (drawn once)."""
    from . import tllibrary
    from .pipeline import tlrender

    doc = _doc(vid)
    f = Path(p)
    if not f.is_file() or not (str(f) in T.files_of(doc) or tllibrary.allowed(doc, f)):
        raise HTTPException(403, "Không phải file của timeline")
    return FileResponse(tlrender.waveform(f, T.work(vid) / "thumbs" / "wave"), headers={"Cache-Control": "max-age=86400"})


@router.post("/api/timeline/{vid}/thumbnail")
async def thumbnail(vid: int, at: float = Form(-1.0), lines: str = Form("[]"), highlight: str = Form(""), layout: str = Form(""),
                    file: UploadFile | None = File(None)):
    """The video's thumbnail: a frame of the video (at, seconds) or a picture from the computer, with up to three lines
    of big text (app.pipeline.thumbnail.compose, the same maker the app's own thumbnails use). Every one is kept."""
    from .pipeline import thumbnail as TH, tlrender

    doc = _doc(vid)
    d = T.work(vid) / "thumbnail"
    d.mkdir(exist_ok=True)
    n = len(list(d.glob("thumb_*.jpg"))) + 1
    if file is not None and file.filename:
        bg = d / f"bg_{n:02d}{Path(file.filename).suffix.lower() or '.png'}"
        with bg.open("wb") as f:
            shutil.copyfileobj(file.file, f)
    elif at >= 0:
        try:
            bg = tlrender.thumb_frame(doc, at, d / f"bg_{n:02d}")
        except (ValueError, RuntimeError) as e:
            raise HTTPException(400, str(e)) from e
    else:
        raise HTTPException(400, "Chọn khung hình hoặc tải ảnh lên")
    out = d / f"thumb_{n:02d}.jpg"
    try:
        words = [str(x) for x in json.loads(lines or "[]")][:3]
    except ValueError:
        words = []
    TH.compose(bg, out, words, highlight, "vi", "16:9", layout=layout)
    doc = T.get(vid)
    doc["publish"]["thumbnail"] = str(out)
    T.save(vid, doc)
    return _view(vid, T.get(vid))


@router.post("/api/timeline/{vid}/thumbnail/youtube")
def thumbnail_youtube(vid: int):
    """The chosen thumbnail onto the video already on YouTube."""
    from . import db
    from .pipeline import youtube

    doc = _doc(vid)
    th, yid = doc["publish"].get("thumbnail"), doc["publish"].get("youtube_id")
    if not th or not Path(th).exists() or not yid:
        raise HTTPException(400, "Cần có thumbnail và video đã đăng YouTube")
    v = db.get_video(vid)

    def run(log, tick):
        youtube.set_thumbnail(v["channel_id"], yid, Path(th))
        log("Đã đặt thumbnail lên YouTube")
        return {"youtube_id": yid}

    return tltasks.start("yt_thumbnail", vid, run)


@router.post("/api/timeline/{vid}/chapters")
def put_chapters(vid: int):
    """The video's chapters written into its description (an older list replaced)."""
    doc = _doc(vid)
    ch = T.chapters(doc)
    if not ch:
        raise HTTPException(400, "Chưa đủ chương cho YouTube: cần từ 3 chương, mỗi chương từ 10 giây")
    T.set_finish(vid, {"publish": {"description": T.with_chapters(doc["publish"].get("description") or "", ch)}})
    return _view(vid, T.get(vid))


@router.post("/api/timeline/{vid}/shot/{sid}/rewrite")
def rewrite(vid: int, sid: str, body: dict):
    """The fault marked (picture or clip, the owner's words), then the prompts rewritten by the AI to fix it."""
    from . import tlfix

    kind, note = body.get("kind") if body.get("kind") in ("picture", "clip") else "picture", (body.get("note") or "").strip()
    if not note:
        raise HTTPException(400, "Viết lỗi gì trước")
    try:
        T.change(vid, sid, {"ok": {kind: "bad"}, "notes": {kind: note}})
    except KeyError as e:
        raise HTTPException(404, "Không có cảnh này") from e
    return tltasks.start("rewrite", vid, lambda log, tick: tlfix.rewrite(vid, sid, kind, note, log), sid=sid)


@router.post("/api/timeline/{vid}/shot/{sid}/rewrite/apply")
def rewrite_apply(vid: int, sid: str):
    """The AI's prompts become the shot's prompts (and its Flow prompt file); the old ones are kept."""
    from . import tlfix

    try:
        tlfix.apply(vid, sid)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return _view(vid, T.get(vid))
