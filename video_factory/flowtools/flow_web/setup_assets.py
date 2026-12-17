"""Put a film's Characters (picture, name, info, voice) and its place pictures into a Flow project, the way a person
would on the page; what is there already (same name) is left alone. Spends no credits: it never asks for a picture
to be drawn. Never closes the window or a tab (owner 2026-12-11).

    ..\\dreamina_web\\venv\\Scripts\\python.exe setup_assets.py <project url> <assets.json> <voices.json> [--only NAME] [--dry]

assets.json is app.flow_pack's (items: type Character|Scene|Voice, name, who, image, description); voices.json maps a
person (base name, outfit dropped) to {name, existing} or {name, preset, perform}.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

import browser as B

HERE = B.HERE   # FLOW_HOME (browser.py): the log, uploads and failure pictures sit beside the profile
LOG = HERE / "setup_assets.log"
UPLOADS = HERE / "uploads"   # pictures are copied here first: a name the page shows, no path of the data folder

CAPTURE = """() => {
  window.__vfInput = null;
  if (window.__vfPatched) return;
  window.__vfPatched = true;
  const click = HTMLInputElement.prototype.click;
  HTMLInputElement.prototype.click = function () {
    if (this.type === 'file') { window.__vfInput = this; if (!this.isConnected) document.body.appendChild(this); return; }
    return click.call(this);
  };
}"""

ALL_VOICES = """async () => {
  const v = document.querySelector('cdk-virtual-scroll-viewport'); const out = new Set();
  if (!v) return [];
  for (let y = 0; y <= v.scrollHeight; y += 200) {
    v.scrollTop = y; await new Promise(r => setTimeout(r, 120));
    document.querySelectorAll('[role=option]').forEach(o => {
      const t = o.innerText.split(String.fromCharCode(10)).map(s => s.trim()).filter(s => s && !/^(voice_selection|settings_2|delete)$/.test(s));
      if (t.length) out.add(t[0]);
    });
  }
  v.scrollTop = 0; return [...out];
}"""


def say(m: str) -> None:
    line = f"{time.strftime('%H:%M:%S')} {m}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def base(name: str) -> str:
    return name.split(" (")[0].strip()


def _agree(page: Page) -> bool:
    """The image-rights dialog ("Rights to use this image"): the owner said yes to it for every character and scene
    picture upload (2026-12-11)."""
    btn = page.get_by_role("button", name="I agree")
    if btn.count() and btn.first.is_visible():
        btn.first.click()
        page.wait_for_timeout(1500)
        return True
    return False


def _upload(page: Page, opener, picture: Path) -> None:
    """Click `opener` (it opens the page's file picker) with the picker caught, and give it `picture`."""
    UPLOADS.mkdir(exist_ok=True)
    local = UPLOADS / picture.name
    if picture.resolve() != local.resolve():
        shutil.copyfile(picture, local)
    page.evaluate(CAPTURE)
    opener()
    for _ in range(20):
        page.wait_for_timeout(300)
        if page.evaluate("() => !!window.__vfInput"):
            break
    else:
        raise RuntimeError("không bắt được ô chọn file")
    page.evaluate_handle("window.__vfInput").as_element().set_input_files(str(local))
    for _ in range(30):
        page.wait_for_timeout(1000)
        _agree(page)
        if not page.locator("text=/^\\d{1,3}%$/").filter(visible=True).count():
            break


def open_project(page: Page, url: str) -> None:
    if not page.url.startswith(url):
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_timeout(7000)
    if not B.signed_in(page):
        raise RuntimeError("Chrome của tool chưa đăng nhập Google: chủ kênh đăng nhập lại trong cửa sổ đó")


def _tab(page: Page, name: str) -> None:
    # 2026-12-15 layout: the sidebar's "Characters"/"Uploads" are icon buttons in the top bar, named by aria-label
    # it is a toggle (aria-pressed): pressed a second time it turned the filter off and "New character" was gone
    icon = page.locator(f"button[aria-label='{name}']").filter(visible=True)
    if icon.count():
        if icon.first.get_attribute("aria-pressed") != "true":
            icon.first.click()
    else:
        page.get_by_role("button").filter(has_text=re.compile(rf"(^|\s){name}$")).first.click()
    page.wait_for_timeout(2500)


def existing_characters(page: Page) -> set[str]:
    _tab(page, "Characters")
    return set(page.evaluate("""() => [...document.querySelectorAll('*')].filter(e => e.children.length == 0 &&
        /^lang_|^[a-z0-9_]{4,}$/.test(e.textContent.trim())).map(e => e.textContent.trim())"""))


def pick_voice(page: Page, v: dict) -> str:
    """In the open voice picker. Searching shows the first match in the right pane; "Add to character" attaches that
    one (clicking a row attaches it at once, unchanged). A new voice: its preset searched, the performance written,
    named, "Save new voice" (Flow makes a preview first), then searched by its own name and attached."""
    search = page.get_by_placeholder("Search assets")
    search.fill("")          # the list shows only what the search box matches
    page.wait_for_timeout(1200)
    have = page.evaluate(ALL_VOICES)
    made = ""
    if v["name"] not in have:
        if v.get("existing"):
            raise RuntimeError(f"không thấy giọng {v['name']} đã lưu")
        if v["preset"] not in have:
            raise RuntimeError(f"Flow không có giọng mẫu {v['preset']} (có: {', '.join(have)})")
        search.fill(v["preset"])
        page.wait_for_timeout(1500)
        page.get_by_placeholder("Describe the voice performance style...").fill(v["perform"])
        page.wait_for_timeout(1200)
        name = page.locator("input").filter(visible=True).last
        name.fill(v["name"])
        page.get_by_role("button").filter(has_text="Save new voice").click()
        # Flow renders a preview first (the button shows an hourglass), then saves and resets the pane
        for _ in range(120):
            page.wait_for_timeout(1000)
            if not page.get_by_role("button").filter(has_text="Save new voice").count():
                break
        search.fill("")
        page.wait_for_timeout(1500)
        if v["name"] not in page.evaluate(ALL_VOICES):
            raise RuntimeError(f"giọng {v['name']} chưa được lưu sau 2 phút")
        made = "mới "
    search.fill(v["name"])
    page.wait_for_timeout(1800)
    shown = page.locator("input").filter(visible=True).last.input_value()
    if shown != v["name"]:
        raise RuntimeError(f"khung giọng đang hiện {shown!r}, không phải {v['name']}")
    page.get_by_role("button").filter(has_text="Add to character").click()
    page.wait_for_timeout(2500)
    if v["name"] not in page.locator("body").inner_text():
        raise RuntimeError(f"giọng {v['name']} chưa gắn vào nhân vật")
    return f"giọng {made}{v['name']}" + (f" ({v['preset']})" if made else "")


def rename_character(page: Page, old: str, new: str) -> None:
    _tab(page, "Characters")
    page.get_by_text(old, exact=True).first.click()
    page.wait_for_timeout(3000)
    n = page.get_by_label("Character name")
    n.click()
    n.fill(new)
    n.press("Enter")
    page.wait_for_timeout(1000)
    page.get_by_role("button", name="Done").click()
    page.wait_for_timeout(3000)
    say(f"Đổi tên {old} -> {new}")


def make_character(page: Page, url: str, it: dict, voice: dict | None, dry: bool) -> None:
    _tab(page, "Characters")
    if dry:
        say(f"[dry] sẽ tạo {it['name']} từ {Path(it['image']).name}, giọng {voice and voice['name']}")
        return
    # the card's own button does nothing when clicked by name: the click has to land on the card (2026-12-11)
    # (matched loosely, "New character" also hits the sidebar's "accessibility_new Characters")
    card = page.get_by_text("New character", exact=True).first.bounding_box()
    page.mouse.click(card["x"] + card["width"] / 2, card["y"] + card["height"] / 2)
    for _ in range(20):
        page.wait_for_timeout(500)
        if page.get_by_text("Build and reuse characters", exact=False).count():
            break
    else:
        raise RuntimeError("không mở được trang New character")
    _upload(page, lambda: page.get_by_role("button").filter(has_text="Upload").last.click(), Path(it["image"]))
    page.wait_for_timeout(3000)
    n = page.get_by_label("Character name")
    n.click()
    n.fill(it["name"])
    n.press("Enter")
    page.get_by_label("Character personality").fill((it.get("description") or "")[:1500])
    got = "không gắn giọng"
    if voice:
        page.get_by_role("button").filter(has_text="Select a voice").click()
        page.wait_for_timeout(2500)
        got = pick_voice(page, voice)
    page.wait_for_timeout(1500)
    page.get_by_role("button", name="Done").click()
    page.wait_for_timeout(3000)
    say(f"Đã tạo {it['name']}: ảnh {Path(it['image']).name}, {got}")


def existing_uploads(page: Page) -> set[str]:
    _tab(page, "Uploads")
    return set(page.evaluate("""() => [...document.querySelectorAll('button[aria-label]')].map(b => b.getAttribute('aria-label'))"""))


def add_place(page: Page, it: dict, dry: bool) -> None:
    """A place picture, uploaded under its Scene name (lang_rom_scene_...png) so a prompt can name it."""
    src = Path(it["image"])
    named = UPLOADS / f"{it['name']}{src.suffix}"
    UPLOADS.mkdir(exist_ok=True)
    shutil.copyfile(src, named)
    if dry:
        say(f"[dry] sẽ tải lên {named.name}")
        return
    _tab(page, "Uploads")
    page.get_by_role("button", name="Add media menu").click()
    page.wait_for_timeout(1500)
    _upload(page, lambda: page.get_by_role("menuitem").filter(has_text="Upload").first.click(), named)
    say(f"Đã tải ảnh bối cảnh {named.name}")


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    url, assets, voices = argv[0], json.loads(Path(argv[1]).read_text(encoding="utf-8")), json.loads(Path(argv[2]).read_text(encoding="utf-8"))
    only = argv[argv.index("--only") + 1] if "--only" in argv else None
    dry = "--dry" in argv
    with sync_playwright() as p:
        br, ctx, page = B.connect(p)
        page = ctx.pages[0]
        page.bring_to_front()   # a background tab is throttled: "New character" never showed (2026-12-17)
        open_project(page, url)
        have = existing_characters(page)
        for it in assets["items"]:   # the first trial's characters were named without "_char_"
            old = it["name"].replace("_char_", "_", 1)
            if it["type"] == "Character" and it["name"] not in have and old in have and not dry:
                rename_character(page, old, it["name"])
                have.add(it["name"])
        for it in assets["items"]:
            if only and only not in (it["name"], it.get("who")):
                continue
            if it["type"] == "Character":
                if it["name"] in have:
                    say(f"Có rồi: {it['name']}")
                    continue
                v = voices.get(base(it["who"])) or voices.get(it["who"])
                try:
                    make_character(page, url, it, v, dry)
                except Exception as e:  # noqa: BLE001 - one fails, the others still go in
                    say(f"LỖI {it['name']}: {type(e).__name__}: {str(e)[:300]}")
                    page.screenshot(path=str(HERE / f"fail_{it['name']}.png"))
                    open_project(page, url)
        ups = existing_uploads(page)
        for it in assets["items"]:
            if it["type"] != "Scene" or (only and only != it["name"]):
                continue
            if any(it["name"] in (u or "") for u in ups):
                say(f"Có rồi: {it['name']}")
                continue
            try:
                add_place(page, it, dry)
            except Exception as e:  # noqa: BLE001
                say(f"LỖI {it['name']}: {type(e).__name__}: {str(e)[:300]}")
                page.screenshot(path=str(HERE / f"fail_{it['name']}.png"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
