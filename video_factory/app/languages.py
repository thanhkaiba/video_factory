"""Languages are data, not code: edit languages.json to add one.

Required keys per language: label, name, unit ("words" | "characters"),
units_per_sec, spoken_rule. Everything else has a default below.
"""
from __future__ import annotations

import json

from . import config

FILE = config.ROOT / "languages.json"
_DEFAULTS = {
    "word_mode": "space",  # space | japanese | chars (no spaces between words: Chinese, Thai ...)
    "subtitle_chars": {"long": 44, "short": 20},
    "thumbnail_uppercase": False,
    "engines": [],  # language-specific voice engines; "openai" and "dummy" are always offered
    "default_engine": "openai",
    "dummy_sec_per_char": 0.07,
    "preview_text": "",
    "demo": [],
    "demo_thumbnail": [],
    "fonts": {"download": [], "system": []},
}
_cache: tuple[float, dict] | None = None


class LanguageError(RuntimeError):
    pass


def all() -> dict[str, dict]:
    global _cache
    try:
        mtime = FILE.stat().st_mtime
        if _cache and _cache[0] == mtime:
            return _cache[1]
        raw = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise LanguageError(f"languages.json lỗi: {e}") from e
    out = {}
    for code, lang in raw.items():
        missing = [k for k in ("label", "name", "unit", "units_per_sec", "spoken_rule") if k not in lang]
        if missing:
            raise LanguageError(f"languages.json: ngôn ngữ '{code}' thiếu {', '.join(missing)}")
        merged = {**_DEFAULTS, **lang, "code": code}
        merged["fonts"] = {**_DEFAULTS["fonts"], **lang.get("fonts", {})}
        out[code] = merged
    _cache = (mtime, out)
    return out


def get(code: str) -> dict:
    langs = all()
    if code not in langs:
        raise LanguageError(f"Ngôn ngữ '{code}' không có trong languages.json")
    return langs[code]
