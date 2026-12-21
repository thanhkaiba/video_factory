"""Draw one NEW picture with Flow's agent (its chat box, text to image with Nano Banana), only when no price is shown.

    ..\\dreamina_web\\venv\\Scripts\\python.exe make_image.py <project url> "<words>" --out new.png [--ref pic.png ...] [--ratio 16:9]

Since the 2026-12-15 redesign a project's pictures are made by the agent on the right ("What do you want to create?").
Its own Edit (edit_image.py) has a small daily cap (~10-15); making new pictures has a far larger one (the owner,
2026-12-21: ~100 a day). Each picture is asked for in a new chat session (an old one carries its earlier pictures
into the next answer), the image defaults are set to one picture of the model and shape asked for, each ref goes up
as an upload (ref_<name>) and is put in the words as its @ chip, and the agent's picture is read straight from the page.
Never closes the window or a tab. Exit 0 = OK, 1 = error, 3 = Flow's daily limit reached.
"""
from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

import browser as B
import gen
from edit_image import _shot, _up

# the model: FLOW_IMAGE_MODEL (flowdraw passes a channel's flow_image_model), else the project's own Image default is kept
# - each model has its own daily cap (Nano Banana 3 on the free plan: ~20 a day, 2026-12-21), so a channel moves on to
# "Nano Banana 2.1" when it is spent
MODEL = os.environ.get("FLOW_IMAGE_MODEL", "").strip()
# the chat column's pictures (the panel starts at x ~1130 in the 1500-wide window; the grid's tiles end before it)
CHAT_IMGS = ("() => [...document.querySelectorAll('img')].filter(i => { const r = i.getBoundingClientRect(); "
             "return r.x > 1100 && r.width > 120 && i.naturalWidth > 200; }).map(i => i.currentSrc)")
LIMIT = re.compile(r"usage limit|reached your (daily )?limit|try again later|out of credits", re.I)
ASK = ("Generate exactly ONE image now (no questions, no variations, do not change or shorten my description), "
       "aspect ratio {ratio}: ")


def _panel(page) -> str:
    """The chat column's text (what the agent said)."""
    try:
        return page.evaluate("() => { const p = [...document.querySelectorAll('div')].filter(d => { const r = d.getBoundingClientRect(); "
                             "return r.x > 1100 && r.width > 250 && r.height > 300; }).sort((a, b) => a.getBoundingClientRect().height - b.getBoundingClientRect().height)[0]; "
                             "return p ? p.innerText : ''; }") or ""
    except Exception:  # noqa: BLE001
        return ""


def _defaults(page, ratio: str) -> None:
    """Agent settings > Image defaults: the model, one output, the shape. Left the way it found the chat."""
    for _ in range(3):   # a run that stopped half way left a settings page open over the chat
        back = page.get_by_role("button", name="Back").filter(visible=True)
        if page.get_by_role("button", name="Agent settings").filter(visible=True).count() or not back.count():
            break
        back.first.click()
        page.wait_for_timeout(1000)
    page.get_by_role("button", name="Agent settings").first.click()
    page.wait_for_timeout(1500)
    page.get_by_role("button").filter(has_text="Image defaults").first.click()
    page.wait_for_timeout(1500)
    model = page.locator("label").filter(has_text=re.compile(rf"(^|\s){re.escape(MODEL)}\s*$")) if MODEL else None   # "radio_button_unchecked 🍌 Nano Banana 3"
    if model is None:
        pass
    elif model.count():
        model.first.click()
        page.wait_for_timeout(600)
    else:
        print(f"(không thấy mẫu {MODEL} trong Image defaults: giữ mẫu đang chọn)")
    page.get_by_role("radio", name="x1", exact=True).first.click()
    page.wait_for_timeout(600)
    shape = page.get_by_role("button", name=re.compile(r"^Aspect ratio"))
    if shape.count() and ratio not in shape.first.get_attribute("aria-label"):
        shape.first.click()
        page.wait_for_timeout(1000)
        page.get_by_role("option").filter(has_text=ratio).first.click()
        page.wait_for_timeout(800)
    for _ in range(2):
        back = page.get_by_role("button", name="Back").filter(visible=True)
        if back.count():
            back.first.click()
            page.wait_for_timeout(1000)


def _new_session(page) -> None:
    page.get_by_role("button", name="Open session history").first.click()
    page.wait_for_timeout(1500)
    page.get_by_role("button").filter(has_text="Create new session").first.click()
    page.wait_for_timeout(1500)


def _read(page, src: str) -> bytes:
    """The picture at full size (Flow's =s1600 view asked for as =s0, its original), else as shown."""
    for u in (re.sub(r"=s\d+(-rw)?", "=s0", src), src):
        r = page.request.get(u)
        b = r.body()
        if r.ok and (b[:8] == b"\x89PNG\r\n\x1a\n" or b[:3] == b"\xff\xd8\xff" or b[8:12] == b"WEBP"):
            return b
    raise RuntimeError("tải ảnh về ra trang web, không phải ảnh")


def main(argv: list[str]) -> int:
    try:
        return _main(argv)
    except Exception as e:  # noqa: BLE001
        import traceback
        print(f"LỖI: {type(e).__name__}: {str(e)[:300]} @ " + " < ".join(f"{f.name}:{f.lineno}" for f in traceback.extract_tb(e.__traceback__)[-3:]))
        return 1


def _main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    url, words = argv[0], " ".join(argv[1].replace("@", " ").split())
    out = Path(argv[argv.index("--out") + 1])
    refs = [Path(argv[i + 1]) for i, a in enumerate(argv) if a == "--ref"]
    ratio = argv[argv.index("--ratio") + 1] if "--ratio" in argv else "16:9"
    with sync_playwright() as p:
        br, ctx, page = B.connect(p)
        page = B.tab(ctx, "pictures", int(os.environ.get("FLOW_TAB", "0")))
        if page.url.split("?")[0].rstrip("/") != url.rstrip("/"):
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_timeout(7000)
        names = [Path(_up(page, r, f"ref_{r.name}")).stem for r in refs]
        if page.url.split("?")[0].rstrip("/") != url.rstrip("/"):   # (an upload's search view may have moved it)
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_timeout(7000)
        page.keyboard.press("Escape")
        _defaults(page, ratio)
        _new_session(page)
        text = ASK.format(ratio=ratio) + ("".join(f"@{n} " for n in names) + "(the reference pictures above, in this order) " if names else "") + words
        linked = gen._type_prompt(page, text)
        if any(n.endswith("?") for n in linked):
            print("DỪNG: không tìm thấy trong menu @: " + ", ".join(n for n in linked if n.endswith("?")))
            return 1
        page.wait_for_timeout(800)
        before = set(page.evaluate(CHAT_IMGS))
        page.get_by_role("button", name="Start generation").first.click()
        t0 = time.time()
        new = []
        while time.time() - t0 < 360:
            page.wait_for_timeout(5000)
            new = [s for s in page.evaluate(CHAT_IMGS) if s not in before]
            if new:
                break
            said = _panel(page)
            if LIMIT.search(said[-600:]):
                _shot(page, out.with_suffix(".page.png"))
                print("GIỚI HẠN: " + " ".join(said.split())[-300:])
                return 3
        else:
            _shot(page, out.with_suffix(".page.png"))
            print("LỖI: hết 6 phút chưa thấy ảnh mới. Agent nói: " + " ".join(_panel(page).split())[-500:])
            return 1
        page.wait_for_timeout(2500)
        new = [s for s in page.evaluate(CHAT_IMGS) if s not in before] or new
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(_read(page, new[-1]))
        print(f"OK {out} ({time.time() - t0:.0f}s)")
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
