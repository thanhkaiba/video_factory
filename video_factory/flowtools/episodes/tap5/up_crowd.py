"""Upload approved crowd plates under their element names and list them in crowd/approved.json.
    up_crowd.py <flow out dir> clip003 [clip001 ...]"""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
import browser as B, edit_image
out = Path(sys.argv[1]); clips = sys.argv[2:]
with sync_playwright() as p:
    br, ctx, page = B.connect(p); page = B.tab(ctx, "pictures", 2)
    if page.url.rstrip("/") != edit_image.__dict__.get("URL", "").rstrip("/"):
        page.goto("https://flow.google.com/project/bf13e4ef-ba82-4842-b789-8ff433a95364", wait_until="domcontentloaded")
        page.wait_for_timeout(7000)
    for c in clips:
        spec = json.loads((out / "crowd" / f"{c}.json").read_text(encoding="utf-8"))
        name = edit_image._up(page, out / "crowd" / f"{c}.png", spec["upload"] + ".png")
        print("lên Flow:", name)
    page.locator("input[aria-label=Search]").first.fill("")
aj = out / "crowd" / "approved.json"
have = json.loads(aj.read_text(encoding="utf-8")) if aj.exists() else []
aj.write_text(json.dumps(sorted(set(have) | set(clips))), encoding="utf-8"); print("approved:", sorted(set(have) | set(clips)))
