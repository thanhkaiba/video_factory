"""The fixed look of each channel's recurring characters: a written description plus one portrait.

The art-direction pass decides a look the first time a character appears and reuses it afterwards, so
the same person is described the same way in every video. The portrait is what image models that
accept reference pictures are shown, which keeps the face itself the same from scene to scene."""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from . import config


def _dir(cid: int) -> Path:
    d = config.DATA / "cast" / str(cid)
    d.mkdir(parents=True, exist_ok=True)
    return d


def slug(name: str) -> str:
    text = unicodedata.normalize("NFKD", name.replace("đ", "d").replace("Đ", "D")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "nhan_vat"


def load(cid: int | None) -> list[dict]:
    if not cid:
        return []
    try:
        return json.loads((_dir(cid) / "cast.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def save(cid: int, cast: list[dict]) -> None:
    (_dir(cid) / "cast.json").write_text(json.dumps(cast, ensure_ascii=False, indent=1), encoding="utf-8")


def merge(cid: int | None, new: list[dict]) -> list[dict]:
    """Add characters seen for the first time; a look that is already fixed stays as it is."""
    if not cid:
        return new
    cast = load(cid)
    known = {slug(c["name"]) for c in cast}
    for c in new:
        if c.get("name") and c.get("look") and slug(c["name"]) not in known:
            cast.append({"name": c["name"], "look": c["look"]})
            known.add(slug(c["name"]))
    save(cid, cast)
    return cast


def portrait(cid: int, name: str) -> Path:
    return _dir(cid) / f"{slug(name)}.jpg"


def find(cid: int | None, name: str) -> dict | None:
    return next((c for c in load(cid) if slug(c["name"]) == slug(name)), None)


def remove(cid: int, name: str) -> None:
    save(cid, [c for c in load(cid) if slug(c["name"]) != slug(name)])
    portrait(cid, name).unlink(missing_ok=True)


def view(cid: int) -> list[dict]:
    return [{**c, "slug": slug(c["name"]), "has_portrait": portrait(cid, c["name"]).exists()} for c in load(cid)]
