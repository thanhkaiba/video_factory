"""Sponsored stretches inside a foreign video (a maker selling a herbal pack, an app, a discount code) cut out before
the video is subtitled and dubbed. The owner, 2026-12-14: "ok cắt đi" - after #75 carried a mugwort-pack ad.

The AI reads the source lines with their translation and names the runs of lines that promote a product; the
source video is cut there (picture and sound), and the lines, their translations and the hard-sub data are shifted
so every later step works on the shorter video as if it had always been so."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .. import config, llm

ADS_SCHEMA = {
    "type": "object",
    "properties": {"ads": {"type": "array", "items": {"type": "object", "properties": {
        "first": {"type": "integer"}, "last": {"type": "integer"}, "what": {"type": "string"}},
        "required": ["first", "last", "what"], "additionalProperties": False}}},
    "required": ["ads"],
    "additionalProperties": False,
}
MIN_AD = 3.0        # seconds: a shorter run is a passing mention, not an ad break
MAX_SHARE = 0.4     # never cut more than this share of a video: past it the "ad" is the video itself


def find(segments: list[dict], lines: list[str], source: dict) -> list[dict]:
    """[{first, last, what}] runs of line numbers that are a sponsored segment."""
    if not segments:
        return []
    listing = "\n".join(f"{i} [{s['start']:.1f}-{s['end']:.1f}s] {s.get('text', '')} => {lines[i] if i < len(lines) else ''}"
                        for i, s in enumerate(segments))
    res = llm.ask(
        "You check a foreign video before a channel republishes it with translated subtitles. Find the SPONSORED "
        "segments: stretches where the maker advertises a product, brand, shop, app, course or service for money - "
        "a herbal pack, knee warmers, a phone game, 'link in the comments', a discount code, 'thanks to X for "
        "sponsoring', the maker's own merchandise. A segment starts at its SEGUE - the first line that turns from the "
        "video's topic toward the product's problem (\"and our knees are all worn these days... our parents' knees even "
        "more\" before a knee massager is named) - not at the product's name; it ends with the last line about the "
        "product, before the video returns to its topic. NOT an ad: the video's own subject, even when it is a product the video is "
        "about; a passing brand name; asking viewers to like, follow or subscribe. Give each segment as the first and "
        "last line number (inclusive) and a few words on what it sells. Most videos have none: return an empty list "
        "unless you are sure.",
        f"Video: {source.get('title', '')}\nChannel: {source.get('uploader', '')}\n\nLINES (number [time] original => translation)\n{listing}",
        ADS_SCHEMA, max_tokens=2000,
    )
    out = []
    for a in res.get("ads") or []:
        try:
            first, last = int(a["first"]), int(a["last"])
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= first <= last < len(segments):
            out.append({"first": first, "last": last, "what": str(a.get("what") or "").strip()})
    return out


def ranges(segments: list[dict], ads: list[dict], dur: float) -> list[tuple[float, float]]:
    """Time stretches to cut: from halfway into the gap before an ad's first line to halfway into the gap after its
    last line (the picture usually turns to the product a moment before the words do). Overlaps merge; short runs
    and an implausibly large total are dropped."""
    spans = []
    for a in ads:
        f, l = a["first"], a["last"]
        start = (segments[f - 1]["end"] + segments[f]["start"]) / 2 if f > 0 else 0.0
        end = (segments[l]["end"] + segments[l + 1]["start"]) / 2 if l + 1 < len(segments) else dur
        spans.append((max(0.0, start), min(dur, end)))
    spans.sort()
    merged: list[tuple[float, float]] = []
    for s, e in spans:
        if merged and s <= merged[-1][1] + 0.05:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    merged = [(s, e) for s, e in merged if e - s >= MIN_AD]   # runs next to each other count as one before this
    if sum(e - s for s, e in merged) > MAX_SHARE * dur:
        return []
    return merged


def shift(segments: list[dict], cut: list[tuple[float, float]]) -> tuple[list[dict], list[int]]:
    """The segments that stay (their middle is outside every cut), with times moved back by what was cut before
    them; and the indices of the kept segments in the old list."""
    kept, idx = [], []
    for i, s in enumerate(segments):
        mid = (s["start"] + s["end"]) / 2
        if any(a <= mid < b for a, b in cut):
            continue
        before = lambda t: sum(min(b, t) - a for a, b in cut if a < t)  # noqa: E731
        st, en = s["start"] - before(s["start"]), s["end"] - before(s["end"])
        kept.append({**s, "start": round(st, 3), "end": round(max(st, en), 3)})
        idx.append(i)
    return kept, idx


def cut_video(src: Path, cut: list[tuple[float, float]], dur: float, out: Path) -> None:
    """src without the cut stretches -> out (picture and sound, re-encoded so the joins are frame exact)."""
    keep, t = [], 0.0
    for a, b in cut:
        if a - t > 0.05:
            keep.append((t, a))
        t = b
    if dur - t > 0.05:
        keep.append((t, dur))
    parts = "".join(f"[0:v]trim={a:.3f}:{b:.3f},setpts=PTS-STARTPTS[v{k}];[0:a]atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS[a{k}];"
                    for k, (a, b) in enumerate(keep))
    graph = parts + "".join(f"[v{k}][a{k}]" for k in range(len(keep))) + f"concat=n={len(keep)}:v=1:a=1[v][a]"
    tmp = out.with_suffix(".part.mp4")
    p = subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(src), "-filter_complex", graph, "-map", "[v]", "-map", "[a]",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                        "-movflags", "+faststart", str(tmp)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode or not tmp.exists():
        raise RuntimeError(f"Cắt đoạn quảng cáo không được: {(p.stderr or '').strip()[-300:]}")
    tmp.replace(out)


def apply(proj: Path, src: Path, segments: list[dict], lines: list[str], source: dict, dur: float, log=print) -> tuple[list[dict], list[str], float]:
    """Find and cut the sponsored stretches of the project's source, once (ads.json records the result). Rewrites
    source.mp4 (the full one kept as source_full.mp4), source_subs.json, subs_vi.json and hardsub.json.
    Returns the segments, lines and duration to carry on with."""
    mark = proj / "ads.json"
    if mark.exists():
        return segments, lines, dur
    ads = find(segments, lines, source)
    cut = ranges(segments, ads, dur)
    if not cut:
        if ads:
            log("AI thấy đoạn giống quảng cáo nhưng quá ngắn hoặc quá dài để cắt, giữ nguyên video.")
        mark.write_text(json.dumps({"ads": ads, "cut": []}, ensure_ascii=False), encoding="utf-8")
        return segments, lines, dur
    for a in ads:
        log(f"Quảng cáo trong video gốc: dòng {a['first']}–{a['last']} ({segments[a['first']]['start']:.0f}s–{segments[a['last']]['end']:.0f}s): {a['what']}")
    full = proj / "source_full.mp4"
    if not full.exists():
        src.replace(full)
    cut_video(full, cut, dur, src)
    kept, idx = shift(segments, cut)
    lines = [lines[i] if i < len(lines) else "" for i in idx]
    seg_file, cover_file = proj / "source_subs.json", proj / "hardsub.json"
    heard = json.loads(seg_file.read_text(encoding="utf-8"))
    seg_file.write_text(json.dumps({**heard, "segments": kept}, ensure_ascii=False), encoding="utf-8")
    (proj / "subs_vi.json").write_text(json.dumps(lines, ensure_ascii=False), encoding="utf-8")
    if cover_file.exists():
        cover = json.loads(cover_file.read_text(encoding="utf-8"))
        cover["segments"] = shift(cover.get("segments") or [], cut)[0]   # the source's own lines on the picture
        cover_file.write_text(json.dumps(cover, ensure_ascii=False), encoding="utf-8")
    gone = sum(b - a for a, b in cut)
    mark.write_text(json.dumps({"ads": ads, "cut": cut, "removed": round(gone, 2)}, ensure_ascii=False), encoding="utf-8")
    log(f"Đã cắt {len(cut)} đoạn quảng cáo, tổng {gone:.0f} giây; video còn {(dur - gone) / 60:.1f} phút.")
    return kept, lines, dur - gone
