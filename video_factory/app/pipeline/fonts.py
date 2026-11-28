"""Font lookup per language: downloaded fonts in data/fonts first, then system fonts (see languages.json)."""
from __future__ import annotations

from pathlib import Path

from .. import config, languages


def missing_downloads(lang: str) -> list[list[str]]:
    """[file name in data/fonts, family name for libass, download URL] entries not yet downloaded."""
    return [d for d in languages.get(lang)["fonts"]["download"] if not (config.FONTS / d[0]).exists()]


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
