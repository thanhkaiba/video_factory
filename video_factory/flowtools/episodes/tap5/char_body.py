"""Give a Flow Character its body picture (the Body slot, next to the Portrait) from the sheet files.
    char_body.py <element name> [--shot out.png]
Works only in its own tab (a page whose address has /character/, else a new one): never a tool's tab by index."""
import re, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
import browser as B

URL = "https://flow.google.com/project/bf13e4ef-ba82-4842-b789-8ff433a95364"
ASSETS = Path("D:/VideoFactory/flow_tap5/assets.json")


def main(argv):
    import json
    sys.stdout.reconfigure(encoding="utf-8")
    name = argv[0]
    item = next(it for it in json.loads(ASSETS.read_text(encoding="utf-8"))["items"] if it["name"] == name)
    body = Path(item["image"])
    with sync_playwright() as p:
        br, ctx, _ = B.connect(p)
        mine = [pg for pg in ctx.pages if "/character/" in pg.url]
        pg = mine[0] if mine else ctx.new_page()
        pg.goto(URL, wait_until="domcontentloaded"); pg.wait_for_timeout(7000)
        pg.get_by_role("button").filter(has_text=re.compile(r"(^|\s)Characters$")).filter(visible=True).first.click()
        pg.wait_for_timeout(4000)
        pg.get_by_text(name, exact=True).filter(visible=True).first.click()
        pg.wait_for_timeout(6000)
        pg.get_by_role("button", name="Create body").first.click()
        pg.wait_for_timeout(2500)
        up = pg.get_by_role("button", name=re.compile("^(file_upload|upload)?\\s*Upload$", re.I)).filter(visible=True)
        if not up.count():
            up = pg.get_by_text("Upload", exact=True).filter(visible=True)
        with pg.expect_file_chooser(timeout=15000) as fc:
            up.first.click()
        fc.value.set_files(str(body))
        for _ in range(30):
            pg.wait_for_timeout(2000)
            if pg.get_by_text("Generate or add an image of your character").filter(visible=True).count() == 0:
                break
        pg.wait_for_timeout(3000)
        if "--shot" in argv:
            pg.bring_to_front(); pg.wait_for_timeout(800)
            pg.screenshot(path=argv[argv.index("--shot") + 1], timeout=15000)
        print("OK body", name, body.name, pg.url)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
