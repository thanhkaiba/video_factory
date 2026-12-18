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


NIGHT_PROBE = "at night in the room"


def _when(r: dict, words: str, hour: str | None) -> bool:
    """A rule applies to these words. `hour` known ('' day, 'dusk', 'night' - a spec scene's, sets.hour_of): a rule
    about the night (one the bare words "at night in the room" set off) goes by the hour, never by a word found
    somewhere in the scene - a church's "candle stand" in an afternoon scene made it "a dark night scene" (#129 130)."""
    if hour is not None and _hit(r["when"], NIGHT_PROBE):
        # at night: the rule's own test on each sentence with the night said in it (a rule about night rooms still
        # needs its room: a lane at night keeps its lit window)
        return hour == "night" and any(_hit(r["when"], f"at night {s_}") for s_ in re.split(r"(?<=[.!?])\s+", words or ""))
    return _hit(r["when"], words)


def style_for(style: str, words: str, hour: str | None = None) -> str:
    """The channel's style for this picture: a matching swap leaves out the style's clauses it drops and adds its own."""
    if not style:
        return style
    for r in load().get("style_swaps") or []:
        if not isinstance(r, dict) or not r.get("when") or not _when(r, words, hour):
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


def after_scene(words: str, hour: str | None = None) -> str:
    return ". ".join(str(r["add"]).strip().rstrip(".") for r in load().get("after_scene") or []
                     if isinstance(r, dict) and r.get("add") and r.get("when") and _when(r, words, hour))


# ---- logic, read live: data/rules/hooks.py ----
# The owner (2026-12-08): "a file in Python, code that makes logic - the rules for drawing and for the review - and an
# update of that logic must not need a restart of the app". The file is loaded again whenever it changes; each function
# it defines is called at its point of the run. A file that fails to load keeps the last good one; a hook that raises is
# skipped for that call (the run goes on as without it), and both are written to the app's log.

HOOKS_TEMPLATE = '''"""Live rules in Python: the app loads this file again whenever it changes - no restart.
Define any of these; leave out the ones not needed. Each gets plain values and returns the same kind.
A hook that raises is skipped for that call; a file that does not load keeps the last good one (see the app's log).

def brief(prompt: str, refs: list, scene: dict, sb: dict) -> tuple[str, list]:
    \\"\\"\\"A picture's whole prompt and its reference pictures [(what, file)], just before drawing.\\"\\"\\"

def check_note(scene: dict) -> str:
    \\"\\"\\"More to tell the picture check about this scene (scene: the scene as the check reads it).\\"\\"\\"

def verdict(ok: bool, problem: str, score: int, scene: dict) -> tuple[bool, str, int]:
    \\"\\"\\"The picture check's answer, to correct (e.g. a fault the owner said is no fault).\\"\\"\\"

def review_note(rows: list[dict]) -> str:
    \\"\\"\\"More to tell the review of the picture words before drawing (rows: scene, shot, narration, words).\\"\\"\\"
"""
import re
'''

_hooks: dict = {"mtime": None, "mod": None}


def hooks_file():
    return config.DATA / "rules" / "hooks.py"


def _log(msg: str) -> None:
    import logging

    logging.getLogger("vf.rules").warning(msg)
    print(msg, flush=True)


def _module():
    import importlib.util

    f = hooks_file()
    with _lock:
        try:
            m = f.stat().st_mtime
        except OSError:
            try:
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(HOOKS_TEMPLATE, encoding="utf-8")
            except OSError:
                pass
            return _hooks["mod"]
        if m == _hooks["mtime"]:
            return _hooks["mod"]
        _hooks["mtime"] = m   # (tried once per change: a broken file is not loaded again at every picture)
        try:
            spec = importlib.util.spec_from_file_location(f"vf_live_hooks_{int(m * 1000)}", f)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        except Exception as e:  # noqa: BLE001 - a broken file: the last good one stays
            _log(f"Luật trực tiếp {f.name} lỗi, giữ bản trước: {type(e).__name__}: {str(e)[:200]}")
            return _hooks["mod"]
        _hooks["mod"] = mod
        return mod


def hook(name: str, default, *args):
    """Call data/rules/hooks.py's `name`(*args); `default` when it is not defined or fails."""
    fn = getattr(_module(), name, None)
    if not callable(fn):
        return default
    try:
        got = fn(*args)
    except Exception as e:  # noqa: BLE001 - the run goes on as without the hook
        _log(f"Luật trực tiếp {name}() lỗi, bỏ qua lần này: {type(e).__name__}: {str(e)[:200]}")
        return default
    return default if got is None else got
