"""Rename Flow uploads: old=new pairs (exact file names).   python rename_uploads.py a_v2.png=a.png ..."""
import sys
from playwright.sync_api import sync_playwright
import browser as B
from trash_uploads import TILE

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    with sync_playwright() as p:
        br, ctx, page = B.connect(p); page = ctx.pages[0]
        for pair in sys.argv[1:]:
            old, new = pair.split("=")
            box = page.locator('input[aria-label="Editable text"]').filter(has_not_text="x")
            ed = page.locator('input[aria-label="Editable text"]')
            # an open rename box for this name (left from a look) first, else open one from the tile's menu
            if not any(e.input_value() == old for e in ed.all()):
                page.locator("input[aria-label=Search]").first.fill(old.rsplit(".", 1)[0]); page.wait_for_timeout(2500)
                r = page.evaluate(TILE, old)
                if not r:
                    print("không thấy", old); continue
                page.mouse.move(r[0] + r[2] / 2, r[1] + r[3] / 2); page.wait_for_timeout(800)
                page.mouse.click(r[0] + r[2] - 26, r[1] + 25); page.wait_for_timeout(1200)
                page.get_by_role("menuitem").filter(has_text="Rename").first.click(); page.wait_for_timeout(1500)
            field = next(e for e in ed.all() if e.input_value() == old)
            field.fill(new); field.press("Enter"); page.wait_for_timeout(2000)
            page.locator("input[aria-label=Search]").first.fill(new.rsplit(".", 1)[0]); page.wait_for_timeout(2500)
            print(("đã đổi tên: " if page.evaluate(TILE, new) else "CHƯA ĐỔI ĐƯỢC: ") + f"{old} -> {new}")
        page.locator("input[aria-label=Search]").first.fill("")
