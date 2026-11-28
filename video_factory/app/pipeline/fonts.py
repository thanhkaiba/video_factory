"""Font lookup per language: downloaded fonts in data/fonts first, then system fonts (see languages.json)."""
from __future__ import annotations

from pathlib import Path

from .. import config, languages


# Display fonts for thumbnail text in Latin-script languages (all cover Vietnamese). Kept in code, not in
# languages.json, because that file is seeded once next to the exe and would never receive new fonts.
THUMB_FONTS = {
    "anton": ("Anton-Regular.ttf", "Anton - cao, đặc, kiểu giật tít YouTube", "https://raw.githubusercontent.com/google/fonts/main/ofl/anton/Anton-Regular.ttf"),
    "barlow": ("BarlowCondensed-Black.ttf", "Barlow Condensed Black - gọn, hiện đại", "https://raw.githubusercontent.com/google/fonts/main/ofl/barlowcondensed/BarlowCondensed-Black.ttf"),
    "bevietnam": ("BeVietnamPro-Black.ttf", "Be Vietnam Pro Black - tròn, dễ đọc", "https://raw.githubusercontent.com/google/fonts/main/ofl/bevietnampro/BeVietnamPro-Black.ttf"),
    "paytone": ("PaytoneOne-Regular.ttf", "Paytone One - mập, thân thiện", "https://raw.githubusercontent.com/google/fonts/main/ofl/paytoneone/PaytoneOne-Regular.ttf"),
    "bangers": ("Bangers-Regular.ttf", "Bangers - nghiêng, kiểu truyện tranh", "https://raw.githubusercontent.com/google/fonts/main/ofl/bangers/Bangers-Regular.ttf"),
}
THUMB_DEFAULT = "anton"


def latin(lang: str) -> bool:
    return lang != "ja"


def _all_downloads(lang: str) -> list[list[str]]:
    """Subtitle fonts plus the dedicated thumbnail display font, de-duplicated by file name."""
    spec = languages.get(lang)["fonts"]
    out, seen = [], set()
    extra = [[f, label.split(" - ")[0], url] for f, label, url in THUMB_FONTS.values()] if latin(lang) else []
    for entry in spec["download"] + extra + spec.get("thumbnail", []):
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


def thumbnail_pick(lang: str, choice: str = "") -> tuple[Path | None, str]:
    """A bold display font for thumbnail text (heavier than the subtitle font), else the heaviest subtitle font.
    `choice` is the channel's pick from THUMB_FONTS; the default is used when it is empty or not downloaded yet."""
    if latin(lang):
        for key in (choice, THUMB_DEFAULT):
            if key in THUMB_FONTS and (config.FONTS / THUMB_FONTS[key][0]).exists():
                return config.FONTS / THUMB_FONTS[key][0], THUMB_FONTS[key][1].split(" - ")[0]
    for fname, family, _ in languages.get(lang)["fonts"].get("thumbnail", []):
        if (config.FONTS / fname).exists():
            return config.FONTS / fname, family
    return pick(lang, heavy=True)
