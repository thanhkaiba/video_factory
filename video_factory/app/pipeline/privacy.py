"""Personal details shown in the picture of a source video - phone numbers, e-mail addresses, ID and card numbers -
found by reading the text on screen and blurred out of the source itself, before anything is made from it.

YouTube removed #77 (2026-12-15, harassment policy: "non-public personally identifiable information") for a
spreadsheet in a screen recording that listed names with full mobile numbers for a few seconds; the source's own
sample data, but the rule does not care. Run once per video, right after the speech or burned-in subtitles are read
(the subtitles' full OCR pass is reused when there is one), so subtitles, thumbnail and Short all start clean."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from .. import config

EVERY = 2.0        # seconds between frames read when no OCR pass of the whole picture exists yet
MIN_SCORE = 0.5

# 9+ digits written as one number - in a row, or in groups of 3+ with spaces or dashes ("137 0712 1027", "010-12345678",
# "+84 912 345 678"): a phone, an ID card, a bank card, an account. Not money ("¥1,056.40", "100,000": commas, a point),
# a date or time ("20260820", "2026-08-23-11-20": 2-digit groups), a masked number ("197****2915"), or digits inside a
# code or hash ("91888971842CE20C8F8", "jimeng-2026-05-09-8323") - the published videos scanned 2026-12-15 had those.
_DIGITS = re.compile(r"(?<![A-Za-z0-9.,¥$€£₫+\-])(?:\+\d{1,3}[ \-]?)?\d{3,}(?:[ \-]\d{3,})*(?![A-Za-z0-9]|[.,]\d)")
_EMAIL = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)*\.[A-Za-z]{2,}")


def private(text: str) -> str:
    """What in `text` is a personal detail: "phone" (any long number), "email", or ""."""
    t = str(text or "")
    if _EMAIL.search(t):
        return "email"
    if any(len(re.sub(r"\D", "", m.group())) >= 9 for m in _DIGITS.finditer(t)):
        return "phone"
    return ""


def _blocks(items: list[dict]) -> list[list[int]]:
    """The hits of one frame as blocks [x0, y0, x1, y1]: a column of numbers in a table becomes one block."""
    out: list[list[int]] = []
    for it in sorted(items, key=lambda i: (i["x0"], i["y0"])):
        h = max(6, it["y1"] - it["y0"])
        pad = int(0.35 * h)
        b = [it["x0"] - pad, it["y0"] - pad, it["x1"] + pad, it["y1"] + pad]
        for o in out:
            over = min(o[2], b[2]) - max(o[0], b[0])
            gap = max(o[1], b[1]) - min(o[3], b[3])
            if over > 0.4 * min(o[2] - o[0], b[2] - b[0]) and gap <= 1.6 * h:
                o[:] = [min(o[0], b[0]), min(o[1], b[1]), max(o[2], b[2]), max(o[3], b[3])]
                break
        else:
            out.append(b)
    return out


def _iou(a: list[int], b: list[int]) -> float:
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    inter = w * h
    small = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return inter / max(1, small)


def tracks(frames: list[dict], step: float, W: int, H: int, dur: float) -> list[dict]:
    """[{x, y, w, h, a, b, what, n}]: where and when to blur. A block seen in frames read `step` apart stays one
    blur; each is held half a step before the first and after the last frame it was read in (and a little more), so
    a table on screen between two reads is still covered."""
    live: list[dict] = []
    done: list[dict] = []
    for f in sorted(frames, key=lambda f: f["time"]):
        t = float(f["time"])
        hits = [it for it in f.get("items") or [] if float(it.get("s", 1)) >= MIN_SCORE and private(it["t"])]
        for tr in [tr for tr in live if t - tr["last"] > 1.6 * step]:
            live.remove(tr)
            done.append(tr)
        for b in _blocks(hits):
            what = {private(it["t"]) for it in hits if b[0] <= (it["x0"] + it["x1"]) / 2 <= b[2] and b[1] <= (it["y0"] + it["y1"]) / 2 <= b[3]}
            tr = next((tr for tr in live if _iou(tr["box"], b) > 0.3), None)
            if tr:
                tr["box"] = [min(tr["box"][0], b[0]), min(tr["box"][1], b[1]), max(tr["box"][2], b[2]), max(tr["box"][3], b[3])]
                tr["last"], tr["n"] = t, tr["n"] + 1
                tr["what"] |= what
            else:
                live.append({"box": b, "first": t, "last": t, "n": 1, "what": set(what)})
    done += live
    out = []
    for tr in done:
        x0, y0 = max(1, tr["box"][0]), max(1, tr["box"][1])
        x1, y1 = min(W - 2, tr["box"][2]), min(H - 2, tr["box"][3])
        if x1 - x0 < 4 or y1 - y0 < 4:
            continue
        a = max(0.0, tr["first"] - 0.6 * step - 0.3)
        b = min(dur or tr["last"] + step, tr["last"] + 0.6 * step + 0.3)
        out.append({"x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0, "a": round(a, 2), "b": round(b, 2), "what": sorted(tr["what"]), "n": tr["n"]})
    return sorted(out, key=lambda o: o["a"])


def _reused(proj: Path, src: Path) -> tuple[list[dict], float] | None:
    """The burned-in subtitles' full OCR pass of this very source (every 0.25 s, the whole frame), if one was made."""
    job, res = proj / "job_ocr.json", proj / "result_ocr.json"
    try:
        j = json.loads(job.read_text(encoding="utf-8"))
        if j.get("every") and not j.get("crop") and not j.get("times") and Path(j["video"]).resolve() == src.resolve() and res.stat().st_mtime >= src.stat().st_mtime:
            return json.loads(res.read_text(encoding="utf-8"))["frames"], float(j["every"])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def scan(video: Path, work: Path, tick=lambda n: None, every: float = EVERY) -> list[dict]:
    """The blurs a video needs (see tracks); reads the picture every `every` seconds."""
    from .vietsub import _worker, probe

    W, H, dur = probe(video)
    res = _worker({"mode": "ocr", "video": str(video), "every": every}, work, tick)
    return tracks(res["frames"], every, W, H, dur)


def _ff() -> str:
    return config.find_tool("ffmpeg")


def blur(src: Path, keep: Path, boxes: list[dict]) -> None:
    """source.mp4 again with every box blurred while it shows; the untouched one kept as `keep`."""
    src.replace(keep)
    chain = ",".join(f"delogo=x={b['x']}:y={b['y']}:w={b['w']}:h={b['h']}:enable='between(t,{b['a']},{b['b']})'" for b in boxes)
    r = subprocess.run([_ff(), "-y", "-v", "error", "-i", str(keep), "-vf", chain, "-c:v", "libx264", "-crf", "17", "-preset", "veryfast",
                        "-c:a", "copy", "-movflags", "+faststart", str(src)], capture_output=True, text=True, errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0 or not src.exists():
        src.unlink(missing_ok=True)
        keep.replace(src)
        raise RuntimeError("Không che được thông tin cá nhân trên hình: " + (r.stderr or "")[-300:])


def apply(proj: Path, src: Path, log=print, tick=lambda n: None) -> int:
    """Once per video (privacy.json): find the personal details on screen and blur them out of source.mp4.
    Returns how many blurs were made."""
    note = proj / "privacy.json"
    if note.exists():
        return 0
    from .vietsub import probe

    W, H, dur = probe(src)
    got = _reused(proj, src)
    if got:
        boxes = tracks(got[0], got[1], W, H, dur)
    else:
        log("Đọc chữ trên hình để tìm số điện thoại, email, số giấy tờ...")
        boxes = scan(src, proj / "privacy", tick)
    if boxes:
        blur(src, proj / "source_private.mp4", boxes)
        kinds = {"phone": "số điện thoại/số dài", "email": "email"}
        what = ", ".join(sorted({kinds[w] for b in boxes for w in b["what"]}))
        when = ", ".join(f"{int(b['a']) // 60}:{int(b['a']) % 60:02d}" for b in boxes[:8]) + ("..." if len(boxes) > 8 else "")
        log(f"Đã che {len(boxes)} chỗ có {what} trên hình (lúc {when}); YouTube gỡ video lộ thông tin cá nhân. Xem lại khi duyệt.")
    note.write_text(json.dumps({"boxes": boxes}), encoding="utf-8")
    return len(boxes)
