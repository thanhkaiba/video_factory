"""Runs inside tools/engines/book/.venv (pypdf + pypdfium2). One job file in, one result file out.

  extract  {"mode": "extract", "pdf": path, "result": path}
           -> {"pages": ["text of page 1", ...]}            (an empty string for a page without a text layer)
  render   {"mode": "render", "pdf": path, "pages": [0, 4, ...], "out": dir, "result": path}
           -> {"images": {"0": "dir/p0001.jpg", ...}}       (pages drawn as pictures, for reading scanned pages)

Prints "DONE <percent>" lines as progress.
"""
import json
import sys
from pathlib import Path


def do_extract(job: dict) -> dict:
    from pypdf import PdfReader

    reader = PdfReader(job["pdf"])
    pages, n = [], len(reader.pages)
    for i, page in enumerate(reader.pages):
        try:
            text = page.extract_text() or ""
        except Exception:  # noqa: BLE001 - one broken page must not lose the book
            text = ""
        pages.append(text.strip())
        print(f"DONE {int(100 * (i + 1) / n)}", flush=True)
    return {"pages": pages}


def do_render(job: dict) -> dict:
    import pypdfium2 as pdfium

    out = Path(job["out"])
    out.mkdir(parents=True, exist_ok=True)
    pdf = pdfium.PdfDocument(job["pdf"])
    images, wanted = {}, job["pages"]
    for k, i in enumerate(wanted):
        page = pdf[i]
        scale = min(2.2, 1700 / max(page.get_width(), page.get_height()))  # about 1700 px on the long side: enough to read, small to send
        img = page.render(scale=scale).to_pil().convert("RGB")
        path = out / f"p{i + 1:04d}.jpg"
        img.save(path, "JPEG", quality=85)
        images[str(i)] = str(path)
        print(f"DONE {int(100 * (k + 1) / len(wanted))}", flush=True)
    return {"images": images}


def main() -> None:
    job = json.loads(open(sys.argv[1], encoding="utf-8").read())
    result = {"extract": do_extract, "render": do_render}[job["mode"]](job)
    with open(job["result"], "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False)


if __name__ == "__main__":
    main()
