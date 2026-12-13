"""What the timeline can add from (owner, 2026-12-13: "muốn add ảnh hay tiếng động hay video để chèn thêm thì mở ra có
library, hoặc nút prompt để request máy mượn hoặc API gen"): the pictures, clips and sounds already on this machine, a
search of public-domain sounds on the web, and making a new one from words with the app's own makers.

    items(vid, kind, q)        image | video | audio: this video's pictures and clips, the Flow folder's, the media
                               library, the sound pack, the owner's sounds, the music library, the timeline's uploads
    web_sounds(q)              public-domain sounds (app.pipeline.sfx.search: Freesound / Openverse / Commons)
    generate(vid, what, ...)   a picture (app.pipeline.images.generate: the app's picture backend, a borrowed machine or
                               an API, as Settings say), a sound effect (sfx.make), music (music.generate)
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import config
from . import timeline as T

PIC = {".png", ".jpg", ".jpeg", ".webp"}
VID = {".mp4", ".mov", ".webm", ".m4v"}
AUD = {".mp3", ".wav", ".ogg", ".m4a", ".flac", ".opus"}


def roots(doc: dict) -> list[Path]:
    """The folders the library (and the page) may read from."""
    vid = doc["video"]
    out = [config.DATA / "projects" / str(vid), config.DATA / "media", config.DATA / "sfx", config.DATA / "music", config.BUNDLE / "sfx_pack"]
    fd = (doc.get("flow") or {}).get("dir")
    if fd:
        out.append(Path(fd))
    return [p.resolve() for p in out if p.exists()]


def allowed(doc: dict, f: Path) -> bool:
    """A picture, clip or sound inside one of the library's folders (never the script, settings or keys there)."""
    if Path(f).suffix.lower() not in PIC | VID | AUD:
        return False
    r = str(Path(f).resolve()).lower()
    return any(r.startswith(str(p).lower() + "\\") or r.startswith(str(p).lower() + "/") for p in roots(doc))


def _row(f: Path, kind: str, group: str, title: str = "", tags: str = "") -> dict:
    return {"path": str(f), "kind": kind, "group": group, "title": title or f.stem, "tags": tags}


def _files(folder: Path, exts: set, deep: bool = False) -> list[Path]:
    if not folder.exists():
        return []
    it = folder.rglob("*") if deep else folder.iterdir()
    return sorted((p for p in it if p.is_file() and p.suffix.lower() in exts), key=lambda p: p.name)


def items(vid: int, kind: str, q: str = "", limit: int = 400) -> list[dict]:
    doc = T.get(vid)
    rows: list[dict] = []
    seen: set[str] = set()

    def add(r: dict) -> None:
        k = str(Path(r["path"]).resolve()).lower()
        if k not in seen and Path(r["path"]).exists():
            seen.add(k)
            rows.append(r)

    w = T.work(vid)
    if kind == "image":
        for s in doc["shots"]:
            for v in (s.get("picture") or {}).get("versions") or []:
                add(_row(Path(v["file"]), "image", "Ảnh của video", f"{s['id']} · {v.get('from', '')}"))
        for f in _files(w / "overlays", PIC) + _files(w / "pics", PIC):
            add(_row(f, "image", "Đã tải lên"))
        for f in _files(config.DATA / "projects" / str(vid) / "images", PIC):
            add(_row(f, "image", "Ảnh app vẽ"))
        fd = Path((doc.get("flow") or {}).get("dir") or "")
        if fd.parts:
            for sub in ("stills", "fixed", "stills_h3"):
                for f in _files(fd / sub, PIC):
                    add(_row(f, "image", f"Flow · {sub}"))
        for s in doc["shots"]:
            if s.get("sketch"):
                add(_row(Path(s["sketch"]), "image", "Phác hoạ", s["id"]))
        for f in _files(config.DATA / "media", PIC, deep=True):
            add(_row(f, "image", "Kho hình"))
    elif kind == "video":
        for s in doc["shots"]:
            for v in (s.get("clip") or {}).get("versions") or []:
                add(_row(Path(v["file"]), "video", "Clip của video", f"{s['id']} · {v.get('from', '')}"))
        for f in _files(w / "overlays", VID) + _files(w / "clips", VID):
            add(_row(f, "video", "Đã tải lên"))
        fd = Path((doc.get("flow") or {}).get("dir") or "")
        if fd.parts:
            for sub in ("clips", "h3v2", "h3"):
                for f in _files(fd / sub, VID):
                    add(_row(f, "video", f"Flow · {sub}"))
        for f in _files(config.DATA / "media", VID, deep=True):
            add(_row(f, "video", "Kho hình"))
    else:
        for f in _files(w / "audio", AUD):
            add(_row(f, "audio", "Đã tải lên"))
        for e in doc.get("audio") or []:
            add(_row(Path(e["file"]), "audio", "Đang dùng", e.get("name") or ""))
        try:
            from .pipeline import sfx

            pack = config.BUNDLE / "sfx_pack"
            for x in json.loads((pack / "index.json").read_text(encoding="utf-8")) if (pack / "index.json").exists() else []:
                if x.get("file"):
                    add(_row(pack / x["file"], "audio", "Kho tiếng động", x.get("title") or "", " ".join(x.get("tags") or [])))
            for x in sfx._own_files():
                add(_row(Path(x["path"]), "audio", "Tiếng động của tôi", x.get("title") or ""))
            for x in sfx._json(sfx._store() / "credits.json", []):
                if x.get("path"):
                    add(_row(Path(x["path"]), "audio", "Tiếng động đã tải", x.get("title") or "", " ".join(x.get("wants") or [])))
        except Exception:  # noqa: BLE001 - the sound library is optional
            pass
        for f in _files(config.DATA / "music", AUD):
            add(_row(f, "audio", "Nhạc", re.sub(r"[_\-]+", " ", f.stem)))
    if q:
        words = [w for w in re.findall(r"\w+", q.lower()) if w]
        rows = [r for r in rows if all(w in f"{r['title']} {r['tags']} {Path(r['path']).name} {r['group']}".lower() for w in words)]
    return rows[:limit]


def web_sounds(q: str) -> list[dict]:
    from .pipeline import sfx

    out = []
    for c in sfx.search(q, limit=12):
        out.append({"id": c.get("id"), "title": c.get("title") or "", "seconds": c.get("seconds") or 0, "preview": c.get("preview") or c.get("url") or "",
                    "license": c.get("license") or "", "source": c.get("source") or "", "cand": c})
    return out


def fetch_web(cand: dict) -> Path:
    """A web sound kept on this machine (data/sfx/web) before it goes on the timeline."""
    from .pipeline import sfx

    return sfx.raw_file(cand)


def generate(vid: int, what: str, prompt: str, seconds: float, log) -> Path:
    """Something new made from the owner's words with the app's own makers, saved in the timeline's folder."""
    d = T.work(vid) / "made"
    d.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    if what == "image":
        from .pipeline import images

        W, H = T.get(vid).get("size") or T.SIZE
        out = d / f"{stamp}_image.png"
        log(f"Vẽ ảnh ({config.get('image_backend') or 'mặc định'})...")
        images.generate(prompt, "", int(W * 1.05) // 16 * 16, int(H * 1.05) // 16 * 16, out)
        return out
    if what == "sfx":
        from .pipeline import sfx

        log("Tạo tiếng động...")
        row = sfx.make(prompt, max(1.0, seconds), seconds > 10, log=log)
        return Path(row.get("path") or row.get("file"))
    if what == "music":
        from .pipeline import music

        out = d / f"{stamp}_music.mp3"
        log("Tạo nhạc...")
        music.generate(prompt, "calm", max(10.0, seconds), out)
        return out
    raise ValueError("Chỉ tạo được ảnh, tiếng động hoặc nhạc; clip thì tạo trên Flow ở thẻ Prompt")
