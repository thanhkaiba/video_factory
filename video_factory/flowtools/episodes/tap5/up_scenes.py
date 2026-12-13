"""Upload place pictures under their element names (src=name pairs); skips a name Flow already has.
    up_scenes.py <src.png>=<element name> ..."""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
import browser as B, edit_image, gen
with sync_playwright() as p:
    br, ctx, page = B.connect(p); page = ctx.pages[0]
    url = "https://flow.google.com/project/bf13e4ef-ba82-4842-b789-8ff433a95364"
    if page.url.rstrip("/") != url:
        page.goto(url, wait_until="domcontentloaded"); page.wait_for_timeout(7000)
    for pair in sys.argv[1:]:
        src, name = pair.split("=")
        print("lên Flow:", edit_image._up(page, Path(src), name + ".png"))
    gen._all_media(page)
