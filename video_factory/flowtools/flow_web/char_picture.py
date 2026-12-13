"""Give Flow Characters a new picture (owner, 2026-12-13: the cast redrawn in one style, "update nhân vật trên flow").

    ..\\dreamina_web\\venv\\Scripts\\python.exe char_picture.py <project url> <Character name>=<picture> ... [--shots dir]

For each: the Character's page is opened in a tab of its own (an address with /character/, else a new one - never a
tool's tab by index), its picture deleted (hover, Delete image, Delete) and the new one uploaded. Spends no credits,
no Claude. Never closes the window or a tab.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

import browser as B


def open_character(pg, url: str, name: str) -> None:
    pg.goto(url, wait_until="domcontentloaded")
    pg.wait_for_timeout(7000)
    pg.get_by_role("button").filter(has_text=re.compile(r"(^|\s)Characters$")).filter(visible=True).first.click()
    pg.wait_for_timeout(4000)
    pg.get_by_text(name, exact=True).filter(visible=True).first.click()
    pg.wait_for_timeout(6000)


def replace(pg, picture: Path) -> None:
    if pg.locator("img.preview-image").filter(visible=True).count():
        pg.locator("img.preview-image").first.hover()
        pg.wait_for_timeout(800)
        pg.get_by_role("button", name="Delete image").first.click(force=True)
        pg.wait_for_timeout(2000)
        pg.get_by_role("dialog").get_by_role("button").filter(has_text=re.compile(r"^Delete$")).first.click()
        pg.wait_for_timeout(3000)
    up = pg.get_by_role("button").filter(has_text=re.compile(r"\bUpload\s*$")).filter(visible=True)   # (its text is "upload Upload ": icon + word)
    with pg.expect_file_chooser(timeout=15000) as fc:
        up.first.click()
    fc.value.set_files(str(picture))
    for _ in range(45):
        pg.wait_for_timeout(2000)
        if pg.locator("img.preview-image").filter(visible=True).count():
            break
    else:
        raise RuntimeError("không thấy ảnh mới sau khi tải lên")
    pg.wait_for_timeout(2000)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    url = argv[0]
    shots = Path(argv[argv.index("--shots") + 1]) if "--shots" in argv else None
    pairs = [a.split("=", 1) for a in argv[1:] if "=" in a and not a.startswith("--")]
    bad = []
    with sync_playwright() as p:
        br, ctx, _ = B.connect(p)
        mine = [pg for pg in ctx.pages if "/character/" in pg.url]
        pg = mine[0] if mine else ctx.new_page()
        for name, pic in pairs:
            try:
                open_character(pg, url, name)
                replace(pg, Path(pic))
                if shots:
                    shots.mkdir(parents=True, exist_ok=True)
                    try:
                        pg.bring_to_front()
                        pg.screenshot(path=str(shots / f"{name}.png"), timeout=10000)
                    except Exception:  # noqa: BLE001 - a record only
                        pass
                print(f"OK {name} <- {Path(pic).name}", flush=True)
            except Exception as e:  # noqa: BLE001 - the next one goes on
                bad.append(name)
                print(f"LỖI {name}: {type(e).__name__}: {str(e)[:200]}", flush=True)
    print("XONG; lỗi:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
