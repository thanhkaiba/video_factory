"""Font lookup per language: downloaded fonts in data/fonts first, then system fonts (see languages.json)."""
from __future__ import annotations

from pathlib import Path

from .. import config, languages


def _all_downloads(lang: str) -> list[list[str]]:
    """Subtitle fonts plus the dedicated thumbnail display font, de-duplicated by file name."""
    spec = languages.get(lang)["fonts"]
    out, seen = [], set()
    for entry in spec["download"] + spec.get("thumbnail", []):
        if entry[0] not in seen:
            seen.add(entry[0])
            out.append(entry)
    return out


def missing_downloads(lang: str) -> list[list[str]]:
    """[file name in data/fonts, family name for libass, download URL] entries not yet downloaded."""
    return [d for d in _all_downloads(lang) if not (config.FONTS / d[0]).exists()]


def pick(lang: str, heavy: bool = False) -> tuple[Path | None, str]:
    """Return (font file for Pillow, family name for subtitles). The heaviest weight is listed first."""
    spec = languages.get(lang)["fonts"]
    order = spec["download"] if heavy else list(reversed(spec["download"]))
    for fname, family, _ in order:
        if (config.FONTS / fname).exists():
            return config.FONTS / fname, family
    for path, family in spec["system"]:
        if Path(path).exists():
            return Path(path), family
    return None, "Arial"


def thumbnail_pick(lang: str) -> tuple[Path | None, str]:
    """A bold display font for thumbnail text (heavier than the subtitle font), else the heaviest subtitle font."""
    for fname, family, _ in languages.get(lang)["fonts"].get("thumbnail", []):
        if (config.FONTS / fname).exists():
            return config.FONTS / fname, family
    return pick(lang, heavy=True)
