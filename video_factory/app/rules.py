"""Rules for the picture words, read LIVE from data/rules/prompt.json: an edit there reaches the very next picture,
with no restart of the app.

The owner, Tập 4 (2026-12-08): "is there no way to update in real time instead of restarting every time - I said to
make a set of rules or code that works in real time". A fault seen mid-run (the channel's daylight style drawing a
night room as bright day) used to need a code change and a restart, which loses the picture being drawn.

    {"style_swaps": [{"name", "when", "drop", "add"}],   for a scene whose words match `when` (a regex): the style's
                                                          clauses matching `drop` are left out and `add` is put in
     "after_scene": [{"name", "when", "add"}]}           positive words said right after a matching scene's own

Words only, said positively: the image models sample at CFG 1, where a negative prompt does nothing and "no sun"
draws the sun. A file that does not parse (being written) keeps the last good rules; a bad regex skips its rule.
"""
from __future__ import annotations

import json
import re
import threading

from . import config

DEFAULTS = {
    "style_swaps": [
        {"name": "night",
         "why": "Tập 4 scene 53: 'warm gentle natural light, fresh soft colours' in the style drew a lamp-lit night room as bright day",
         "when": r"\b(at night|night|nighttime|midnight|moonlight|moonlit|kerosene lamp|oil lamp|lamp flame|lamplight|candlelight|candle)\b",
         "drop": r"\b(natural light|daylight|sunlight|sunlit|bright|fresh soft colou?rs?|sunny)\b",
         "add": "a dark night scene in deep shadow, lit only by the light sources named here, warm glow falling off into darkness"},
    ],
    "after_scene": [],
}

_lock = threading.Lock()
_cache: dict = {"mtime": None, "rules": DEFAULTS}


def file():
    return config.DATA / "rules" / "prompt.json"


def load() -> dict:
    """The rules as the file holds them now (written with the defaults the first time)."""
    f = file()
    with _lock:
        try:
            m = f.stat().st_mtime
        except OSError:
            try:
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(json.dumps(DEFAULTS, ensure_ascii=False, indent=1), encoding="utf-8")
            except OSError:
                pass
            return DEFAULTS
        if m == _cache["mtime"]:
            return _cache["rules"]
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            if not isinstance(d, dict):
                raise ValueError
        except (OSError, ValueError):
            return _cache["rules"]
        _cache.update(mtime=m, rules=d)
        return d


def _hit(pattern: str, text: str) -> bool:
    try:
        return bool(re.search(pattern, text or "", re.I))
    except re.error:
        return False


def style_for(style: str, words: str) -> str:
    """The channel's style for this picture: a matching swap leaves out the style's clauses it drops and adds its own."""
    if not style:
        return style
    for r in load().get("style_swaps") or []:
        if not isinstance(r, dict) or not r.get("when") or not _hit(r["when"], words):
            continue
        if r.get("drop"):
            try:
                keep = [c for c in re.split(r",\s*", style) if not re.search(r["drop"], c, re.I)]
            except re.error:
                keep = [style]
            style = ", ".join(c.strip() for c in keep if c.strip())
        if r.get("add") and r["add"] not in style:
            style = f"{style}, {r['add']}" if style else r["add"]
    return style


def after_scene(words: str) -> str:
    return ". ".join(str(r["add"]).strip().rstrip(".") for r in load().get("after_scene") or []
                     if isinstance(r, dict) and r.get("add") and r.get("when") and _hit(r["when"], words))
