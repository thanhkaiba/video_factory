"""Make one clip with the Flow agent, the way a person would, with a credit cap. Never closes the window or a tab.

    ..\\dreamina_web\\venv\\Scripts\\python.exe gen.py <project url> <clipNNN.txt> --out clips\\clipNNN.mp4 --max-credits 30 [--dry]

clipNNN.txt is app.flow_pack's: "# key: value" lines (duration, scenes, place, cast), then the prompt in one paragraph.
Every @name in it becomes the asset's chip, picked from the "@" menu (typed text alone is not a link). The agent answers
with what it will make and its price ("… costing 30 credits?") and waits ("Confirm before generating: Always"): above
--max-credits plus 20 % it presses Reject and spends nothing; otherwise Approve. Then it waits for the new video in the panel and
saves it. --dry fills the prompt and stops before sending it. Writes <out>.json with the agent's words, price and
result. Redoing a clip is the owner's call (2026-12-11): this tool never retries on its own.
"""
from __future__ import annotations

import json
import math
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

import browser as B

MENTION = re.compile(r"@([A-Za-z0-9_]{3,60})")
PRICE = re.compile(r"costing\s+([\d,]+)\s+credits", re.I)


def save(download, dst) -> None:
    """Save a Flow download. Two tools attached to the one Chrome (clips in two tabs, pictures in a third) each set
    Chrome's download folder to their own, so a file can land in the other tool's folder (ENOENT, 2026-12-11): it is
    found there by its id once it stops growing."""
    try:
        download.save_as(str(dst))
        return
    except Exception as e:  # noqa: BLE001
        m = re.search(r"playwright-artifacts-[^\\/]+[\\/]([0-9a-f-]{36})", str(e))
        if not m:
            raise
        import glob, os, shutil, tempfile
        for _ in range(120):
            hits = glob.glob(os.path.join(tempfile.gettempdir(), "playwright-artifacts-*", m.group(1)))
            if hits:
                n = os.path.getsize(hits[0])
                time.sleep(2)
                if n and os.path.getsize(hits[0]) == n:
                    shutil.copyfile(hits[0], str(dst))
                    return
            time.sleep(1)
        raise


def _raise(page: Page) -> None:
    """The tool's Chrome window put on top of the others (not focused): a covered window is throttled by Chrome, and
    the price question went unseen until Flow cancelled it, and a screenshot timed out (2026-12-17, the owner working
    in another window). Raised while a clip is being made only."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes
        title = (page.title() or "").strip()
        if not title:
            return
        u = ctypes.windll.user32
        hits = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(h, _):
            buf = ctypes.create_unicode_buffer(512)
            u.GetWindowTextW(h, buf, 512)
            if u.IsWindowVisible(h) and buf.value.startswith(title):
                hits.append(h)
            return True
        u.EnumWindows(cb, 0)
        for h in hits:
            if u.IsIconic(h):
                u.ShowWindow(h, 9)   # SW_RESTORE
            u.SetWindowPos(h, -1, 0, 0, 0, 0, 0x0013)   # HWND_TOPMOST, no move/size/activate
            u.SetWindowPos(h, -2, 0, 0, 0, 0, 0x0013)   # back to normal order, still above the rest
    except Exception:  # noqa: BLE001
        pass


def _shot(page: Page, path: str) -> None:
    """A screenshot for the record only: a covered or minimised window times it out (2026-12-17: the clip was made
    and paid for, and the timeout lost its download)."""
    try:
        page.screenshot(path=path, timeout=8000)
    except Exception:  # noqa: BLE001
        pass


def _read(f: Path) -> tuple[dict, str]:
    meta, body = {}, []
    for line in f.read_text(encoding="utf-8").splitlines():
        m = re.match(r"#\s*(\w+):\s*(.*)", line)
        if m and not body:
            meta[m.group(1)] = m.group(2).strip()
        elif line.strip():
            body.append(line.strip())
    return meta, " ".join(body)


def _box(page: Page):
    return page.get_by_role("textbox", name="What do you want to create?")


def _type_prompt(page: Page, text: str, box=None) -> list[str]:
    """Type the prompt; each @name typed as "@", the name searched in the menu and picked. Returns the names linked
    (a name with "?" was not found in the menu). `box`: another text box (an image's Edit box) instead of the agent's."""
    if box is None:
        clear = page.get_by_role("button", name="Clear prompt")
        if clear.count() and clear.first.is_visible():   # a prompt left from a dry run, chips included
            clear.first.click()
            page.wait_for_timeout(800)
        box = _box(page)
    box.click()
    linked = []
    pos = 0
    for m in MENTION.finditer(text):
        if m.start() > pos:
            page.keyboard.insert_text(text[pos:m.start()])
        page.keyboard.type("@")
        page.wait_for_timeout(1200)
        # saved voices are found only under the picker's Voices tab; the picker remembers the last tab, so pick each time
        tab = "Voices" if "_giong_" in m.group(1) else "All"
        page.locator("mat-list-item").filter(has_text=re.compile(rf"{tab}\s*$")).filter(visible=True).first.click()
        page.wait_for_timeout(1200)
        page.get_by_placeholder("Search assets").fill(m.group(1))
        page.wait_for_timeout(1500)
        # the whole name, never a longer one it begins: "lang_rom_char_cuong" also matched "..._cuong_ao_trang", which
        # the menu listed first, so Tập 5 s040/s043/s049 got Cuong in the white shirt instead of the army-green one
        # (an option reads "name\nCharacter": its first line must be the name itself)
        # (an uploaded picture reads "name.png\nImage": its extension is allowed, nothing else)
        opts = [o for o in page.get_by_role("option").all()
                if re.fullmatch(re.escape(m.group(1)) + r"(\.(png|jpe?g|webp))?",
                                (o.inner_text().strip().splitlines() or [""])[0].strip())]
        if opts:
            opts[0].click()
            page.wait_for_timeout(800)
            add = page.get_by_role("button").filter(has_text="Add to prompt")
            if add.count() and add.first.is_visible():
                add.first.click()
                page.wait_for_timeout(800)
            linked.append(m.group(1))
        else:
            # a name Flow does not have (lang_rom_char_cuong_ao_may_o was never made a Character): stop here and say so;
            # typing on left the menu half open and the next "@" timed out, hiding why (Tập 5 s115/s121/s123)
            page.keyboard.press("Escape")
            linked.append(m.group(1) + "?")
            return linked
        pos = m.end()
    if pos < len(text):
        page.keyboard.insert_text(text[pos:])
    return linked


def _panel(page: Page) -> str:
    return page.locator("body").inner_text()


def _videos(page: Page) -> list[str]:
    """A finished video shows in the grid as an <img alt="Generated video thumbnail"> (no <video> until opened)."""
    return page.evaluate("() => [...document.querySelectorAll('img[alt=\"Generated video thumbnail\"]')]"
                         ".map(i => i.currentSrc || i.src).filter(Boolean)")


def run(url: str, prompt_file: Path, out: Path, cap: int, dry: bool) -> dict:
    meta, prompt = _read(prompt_file)
    rec = {"prompt_file": str(prompt_file), "meta": meta, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    with sync_playwright() as p:
        br, ctx, page = B.connect(p)
        page = ctx.pages[0]
        try:
            # a tab in the background is throttled by Chrome: the price question timed out before Approve was
            # pressed and the run hung (new account, 2026-12-16); in front it took a minute
            page.bring_to_front()
            _raise(page)
            if not page.url.startswith(url):
                page.goto(url, wait_until="domcontentloaded")
                page.wait_for_timeout(7000)
            if not B.signed_in(page):
                raise RuntimeError("Chrome của tool chưa đăng nhập Google")
            ask = (f"Make exactly 1 video, {meta.get('duration', '10')} seconds long, {meta.get('aspect', '16:9')}, 720p, with your default "
                   "video model, using exactly this prompt and the referenced characters and place: ")
            _all_media(page)
            rec["linked"] = _type_prompt(page, ask + prompt)
            if any(n.endswith("?") for n in rec["linked"]):
                rec["error"] = "có @ không tìm thấy trong menu: " + ", ".join(rec["linked"])
            if rec.get("error") or dry:
                _shot(page, str(out.with_suffix(".before.png")))
                rec["result"] = "dừng trước khi gửi" + ("" if rec.get("error") else " (dry)")
                return rec
            before_text = _panel(page)
            seen = set(_videos(page))
            page.get_by_role("button", name="Start generation").last.click()
            # the agent thinks, then asks: "Would you like me to kick off this 1 video generation, costing N credits?"
            price = None
            anchor = prompt.strip()[-80:]   # the panel echoes the prompt; the question comes after it
            for _ in range(120):
                page.wait_for_timeout(2000)
                _raise(page)
                text = _panel(page)
                at = text.rfind(anchor)
                tail = text[at:] if at >= 0 else ""
                short = re.search(r"(?:requires|needs)\s+([\d,]+)\s+credits?,?\s+(?:and|but)\s+you have\s+([\d,]+)\s+credits?", tail, re.I)
                # (2026-12-17 wording: "you currently have 5 credits remaining ..., which isn't enough"; or the clip is
                # longer than the model makes: "supports video durations up to 10 seconds") - both stop at once
                few = re.search(r"you (?:currently )?have\s+([\d,]+)\s+credits? remaining[^.]*isn.t enough", tail, re.I)
                cap_s = re.search(r"supports video durations up to\s+(\d+)\s+seconds", tail, re.I)
                if not short and (few or cap_s):
                    rec["error"] = ((f"Flow hết credit: còn {few.group(1)}. " if few else "")
                                    + (f"Model chỉ làm tối đa {cap_s.group(1)} giây một clip." if cap_s else "")).strip()
                    rec["agent_said"] = tail[-400:]
                    rec["result"] = "lỗi"
                    return rec
                if short:   # not enough credits: Flow says so instead of asking (2026-12-15); nothing is spent
                    rec["error"] = f"Flow hết credit: cần {short.group(1)}, còn {short.group(2)}"
                    rec["agent_said"] = tail[-400:]
                    rec["result"] = "lỗi"
                    return rec
                m = list(PRICE.finditer(tail))
                if m and _choice(page, "Approve").count():
                    price = int(m[-1].group(1).replace(",", ""))
                    rec["agent_said"] = tail[-600:]
                    break
            if price is None:
                rec["error"] = "agent không hỏi xác nhận giá trong 4 phút"
                rec["agent_said"] = _panel(page)[-800:]
                rec["result"] = "lỗi"
                return rec
            rec["price"] = price
            if price > cap:
                _choice(page, "Reject").last.click()
                rec["error"] = f"giá {price} > mức cho phép {cap}: đã bấm Reject, không tốn credit"
                rec["result"] = "lỗi"
                return rec
            _choice(page, "Approve").last.click()
            rec["approved"] = time.strftime("%Y-%m-%d %H:%M:%S")
            return _await_video(page, seen, out, rec, anchor)
        except Exception as e:  # noqa: BLE001
            rec["error"] = f"{type(e).__name__}: {str(e)[:300]}"
            rec["result"] = "lỗi"
            _shot(page, str(out.with_suffix(".fail.png")))
            return rec
        finally:
            rec["ended"] = time.strftime("%Y-%m-%d %H:%M:%S")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.with_suffix(".json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")


def _all_media(page: Page, home: str = "") -> None:
    """Show the grid's All media view: a new video's thumbnail is missing from Uploads or Images (14:41, clip 1)."""
    b = page.get_by_role("button").filter(has_text=re.compile(r"(^|\s)All media$")).filter(visible=True)
    if not b.count():
        # a search left open (a picture tool searched "fix_src_s088_v2" in this tab) hides the sidebar, and every
        # click or fill after it timed out (Tập 5 s049/s060/s077, 22:00): the project page is opened afresh
        # only ever the project page (home): a tab already on Flow's start page was sent there again (22:10)
        target = home or (page.url.split("?")[0].split("/edit/")[0] if "/project/" in page.url else "")
        if not target:
            raise RuntimeError("tab không ở trong dự án và không biết địa chỉ dự án")
        page.goto(target, wait_until="domcontentloaded")
        page.wait_for_timeout(7000)
        b = page.get_by_role("button").filter(has_text=re.compile(r"(^|\s)All media$")).filter(visible=True)
    if b.count():
        b.first.click()
        page.wait_for_timeout(2500)
    box = page.locator("input[aria-label=Search]").filter(visible=True)   # a narrow tab hides it: nothing to clear then
    if box.count():
        box.first.fill("")


def _choice(page: Page, name: str):
    """The agent's Approve / Always approve in project / Reject are radios (role=radio, aria-label = the word). Old
    questions stay in the panel as read-only radios (aria-disabled=true, e.g. after "confirmation timed out"): only a
    live one counts."""
    return page.locator(f'[role=radio][aria-label="{name}"]:not([aria-disabled="true"])').filter(visible=True)


def _blocked_tiles(page: Page) -> list[str]:
    """The texts of the library's failed tiles ("Failed / This result was blocked because...")."""
    try:
        body = page.locator("body").inner_text()
    except Exception:  # noqa: BLE001 - a page between two states: nothing seen this time
        return []
    return re.findall(r"This result was blocked[^\n]*(?:\n[^\n]+){0,2}", body)


def _await_video(page: Page, seen: set, out: Path, rec: dict, anchor: str) -> dict:
    """After Approve: wait up to 20 minutes for a new video thumbnail, open it and download the 720p original.
    Failure words count only in the agent's answer to this prompt (the text after its echo): an older failed tile
    elsewhere on the page says "failed" too."""
    src = None
    _all_media(page)
    blocked = _blocked_tiles(page)   # a new "Failed / blocked" tile in the library is this run's (2026-12-16: Flow
    deadline = time.time() + 20 * 60   # blocked Tủ Đồ Xinh's clip at once and the wait went on for 20 minutes)
    while time.time() < deadline:
        page.wait_for_timeout(10000)
        _raise(page)
        new = [v for v in _videos(page) if v not in seen]
        if new:
            src = new[0]
            break
        text = _panel(page)
        at = text.rfind(anchor)
        low = text[at:].lower() if at >= 0 else ""
        if any(w in low for w in ("couldn't generate", "failed", "violat", "unable to generate", "invalid argument")):
            rec["error"] = "Flow báo lỗi: " + text[at:][-400:]
            break
        now = _blocked_tiles(page)
        if len(now) > len(blocked):
            rec["error"] = "Flow chặn video (đã hoàn credit): " + now[-1][:300]
            break
    _shot(page, str(out.with_suffix(".after.png")))
    if src:
        back = page.url
        page.locator(f'img[alt="Generated video thumbnail"][src="{src}"]').first.click()
        page.wait_for_timeout(4000)
        out.parent.mkdir(parents=True, exist_ok=True)
        with page.expect_download(timeout=180000) as d:
            page.get_by_role("button", name="Download media").first.click()
            page.wait_for_timeout(1500)
            page.get_by_role("menuitem").filter(has_text="Original size").first.click()
        save(d.value, out)
        rec.update(file=str(out), bytes=out.stat().st_size, flow_name=d.value.suggested_filename, edit_url=page.url)
        page.goto(back, wait_until="domcontentloaded")
        page.wait_for_timeout(5000)
    elif not rec.get("error"):
        rec["error"] = "hết 20 phút chưa thấy video mới"
    rec["result"] = "ok" if rec.get("file") else "lỗi"
    return rec


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else Path("clip.mp4")
    # --max-credits is the estimate (seconds x 3 for Omni Flash); the owner allows 20 % over it (2026-12-11), since
    # Flow may round a clip's length up and a too-tight cap rejects every clip
    est = int(argv[argv.index("--max-credits") + 1]) if "--max-credits" in argv else 0
    cap = math.ceil(est * 1.2)
    rec = run(argv[0], Path(argv[1]), out, cap, "--dry" in argv)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({k: v for k, v in rec.items() if k != "meta"}, ensure_ascii=False, indent=1))
    return 0 if rec.get("result") in ("ok", "dừng trước khi gửi (dry)") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
