"""Approve the Flow agent's pending price question for one clip (after gen.py missed it), then wait and save the video.

    resume_pending.py <clipNNN.txt> --out clips\\clipNNN.mp4 --max-credits <estimate>   (approves up to estimate + 20 %)
"""
import json, math, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright
import browser as B, gen

argv = sys.argv[1:]
pf, out = Path(argv[0]), Path(argv[argv.index("--out") + 1])
cap = math.ceil(int(argv[argv.index("--max-credits") + 1]) * 1.2)
meta, prompt = gen._read(pf)
with sync_playwright() as p:
    br, ctx, page = B.connect(p); page = ctx.pages[0]
    text = gen._panel(page); at = text.rfind(prompt.strip()[-80:])
    m = list(gen.PRICE.finditer(text[at:])) if at >= 0 else []
    print("Reject radio:", gen._choice(page, "Reject").count(), "Approve radio:", gen._choice(page, "Approve").count())
    if not m or not gen._choice(page, "Approve").count():
        print("Không thấy câu hỏi giá đang chờ cho clip này"); sys.exit(1)
    price = int(m[-1].group(1).replace(",", ""))
    print("giá", price, "mức cho phép", cap)
    if price > cap:
        print("Giá vượt mức, không bấm gì"); sys.exit(1)
    rec = {"prompt_file": str(pf), "meta": meta, "price": price, "started": time.strftime("%Y-%m-%d %H:%M:%S"), "resumed": True}
    seen = set(gen._videos(page))
    gen._choice(page, "Approve").last.click()
    rec["approved"] = time.strftime("%Y-%m-%d %H:%M:%S")
    rec = gen._await_video(page, seen, out, rec, prompt.strip()[-80:])
    rec["ended"] = time.strftime("%Y-%m-%d %H:%M:%S")
    out.with_suffix(".json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    print(rec["result"], rec.get("file") or rec.get("error"))
