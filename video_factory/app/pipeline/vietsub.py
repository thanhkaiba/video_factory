"""Vietsub channels: take a video from another platform, add Vietnamese subtitles and the source credit.

Stages: list the sources -> download one video -> recognise the speech -> translate -> burn the subtitles
in. Downloading and speech recognition run in their own Python environment (tools/engines/vietsub, with
yt-dlp and faster-whisper), like the voice engines, so the app itself stays small.

Reposting someone else's video needs the right to do so (your own content, a licence, or the owner's
permission). A credit line does not replace that. The channel therefore has to confirm it before any
source is crawled, and every video keeps its source in the description.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Callable

from .. import config, languages, llm
from ..proc import run
from . import fonts, render, subtitles

ENGINE = "vietsub"
LANGS = {"": "Tự nhận dạng", "zh": "Tiếng Trung", "ru": "Tiếng Nga", "en": "Tiếng Anh", "ja": "Tiếng Nhật", "ko": "Tiếng Hàn", "th": "Tiếng Thái", "es": "Tiếng Tây Ban Nha", "fr": "Tiếng Pháp", "de": "Tiếng Đức"}
# Languages the subtitles can be translated INTO: code -> (label in the app, English name for the AI, tag put in
# front of the title, subtitle font family when the channel's own font lacks the script, language whose display
# font draws the thumbnail text - None = no text on the thumbnail).
TARGETS = {
    "vi": ("Tiếng Việt", "Vietnamese", "[Vietsub]", "", "vi"),
    "en": ("Tiếng Anh", "English", "[Eng Sub]", "", "vi"),
    "id": ("Tiếng Indonesia", "Indonesian", "[Sub Indo]", "", "vi"),
    "es": ("Tiếng Tây Ban Nha", "Spanish", "[Sub Español]", "", "vi"),
    "pt": ("Tiếng Bồ Đào Nha", "Portuguese", "[Legendado]", "", "vi"),
    "fr": ("Tiếng Pháp", "French", "[VOSTFR]", "", "vi"),
    "de": ("Tiếng Đức", "German", "[Deutsche UT]", "", "vi"),
    "ja": ("Tiếng Nhật", "Japanese", "【日本語字幕】", "Noto Sans CJK JP", "ja"),
    "zh": ("Tiếng Trung", "Simplified Chinese", "【中文字幕】", "Noto Sans CJK JP", "ja"),
    "ko": ("Tiếng Hàn", "Korean", "[한글자막]", "Noto Sans CJK JP", "ja"),
    "ru": ("Tiếng Nga", "Russian", "[Рус. суб]", "Arial", None),
    "th": ("Tiếng Thái", "Thai", "[ซับไทย]", "Leelawadee UI", None),
    "ar": ("Tiếng Ả Rập", "Arabic", "[مترجم]", "Arial", None),
    "hi": ("Tiếng Hindi", "Hindi", "[Hindi Sub]", "Nirmala UI", None),
}


def target(cfg: dict) -> str:
    """The language this channel's subtitles are translated into."""
    code = cfg.get("sub_lang") or cfg.get("language") or "vi"
    return code if code in TARGETS else "vi"


def font_downloads(cfg: dict) -> list[list[str]]:
    """Fonts this channel's subtitle language needs that are not downloaded yet."""
    code = target(cfg)
    return fonts.script_downloads(code) + (fonts.missing_downloads("ja") if code == "ja" and cfg.get("language") != "ja" else [])


def thumb_cfg(cfg: dict) -> dict | None:
    """Channel settings for drawing thumbnail text in the subtitle language, or None when this machine
    cannot draw that script properly (then the thumbnail is a clean frame)."""
    code = target(cfg)
    if code in fonts.SCRIPT_FONTS:
        return {**cfg, "language": "ja" if code in ("zh", "ko") else "vi", "thumb_font": code} if fonts.can_draw(code) else None
    return {**cfg, "language": "ja"} if code == "ja" else {**cfg, "language": "vi"}


def title_tag(cfg: dict) -> str:
    tag = str(cfg.get("title_tag") or "").strip()
    return "" if tag == "-" else tag or TARGETS[target(cfg)][2]


ASR_MODELS = {"tiny": "Tiny - nhanh nhất, hay sai", "base": "Base", "small": "Small - cân bằng (nên dùng)", "medium": "Medium - chính xác hơn, chậm", "large-v3": "Large v3 - chính xác nhất, cần GPU"}


def _track(p) -> None:
    """Register a long-running program so that cancelling the video kills it at once."""
    from .. import proc as procs

    p._tracker = procs.tracked(p)
    p._tracker.__enter__()


def _untrack(p) -> None:
    from .. import proc as procs

    if getattr(p, "_tracker", None):
        p._tracker.__exit__(None, None, None)
    if p.poll() is not None:
        procs.check()  # it ended because the video was cancelled: say so instead of reporting a failed program


class VietsubError(RuntimeError):
    pass


def engine_python() -> Path:
    venv = config.TOOLS / "engines" / ENGINE / ".venv"
    return venv / ("Scripts/python.exe" if config.IS_WINDOWS else "bin/python")


def installed() -> bool:
    return engine_python().exists()


def _worker(job: dict, work: Path, tick: Callable[[int], None] = lambda n: None) -> dict:
    """Run one job in the engine environment and return its result."""
    py = engine_python()
    if not py.exists():
        raise VietsubError("Chưa cài bộ tải video và nhận dạng lời nói. Vào trang Hệ thống, mục Kênh sub video, bấm Cài.")
    work.mkdir(parents=True, exist_ok=True)
    job_file, result = work / f"job_{job['mode']}.json", work / f"result_{job['mode']}.json"
    result.unlink(missing_ok=True)
    job_file.write_text(json.dumps({**job, "result": str(result)}, ensure_ascii=False), encoding="utf-8")
    proc = subprocess.Popen([str(py), str(config.ENGINE_WORKERS / "vietsub_worker.py"), str(job_file)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    _track(proc)
    tail: list[str] = []
    try:
        for line in proc.stdout:
            line = line.strip()
            if line.startswith("DONE "):
                try:
                    tick(int(line.split()[1]))  # raises when the video is cancelled
                except ValueError:
                    pass
            elif line:
                tail = (tail + [line])[-12:]
    except BaseException:
        proc.kill()
        proc.wait()
        raise
    finally:
        _untrack(proc)
    if proc.wait() != 0 or not result.exists():
        raise VietsubError(_explain("\n".join(tail)))
    return json.loads(result.read_text(encoding="utf-8"))


def _explain(tail: str) -> str:
    """The worker's last lines, with the common causes said plainly."""
    low = tail.lower()
    if "unsupported url" in low:
        return "Địa chỉ này không phải trang video mà chương trình tải được. Hãy dán link của một video, một kênh hoặc một danh sách phát."
    if "sign in" in low or "login" in low or "cookies" in low or "private" in low:
        return "Trang nguồn yêu cầu đăng nhập hoặc video ở chế độ riêng tư, nên không tải được."
    if "geo" in low or "not available in your country" in low:
        return "Video này bị chặn theo quốc gia, không tải được từ máy này."
    if "http error 404" in low or "not found" in low:
        return "Không tìm thấy video ở địa chỉ này (link sai hoặc video đã bị gỡ)."
    if "http error 4" in low or "unable to download" in low or "timed out" in low or "downloaderror" in low:
        return "Không lấy được video từ địa chỉ này: trang không có video tải được, trang chặn, hoặc mạng chập chờn."
    last = [ln for ln in tail.splitlines() if ln.strip()][-1:] or [""]
    return "Bộ tải video / nhận dạng lời nói báo lỗi: " + last[0][-300:]


# --- sources ------------------------------------------------------------------
VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm", ".m4v", ".flv", ".avi")


def local(src: str) -> Path | None:
    """A source line that is a file or folder on this machine (the creator's own files, e.g. saved from Douyin), else None."""
    s = (src or "").strip().strip('"')
    if not s or re.match(r"https?://", s):
        return None
    p = Path(s)
    return p if p.exists() else None


def source_urls(cfg: dict) -> list[str]:
    """The channel's sources: links, and folders or files on this machine."""
    return [u.strip().strip('"') for u in str(cfg.get("sources") or "").splitlines() if re.match(r"https?://", u.strip()) or local(u)]


def _file_entry(f: Path) -> dict:
    st = f.stat()
    try:
        dur = probe(f)[2]
    except Exception:  # noqa: BLE001 - a file that is not a video is skipped by the caller
        dur = 0
    return {"id": f"{f.stem}-{st.st_size}", "url": str(f), "title": f.stem, "duration": dur, "uploader": "", "platform": "file", "description": ""}


def list_source(url: str, limit: int, work: Path) -> list[dict]:
    """Newest videos of a channel / playlist page (or the single video behind the URL); for a folder on this machine,
    its video files, oldest first (a creator's series goes out in the order it was made)."""
    here = local(url)
    if here:
        files = [here] if here.is_file() else sorted((f for f in here.iterdir() if f.is_file() and f.suffix.lower() in VIDEO_EXT), key=lambda f: f.stat().st_mtime)
        return [e for e in (_file_entry(f) for f in files[: max(1, limit) * 4]) if e["duration"]]
    return _worker({"mode": "list", "url": url, "limit": limit}, work).get("entries", [])


def download(url: str, out: Path, tick=lambda n: None) -> dict:
    ff = config.find_tool("ffmpeg")
    here = local(url)
    if here and here.is_file():   # a file on this machine: copied in as mp4 (the picture and sound as they are)
        out.parent.mkdir(parents=True, exist_ok=True)
        run([ff, "-y", "-v", "error", "-i", str(here), "-map", "0:v:0", "-map", "0:a?", "-c", "copy", "-movflags", "+faststart", str(out)])
        tick(100)
        return _file_entry(here)
    info = _worker({"mode": "download", "url": url, "out": str(out), "max_height": 1080, "ffmpeg": str(Path(ff).parent) if ff else ""}, out.parent, tick)
    if not out.exists():  # yt-dlp may have kept another container
        other = next((p for p in out.parent.glob(out.stem + ".*") if p.suffix.lower() in (".mkv", ".webm", ".mov", ".flv")), None)
        if not other:
            raise VietsubError("Tải xong nhưng không thấy file video.")
        run([ff, "-y", "-v", "error", "-i", str(other), "-c", "copy", str(out)])
        other.unlink(missing_ok=True)
    return info


def transcribe(video: Path, lang: str, work: Path, tick=lambda n: None) -> dict:
    """Speech -> [{start, end, text}] in the source language."""
    audio = work / "speech.wav"
    run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(audio)])
    try:
        if config.rented():   # "GPU thuê": faster-whisper on the rented GPU, its biggest model (the card has room)
            from .. import gpu_remote

            try:
                return gpu_remote.align(audio, lang or "", "large-v3" if (config.get("asr_model") or "small") == "small" else config.get("asr_model"), tick)
            except gpu_remote.GpuError as e:
                raise VietsubError(f"Nhận dạng lời nói trên GPU thuê lỗi: {e}") from e
        return _worker({"mode": "transcribe", "audio": str(audio), "lang": lang or "", "model": config.get("asr_model") or "small", "models": str(config.TOOLS / "engines" / ENGINE / "models")}, work, tick)
    finally:
        audio.unlink(missing_ok=True)


# --- translation --------------------------------------------------------------
TRANSLATE_SCHEMA = {
    "type": "object",
    "properties": {"lines": {"type": "array", "items": {"type": "object", "properties": {"i": {"type": "integer"}, "t": {"type": "string"}}, "required": ["i", "t"], "additionalProperties": False}}},
    "required": ["lines"],
    "additionalProperties": False,
}
META_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"}, "title_options": {"type": "array", "items": {"type": "string"}}, "summary": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}}, "hashtags": {"type": "array", "items": {"type": "string"}},
        "thumbnail_lines": {"type": "array", "items": {"type": "string"}}, "thumbnail_highlight": {"type": "string"},
        "source_label": {"type": "string"}, "original_label": {"type": "string"}, "rights_note": {"type": "string"},
    },
    "required": ["title", "title_options", "summary", "tags", "hashtags", "thumbnail_lines", "thumbnail_highlight", "source_label", "original_label", "rights_note"],
    "additionalProperties": False,
}


DUB_CPS = 13.0   # characters a second the Edge voice reads Vietnamese at its own pace (measured: 44 in 3.4 s of speech)


def slots(segments: list[dict], total: float) -> list[float]:
    """Seconds each line may be spoken in: from its start to the next line's start (the gap after it is borrowed),
    the last one to the end of the video."""
    out = []
    for k, seg in enumerate(segments):
        nxt = float(segments[k + 1]["start"]) if k + 1 < len(segments) else max(total, float(seg["end"]))
        out.append(max(0.4, nxt - float(seg["start"])))
    return out


def translate(segments: list[dict], source: dict, lang: str, log=print, tick=lambda n: None, budget: list[int] | None = None) -> list[str]:
    """One translated subtitle per source segment, in order. Batches keep earlier lines as context. `budget`: for a
    dubbed video, the most characters each line may have so that it can be SPOKEN in its time."""
    name = TARGETS[lang][1]
    system = (
        f"You translate video subtitles into natural, native {name} for viewers who do not understand the original. "
        "You get numbered subtitle lines in order, with their times. Translate the MEANING, the way a good human "
        "subtitler would: short, spoken, easy to read in the time shown - one line of about 40 characters where "
        f"possible, two at most. Keep names, numbers and units exact; write names of people and places the way {name} "
        "media writes them; keep a term consistent once you have chosen it. Speech recognition makes mistakes: when a "
        "line is garbled, use the lines around it to give what was most likely said, and never invent content. "
        "Return exactly one item per input line with the same number `i`; an empty string only for noise that is not speech."
    ) + (" These lines are also SPOKEN as a voice-over in the same time as the original: each line shows its limit "
         "(max N chars) - stay within it, saying the gist naturally rather than every word; never cut a line off mid-thought." if budget else "")
    out: dict[int, str] = {}
    size = 60
    for a in range(0, len(segments), size):
        block = segments[a : a + size]
        before = "\n".join(f"{segments[k]['text']} => {out.get(k, '')}" for k in range(max(0, a - 6), a))
        listing = "\n".join(f"{a + k} [{s['start']:.1f}-{s['end']:.1f}s{f', max {budget[a + k]} chars' if budget else ''}] {s['text']}" for k, s in enumerate(block))
        res = llm.ask(system, f"Video: {source.get('title', '')}\nChannel: {source.get('uploader', '')}\n"
                      + (f"\nThe lines just before (already translated, for context):\n{before}\n" if before else "")
                      + f"\nTRANSLATE THESE LINES\n{listing}", TRANSLATE_SCHEMA, max_tokens=16000)
        for item in res.get("lines") or []:
            try:
                i = int(item["i"])
            except (KeyError, TypeError, ValueError):
                continue
            if a <= i < a + len(block):
                out[i] = str(item.get("t") or item.get("vi") or "").strip()
        missing = [i for i in range(a, a + len(block)) if i not in out]
        if len(missing) > len(block) // 3:
            raise VietsubError(f"AI dịch thiếu {len(missing)}/{len(block)} dòng phụ đề. Bấm Thử lại.")
        for i in missing:
            out[i] = ""
        tick(min(100, int(100 * (a + len(block)) / len(segments))))
    return [out.get(i, "") for i in range(len(segments))]


def write_meta(lines: list[str], source: dict, ch: dict) -> dict:
    """Title, summary, tags and thumbnail text for the translated video, in the subtitle language."""
    name = TARGETS[target(ch["config"])][1]
    sample = " ".join(x for x in lines if x)[:6000]
    return llm.ask(
        f"You package a foreign video that the YouTube channel \"{ch['name']}\" republishes with {name} subtitles. "
        f"Everything you write is in natural {name}. `title`: 30-50 characters (60 at most), the hook in the first "
        "words, one concrete detail from the video, honest about what is shown; do not add a subtitle tag in brackets (it is "
        "added automatically). `title_options`: 4 other candidates. `summary`: 2-4 sentences saying what the viewer "
        "will see and why it is worth watching, no links, no hashtags. `tags`: 10-15 search phrases without '#'. "
        "`hashtags`: exactly 3 without '#'. `thumbnail_lines`: a hook of 2-5 words over 1-2 lines that does not repeat "
        "the title; `thumbnail_highlight`: the word in it that carries the punch. Three "
        f"short fixed labels, also in {name}: `source_label` (the word for 'Source'), `original_label` (for 'Original "
        "video'), `rights_note` (one sentence: subtitles made by this channel; all rights to the original video belong "
        "to its creator).",
        f"Original title: {source.get('title', '')}\nOriginal channel: {source.get('uploader', '')} ({source.get('platform', '')})\n"
        + (f"Channel niche: {ch['config']['niche']}\n" if ch["config"].get("niche") else "")
        + f"\nTRANSLATED SUBTITLES (start of the video)\n{sample}",
        META_SCHEMA, max_tokens=4000,
    )


def credit(source: dict, template: str = "", label: str = "") -> str:
    """The credit line shown on the video and written in the description. `label` is the word for
    "Source" in the subtitle language, used when the channel has no template of its own."""
    if not template or template.strip() == "Nguồn: {uploader} ({platform})":
        template = f"{label or 'Nguồn'}: {{uploader}} ({{platform}})"
    from urllib.parse import urlparse

    site = re.sub(r"^www\.", "", urlparse(source.get("url") or "").hostname or "")
    platform = source.get("platform") or ""
    if platform.lower() in ("generic", "html5", ""):  # a plain page: the site name says more than the extractor's
        platform = site
    who = source.get("uploader") or platform or "kênh gốc"
    if who == platform:
        platform = ""
    text = (template or "Nguồn: {uploader} ({platform})").replace("{uploader}", who).replace("{platform}", platform).replace("{url}", source.get("url") or "").replace("{title}", source.get("title") or "")
    return re.sub(r"\s*\(\s*\)", "", text).strip()


# --- subtitles and render -----------------------------------------------------
def events(segments: list[dict], lines: list[str]) -> list[tuple[float, float, str]]:
    """(start, end, text) for every translated line; a line stays up long enough to be read."""
    out = []
    for k, (seg, text) in enumerate(zip(segments, lines)):
        text = re.sub(r"\s+", " ", text).strip()
        if not text:
            continue
        end = max(float(seg["end"]), float(seg["start"]) + min(6.0, max(1.2, len(text) / 16)))
        if k + 1 < len(segments):  # never still on screen when the next line starts
            end = max(float(seg["start"]) + 0.1, min(end, float(segments[k + 1]["start"]) - 0.04))
        out.append((float(seg["start"]), end, _wrap(text)))
    return out


def _wrap(text: str, width: int = 42) -> str:
    if len(text) <= width:
        return text
    if " " not in text:  # Chinese, Japanese: no spaces to break at - two lines of about half the length
        half = (len(text) + 1) // 2
        cut = next((i + 1 for i in sorted(range(len(text) // 4, len(text) * 3 // 4), key=lambda i: abs(i + 1 - half)) if text[i] in "，。、！？,.!?"), half)
        return f"{text[:cut]}\\N{text[cut:]}" if len(text) > 22 else text
    words, best = text.split(" "), None
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        score = abs(len(a) - len(b)) + (40 if max(len(a), len(b)) > width + 8 else 0)
        if best is None or score < best[0]:
            best = (score, a, b)
    return f"{best[1]}\\N{best[2]}" if best else text


def probe(video: Path) -> tuple[int, int, float]:
    out = run([config.find_tool("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration", "-of", "json", str(video)])
    data = json.loads(out)
    if not data.get("streams"):
        raise VietsubError("File tải về không có hình (chỉ có tiếng), không gắn phụ đề được.")
    st = data["streams"][0]
    return int(st["width"]), int(st["height"]), float(data["format"].get("duration") or 0)


def burn(project: Path, video: Path, evs: list[tuple[float, float, str]], cfg: dict, credit_line: str, tick=lambda f: None, audio: Path | None = None) -> tuple[Path, float]:
    """source video + Vietnamese subtitles + the credit in a corner -> final.mp4 (original sound kept, or `audio`: the dub mix)."""
    w, h, dur = probe(video)
    if min(w, h) > 1080:  # keep uploads light: the short side at most 1080 (a vertical 1080x1920 stays as it is)
        k = 1080 / min(w, h)
        w, h = round(w * k / 2) * 2, round(h * k / 2) * 2
    w, h = w - w % 2, h - h % 2
    ass = project / "subs.ass"
    sub_cfg = {**cfg, "format": "short" if h > w else "long", "subtitle_style": "page"}
    code = target(cfg)
    family = fonts.sub_family(code) or TARGETS[code][3]  # the font made for this script, else a system font that has it
    if family:  # the channel's own subtitle font does not have this script
        sub_cfg["subtitle_font"] = family
    if code == "ja" and cfg.get("language") != "ja":
        sub_cfg["subtitle_font"] = fonts.pick("ja")[1]
    if not cfg.get("subtitle_size"):  # translated subtitles sit under someone else's picture: a little smaller than narration subs
        sub_cfg["subtitle_size"] = int((w * 0.058 if h > w else h * 0.052))
    subtitles.write_ass([(a, b, t) for a, b, t in evs], ass, sub_cfg, w, h)
    if credit_line:  # small, top-left, for the whole video
        size = max(18, int(min(w, h) * 0.032))
        safe = credit_line.replace("{", "(").replace("}", ")")
        with open(ass, "a", encoding="utf-8") as f:
            f.write(f"Dialogue: 2,0:00:00.00,{subtitles._ts(dur + 1)},Sub,,0,0,0,,{{\\an7\\pos({int(w * 0.025)},{int(h * 0.03)})\\fs{size}\\b0\\bord{max(1, size // 14)}\\shad0\\1a&H30&\\3a&H60&}}{safe}\n")
    subtitles.write_srt([(a, b, t.replace("\\N", "\n")) for a, b, t in evs], project / "subs.srt")
    out = project / "final.mp4"
    tmp = project / "final.tmp.mp4"
    ff = config.find_tool("ffmpeg")
    sound = ["-i", str(audio), "-map", "0:v:0", "-map", "1:a:0"] if audio else []
    cmd = [ff, "-y", "-v", "error", "-progress", "pipe:1", "-i", str(video), *sound, "-vf", f"scale={w}:{h},ass=subs.ass:fontsdir=../../fonts", *render._venc(20), "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "final.tmp.mp4"]
    errlog = open(project / "ffmpeg.log", "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(cmd, cwd=project, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errlog, text=True, encoding="utf-8", errors="replace")
    _track(proc)
    try:
        for line in proc.stdout:
            if line.startswith("out_time_ms=") and dur:
                try:
                    tick(min(1.0, int(line.split("=")[1]) / 1e6 / dur))
                except ValueError:
                    pass
    except BaseException:
        proc.kill()
        proc.wait()
        raise
    finally:
        _untrack(proc)
        errlog.close()
    if proc.wait() != 0 or not tmp.exists():
        raise VietsubError("FFmpeg không ghép được phụ đề: " + (project / "ffmpeg.log").read_text(encoding="utf-8", errors="replace")[-400:])
    (project / "ffmpeg.log").unlink(missing_ok=True)
    tmp.replace(out)
    return out, dur


def frame(video: Path, at: float, out: Path) -> None:
    run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-ss", f"{max(0.0, at):.2f}", "-i", str(video), "-frames:v", "1", str(out)])
