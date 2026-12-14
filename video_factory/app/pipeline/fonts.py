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
    "baloo": ("Baloo2-Variable.ttf", "Baloo 2 - mập, tròn, dễ thương", "https://raw.githubusercontent.com/google/fonts/main/ofl/baloo2/Baloo2%5Bwght%5D.ttf"),
    "dancing": ("DancingScript-Variable.ttf", "Dancing Script - chữ viết tay, kiểu áp phích phim", "https://raw.githubusercontent.com/google/fonts/main/ofl/dancingscript/DancingScript%5Bwght%5D.ttf"),
}
THUMB_DEFAULT = "anton"
# variable fonts among them: the weight to draw at (their default instance is the regular one)
THUMB_WEIGHTS = {"baloo": 800, "dancing": 700}

# Fonts for scripts the fonts above do not cover - one for subtitles (bold, built for reading) and one for
# thumbnail text (the heaviest weight of the same family), each chosen as a face designed for that script
# rather than a fallback. code -> {"sub": (file, family name for subtitles, url), "thumb": (file, name, url)}.
SCRIPT_FONTS = {
    "ru": {"sub": ("FiraSans-ExtraBold.ttf", "Fira Sans ExtraBold", "https://raw.githubusercontent.com/google/fonts/main/ofl/firasans/FiraSans-ExtraBold.ttf"), "thumb": ("FiraSans-Black.ttf", "Fira Sans Black", "https://raw.githubusercontent.com/google/fonts/main/ofl/firasans/FiraSans-Black.ttf")},
    "th": {"sub": ("Kanit-Bold.ttf", "Kanit", "https://raw.githubusercontent.com/google/fonts/main/ofl/kanit/Kanit-Bold.ttf"), "thumb": ("Kanit-Black.ttf", "Kanit Black", "https://raw.githubusercontent.com/google/fonts/main/ofl/kanit/Kanit-Black.ttf")},
    "ar": {"sub": ("Tajawal-ExtraBold.ttf", "Tajawal ExtraBold", "https://raw.githubusercontent.com/google/fonts/main/ofl/tajawal/Tajawal-ExtraBold.ttf"), "thumb": ("Tajawal-Black.ttf", "Tajawal Black", "https://raw.githubusercontent.com/google/fonts/main/ofl/tajawal/Tajawal-Black.ttf")},
    "hi": {"sub": ("Poppins-Bold.ttf", "Poppins", "https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/Poppins-Bold.ttf"), "thumb": ("Poppins-Black.ttf", "Poppins Black", "https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/Poppins-Black.ttf")},
    "zh": {"sub": ("NotoSansCJKsc-Bold.otf", "Noto Sans CJK SC", "https://raw.githubusercontent.com/notofonts/noto-cjk/main/Sans/OTF/SimplifiedChinese/NotoSansCJKsc-Bold.otf"), "thumb": ("NotoSansCJKsc-Black.otf", "Noto Sans CJK SC Black", "https://raw.githubusercontent.com/notofonts/noto-cjk/main/Sans/OTF/SimplifiedChinese/NotoSansCJKsc-Black.otf")},
    "ko": {"sub": ("NotoSansCJKkr-Bold.otf", "Noto Sans CJK KR", "https://raw.githubusercontent.com/notofonts/noto-cjk/main/Sans/OTF/Korean/NotoSansCJKkr-Bold.otf"), "thumb": ("NotoSansCJKkr-Black.otf", "Noto Sans CJK KR Black", "https://raw.githubusercontent.com/notofonts/noto-cjk/main/Sans/OTF/Korean/NotoSansCJKkr-Black.otf")},
}
COMPLEX = {"th", "ar", "hi"}  # scripts whose letters join or stack: drawing them needs the shaping engine


def _raw(url: str) -> str:
    """github.com/<repo>/raw/main/... as the raw host, which serves the file directly (the other form
    redirects, and the redirect is refused on some networks)."""
    import re

    return re.sub(r"^https://github\.com/([^/]+/[^/]+)/raw/([^/]+)/", r"https://raw.githubusercontent.com/\1/\2/", url)


def script_downloads(code: str) -> list[list[str]]:
    """Fonts of one script that are not on disk yet, as [file, family, url]."""
    spec = SCRIPT_FONTS.get(code) or {}
    return [list(v) for v in spec.values() if not (config.FONTS / v[0]).exists()]


def sub_family(code: str) -> str:
    """Subtitle font family for a script, once its file is there ("" = leave the channel's font)."""
    spec = SCRIPT_FONTS.get(code)
    return spec["sub"][1] if spec and (config.FONTS / spec["sub"][0]).exists() else ""


def can_shape() -> bool:
    try:
        from PIL import features

        return bool(features.check("raqm"))
    except Exception:  # noqa: BLE001
        return False


def can_draw(code: str) -> bool:
    """Can thumbnail text in this script be drawn correctly on this machine?"""
    spec = SCRIPT_FONTS.get(code)
    if not spec or not (config.FONTS / spec["thumb"][0]).exists():
        return False
    return code not in COMPLEX or can_shape()


def latin(lang: str) -> bool:
    """Written in Latin letters (the display fonts for thumbnails cover only those)."""
    try:
        return bool(languages.get(lang).get("latin", lang != "ja"))
    except Exception:  # noqa: BLE001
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
    return [[d[0], d[1], _raw(d[2])] for d in _all_downloads(lang) if not (config.FONTS / d[0]).exists()]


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
    `choice` is the channel's pick from THUMB_FONTS, or a script code of SCRIPT_FONTS (subtitle channels in
    another script); the default is used when it is empty or not downloaded yet."""
    if choice in SCRIPT_FONTS and (config.FONTS / SCRIPT_FONTS[choice]["thumb"][0]).exists():
        return config.FONTS / SCRIPT_FONTS[choice]["thumb"][0], SCRIPT_FONTS[choice]["thumb"][1]
    if latin(lang):
        for key in (choice, THUMB_DEFAULT):
            if key in THUMB_FONTS and (config.FONTS / THUMB_FONTS[key][0]).exists():
                return config.FONTS / THUMB_FONTS[key][0], THUMB_FONTS[key][1].split(" - ")[0]
    for fname, family, _ in languages.get(lang)["fonts"].get("thumbnail", []):
        if (config.FONTS / fname).exists():
            return config.FONTS / fname, family
    return pick(lang, heavy=True)
