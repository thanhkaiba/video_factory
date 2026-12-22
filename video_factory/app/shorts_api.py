"""The "Tạo Short" page's calls (app/shortmaker.py)."""
from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from . import shortkinds
from . import shortmaker as M

router = APIRouter(prefix="/api/channels/{cid}/shorts")


def _do(fn, *a):
    try:
        return fn(*a)
    except M.ShortError as e:
        raise HTTPException(400, str(e)) from e


@router.get("")
def listing(cid: int):
    _do(M._channel, cid)
    return {"ideas": M.ideas_of(cid), "shorts": M.all_of(cid), "kinds": shortkinds.listing(), "flow": M.flow_link(cid)}


@router.post("/ideas")
def ideas(cid: int, body: dict):
    return _do(M.start_find, cid, str(body.get("wish") or ""), str(body.get("kind") or ""), body.get("product"))


@router.post("/flow")
def flow(cid: int, body: dict):
    return {"flow": _do(M.set_flow_link, cid, str(body.get("url") or ""))}


@router.post("")
def new(cid: int, body: dict):
    idea = body.get("idea") if isinstance(body.get("idea"), dict) else {"story": str(body.get("idea") or "")}
    try:
        count, seconds = int(body.get("count") or 6), int(body.get("seconds") or 10)
    except (TypeError, ValueError) as e:
        raise HTTPException(400, "Số đoạn và số giây phải là số.") from e
    return _do(M.create, cid, idea, count, seconds, str(body.get("voice") or ""), str(body.get("kind") or ""), body.get("product"))


@router.post("/{sid}")
def edit(cid: int, sid: str, body: dict):
    return _do(M.edit, cid, sid, body)


@router.post("/{sid}/rewrite")
def rewrite(cid: int, sid: str):
    return _do(M.rewrite, cid, sid)


@router.post("/{sid}/picture/{slot}")
def picture(cid: int, sid: str, slot: str, file: list[UploadFile] = File(...)):
    return _do(M.add_pictures, cid, sid, slot, [f.file.read(40 * 1024 * 1024) for f in file[:M.TRIES]])


@router.post("/{sid}/picture/{slot}/use/{n}")
def use(cid: int, sid: str, slot: str, n: int):
    return _do(M.swap, cid, sid, slot, n)


@router.post("/{sid}/clip/{k}")
def clip(cid: int, sid: str, k: int, file: UploadFile = File(...)):
    _do(M.load, cid, sid)
    with tempfile.NamedTemporaryFile(dir=M.folder(cid, sid), prefix="up_", suffix=".part", delete=False) as t:
        shutil.copyfileobj(file.file, t)
    f = Path(t.name)
    try:
        return _do(M.add_clip, cid, sid, k, f)
    finally:
        f.unlink(missing_ok=True)


@router.post("/{sid}/make")
def make(cid: int, sid: str):
    return _do(M.start_make, cid, sid)


@router.post("/{sid}/publish")
def publish(cid: int, sid: str, body: dict):
    return _do(M.start_publish, cid, sid, [str(w) for w in body.get("where") or []])


@router.post("/{sid}/remove")
def remove(cid: int, sid: str):
    _do(M.remove, cid, sid)
    return {"ok": True}


@router.get("/{sid}/file/{name}")
def file(cid: int, sid: str, name: str, download: int = 0):
    if not re.fullmatch(r"(?:[psg][1-9](?:_alt[1-9])?|c[1-9]_last)\.png|(?:c[1-9]|short)\.mp4", name):
        raise HTTPException(404, "Không có file này.")
    f = _do(M.folder, cid, sid) / name
    if not f.exists():
        raise HTTPException(404, "Không có file này.")
    return FileResponse(f, headers={"Cache-Control": "no-store"}, **({"filename": M.asset_name(M.load(cid, sid), Path(name).stem.split("_alt")[0]) + Path(name).suffix} if download else {}))
