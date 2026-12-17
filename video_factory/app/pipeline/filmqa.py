"""Checks on original films only. ASR warnings are for human review, never auto-rewrites."""
from __future__ import annotations

import difflib
import json
import re
import tempfile
import unicodedata
from pathlib import Path

from .. import timeline as T


def blockers(doc: dict) -> list[str]:
    issues, covered = [], set()
    tracks = doc.get("tracks") or {}
    if not doc.get("shots"):
        return ["Timeline trống"]
    for s in doc["shots"]:
        sid = s["id"]
        scenes = s.get("scenes") or []
        if scenes:
            covered.update(range(scenes[0], scenes[-1] + 1))
        layers = T.layers(s, doc)
        if not layers:
            issues.append(f"{sid}: thiếu hình")
        for k in layers:
            v = T.current(s, k)
            if not v:
                issues.append(f"{sid}: chỉ có phác thảo")
                continue
            if (s.get("ok") or {}).get(k) == "bad":
                issues.append(f"{sid}: đã đánh dấu lỗi {k}")
            if k == "clip" and s[k].get("stale"):
                issues.append(f"{sid}: clip cũ, cần duyệt lại")
            if k == "clip" and v.get("from") == "flow" and v.get("file") and (s.get("ok") or {}).get(k) != "ok":
                src = Path(v["file"])
                report = src.with_suffix(".check.json")
                if report.is_file() and src.is_file():
                    try:
                        check = json.loads(report.read_text(encoding="utf-8"))
                        st = src.stat()
                        if check.get("source") != [st.st_size, st.st_mtime_ns]:
                            issues.append(f"{sid}: báo cáo kiểm clip cũ, cần duyệt lại")
                        elif check.get("faults"):
                            issues.append(f"{sid}: {check['faults'][0]}")
                    except (ValueError, OSError, AttributeError):
                        issues.append(f"{sid}: chưa đọc được kết quả kiểm clip")
            for p in v.get("parts") or [v]:
                if not (p.get("file") or p.get("image")):
                    issues.append(f"{sid}: thiếu nguồn hình")
                for src in [p.get("file") or p.get("image"), p.get("asrc") or None]:
                    if src and not Path(src).is_file():
                        issues.append(f"{sid}: thiếu {Path(src).name}")
        sound = s.get("sound") or {}
        if "clip" in layers and s.get("cut_in") and float(s["cut_in"]) >= (T.src_len(s) or 0):
            issues.append(f"{sid}: đã cắt hết clip")
        own = "clip" in layers and sound.get("own", True)
        for line in T.visible_lines(s):
            if not line.get("text"):
                continue
            if own and (not line.get("narr") or sound.get("flow_narrated")):
                if not float(sound.get("gain", 1)):
                    issues.append(f"{sid}: đã tắt tiếng thoại của clip")
            elif (tracks.get("voice") or {}).get("hide") or not Path(line.get("wav") or "").is_file():
                issues.append(f"{sid}: thiếu giọng cho câu “{line['text'][:50]}”")
    for e in (doc.get("audio") or []) + (doc.get("overlays") or []):
        track = e.get("track") or f"ov{e.get('lane', 1)}"
        if not (tracks.get(track) or {}).get("hide") and not Path(e.get("file") or "").is_file():
            issues.append(f"Thiếu nguồn {track}: {Path(e.get('file') or '').name}")
    if (doc.get("flow") or {}).get("dir"):
        count = len(T.storyboard(doc["video"]).get("scenes") or [])
        missing = sorted(set(range(1, count+1)) - covered)
        if missing:
            issues.append(f"Gói Flow thiếu {len(missing)}/{count} cảnh, bắt đầu ở cảnh {missing[0]}")
    return list(dict.fromkeys(issues))


def _tokens(text: str) -> list[str]:
    clean = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    clean = "".join(c for c in clean if not unicodedata.combining(c))
    return re.findall(r"[\u3400-\u9fff\u3040-\u30ff]|[^\W_\u3400-\u9fff\u3040-\u30ff]+", clean)


def compare(rows: list[tuple[str, float, float, str]], heard: list[dict]) -> list[str]:
    """Align once across cuts; check completeness and time per line even if ASR merged turns."""
    wanted, spans, actual, times = [], [], [], []
    for sid, start, end, text in rows:
        at = len(wanted)
        wanted.extend(_tokens(text))
        if len(wanted) > at:
            spans.append((sid, start, end, text, at, len(wanted)))
    for seg in heard:
        words = _tokens(seg["text"])
        actual.extend(words)
        times.extend(seg["start"] + (j+.5)*(seg["end"]-seg["start"])/len(words) for j in range(len(words)))
    match = difflib.SequenceMatcher(None, wanted, actual, autojunk=False)
    aligned = {a+j: b+j for a, b, n in match.get_matching_blocks() for j in range(n)}
    out = []
    for sid, start, end, text, a, b in spans:
        hits = [times[aligned[j]] for j in range(a, b) if j in aligned]
        if len(hits) < (b-a)*.72 or (b-a >= 2 and b-1 not in aligned and b-2 not in aligned):
            out.append(f"{sid} ({start:.1f}s): kiểm tra thiếu hoặc sai lời “{text[:90]}”")
        elif hits[0] > end + .4 or hits[-1] < start - .4 or hits[-1] > end + 1.2:
            out.append(f"{sid} ({start:.1f}s): kiểm tra lệch tiếng và phụ đề")
    for op, a, b, i, j in match.get_opcodes():
        if op == "insert" and j-i >= 3:
            out.append(f"{times[i]:.1f}s: có thể thừa lời “{' '.join(actual[i:i+min(j-i, 10)])}”")
    return out


def speech(path: Path, rows: list[tuple[str, float, float, str]], lang: str = "") -> list[str]:
    if not rows:
        return []
    from . import audiostory
    try:
        with tempfile.TemporaryDirectory(prefix="film_asr_") as work:
            segments = audiostory.transcribe(path, lang, Path(work), "small")
        return compare(rows, segments)
    except Exception as exc:
        return [f"Chưa xác minh được lời thoại, cần nghe lại ({str(exc)[:180]})"]


def freeze_warnings(found: dict, clips: list[tuple[str, float, float]]) -> list[str]:
    return [f"{sid}: đứng hình ở {max(t,a):.1f}s trong {min(u,b)-max(t,a):.1f}s"
            for t, u in found.get("freezes", []) for sid, a, b in clips if min(u,b)-max(t,a) >= 1.45]
