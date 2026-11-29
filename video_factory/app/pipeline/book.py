"""Book channels: a book (text, PDF or page photos) adapted into a series of episodes.

  convert   whatever was uploaded -> one clean text, cut into numbered blocks
              .txt / .md           read as text
              .pdf with text       text taken from the file
              .pdf scanned, images each page read by the AI (vision), page by page, resumable
  plan      the AI reads the whole book (or block summaries of a very long one) and lays out the
            episodes: which blocks each one covers, what it keeps and cuts, where it ends
  brief     for one episode: the plan entry plus the source text it adapts, for the script writer

Everything lives in data/books/<channel id>/. Adapting a book needs the right to do so (public
domain, your own work, or permission); the channel confirms that before anything is read.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from .. import config, languages, llm

ENGINE = "book"
TEXT_EXT = {".txt", ".md"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
SOURCE_CAP = 110_000  # characters of source text handed to the writer (and the reviewer) for one episode
BLOCK = 1400  # characters per numbered block of the book (a few paragraphs)
FULL_READ = 380_000  # books up to this many characters are planned from their full text; longer ones from block summaries


class BookError(RuntimeError):
    pass


def folder(cid: int) -> Path:
    d = config.DATA / "books" / str(cid)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


# --- the engine environment (PDF reading) -----------------------------------------
def engine_python() -> Path:
    venv = config.TOOLS / "engines" / ENGINE / ".venv"
    return venv / ("Scripts/python.exe" if config.IS_WINDOWS else "bin/python")


def ensure_engine(log) -> None:
    if engine_python().exists():
        return
    from ..setup import system

    log("Cài bộ đọc PDF (lần đầu, khoảng 20 MB)...")
    venv = config.TOOLS / "engines" / ENGINE / ".venv"
    system._make_venv(venv, log)
    system._pip(system._venv_python(venv), ["pypdf", "pypdfium2", "pillow"], log)


def _worker(job: dict, work: Path, tick=lambda n: None) -> dict:
    result = work / f"result_{job['mode']}.json"
    result.unlink(missing_ok=True)
    job_file = work / f"job_{job['mode']}.json"
    job_file.write_text(json.dumps({**job, "result": str(result)}, ensure_ascii=False), encoding="utf-8")
    proc = subprocess.Popen([str(engine_python()), str(config.ENGINE_WORKERS / "book_worker.py"), str(job_file)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    tail: list[str] = []
    for line in proc.stdout:
        line = line.strip()
        if line.startswith("DONE "):
            tick(int(line.split()[1]))
        elif line:
            tail = (tail + [line])[-8:]
    if proc.wait() != 0 or not result.exists():
        low = "\n".join(tail).lower()
        if "password" in low or "encrypt" in low:
            raise BookError("File PDF này có mật khẩu hoặc bị khoá, không đọc được.")
        raise BookError("Không đọc được file PDF này: " + (tail[-1] if tail else "file hỏng?")[-200:])
    return json.loads(result.read_text(encoding="utf-8"))


# --- convert ------------------------------------------------------------------
OCR_SCHEMA = {"type": "object", "properties": {"text": {"type": "string"}, "kind": {"type": "string", "enum": ["text", "blank", "picture", "contents"]}}, "required": ["text", "kind"], "additionalProperties": False}


def read_page(image: Path) -> str:
    """One scanned page -> its text, read by the AI."""
    out = llm.ask(
        "You transcribe one scanned or photographed book page exactly as printed, in its own language. Give the "
        "running text only, in reading order: join words split by a line-end hyphen, keep paragraph breaks as blank "
        "lines, keep dialogue marks and every accent. Leave out page numbers, running headers and footers, and "
        "library stamps. Do not translate, summarise, correct or comment. `kind`: text for a normal page, blank, "
        "picture (an illustration without running text - then describe nothing, return empty text) or contents (a "
        "table of contents or index - return empty text).",
        "Transcribe this page.", OCR_SCHEMA, max_tokens=8000, images=[image],
    )
    return "" if out.get("kind") in ("blank", "picture", "contents") else str(out.get("text") or "").strip()


def _clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("­", "")
    text = re.sub(r"([a-zà-ỹ])-\n([a-zà-ỹ])", r"\1\2", text)  # a word split at a line end (not "1945-\n1954", not "Ha-\nNoi")
    text = re.sub(r"[ \t]+\n", "\n", text)
    # a heading on its own line (CHƯƠNG 1, Chapter II, an all-capitals line) stays its own paragraph
    text = re.sub(r"(?m)^[ \t]*((?:chương|chapter|phần|part|hồi|quyển|stave|book|第)\b[^\n]{0,60}|[^a-zà-ỹ\n]{3,60})\n(?!\n)", r"\1\n\n", text, flags=re.I)
    # a single line break inside a paragraph is only the page's line wrap: join it; blank lines stay paragraph breaks.
    # Between two CJK characters nothing is inserted; elsewhere a space.
    cjk = "\u3040-\u30ff\u3400-\u9fff\uff00-\uffef"
    text = re.sub(rf"(?<=[{cjk}])\n(?=[{cjk}])", "", text)
    text = re.sub(r"(?<![\n.!?:\"”»…。！？])\n(?!\n)", " ", text)
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]{2,}", " ", text)).strip()


def _strip_repeats(pages: list[str]) -> list[str]:
    """Drop running headers / footers: a short first or last line that most pages share."""
    def norm(line: str) -> str:
        return re.sub(r"\d+", "#", line.strip().lower())

    out = pages
    for pos in (0, -1):
        lines = [p.splitlines()[pos] if p.strip() else "" for p in out]
        counts: dict[str, int] = {}
        for ln in lines:
            if 0 < len(ln.strip()) < 70:
                counts[norm(ln)] = counts.get(norm(ln), 0) + 1
        common = {k for k, n in counts.items() if n >= max(4, len(pages) * 0.3)}
        out = ["\n".join(p.splitlines()[1:] if pos == 0 else p.splitlines()[:-1]) if p.strip() and norm(p.splitlines()[pos]) in common else p for p in out]
    # a page number alone on the first or last line of a page (a number alone inside the page is the book's own)
    def edge(p: str) -> str:
        lines = p.strip().splitlines()
        if lines and re.fullmatch(r"\s*[-–—]?\s*\d{1,4}\s*[-–—]?\s*", lines[0]):
            lines = lines[1:]
        if lines and re.fullmatch(r"\s*[-–—]?\s*\d{1,4}\s*[-–—]?\s*", lines[-1]):
            lines = lines[:-1]
        return "\n".join(lines)

    return [edge(p) for p in out]


def blocks_of(text: str) -> list[str]:
    """The book as numbered blocks of whole paragraphs, about BLOCK characters each."""
    out, cur = [], ""
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        while len(para) > BLOCK * 2:  # a wall of text without paragraph breaks: cut at a sentence end
            ends = [para.rfind(m, BLOCK // 2, BLOCK * 2) for m in (". ", ".\n", "! ", "? ", "。", "！", "？", "\n")]
            cut = max(ends) + 1 if max(ends) > 0 else max(para.rfind(" ", 0, BLOCK * 2), BLOCK) + 1  # never inside a word
            out.append((cur + "\n\n" + para[:cut]).strip() if cur else para[:cut])
            cur, para = "", para[cut:].strip()
        if cur and len(cur) + len(para) > BLOCK:
            out.append(cur)
            cur = para
        else:
            cur = (cur + "\n\n" + para).strip()
    if cur:
        out.append(cur)
    return out


def convert(cid: int, log, progress=lambda f: None) -> dict:
    """Turn every uploaded file into text (in file-name order), then into blocks. Scanned pages already
    read are kept, so a stopped conversion picks up where it was."""
    d = folder(cid)
    files = sorted((d / "uploads").glob("*"), key=lambda p: _natural(p.name)) if (d / "uploads").exists() else []
    files = [f for f in files if f.suffix.lower() in TEXT_EXT | IMAGE_EXT | {".pdf"}]
    if not files:
        raise BookError("Chưa có file sách nào. Tải lên file .txt, .pdf hoặc ảnh chụp các trang.")
    ocr_dir = d / "ocr"
    ocr_dir.mkdir(exist_ok=True)
    parts: list[str] = []
    stats = {"files": len(files), "pages": 0, "ocr_pages": 0, "empty_pages": 0}

    def ocr(key: str, image: Path) -> str:
        cache = ocr_dir / f"{key}.txt"
        if not cache.exists():
            cache.write_text(read_page(image), encoding="utf-8")
        stats["ocr_pages"] += 1
        return cache.read_text(encoding="utf-8")

    for k, f in enumerate(files):
        ext = f.suffix.lower()
        span = lambda frac, k=k: progress((k + frac) / len(files))  # noqa: E731
        if ext in TEXT_EXT:
            raw = f.read_bytes()
            # UTF-16 only when the file says so (its byte-order mark): tried blindly it "decodes" any
            # legacy-encoded file of even length into nonsense.
            encodings = ("utf-16",) if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1258", "cp1252")
            for enc in encodings:
                try:
                    parts.append(raw.decode(enc))
                    break
                except UnicodeError:
                    continue
            else:
                parts.append(raw.decode("utf-8", errors="replace"))
        elif ext in IMAGE_EXT:
            log(f"AI đọc ảnh trang: {f.name}")
            parts.append(ocr(_key(f), f))
            stats["pages"] += 1
        else:  # PDF
            ensure_engine(log)
            log(f"Đọc PDF: {f.name}")
            pages = _worker({"mode": "extract", "pdf": str(f)}, d, lambda n: span(0.15 * n / 100))["pages"]
            stats["pages"] += len(pages)
            scanned = [i for i, t in enumerate(pages) if len(t) < 40]
            if scanned and len(scanned) >= max(1, len(pages) * 0.03):  # pages without a text layer: read them as pictures
                log(f"{len(scanned)}/{len(pages)} trang là ảnh quét: AI đọc từng trang (làm một lần, có thể mất vài phút)...")
                todo = [i for i in scanned if not (ocr_dir / f"{_key(f)}_{i + 1:04d}.txt").exists()]
                imgs = _worker({"mode": "render", "pdf": str(f), "pages": todo, "out": str(d / "render")}, d)["images"] if todo else {}
                for n, i in enumerate(scanned):
                    key = f"{_key(f)}_{i + 1:04d}"
                    pages[i] = ocr(key, Path(imgs[str(i)])) if str(i) in imgs else (ocr_dir / f"{key}.txt").read_text(encoding="utf-8")
                    if str(i) not in imgs:
                        stats["ocr_pages"] += 1
                    span(0.15 + 0.85 * (n + 1) / len(scanned))
                    if (n + 1) % 10 == 0:
                        log(f"Đã đọc {n + 1}/{len(scanned)} trang quét...")
                shutil.rmtree(d / "render", ignore_errors=True)
            stats["empty_pages"] += sum(1 for t in pages if not t.strip())
            parts.append("\n\n".join(_strip_repeats(pages)))
        span(1.0)
    text = _clean("\n\n".join(p for p in parts if p.strip()))
    if len(text) < 500:
        raise BookError("Không lấy được chữ nào đáng kể từ các file đã tải lên (file trống, ảnh quá mờ, hoặc PDF bị khoá).")
    blocks = blocks_of(text)
    (d / "book.txt").write_text(text, encoding="utf-8")
    (d / "blocks.json").write_text(json.dumps(blocks, ensure_ascii=False), encoding="utf-8")
    info = {**stats, "chars": len(text), "blocks": len(blocks), "words": len(text.split())}
    (d / "info.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    (d / "plan.json").unlink(missing_ok=True)  # the old plan pointed into the old text
    (d / "summaries.json").unlink(missing_ok=True)
    log(f"Xong: {info['words']} từ, {len(blocks)} đoạn" + (f", {stats['ocr_pages']} trang do AI đọc" if stats["ocr_pages"] else "") + ".")
    return info


def _key(f: Path) -> str:
    """Cache key of an uploaded file: its name, size and time, so two files never share one and a
    corrected file uploaded under the same name is read again."""
    import hashlib

    st = f.stat()
    return hashlib.md5(f"{f.name}|{st.st_size}|{int(st.st_mtime)}".encode("utf-8")).hexdigest()[:16]


def _natural(name: str):
    return [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", name)]


# --- plan ---------------------------------------------------------------------
PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"}, "author": {"type": "string"}, "logline": {"type": "string"},
        "cast": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "look": {"type": "string"}, "voice": {"type": "string"}, "timbre": {"type": "string", "enum": ["child", "young_woman", "woman", "old_woman", "young_man", "man", "old_man"]}}, "required": ["name", "look", "voice", "timbre"], "additionalProperties": False}},
        "setting": {"type": "string"},
        "episodes": {"type": "array", "items": {"type": "object", "properties": {
            "title": {"type": "string"}, "from_block": {"type": "integer"}, "to_block": {"type": "integer"},
            "summary": {"type": "string"}, "keep": {"type": "string"}, "cut": {"type": "string"}, "ending": {"type": "string"},
        }, "required": ["title", "from_block", "to_block", "summary", "keep", "cut", "ending"], "additionalProperties": False}},
    },
    "required": ["title", "author", "logline", "cast", "setting", "episodes"],
    "additionalProperties": False,
}
SUMMARY_SCHEMA = {"type": "object", "properties": {"lines": {"type": "array", "items": {"type": "object", "properties": {"i": {"type": "integer"}, "s": {"type": "string"}}, "required": ["i", "s"], "additionalProperties": False}}}, "required": ["lines"], "additionalProperties": False}


def _summaries(cid: int, blocks: list[str], log, progress) -> list[str]:
    """One line per block, for books too long to hand over whole. Cached, resumable."""
    path = folder(cid) / "summaries.json"
    done: dict[str, str] = _json(path, {})
    size = 45
    for a in range(0, len(blocks), size):
        if all(str(i) in done for i in range(a, min(a + size, len(blocks)))):
            continue
        listing = "\n\n".join(f"[{a + k}]\n{b}" for k, b in enumerate(blocks[a : a + size]))
        res = llm.ask(
            "You index a book for a screenwriter. For every numbered block give ONE line (under 30 words) in the "
            "book's language: who is present, what happens or is decided, and anything revealed. Keep names exact. "
            "A block that only describes scenery or repeats known information gets a line saying so.",
            listing, SUMMARY_SCHEMA, max_tokens=12000,
        )
        for item in res.get("lines") or []:
            try:
                done[str(int(item["i"]))] = str(item.get("s") or "").strip()
            except (KeyError, TypeError, ValueError):
                continue
        path.write_text(json.dumps(done, ensure_ascii=False), encoding="utf-8")
        progress(min(0.7, 0.7 * (a + size) / len(blocks)))
        log(f"Đã đọc lướt {min(a + size, len(blocks))}/{len(blocks)} đoạn...")
    return [done.get(str(i), "") for i in range(len(blocks))]


def plan(ch: dict, episodes: int, log, progress=lambda f: None) -> dict:
    """Lay the book out as episodes. `episodes` = 0 lets the AI choose how many."""
    cid, cfg = ch["id"], ch["config"]
    d = folder(cid)
    blocks: list[str] = _json(d / "blocks.json", [])
    if not blocks:
        raise BookError("Sách chưa được chuyển thành chữ. Tải file lên và chờ bước chuyển đổi xong.")
    lang = languages.get(cfg["language"])["name"]
    seconds = cfg["duration_sec"] if cfg["format"] == "short" else cfg["duration_min"] * 60
    total = sum(len(b) for b in blocks)
    if total <= FULL_READ:
        body = "\n\n".join(f"[{i}]\n{b}" for i, b in enumerate(blocks))
        form = "THE BOOK, in numbered blocks"
    else:
        log(f"Sách dài ({total // 1000} nghìn ký tự): AI đọc lướt từng phần trước khi chia tập...")
        body = "\n".join(f"[{i}] {s}" for i, s in enumerate(_summaries(cid, blocks, log, progress)))
        form = "THE BOOK, as one summary line per numbered block (the full text of each episode's blocks is given to the writer later)"
    count = (f"exactly {episodes} episodes" if episodes else
             f"as many episodes as the story needs so that none is rushed - roughly one per {max(4, min(45, round(seconds / 60 * 9)))} blocks is a sensible density, fewer blocks where a lot happens, and never more than {SOURCE_CAP // BLOCK} blocks in one episode")
    log(f"AI lập kế hoạch chuyển thể ({llm.describe('writer')})...")
    out = llm.ask(
        f"You are the head writer adapting a book into a series of narrated YouTube episodes of about {int(seconds)} "
        f"seconds each, told by one narrator over still pictures, in {lang}. You plan the whole series before any "
        "episode is written.\n\n"
        "Rules of adaptation: stay faithful to the book's events, their order, the characters and the ending - do not "
        "invent plot. Compress: merge characters and places that do the same job before cutting plot; merge scenes "
        "that do the same job; keep every turning point. Each episode is a complete unit with its own question, "
        "rising trouble and a strong last beat, and ends where the viewer wants the next one (a reveal, a decision, "
        "a danger) - except the last, which lands the book's ending. Cover the book from its first story block to its "
        "last with no gaps and no overlap: an episode's `from_block` is the block after the previous episode's "
        "`to_block`. Front matter, prefaces, tables of contents and publisher notes belong to no episode: start at "
        "the first block of the story itself.\n\n"
        f"Write in {lang}: `title` and `author` of the book as printed (author empty if unknown); `logline` (one "
        "sentence); `setting` (when and where, one or two sentences); for each episode a short `title` (no number), "
        "`summary` (3-5 sentences: what happens, in order), `keep` (the moments and lines that must survive), `cut` "
        "(what is dropped or merged, briefly) and `ending` (the last beat and why it pulls into the next episode).\n\n"
        "`cast`: every character who matters across episodes, at most 8. For each: `name` as the series will call "
        "them; `look` - ONE reusable English phrase an image model can draw the same way every time, taken from the "
        "book where it describes them and invented to fit the period and place where it does not (age and build, "
        "face, hair, clothing with colours, nationality; 30-50 words, no name); `voice` - one line in "
        f"{lang} on how they talk; `timbre`.",
        f"Plan {count}.\n\n{form}\n\n{body}",
        PLAN_SCHEMA, max_tokens=24000,
    )
    eps = tile(out.get("episodes") or [], len(blocks))
    if not eps:
        raise BookError("AI không chia được tập nào. Bấm lập kế hoạch lại.")
    if episodes and len(eps) != episodes:
        log(f"Lưu ý: bạn yêu cầu {episodes} tập, AI chia được {len(eps)} tập dùng được.")
    result = {"title": str(out.get("title") or "").strip(), "author": str(out.get("author") or "").strip(), "logline": str(out.get("logline") or "").strip(),
              "setting": str(out.get("setting") or "").strip(), "cast": [c for c in out.get("cast") or [] if isinstance(c, dict) and c.get("name") and c.get("look")][:8], "episodes": eps}
    (d / "plan.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"Kế hoạch: {len(eps)} tập, {len(result['cast'])} nhân vật.")
    return result


def tile(raw: list, n_blocks: int) -> list[dict]:
    """The AI's episodes as ranges that cover the story without gaps or overlap: sorted by where they
    start, each one running up to the block before the next, the last one to the end of the book."""
    found = []
    for e in raw:
        if not isinstance(e, dict) or not str(e.get("title") or "").strip():
            continue
        try:
            a = int(str(e.get("from_block")).split("-")[0])
        except (TypeError, ValueError):
            continue
        found.append((max(0, min(a, n_blocks - 1)), e))
    found.sort(key=lambda x: x[0])
    eps = []
    for k, (a, e) in enumerate(found):
        if eps and a <= eps[-1]["from_block"]:
            continue  # two episodes starting at the same place: keep the first
        eps.append({"title": str(e["title"]).strip(), "from_block": a, "to_block": n_blocks - 1, **{f: str(e.get(f) or "").strip() for f in ("summary", "keep", "cut", "ending")}})
    for k in range(len(eps) - 1):
        eps[k]["to_block"] = eps[k + 1]["from_block"] - 1
    return eps


def get_plan(cid: int) -> dict | None:
    return _json(folder(cid) / "plan.json", None)


def save_plan(cid: int, plan_: dict) -> None:
    (folder(cid) / "plan.json").write_text(json.dumps(plan_, ensure_ascii=False, indent=1), encoding="utf-8")


def state(cid: int) -> dict:
    d = folder(cid)
    up = d / "uploads"
    return {"files": [{"name": p.name, "kb": round(p.stat().st_size / 1024)} for p in sorted(up.glob("*"), key=lambda p: _natural(p.name))] if up.exists() else [],
            "info": _json(d / "info.json", None), "plan": get_plan(cid), "engine": engine_python().exists()}


# --- one episode ------------------------------------------------------------------
def brief(ch: dict, n: int) -> tuple[str, str]:
    """(video topic, the writer's brief) for episode n (1-based): the plan entry, what came before, and
    the source text this episode adapts."""
    cid = ch["id"]
    plan_ = get_plan(cid)
    blocks: list[str] = _json(folder(cid) / "blocks.json", [])
    if not plan_ or not blocks or not 1 <= n <= len(plan_["episodes"]):
        raise BookError("Không có tập này trong kế hoạch chuyển thể.")
    eps = plan_["episodes"]
    e = eps[n - 1]
    cfg = ch["config"]
    seconds = cfg["duration_sec"] if cfg["format"] == "short" else cfg["duration_min"] * 60
    source = "\n\n".join(blocks[e["from_block"] : e["to_block"] + 1])
    if len(source) > SOURCE_CAP:  # a very long stretch: keep its beginning and end whole, sample the middle evenly
        part = blocks[e["from_block"] : e["to_block"] + 1]
        keep = max(6, SOURCE_CAP // BLOCK // 3)
        middle = part[keep:-keep]
        room = max(1, (SOURCE_CAP - 2 * keep * BLOCK) // BLOCK)
        picked = [middle[round(i * (len(middle) - 1) / max(1, room - 1))] for i in range(min(room, len(middle)))]
        source = "\n\n".join(part[:keep] + ["[... lược bớt một số đoạn ở giữa ...]"] + picked + part[-keep:])
    before = "\n".join(f"Tập {k + 1} - {x['title']}: {x['summary']}" for k, x in list(enumerate(eps[: n - 1]))[-6:])
    text = (
        f"CHUYỂN THỂ SÁCH · TẬP {n}/{len(eps)}\n"
        f"Sách: {plan_['title']}" + (f" - {plan_['author']}" if plan_.get("author") else "") + "\n"
        f"Bối cảnh: {plan_.get('setting', '')}\n"
        f"ĐỘ DÀI BẮT BUỘC: khoảng {int(seconds)} giây lời kể (không quá {int(seconds * 1.25)} giây). Phần sách của tập này dài hơn thế rất nhiều: "
        "phải chọn lọc, chỉ giữ những cảnh làm câu chuyện chuyển hướng, không kể lại mọi thứ.\n\n"
        f"TẬP NÀY: {e['title']}\nDiễn biến: {e['summary']}\nPhải giữ: {e['keep']}\nLược bỏ / gộp: {e['cut']}\nKết tập: {e['ending']}\n"
        + (f"\nCÁC TẬP TRƯỚC (người xem đã biết):\n{before}\n" if before else "\nĐây là tập mở đầu của bộ.\n")
        + (f"\nTập sau: {eps[n]['title']}\n" if n < len(eps) else "\nĐây là tập cuối: khép lại câu chuyện.\n")
        + f"\n===== NGUYÊN TÁC CỦA TẬP NÀY (viết bám theo đây) =====\n{source}"
    )
    return f"Tập {n}: {e['title']}", text
