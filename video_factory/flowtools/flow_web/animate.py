"""Make one clip from a picture: the picture goes up as an upload (its name kept, @-findable), then the Flow agent makes
the clip from the prompt that names it (gen.py, with its credit cap). Never closes the window or a tab.

    ..\\dreamina_web\\venv\\Scripts\\python.exe animate.py <project url> <picture.png> <clip.txt> --out clip.mp4 --max-credits 15 [--dry]

clip.txt is gen.py's: "# duration: 5", "# aspect: 9:16" lines, then the prompt with @<picture name without .png>.
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

import browser as B
import edit_image as E
import gen


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    url, pic, prompt = argv[0], Path(argv[1]), Path(argv[2])
    out = Path(argv[argv.index("--out") + 1])
    est = int(argv[argv.index("--max-credits") + 1]) if "--max-credits" in argv else 0
    try:
        with sync_playwright() as p:
            br, ctx, page = B.connect(p)
            page = B.tab(ctx, "pictures", int(os.environ.get("FLOW_TAB", "0")))
            if page.url.rstrip("/") != url.rstrip("/"):
                page.goto(url, wait_until="domcontentloaded")
                page.wait_for_timeout(7000)
            E._up(page, pic, pic.name)
            page.wait_for_timeout(3000)
            E._shot(page, out.with_suffix(".upload.png"))
            from trash_uploads import TILE
            if not page.evaluate(TILE, pic.name):
                print(f"LỖI: ảnh {pic.name} chưa lên Flow (xem {out.with_suffix('.upload.png').name})")
                return 1
            # the submit tab's "@" menu lists the assets it had when it was loaded: a new upload shows only after a reload
            sub = B.tab(ctx, "submit", 0)
            sub.reload(wait_until="domcontentloaded")
            sub.wait_for_timeout(8000)
    except Exception as e:  # noqa: BLE001
        print(f"LỖI tải ảnh lên: {type(e).__name__}: {str(e)[:300]}")
        return 1
    import time
    for attempt in range(4):   # a picture just uploaded takes a while to show in the "@" menu; nothing is sent until it does
        rec = gen.run(url, prompt, out, math.ceil(est * 1.2), "--dry" in argv)
        if not any(n.endswith("?") for n in rec.get("linked") or []):
            break
        time.sleep(30)
    print(json.dumps({k: v for k, v in rec.items() if k != "meta"}, ensure_ascii=False, indent=1))
    return 0 if rec.get("result") in ("ok", "dừng trước khi gửi (dry)") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
