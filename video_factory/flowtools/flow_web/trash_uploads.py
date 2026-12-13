"""Move named uploads of the Flow project to its trash (recoverable there). Matches the exact file name only.
    python trash_uploads.py name.png [name2.png ...]"""
import sys
from playwright.sync_api import sync_playwright
import browser as B

TILE = """(n) => { const f = [...document.querySelectorAll('button[aria-label]')].find(b => b.getAttribute('aria-label') === n);
  if (!f) return null; let e = f; while (e && (e.getBoundingClientRect().width < 150 || e.getBoundingClientRect().height < 150)) e = e.parentElement;
  const b = e.getBoundingClientRect(); return [b.x, b.y, b.width, b.height]; }"""
if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
def main():
  with sync_playwright() as p:
    br, ctx, page = B.connect(p); page = ctx.pages[0]
    for name in sys.argv[1:]:
        search = page.locator("input[aria-label=Search]").first
        search.fill(name.rsplit(".", 1)[0]); page.wait_for_timeout(2500)
        r = page.evaluate(TILE, name)
        if not r:
            print("không thấy", name); continue
        page.mouse.move(r[0] + r[2] / 2, r[1] + r[3] / 2); page.wait_for_timeout(800)
        page.mouse.click(r[0] + r[2] - 26, r[1] + 25); page.wait_for_timeout(1200)   # the tile's ⋮
        item = page.get_by_role("menuitem").filter(has_text="Move to trash")
        if not item.count():
            print("không mở được menu", name); page.keyboard.press("Escape"); continue
        item.first.click(); page.wait_for_timeout(1500)
        dlg = page.get_by_role("button").filter(has_text="Move to trash")
        if dlg.count() and dlg.first.is_visible():
            dlg.first.click(); page.wait_for_timeout(1500)
        page.wait_for_timeout(1500)
        left = page.evaluate(TILE, name)
        print(("đã chuyển vào thùng rác: " if not left else "VẪN CÒN: ") + name)
    page.locator("input[aria-label=Search]").first.fill("")


if __name__ == "__main__":
    main()
