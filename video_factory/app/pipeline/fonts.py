"""Font lookup per language: downloaded fonts in data/fonts first, then system fonts."""
from __future__ import annotations

from pathlib import Path

from .. import config

# (file name in data/fonts, family name for libass, download URL)
DOWNLOADS = {
    "ja": [
        ("NotoSansCJKjp-Black.otf", "Noto Sans CJK JP Black", "https://github.com/notofonts/noto-cjk/raw/main/Sans/OTF/Japanese/NotoSansCJKjp-Black.otf"),
        ("NotoSansCJKjp-Bold.otf", "Noto Sans CJK JP", "https://github.com/notofonts/noto-cjk/raw/main/Sans/OTF/Japanese/NotoSansCJKjp-Bold.otf"),
    ],
    "vi": [
        ("BeVietnamPro-ExtraBold.ttf", "Be Vietnam Pro ExtraBold", "https://github.com/google/fonts/raw/main/ofl/bevietnampro/BeVietnamPro-ExtraBold.ttf"),
        ("BeVietnamPro-Bold.ttf", "Be Vietnam Pro", "https://github.com/google/fonts/raw/main/ofl/bevietnampro/BeVietnamPro-Bold.ttf"),
    ],
}

_SYSTEM = {
    "ja": [
        ("C:/Windows/Fonts/YuGothB.ttc", "Yu Gothic"),
        ("C:/Windows/Fonts/meiryob.ttc", "Meiryo"),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "Noto Sans CJK JP"),
        ("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc", "Hiragino Sans"),
        ("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", "WenQuanYi Zen Hei"),
    ],
    "vi": [
        ("C:/Windows/Fonts/segoeuib.ttf", "Segoe UI"),
        ("C:/Windows/Fonts/arialbd.ttf", "Arial"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "DejaVu Sans"),
        ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "Arial"),
    ],
}


def missing_downloads(lang: str) -> list[tuple[str, str, str]]:
    return [d for d in DOWNLOADS[lang] if not (config.FONTS / d[0]).exists()]


def pick(lang: str, heavy: bool = False) -> tuple[Path | None, str]:
    """Return (font file for Pillow, family name for subtitles)."""
    order = DOWNLOADS[lang] if heavy else list(reversed(DOWNLOADS[lang]))
    for fname, family, _ in order:
        if (config.FONTS / fname).exists():
            return config.FONTS / fname, family
    for path, family in _SYSTEM[lang]:
        if Path(path).exists():
            return Path(path), family
    return None, "Arial"
