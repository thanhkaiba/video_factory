"""Fix one picture with Flow's image Edit (Nano Banana 3, 2k, High), only when Flow says it costs 0 credits.

    ..\\dreamina_web\\venv\\Scripts\\python.exe edit_image.py <project url> <picture.png> "<what to change>" --out fixed.png [--ref other.png ...]

The picture goes up as an upload named fix_<its name> (a ref as ref_<name>), is opened, Edit is given the words (each
ref added from the "+" ingredients by its upload name), and the result is downloaded. Never closes the window or a
tab; stops before generating if the price shown is not 0 credits.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

import browser as B
import gen
import setup_assets as S
from trash_uploads import TILE

UP = B.HERE / "uploads"


def _search(page, text: str) -> None:
    """Flow's search box (2026-12-15 layout: a Search button in the top bar opens it)."""
    box = page.locator("input[aria-label=Search]").filter(visible=True)
    if not box.count():
        page.get_by_role("button", name="Search", exact=True).first.click()
        page.wait_for_timeout(1000)
    page.locator("input[aria-label=Search]").filter(visible=True).first.fill(text)


def _up(page, src: Path, name: str) -> str:
    UP.mkdir(exist_ok=True)
    dst = UP / name
    if src.resolve() != dst.resolve():
        shutil.copyfile(src, dst)
    page.keyboard.press("Escape")   # a menu left open by the last upload covers the sidebar
    page.wait_for_timeout(500)
    # the Uploads filter: a sidebar button until 2026-12-14, an icon button in the top bar (aria-label) since
    ups = page.get_by_role("button", name="Uploads", exact=True).filter(visible=True)
    if not ups.count():
        ups = page.get_by_role("button").filter(has_text=re.compile(r"(^|\s)Uploads$")).filter(visible=True)
    if not ups.count():   # a search view (arrow_back at the top) hides the sidebar: back to the project's grid
        page.goto(page.url.split("/edit/")[0].split("?")[0], wait_until="domcontentloaded")
        page.wait_for_timeout(6000)
        ups = page.get_by_role("button", name="Uploads", exact=True).filter(visible=True)
    ups.first.click()
    page.wait_for_timeout(2000)
    _search(page, dst.stem)
    page.wait_for_timeout(2500)
    if not page.evaluate(TILE, dst.name):
        _search(page, "")
        page.get_by_role("button", name="Add media menu").click()
        page.wait_for_timeout(1500)
        S._upload(page, lambda: page.get_by_role("menuitem").filter(has_text="Upload").first.click(), dst)
        page.wait_for_timeout(2000)
        _search(page, dst.stem)
        page.wait_for_timeout(2500)
    return dst.name


def _shot(page, f) -> None:
    """A record picture of the page; a tab in the background is not painted (Chrome), so it may time out: skipped."""
    try:
        page.screenshot(path=str(f), timeout=8000)
    except Exception:  # noqa: BLE001
        pass


# each model family has its own daily image limit (Pro: ~100 a day): FLOW_IMAGE_MODEL picks another when one is spent
MODEL = os.environ.get("FLOW_IMAGE_MODEL", "Nano Banana 3")


def main(argv: list[str]) -> int:
    """Edit one picture; any error is reported and returns 1, so a batch goes on with the next picture."""
    try:
        return _main(argv)
    except Exception as e:  # noqa: BLE001
        import traceback; print(f"LỖI: {type(e).__name__}: {str(e)[:300]} @ " + " < ".join(f"{f.name}:{f.lineno}" for f in traceback.extract_tb(e.__traceback__)[-3:]))
        return 1


def _main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    url, pic, words = argv[0], Path(argv[1]), argv[2]
    out = Path(argv[argv.index("--out") + 1])
    refs = [Path(argv[i + 1]) for i, a in enumerate(argv) if a == "--ref"]
    with sync_playwright() as p:
        br, ctx, page = B.connect(p)
        # FLOW_TAB: draw in another tab while the clips use the first two (owner, 2026-12-11); opened once, never closed
        idx = int(os.environ.get("FLOW_TAB", "0"))
        page = B.tab(ctx, "pictures", idx)
        if page.url.rstrip("/") != url.rstrip("/"):   # (an image's edit page has no sidebar)
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_timeout(7000)
        ref_names = [_up(page, r, f"ref_{r.name}") for r in refs]
        name = _up(page, pic, f"fix_{pic.name}")
        r = page.evaluate(TILE, name)
        page.mouse.click(r[0] + r[2] / 2, r[1] + r[3] / 2 - 30)
        page.wait_for_timeout(4000)
        page.get_by_role("button").filter(has_text="Edit").filter(has_text="edit").first.click()
        page.wait_for_timeout(2000)
        page.get_by_role("button", name="Settings trigger").first.click()
        page.wait_for_timeout(1200)
        mf = page.get_by_role("button", name="Select model family").first
        if MODEL not in mf.inner_text():
            mf.click(); page.wait_for_timeout(1000)
            page.get_by_role("menuitem").filter(has_text=MODEL).first.click(); page.wait_for_timeout(1500)
            if not page.get_by_role("button", name="Select model family").filter(visible=True).count():   # the pick closed it
                page.get_by_role("button", name="Settings trigger").first.click(); page.wait_for_timeout(1000)
        for q in ("2k", "High"):   # a model without the choice (a lighter one) keeps its own
            r_ = page.get_by_role("radio").filter(has_text=q)
            if r_.count():
                r_.first.click(force=True)
                page.wait_for_timeout(600)
        price = re.findall(r"(\d+) credits?", page.locator("body").inner_text())
        # the settings panel stays open over the prompt box (Escape leaves it): its own button closes it
        # (2026-12-17: the panel has no 2k/High any more on this plan, only "Generating will use N credits": that
        # text, visible, is the open panel - it covered the prompt box and typing timed out)
        def _open() -> bool:
            return bool(page.get_by_role("radio").filter(has_text="High").filter(visible=True).count()
                        or page.locator("text=/Generating will use/").filter(visible=True).count())
        for _ in range(3):
            if not _open():
                break
            page.get_by_role("button", name="Settings trigger").first.click(force=True)   # it toggles the panel
            page.wait_for_timeout(700)
        if _open():
            page.keyboard.press("Escape")
            page.wait_for_timeout(700)
        if price != ["0"]:
            print(f"DỪNG: Flow báo giá {price}, không phải 0 credit")
            return 1
        box = page.get_by_role("textbox", name="What do you want to change?")
        for rn in ref_names:   # each uploaded ref as an @ chip ahead of the words
            words = f"@{Path(rn).stem} " + words
        # every @name in the words (a Character, an upload) becomes its chip, picked from the "@" menu like a clip's
        linked = gen._type_prompt(page, words, box=box)
        if any(n.endswith("?") for n in linked):
            print("DỪNG: không tìm thấy trong menu @: " + ", ".join(n for n in linked if n.endswith("?")))
            return 1
        page.wait_for_timeout(800)
        # an edit lands as a new version in the picture's history (the column on the right)
        HIST = "() => [...document.querySelectorAll('img')].filter(i => i.getBoundingClientRect().x > 1150 && i.getBoundingClientRect().width > 100).length"
        before = page.evaluate(HIST)
        page.get_by_role("button", name="Start generation").first.click()
        t0 = time.time()
        while time.time() - t0 < 300:
            page.wait_for_timeout(5000)
            if page.evaluate(HIST) > before and not page.locator("text=/^\\d{1,3}%$/").filter(visible=True).count():
                break
        else:
            _shot(page, out.with_suffix(".page.png"))
            # what the page said instead (two plates in a row timed out, 23:30): the text and the right column's pictures
            try:
                print("TRANG:", " ".join(page.locator("body").inner_text().split())[-700:])
                print("ẢNH:", page.evaluate("() => [...document.querySelectorAll('img')].map(i => {const r = i.getBoundingClientRect(); return [Math.round(r.x), Math.round(r.width)]}).filter(a => a[1] > 60)"))
                print("URL:", page.url)
            except Exception:  # noqa: BLE001
                pass
            print("LỖI: hết 5 phút chưa thấy ảnh mới")
            return 1
        page.wait_for_timeout(3000)
        _shot(page, out.with_suffix(".page.png"))
        out.parent.mkdir(parents=True, exist_ok=True)
        try:
            with page.expect_download(timeout=90000) as d:
                page.get_by_role("button", name="Download media").first.click()
                page.wait_for_timeout(1500)
                page.get_by_role("menuitem").filter(has_text="Original size").first.click()
            gen.save(d.value, out)
        except Exception as e:  # noqa: BLE001
            # another tool attached to the same Chrome took the download (both set its download folder): the new
            # version is read straight from the page instead (the newest picture of the history column)
            page.keyboard.press("Escape")
            b64 = page.evaluate("""async () => {
                const h = [...document.querySelectorAll('img')].filter(i => i.getBoundingClientRect().x > 1150 &&
                    i.getBoundingClientRect().width > 100).sort((a, b) => a.getBoundingClientRect().y - b.getBoundingClientRect().y);
                if (!h.length) return '';
                const r = await fetch(h[h.length - 1].currentSrc, {credentials: 'include'});
                const buf = new Uint8Array(await r.arrayBuffer()); let s = '';
                for (let i = 0; i < buf.length; i += 32768) s += String.fromCharCode(...buf.subarray(i, i + 32768));
                return btoa(s); }""")
            if not b64:
                raise e
            import base64
            data = base64.b64decode(b64)
            if not (data[:8] == b"\x89PNG\r\n\x1a\n" or data[:3] == b"\xff\xd8\xff" or data[8:12] == b"WEBP"):
                raise RuntimeError("tải qua trang ra trang web, không phải ảnh")   # h83_1/h93_2 were saved as HTML
            out.write_bytes(data)
            print(f"(tải qua trang, không qua Download: {type(e).__name__})")
        print(f"OK {out} ({time.time() - t0:.0f}s)")
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
