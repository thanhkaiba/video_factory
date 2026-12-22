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
import shutil
import subprocess
import time
from pathlib import Path
from typing import Callable

from .. import config, languages, llm
from ..proc import run
from . import fonts, render, subtitles

ENGINE = "vietsub"
LANGS = {"": "Tự nhận dạng", "zh": "Tiếng Trung", "ru": "Tiếng Nga", "en": "Tiếng Anh", "ja": "Tiếng Nhật", "ko": "Tiếng Hàn", "th": "Tiếng Thái", "es": "Tiếng Tây Ban Nha", "fr": "Tiếng Pháp", "de": "Tiếng Đức", "it": "Tiếng Ý", "pl": "Tiếng Ba Lan", "ro": "Tiếng Romania"}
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
    "it": ("Tiếng Ý", "Italian", "[Sub ITA]", "", "vi"),
    "pl": ("Tiếng Ba Lan", "Polish", "[Napisy PL]", "", "vi"),
    "ro": ("Tiếng Romania", "Romanian", "[Sub RO]", "", "vi"),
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


def tagged(cfg: dict, title: str, series: str = "") -> str:
    """The title with the channel's tag in front once: a tag the AI (or an earlier pass) already put there is not
    doubled ("[Vietsub] [Vietsub] Du Học Sinh…" went up on YouTube, 2026-12-15). An episode of a series ends with
    " - <series name>" (the owner, 2026-12-16), the episode's own words shortened when the whole is over 100."""
    tag = title_tag(cfg)
    t = str(title or "").strip()
    if tag:
        while t.lower().startswith(tag.lower()):
            t = t[len(tag):].lstrip(" :-–|")
    name = str(series or "").strip()
    if name and name.lower() not in t.lower():
        end = f" - {name}"
        room = 100 - len(end) - (len(tag) + 1 if tag else 0)
        if room >= 20:
            t = (t if len(t) <= room else t[: room - 1].rstrip(" -–:|") + "…") + end
    return f"{tag} {t}".strip()[:100]


def series_name(cfg: dict, source: dict) -> str:
    """The series name an episode's title ends with: its group's playlist name when the group is a series, else ""."""
    source = source or {}
    series = series_of(cfg, source.get("url") or "") or source.get("series") or ""
    return playlist_name(series) if is_series(cfg, series) else ""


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


def link_in(text: str) -> str:
    """The link inside a pasted line: Douyin's share button copies a whole sentence around it
    ("9.76 复制打开抖音，看看【...】 https://v.douyin.com/xxxx/ 06/07 ..."); anything else as it is."""
    s = (text or "").strip().strip('"')
    m = re.search(r"https?://[^\s\"'<>，。]+", s)
    return m.group(0) if m and not local(s) else s


def source_urls(cfg: dict) -> list[str]:
    """The channel's sources: links (a pasted Douyin share sentence counts as its link), and folders or files on this machine."""
    out = []
    for u in str(cfg.get("sources") or "").splitlines():
        u = link_in(u)
        if re.match(r"https?://", u) or local(u):
            out.append(u)
    return out


def source_groups(cfg: dict) -> list[tuple[str, list[str]]]:
    """The channel's sources by creator: a line starting with "#" names the next group (its creator), the lines under
    it are that creator's links; lines before any "#" line are one group of their own."""
    groups: list[tuple[str, list[str]]] = []
    for raw in str(cfg.get("sources") or "").splitlines():
        line = raw.strip()
        if line.startswith("#"):
            groups.append((line.lstrip("#").strip(), []))
            continue
        u = link_in(line)
        if re.match(r"https?://", u) or local(u):
            if not groups:
                groups.append(("", []))
            groups[-1][1].append(u)
    return [g for g in groups if g[1]]


def _known_key(url: str) -> str:
    """The key a video made from this link is kept under, when the link alone tells it (no network)."""
    m = re.search(r"douyin\.com/(?:video|note)/(\d{8,})", url)
    return f"Douyin:{m.group(1)}" if m else ""


def _when(url: str) -> int:
    """How recent a Douyin video is: its id grows with the time it was posted (0 when the link does not tell)."""
    m = re.search(r"douyin\.com/(?:video|note)/(\d{8,})", url)
    return int(m.group(1)) if m else 0


def crawl_order(cfg: dict, taken: set, last_key: str = "", pick: str = "") -> list[str]:
    """The links to look at, taking turns between the creators: one from each group in a round, starting with the
    group after the one the channel's newest video came from; a link already made (its key in `taken`) is left out.
    A channel of series (crawl_series: each "#" group is one series, its episodes in order) finishes a series before
    the next one starts: the groups one after another, as they are listed.
    `pick` (the owner's choice on the crawl card): a group's number = only that group, in its listed order;
    "newest" = the most recently posted first (on a series channel: the newest series, from its next episode)."""
    every = source_groups(cfg)
    groups = [[u for u in links if _known_key(u) not in taken] for _, links in every]
    if not groups:
        return []
    if pick not in ("", "newest"):
        n = int(pick) if str(pick).isdigit() else -1
        return groups[n] if 0 <= n < len(groups) else []
    if pick == "newest":
        if cfg.get("crawl_series"):
            order = sorted(range(len(every)), key=lambda n: -max(map(_when, every[n][1]), default=0))
            return [u for n in order for u in groups[n]]
        return sorted((u for g in groups for u in g), key=lambda u: -_when(u))
    if cfg.get("crawl_series"):
        return [u for g in groups for u in g]
    start = 0
    for n, (_, links) in enumerate(every):
        if last_key and any(_known_key(u) == last_key for u in links):
            start = (n + 1) % len(groups)
            break
    groups = groups[start:] + groups[:start]
    out, depth = [], max(len(g) for g in groups)
    for i in range(depth):
        out += [g[i] for g in groups if i < len(g)]
    return out


_HAN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]+")
_names_busy: set = set()
_names_tried: set = set()   # asked in this run and left unanswered: not asked again until the app restarts


def _names_file() -> Path:
    return config.DATA / "name_vi.json"


def han_names(text: str) -> list[str]:
    """The Chinese words in a source line (a creator's name, a series' title), each once."""
    return list(dict.fromkeys(_HAN.findall(text or "")))


def names_vi(words: list[str]) -> dict:
    """Chinese names said for a Vietnamese owner: {word: {"hanviet": Hán-Việt reading, "meaning": what it means}}.
    Read from the cache; the words not in it are asked of the AI in the background (once each), so the next look
    has them. (Owner 2026-12-15: "虾仁布凡 thì tôi chịu".)"""
    import threading

    try:
        known = json.loads(_names_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        known = {}
    missing = [w for w in words if w not in known and w not in _names_busy and w not in _names_tried]
    if missing:
        _names_busy.update(missing)
        _names_tried.update(missing)
        threading.Thread(target=_ask_names, args=(missing,), daemon=True).start()
    return {w: known[w] for w in words if w in known}


def creator_elsewhere(cfg: dict, cid: int, e: dict) -> tuple[bool, str]:
    """Before a creator's first video is made (crawl_filter on): does the creator post on Facebook, Instagram or
    YouTube too? Their own upload there would claim ours (Rights Manager / Content ID; owner 2026-12-16: "có thể người đó
    cũng có acc fb rồi"). Searched on the web once per creator and kept; True = found, so the creator is skipped. No
    answer: not held back (the owner still reviews)."""
    who = str(e.get("uploader") or "").strip()
    if not cfg.get("crawl_filter") or not who:
        return False, ""
    f = config.DATA / "channels" / str(cid) / "creator_checked.json"
    try:
        seen = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        seen = {}
    if who in seen:
        return bool(seen[who].get("found")), str(seen[who].get("why") or "")
    try:
        text, _ = llm.research(
            "You check whether a Douyin creator also has their own accounts on Facebook, Instagram or YouTube.",
            f"Douyin creator: {who}\nOne of their videos: {e.get('url', '')}\nIts caption: {str(e.get('title') or '')[:300]}\n\n"
            "Search the web (their name in Chinese and any Latin spelling, with facebook / instagram / youtube). Count only an "
            "account that is clearly the same creator (same name and the same kind of videos), or a page re-uploading their "
            "videos under their name. Write two short lines in Vietnamese of what you found, then a last line exactly "
            "'VERDICT: FOUND <link>' or 'VERDICT: NOT_FOUND'.", role="reviewer")
    except Exception:  # noqa: BLE001
        return False, ""
    m = re.search(r"VERDICT:\s*(FOUND|NOT_FOUND)\s*(\S*)", text or "")
    if not m:
        return False, ""
    found = m.group(1) == "FOUND"
    why = (" ".join((text or "").split("VERDICT")[0].split())[:240] + (f" {m.group(2)}" if found else "")).strip()
    seen[who] = {"found": found, "why": why}
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(seen, ensure_ascii=False, indent=1), encoding="utf-8")
    return found, why


def fits_niche(cfg: dict, cid: int, e: dict) -> tuple[bool, str]:
    """Crawl filter (channel setting crawl_filter): a source video is made only when its title / caption fits the
    channel's topic (niche), and is not a sales pitch or a live-selling clip. Each answer is kept per channel, so a
    video is asked about once; an AI that cannot answer lets the video through (the owner still reviews it)."""
    niche = str(cfg.get("niche") or "").strip()
    if not cfg.get("crawl_filter") or not niche:
        return True, ""
    key = f"{e.get('platform', '')}:{e.get('id') or e.get('url')}"
    f = config.DATA / "channels" / str(cid) / "crawl_checked.json"
    try:
        seen = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        seen = {}
    if key in seen:
        return bool(seen[key].get("fits")), str(seen[key].get("why") or "")
    text = "\n".join(str(e.get(k) or "")[:1500] for k in ("title", "description", "uploader") if e.get(k))
    schema = {"type": "object", "properties": {"fits": {"type": "boolean"}, "why": {"type": "string"}}, "required": ["fits", "why"]}
    try:
        got = llm.ask("You pick source videos for a channel by their title and caption. Answer in Vietnamese, why in one short line.",
                      f"The channel's topic (only these):\n{niche}\n\nThe source video (title, caption with its hashtags, creator):\n{text}\n\n"
                      "fits = true only when the video is clearly inside the channel's topic. fits = false when it is outside it, "
                      "when it is mainly selling (a shop's product pitch, prices, 'link in cart', 下单/链接/小黄车/直播间), a live "
                      "stream clip, or anything the topic says not to make. When the caption says too little to tell, false.",
                      schema, role="reviewer", max_tokens=400)
    except Exception:  # noqa: BLE001 - no answer: not held back
        return True, ""
    ok, why = bool(got.get("fits")), str(got.get("why") or "")[:200]
    seen[key] = {"fits": ok, "why": why, "title": str(e.get("title") or "")[:120]}
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(seen, ensure_ascii=False, indent=1), encoding="utf-8")
    return ok, why


def _ask_names(words: list[str]) -> None:
    schema = {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "object", "properties": {
        "zh": {"type": "string"}, "hanviet": {"type": "string"}, "meaning": {"type": "string"}},
        "required": ["zh", "hanviet", "meaning"]}}}, "required": ["items"]}
    try:
        got = llm.ask("You explain Chinese names to a Vietnamese reader who reads no Chinese.",
                      "For each Chinese word below (a Douyin creator's name, or a series' title) give:\n"
                      "- hanviet: its Hán-Việt reading, each syllable capitalised (虾仁布凡 -> Hà Nhân Bố Phàm)\n"
                      "- meaning: a short plain Vietnamese gloss of what it means or plays on (a few words; for a "
                      "title, its natural Vietnamese title)\n"
                      "Keep zh exactly as given.\n\n" + "\n".join(words), schema, role="writer", max_tokens=3000)
        items = {i["zh"]: {"hanviet": i["hanviet"].strip()[:80], "meaning": i["meaning"].strip()[:120]}
                 for i in got.get("items") or [] if i.get("zh") in words and i.get("hanviet")}
        try:
            known = json.loads(_names_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            known = {}
        known.update(items)
        _names_file().write_text(json.dumps(known, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:  # noqa: BLE001 - only a help for reading: the names stay as they are, asked again next look
        _names_tried.difference_update(words)
    finally:
        _names_busy.difference_update(words)


def crawl_groups(cfg: dict, taken: set) -> list[dict]:
    """The "#" groups for the crawl card's choice: name, how many of its links are made, and how many it lists
    (total 0 when a link is a page of many videos, whose count the list does not tell)."""
    out = []
    for n, (name, links) in enumerate(source_groups(cfg)):
        keys = [_known_key(u) for u in links]
        out.append({"i": n, "name": (playlist_name(name) if cfg.get("crawl_series") else re.sub(r"\s*\(.*$", "", name).strip()) or f"Nhóm {n + 1}",
                    "series": is_series(cfg, name), "playlist": playlist_name(name), "han": han_names(name),
                    "note": (re.search(r"\(([^)]*)\)", name) or [None, ""])[1].strip(),   # the owner's Vietnamese words for it
                    "done": sum(1 for k in keys if k and k in taken), "total": len(links) if all(keys) else 0,
                    "newest": max(map(_when, links), default=0)})
    return out


def series_of(cfg: dict, url: str) -> str:
    """The name of the "#" group a source link is listed under ("" when it is under none)."""
    key = _known_key(url) or url
    for name, links in source_groups(cfg):
        if any((_known_key(u) or u) == key for u in links):
            return name
    return ""


def group_key(series: str) -> str:
    """A "#" group as the channel's settings name it: its line without the note in brackets."""
    return re.sub(r"\s*\(.*$", "", series or "").strip()


SERIES_WORDS = re.compile(r"phim\s*bộ|\btập\s*\d|\bep(isode)?s?\s*\d|第\s*\d+\s*集|连续剧|合集", re.I)


def is_series(cfg: dict, series: str) -> bool:
    """A group whose episodes go into their own YouTube playlist: every group on a channel of series (crawl_series);
    else a group the owner marked (series_groups), or one whose line says it is a series ("phim bộ", "tập 1-12")
    unless the owner took it off (series_off)."""
    if not series:
        return False
    key = group_key(series)
    if cfg.get("crawl_series") or key in (cfg.get("series_groups") or []):
        return True
    return key not in (cfg.get("series_off") or []) and bool(SERIES_WORDS.search(series))


def playlist_name(series: str) -> str:
    """The playlist a series' episodes go into: the Vietnamese name of a group line written
    "原名 · Tên tiếng Việt (ghi chú)", else the line without its note in brackets."""
    name = series.split("·", 1)[1] if "·" in series else series
    return re.sub(r"\s*\(.*$", "", name).strip()[:150]


# --- Douyin ---------------------------------------------------------------------
# yt-dlp cannot fetch Douyin any more (its web API wants signed requests). DouyinSaver, the free service the owner
# uses by hand, answers one video link at a time with the video's files; a creator's page it does not take.
DOUYIN_API = "https://api.douyinsaver.com/api/parse"
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def is_douyin(url: str) -> bool:
    return bool(re.match(r"https?://([a-z0-9-]+\.)*(douyin\.com|iesdouyin\.com)/", url or ""))


def douyin_id(url: str) -> str | None:
    """The video number behind a Douyin link (a short v.douyin.com link is followed to see it); None: not a video
    (a creator's page, an image post that has no number in its address)."""
    import urllib.request

    m = re.search(r"/(?:video|note|share/video|share/note)/(\d{8,})", url) or re.search(r"[?&]modal_id=(\d{8,})", url)
    if m:   # (a creator's page opened on one video carries it as modal_id: www.douyin.com/user/…?modal_id=…)
        return m.group(1)
    if re.match(r"https?://v\.douyin\.com/", url):
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": _UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                return douyin_id(r.geturl()) if r.geturl() != url else None
        except Exception:  # noqa: BLE001 - a link that does not resolve: let the download say so
            return None
    return None


def _douyin_parse(url: str) -> dict:
    import urllib.error
    import urllib.request

    req = urllib.request.Request(DOUYIN_API, data=json.dumps({"url": url}).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Origin": "https://douyinsaver.com", "User-Agent": _UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = str(json.loads(e.read().decode("utf-8")).get("detail") or "")
        except Exception:  # noqa: BLE001
            pass
        if "profile" in detail.lower():
            raise VietsubError("Đây là link trang tác giả Douyin. App chỉ lấy được từng video: mở video, bấm Chia sẻ, Sao chép liên kết rồi dán link đó.") from e
        raise VietsubError(f"DouyinSaver không đọc được link này ({e.code}{': ' + detail[:200] if detail else ''}). Kiểm tra video còn công khai không.") from e
    except OSError as e:
        raise VietsubError(f"Không kết nối được DouyinSaver để lấy video Douyin: {e}") from e


def douyin_entry(url: str, audio: bool = False) -> dict:
    """One Douyin video -> the same entry yt-dlp gives, plus "media": the address of its best video file; with audio,
    only its sound is wanted (an audio-story channel): the sound file when DouyinSaver has one, else the smallest video."""
    d = _douyin_parse(url)
    if (d.get("media_type") or "video") != "video":
        raise VietsubError("Link Douyin này là bài ảnh, không phải video.")
    qs = sorted(d.get("qualities") or [], key=lambda q: (q.get("height") or 0, q.get("bitrate") or 0), reverse=True)
    if audio:
        qs = ([{"url": d["audio_url"]}] if d.get("audio_url") else []) + sorted(
            (q for q in qs if q.get("url")), key=lambda q: q.get("size") or (q.get("bitrate") or 0) * 1e3 or 1e12)
    if not qs or not qs[0].get("url"):
        raise VietsubError("DouyinSaver không trả về file video cho link này.")
    vid = str(d.get("aweme_id") or douyin_id(url) or "")
    return {"id": vid, "url": f"https://www.douyin.com/video/{vid}" if vid else url, "title": str(d.get("title") or "")[:300],
            "duration": round((d.get("duration") or 0) / 1000, 1), "uploader": d.get("author") or "", "platform": "Douyin",
            "description": str(d.get("title") or "")[:2000], "media": qs[0]["url"]}


def douyin_download(url: str, out: Path, tick=lambda n: None, audio: bool = False) -> dict:
    import urllib.request

    e = douyin_entry(url, audio)
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_suffix(".part")
    req = urllib.request.Request(e["media"], headers={"User-Agent": _UA, "Referer": "https://www.douyin.com/"})
    with urllib.request.urlopen(req, timeout=120) as r, open(part, "wb") as f:
        total, got = int(r.headers.get("Content-Length") or 0), 0
        while chunk := r.read(1 << 20):
            f.write(chunk)
            got += len(chunk)
            if total:
                tick(int(100 * got / total))
    part.replace(out)
    tick(100)
    return {k: v for k, v in e.items() if k != "media"}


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
    if is_douyin(url):  # one video link at a time (DouyinSaver does not list a creator's page)
        e = douyin_entry(url)
        return [{k: v for k, v in e.items() if k != "media"}]
    return _worker({"mode": "list", "url": url, "limit": limit}, work).get("entries", [])


def download(url: str, out: Path, tick=lambda n: None, audio: bool = False) -> dict:
    """The video behind the URL into `out`; audio=True: only its sound is wanted, so the smallest file will do."""
    ff = config.find_tool("ffmpeg")
    url = link_in(url)
    if is_douyin(url):
        return douyin_download(url, out, tick, audio)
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


# --- subtitles already burned into the source picture ----------------------------
# Many Douyin / Bilibili videos carry their own subtitles in the picture. Reading them (OCR) gives the exact words and
# the exact times they show, better than hearing the speech; and the translation can then sit exactly over them,
# with that strip blurred while they show, so the viewer never sees two sets of subtitles.
OCR_EVERY = 0.25  # seconds between frames read on the second pass
_INK = re.compile(r"[぀-ヿ㐀-鿿가-힯A-Za-zЀ-ӿ]")


def standing_marks(frames: list[dict]) -> list[dict]:
    """The words that stand at one spot all through the video - the maker's name, a "made with ..." line, a show's
    title: [{t, x0, x1, y0, y1}]. #143 (2026-12-22): "@昔年·AIGC CREATION" stood right under the subtitles, read a little
    differently from frame to frame; it was taken for the subtitle line, every real line was read glued to it, and two
    lines that differ less than the mark is long counted as one: 219 of 306 lines never reached the translation."""
    from collections import defaultdict

    n = len(frames)
    if n < 12:
        return []
    t0, t1 = min(f["time"] for f in frames), max(f["time"] for f in frames)
    at: dict = defaultdict(list)
    for f in frames:
        for it in f.get("items") or []:
            if _INK.search(it["t"]):
                at[it["t"]].append((f["time"], it))
    mid = lambda v: sorted(v)[len(v) // 2]  # noqa: E731
    marks: list[dict] = []
    for text, hits in sorted(at.items(), key=lambda kv: -len(kv[1])):
        if len(hits) < max(3, 0.04 * n) or len(marks) >= 8:
            break
        box = {"t": text, **{k: mid([it[k] for _, it in hits]) for k in ("x0", "x1", "y0", "y1")}}
        if any(_of_mark(box, m) for m in marks):
            continue
        times = [t for other, hh in at.items() for t, it in hh if _of_mark(it, box)]
        if len(set(times)) >= max(6, 0.25 * n) and max(times) - min(times) >= 0.6 * (t1 - t0):
            marks.append(box)
    return marks


def _of_mark(it: dict, mark: dict) -> bool:
    """This text is the standing mark, or a piece or a misreading of it: at its spot, with its letters."""
    from difflib import SequenceMatcher

    h = max(8, mark["y1"] - mark["y0"])
    if abs((it["y0"] + it["y1"]) / 2 - (mark["y0"] + mark["y1"]) / 2) > 0.45 * h or it["x0"] < mark["x0"] - 1.2 * h or it["x1"] > mark["x1"] + 1.2 * h:
        return False
    a, b = it["t"], mark["t"]
    if a == b or a in b:
        return True
    m = SequenceMatcher(None, a, b, autojunk=False)
    return m.ratio() >= 0.6 or m.find_longest_match(0, len(a), 0, len(b)).size >= max(3, 0.6 * len(a))


def roaming_marks(frames: list[dict], H: int) -> list[dict]:
    """A maker's name that wanders over the picture (#145, 2026-12-22: "剧说AIGC" drifting through 66 minutes): the same
    short words seen many times at every height. Read into a line whenever it crossed the subtitles: that line was told
    twice, once with the name glued to it. [{t, "roams": True}]"""
    at: dict = {}
    for f in frames:
        for it in f.get("items") or []:
            t = "".join(_INK.findall(it["t"]))
            if 2 <= len(t) <= 16:
                at.setdefault(t, []).append(((it["y0"] + it["y1"]) / 2, f["time"]))
    out: list[dict] = []
    t0, t1 = min((f["time"] for f in frames), default=0), max((f["time"] for f in frames), default=0)
    for t, ys in sorted(at.items(), key=lambda kv: -len(kv[1])):
        if len(ys) < max(12, 0.004 * len(frames)):
            break
        tenths = {int(10 * y / max(1, H)) for y, _ in ys}
        when = {int(9.99 * (x - t0) / max(1e-6, t1 - t0)) for _, x in ys}   # (all through the film: a shop's sign stays with its scenes)
        # (it reads like a maker's name: a map's moving labels - Mumbai, Istanbul - can be a line of the film too)
        if len(tenths) >= 6 and len(when) >= 8 and re.search(r"[A-Za-z]{3,}|原创|出品|制作|工作室|剧场|漫剧", t) and not any(_is_roaming({"t": t}, m) for m in out):
            out.append({"t": t, "roams": True})
    return out[:4]


def _is_roaming(it: dict, mark: dict) -> bool:
    from difflib import SequenceMatcher

    t = "".join(_INK.findall(it["t"]))
    return bool(t) and (t == mark["t"] or (len(t) >= 2 and t in mark["t"]) or SequenceMatcher(None, t, mark["t"], autojunk=False).ratio() >= 0.75)


def without_marks(frames: list[dict], marks: list[dict]) -> list[dict]:
    if not marks:
        return frames
    roam = [m for m in marks if m.get("roams")]
    marks = [m for m in marks if not m.get("roams")]
    if roam:
        frames = [{**f, "items": [it for it in f.get("items") or [] if not any(_is_roaming(it, m) for m in roam)]} for f in frames]
    return [{**f, "items": [it for it in f.get("items") or [] if not any(_of_mark(it, m) for m in marks)],
             "other": [b for b in f.get("other") or [] if not any(_same_spot(b, m) for m in marks)]} for f in frames]


def _same_spot(b: dict, m: dict) -> bool:
    h = max(8, m["y1"] - m["y0"])
    return abs(b["y0"] - m["y0"]) <= 0.4 * h and abs(b["y1"] - m["y1"]) <= 0.4 * h and b["x0"] >= m["x0"] - h and b["x1"] <= m["x1"] + h


def unread_lines(frames: list[dict], segments: list[dict], W: int, every: float = OCR_EVERY) -> list[tuple[float, str]]:
    """The check on the reading itself: lines that stood in the picture like the subtitles do (centred, their size, near
    their height, half a second or more) at a time no line that was kept says them: [(time, text)]."""
    from difflib import SequenceMatcher

    if not segments:
        return []
    mid = lambda v: sorted(v)[len(v) // 2]  # noqa: E731
    h, yc = mid([s["y1"] - s["y0"] for s in segments]), mid([(s["y0"] + s["y1"]) / 2 for s in segments])
    runs: list[list] = []
    for f in sorted(frames, key=lambda f: f["time"]):
        for it in f.get("items") or []:
            t = it["t"].strip()
            if len(_INK.findall(t)) < 3 or it["s"] < 0.9 or abs((it["x0"] + it["x1"]) / 2 - W / 2) > 0.06 * W \
                    or not 0.4 * h <= it["y1"] - it["y0"] <= 1.4 * h or abs((it["y0"] + it["y1"]) / 2 - yc) > 1.5 * h:
                continue
            r = next((r for r in runs[-4:] if f["time"] - r[1] <= 2.5 * every and SequenceMatcher(None, r[2], t).ratio() >= 0.7), None)
            if r:
                r[1], r[3] = f["time"], r[3] + 1
            else:
                runs.append([f["time"], f["time"], t, 1])
    def said(a: float, b: float, t: str) -> bool:
        for s in segments:
            if s["start"] - 1 <= b and a <= s["end"] + 1:
                m = SequenceMatcher(None, t, s["text"], autojunk=False)
                if t in s["text"] or m.find_longest_match(0, len(t), 0, len(s["text"])).size >= max(2, 0.5 * len(t)) or m.ratio() >= 0.6:
                    return True
        return False
    return [(round(a, 1), t) for a, b, t, k in runs if k >= 2 and b - a >= 0.4 and not said(a, b, t)]


def find_band(frames: list[dict], W: int, H: int) -> tuple[int, int] | None:
    """(y0, y1) of the strip where the burned-in subtitles sit: text lines at one height whose WORDS keep changing
    (a channel name or watermark shows the same words in every frame, a subtitle line does not), centred across the
    picture, in more of the frames than any other such strip. None: no subtitles.
    A screen recording (a tutorial scrolling through a page of text) has changing words at every height: a strip is at
    most two lines high, and the page's lines lose to the subtitle line that shows all through the video (video #68,
    2026-12-14: one strip from top to bottom blurred the whole picture and missed the real subtitles)."""
    boxes = []
    for f in frames:
        for it in f.get("items") or []:
            h = it["y1"] - it["y0"]
            if it["s"] >= 0.8 and _INK.search(it["t"]) and 0.015 * H <= h <= 0.15 * H and it["x1"] - it["x0"] < 0.97 * W:
                boxes.append({**it, "yc": (it["y0"] + it["y1"]) / 2, "h": h, "f": f["time"]})
    if not boxes:
        return None
    groups: list[list[dict]] = []
    for b in sorted(boxes, key=lambda b: b["yc"]):
        g = groups[-1] if groups else None
        if g and b["yc"] - g[-1]["yc"] <= max(0.02 * H, 0.35 * b["h"]) and b["yc"] - g[0]["yc"] <= max(0.04 * H, 0.6 * b["h"]):
            g.append(b)
        else:
            groups.append([b])
    texts = lambda g: len({b["t"] for b in g})  # noqa: E731
    seen = lambda g: len({b["f"] for b in g})  # noqa: E731
    def mid(g):   # how far off centre its lines are: each different line counts once (a mark in a corner shows the same words all along)
        at = {}
        for b in g:
            at.setdefault(b["t"], abs((b["x0"] + b["x1"]) / 2 - W / 2))
        off = sorted(at.values())
        return off[len(off) // 2]
    good = [g for g in groups if texts(g) >= 3 and seen(g) >= 3 and mid(g) <= 0.2 * W]
    if not good:
        return None
    best = max(good, key=lambda g: (seen(g), texts(g), max(b["yc"] for b in g)))  # ties: the lower one (subtitles sit low)
    y0, y1 = min(b["y0"] for b in best), max(b["y1"] for b in best)
    line = sorted(b["h"] for b in best)[len(best) // 2]
    for g in good:  # a second line of two-line subtitles, right above or below
        if g is not best and texts(g) >= 2:
            gy0, gy1 = min(b["y0"] for b in g), max(b["y1"] for b in g)
            if 0 <= gy0 - y1 <= 0.8 * line or 0 <= y0 - gy1 <= 0.8 * line:
                y0, y1 = min(y0, gy0), max(y1, gy1)
    if y1 - y0 > 0.25 * H:   # never a strip a quarter of the picture high: that is not a subtitle line
        return None
    return int(y0), int(y1)


def _centred_lines(inside: list[list[dict]], cx: float) -> list[list[dict]]:
    """Only the subtitle's own words in each frame's strip. A subtitle line is centred across the picture, in one size
    of letters, its pieces on one baseline; a screen recording also has the page it scrolls through at that height, in
    lines that start at the left and are a little smaller (video #68, 2026-12-14: the page's lines were read into the
    subtitles). The subtitle's letter height is the usual height of the lines that sit on the centre."""
    on = [it for its in inside for it in its if abs((it["x0"] + it["x1"]) / 2 - cx) <= 0.06 * 2 * cx]
    if not on:
        return inside
    hs = sorted(it["y1"] - it["y0"] for it in on)[len(on) // 2]
    fits = lambda it: 0.8 * hs <= it["y1"] - it["y0"] <= 1.35 * hs  # noqa: E731  (letters that pop in grow and shrink)
    out = []
    for its in inside:
        keep = [it for it in its if fits(it) and it["x0"] - 0.5 * hs <= cx <= it["x1"] + 0.5 * hs]
        more = True
        while more:   # the rest of a line split into pieces: same size, same baseline, close beside a kept piece
            more = False
            for it in its:
                if it in keep or not fits(it):
                    continue
                yc = (it["y0"] + it["y1"]) / 2
                if any(abs(yc - (k["y0"] + k["y1"]) / 2) <= 0.3 * hs and max(it["x0"] - k["x1"], k["x0"] - it["x1"]) <= 1.5 * hs for k in keep):
                    keep.append(it)
                    more = True
        out.append(keep)
    return out


def hardsub_segments(frames: list[dict], band: tuple[int, int], every: float = OCR_EVERY, cx: float | None = None) -> list[dict]:
    """The subtitle lines read in the strip, frame by frame -> [{start, end, text, x0, x1, y0, y1}]: one per line as it showed.
    A frame the OCR missed inside a line does not cut it in two; a lone low-confidence blip is dropped."""
    from collections import Counter
    from difflib import SequenceMatcher

    y0, y1 = band
    line = max(8, y1 - y0)
    inside = [[it for it in f.get("items") or [] if y0 - 0.4 * line <= (it["y0"] + it["y1"]) / 2 <= y1 + 0.4 * line]
              for f in sorted(frames, key=lambda f: f["time"])]
    if cx is not None:
        inside = _centred_lines(inside, cx)
    per = []
    for f, its in zip(sorted(frames, key=lambda f: f["time"]), inside):
        its.sort(key=lambda it: (round((it["y0"] + it["y1"]) / 2 / max(8, 0.8 * (it["y1"] - it["y0"]))), it["x0"]))
        text = "".join(it["t"] for it in its) if all(not re.search(r"[A-Za-zЀ-ӿ]", it["t"]) for it in its) else " ".join(it["t"] for it in its)
        per.append({"time": f["time"], "text": text.strip(), "score": max((it["s"] for it in its), default=0),
                    "x0": min((it["x0"] for it in its), default=0), "x1": max((it["x1"] for it in its), default=0),
                    "y0": min((it["y0"] for it in its), default=y0), "y1": max((it["y1"] for it in its), default=y1)})
    same = lambda a, b: a == b or SequenceMatcher(None, a, b).ratio() >= 0.7  # noqa: E731
    runs: list[dict] = []
    for p in per:
        if not p["text"]:
            continue
        r = runs[-1] if runs else None
        if r and same(r["last"], p["text"]) and p["time"] - r["t1"] <= 2.5 * every:
            r.update(t1=p["time"], last=p["text"], x0=min(r["x0"], p["x0"]), x1=max(r["x1"], p["x1"]), score=max(r["score"], p["score"]),
                     y0=min(r["y0"], p["y0"]), y1=max(r["y1"], p["y1"]))
            r["seen"].append(p["text"])
        else:
            runs.append({"t0": p["time"], "t1": p["time"], "last": p["text"], "seen": [p["text"]], "x0": p["x0"], "x1": p["x1"], "score": p["score"],
                         "y0": p["y0"], "y1": p["y1"]})
    out = []
    for r in runs:
        if r["score"] < 0.85 or (len(r["seen"]) < 2 and r["score"] < 0.95):
            continue
        text = Counter(r["seen"]).most_common(1)[0][0]
        out.append({"start": round(max(0.0, r["t0"] - every / 2), 2), "end": round(r["t1"] + every / 2, 2), "text": text, "x0": r["x0"], "x1": r["x1"],
                    "y0": round(r["y0"]), "y1": round(r["y1"])})
    for a, b in zip(out, out[1:]):  # never overlapping
        if a["end"] > b["start"]:
            a["end"] = b["start"]
    return widen(out, frames)


def widen(segments: list[dict], frames: list[dict], share: float = 0.4) -> list[dict]:
    """Each line's box grown over a second line of text the OCR saw but could not read, stacked right above or under
    it and centred with it (a Korean or Thai line under the Chinese one): it is part of the subtitle and is covered
    too. Kept only when it shows in at least 40% of the line's frames (not a sign passing in the background)."""
    for sg in segments:
        h = max(8, sg["y1"] - sg["y0"])
        cx = (sg["x0"] + sg["x1"]) / 2
        seen = [f for f in frames if sg["start"] <= f["time"] <= sg["end"]]
        hits = []
        for f in seen:
            got = []
            for b in (f.get("other") or []) + (f.get("items") or []):
                bh = b["y1"] - b["y0"]
                if min(b["y1"], sg["y1"]) - max(b["y0"], sg["y0"]) > 0.3 * max(bh, 1):
                    continue   # the line itself (or text on the same row)
                gap = max(b["y0"] - sg["y1"], sg["y0"] - b["y1"])
                bcx = (b["x0"] + b["x1"]) / 2
                if 0.5 * h <= bh <= 1.6 * h and gap <= 0.8 * h and abs(bcx - cx) <= max(sg["x1"] - sg["x0"], b["x1"] - b["x0"]) / 2 + h:
                    got.append(b)
            if got:
                hits.append(got)
        if seen and len(hits) >= max(1, share * len(seen)):
            every = [b for got in hits for b in got]
            sg.update(x0=min(sg["x0"], min(b["x0"] for b in every)), x1=max(sg["x1"], max(b["x1"] for b in every)),
                      y0=min(sg["y0"], min(b["y0"] for b in every)), y1=max(sg["y1"], max(b["y1"] for b in every)))
    return segments


_OCR_SCRIPT = """$ErrorActionPreference = 'Stop'
$py = Join-Path $PWD '..\\..\\engines\\vietsub\\.venv\\Scripts\\python.exe'
if (-not (Test-Path $py)) { Write-Output 'ERROR chua cai bo doc phu de'; exit 3 }
& $py -c "import onnxruntime as o; raise SystemExit(0 if 'DmlExecutionProvider' in o.get_available_providers() else 1)"
if ($LASTEXITCODE -ne 0) { & uv pip uninstall --python $py onnxruntime; & uv pip install --python $py onnxruntime-directml }
Get-ChildItem -File | Where-Object { $_.Name -match '^[0-9a-f]{16}\\.' -and $_.Name -ne '%VIDEO%' -and $_.LastWriteTime -lt (Get-Date).AddDays(-1) } | Remove-Item -ErrorAction SilentlyContinue
$job = Get-Content -Raw -Encoding UTF8 %JOB% | ConvertFrom-Json
$job | Add-Member -Force parts ([Math]::Max(2, [Math]::Min(6, [int]([Environment]::ProcessorCount / 4))))
$job | Add-Member -Force threads 3
$job | Add-Member -Force gpu $true
$job | Add-Member -Force video (Join-Path $PWD '%VIDEO%')
$job | Add-Member -Force result (Join-Path $PWD '%RESULT%')
[IO.File]::WriteAllText((Join-Path $PWD '%JOB%'), ($job | ConvertTo-Json -Depth 6 -Compress))
& $py -u vietsub_worker.py '%JOB%'
$code = $LASTEXITCODE
Remove-Item -ErrorAction SilentlyContinue '%JOB%'
exit $code
"""


def _ocr(job: dict, work: Path, tick=lambda n: None, peer: str = "", log=print) -> dict:
    """The words in the picture read by this machine, or by another of the owner's (`peer`: the machine the channel's
    voice step runs on - the owner, 2026-12-22: a film of an hour and more, all of it on the 4090). It is a command of
    the lender's (app/peerjob.py "cmd") with this machine's own reader sent along: both read the same way, whatever
    version the lender's app is. Not possible there: read here, said."""
    if not peer:
        return _worker(job, work, tick)
    from .. import gpu_remote, peerjob

    try:
        box = peerjob.box(peerjob.find(peer)["name"], "cmd")
        video = Path(job["video"])
        ref = box.blob(video)
        tag = ref["blob"][:16]
        jf = work / "ocr_peer_job.json"
        jf.parent.mkdir(parents=True, exist_ok=True)
        jf.write_text(json.dumps({k: v for k, v in job.items() if k != "video"}), encoding="utf-8")
        names = {"%JOB%": f"job_{tag}.json", "%VIDEO%": f"{tag}{video.suffix}", "%RESULT%": f"result_{tag}.json"}
        script = _OCR_SCRIPT
        for a, b in names.items():
            script = script.replace(a, b)
        jid = box.submit("cmd", {"script": script, "shell": "powershell", "folder": "vietsub_ocr", "timeout": 5 * 3600, "fetch": [names["%RESULT%"]],
                                 "files": [{"name": names["%VIDEO%"], **ref}, {"name": names["%JOB%"], **box.blob(jf)},
                                           {"name": "vietsub_worker.py", **box.blob(config.ENGINE_WORKERS / "vietsub_worker.py")}]})
        seen = {"at": 0.0, "n": 0}

        def on(j: dict) -> None:
            tick(seen["n"])   # (raises when the video is cancelled)
            if j.get("status") != "running" or time.time() - seen["at"] < 8:
                return
            seen["at"] = time.time()
            try:
                txt = box.fetch(jid, "log.txt", work / "ocr_peer_log.txt").read_text(encoding="utf-8", errors="replace")
            except gpu_remote.GpuError:
                return
            done = re.findall(r"^DONE (\d+)", txt, re.M)
            seen["n"] = int(done[-1]) if done else seen["n"]
        try:
            j = box.wait(jid, on_progress=on, timeout=5 * 3600)
            if (j.get("result") or {}).get("code") != 0:
                raise gpu_remote.GpuError(" | ".join((j.get("result") or {}).get("tail") or [])[-400:] or "không rõ")
            got = json.loads(box.fetch(jid, names["%RESULT%"], work / "result_ocr.json").read_text(encoding="utf-8"))
        finally:
            box.drop(jid)
        if got.get("frames"):
            # what this reading was of, as a reading done here leaves it: privacy.py takes it instead of reading again
            (work / "job_ocr.json").write_text(json.dumps({**job, "result": str(work / "result_ocr.json")}, ensure_ascii=False), encoding="utf-8")
            return got
        log(f"Máy {peer} không đọc được khung hình nào: đọc trên máy này.")
    except (peerjob.PeerError, gpu_remote.GpuError, OSError, ValueError) as e:
        log(f"Đọc phụ đề trên máy {peer} không được ({str(e)[:240]}): đọc trên máy này.")
    return _worker(job, work, tick)


def second_lines(video: Path, segs: list[dict], band: tuple[int, int], W: int, H: int, work: Path, marks: list[dict] | None = None, peer: str = "", log=print) -> list[dict]:
    """A second subtitle line in another script (Korean under the Chinese, #71) is found only on a close-up of the
    strip: on the whole frame the text finder misses it. One frame per line, read on the strip, grows the boxes."""
    line = max(8, band[1] - band[0])
    crop = [0, max(0, int(band[0] - line)), W, min(H, int(band[1] + line))]
    times = sorted({round(s["start"] + (s["end"] - s["start"]) * q, 3) for s in segs for q in (0.25, 0.5, 0.75)})
    try:
        res = _ocr({"mode": "ocr", "video": str(video), "times": times, "crop": crop, "close": True}, work / "strip", peer=peer, log=log)
    except VietsubError:
        return segs
    return widen(segs, without_marks(res["frames"], marks or []), share=0.3)   # seen in 1 of its 3 frames: the finder misses it every other time


def cover_box(segments: list[dict], band: tuple[int, int], W: int, H: int) -> list[int]:
    """[x0, y0, x1, y1] the blur covers: every line's width and the strip's height, with a margin."""
    y0, y1 = band
    line = max(8, y1 - y0)
    pad_x, pad_y = max(10, int(0.9 * line)), max(5, int(0.5 * line))  # room for the soft edge (cover_mask) outside the letters
    x0 = min(s["x0"] for s in segments) - pad_x
    x1 = max(s["x1"] for s in segments) + pad_x
    return [max(0, x0), max(0, y0 - pad_y), min(W, x1), min(H, y1 + pad_y)]


HARDSUB_MIN_SHARE = 0.35  # text on screen for less of the video than this: listen too before trusting it


def _span(segments: list[dict]) -> float:
    return sum(max(0.0, float(s["end"]) - float(s["start"])) for s in segments)


def doubt_hardsub(segments: list[dict], dur: float) -> bool:
    """Text read off the picture that is on screen for only a small part of the video may not be subtitles at all
    (#77, 2026-12-15: a spreadsheet in a screen recording read as 56 'lines', 37 s of 258 s, the speech never heard)."""
    return dur > 0 and _span(segments) < dur * HARDSUB_MIN_SHARE


def prefer_speech(ocr: list[dict], speech: list[dict]) -> bool:
    """Speech heard for far longer than the text on screen, and saying something else: the text was not the subtitles -
    use the speech. Text that says what is heard at that moment IS the subtitles, however little of the film is talked
    through (#130, 2026-12-22: an episode with 25 lines; the hearing held one word for 74 s and so looked longer, and the
    translation went over the Chinese lines, late and wrong)."""
    return _span(speech) > 2 * _span(ocr) and agree(ocr, speech) < 0.5


def _alike(a: str, b: str) -> bool:
    from difflib import SequenceMatcher

    a, b = "".join(_INK.findall(a)), "".join(_INK.findall(b))
    if not a or not b:
        return False
    return SequenceMatcher(None, a, b, autojunk=False).find_longest_match(0, len(a), 0, len(b)).size >= max(2, 0.4 * min(len(a), len(b)))


def agree(ocr: list[dict], speech: list[dict]) -> float:
    """The share of the picture's lines that are heard at the same moment (2 s either way)."""
    said = [any(s["start"] - 2 <= o["end"] and o["start"] <= s["end"] + 2 and _alike(o["text"], s["text"]) for s in speech) for o in ocr]
    return sum(said) / len(said) if said else 0.0


def with_heard(ocr: list[dict], speech: list[dict]) -> list[dict]:
    """The picture's lines plus the ones only heard, where the picture shows none: spoken at a speaker's pace (a word
    held for a minute is the recogniser lost in music), and not a line the picture shows a moment before or after."""
    more = []
    for s in speech:
        n, secs = len(_INK.findall(s["text"])), float(s["end"]) - float(s["start"])
        if n < 2 or secs <= 0 or not 1.5 <= n / secs <= 16 or secs > 12:
            continue
        if any(s["start"] < o["end"] + 0.1 and o["start"] < s["end"] + 0.1 for o in ocr) \
                or any(abs(o["start"] - s["start"]) < 4 and _alike(o["text"], s["text"]) for o in ocr):
            continue
        more.append({"start": s["start"], "end": s["end"], "text": s["text"]})
    return sorted([*ocr, *more], key=lambda s: s["start"])


def read_hardsub(video: Path, work: Path, tick=lambda n: None, peer: str = "", log=print) -> dict | None:
    """Subtitles burned into the source picture -> {"segments", "box", "size"}; None when it has none."""
    W, H, dur = probe(video)
    if dur <= 0:
        return None
    k = max(24, min(60, int(dur / 2)))
    try:
        first = _worker({"mode": "ocr", "video": str(video), "times": [dur * (i + 0.5) / k for i in range(k)]}, work, lambda n: tick(n * 0.15))
    except VietsubError as e:
        if "rapidocr" in str(e).lower() or "cv2" in str(e).lower():
            raise VietsubError("Chưa cài bộ đọc chữ trên hình (RapidOCR). Vào trang Hệ thống, mục Kênh sub video, bấm Cài lại.") from e
        raise
    band = find_band(without_marks(first["frames"], standing_marks(first["frames"])), W, H)
    if not band:
        return None
    # the whole frame, not just the strip: on a cut-out strip the text finder misses short lines ("嘘", "T^T"),
    # and it is hardly faster (measured on a 960x720 Douyin video, 2026-12-14); the strip is picked out afterwards
    full = _ocr({"mode": "ocr", "video": str(video), "every": OCR_EVERY}, work, lambda n: tick(15 + n * 0.85), peer, log)
    marks = [*standing_marks(full["frames"]), *roaming_marks(full["frames"], H)]
    frames = without_marks(full["frames"], marks)
    if any(not m.get("roams") and min(m["y1"], band[1]) - max(m["y0"], band[0]) > 0.5 * (m["y1"] - m["y0"]) for m in marks):
        band = find_band(frames, W, H) or band   # (the few frames of the first pass had taken a mark for the subtitles)
    segs = hardsub_segments(frames, band, cx=W / 2)
    if len(segs) < 2:
        return None
    left = unread_lines(frames, segs, W)
    second_lines(video, segs, band, W, H, work, marks, peer, log)
    return {"segments": segs, "box": cover_box(segs, band, W, H), "size": [W, H], "band": list(band),
            **({"marks": marks} if marks else {}), **({"unread": left} if len(left) > max(8, 0.08 * len(segs)) else {})}


def cover_times(segments: list[dict], evs: list[tuple[float, float, str]], gap: float = 1.0) -> list[tuple[float, float]]:
    """When the blur shows: while a source line OR its translation is on screen, short gaps bridged (no flicker)."""
    spans = sorted([(float(s["start"]), float(s["end"])) for s in segments] + [(a, b) for a, b, _ in evs])
    out: list[list[float]] = []
    for a, b in spans:
        if out and a - out[-1][1] <= gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(round(a, 2), round(b, 2)) for a, b in out]


def clear_time(segments: list[dict], at: float, dur: float) -> float:
    """A moment near `at` with no source subtitle on screen (for the thumbnail frame)."""
    busy = lambda t: any(float(s["start"]) - 0.1 <= t <= float(s["end"]) + 0.1 for s in segments)  # noqa: E731
    if not busy(at):
        return at
    for d in [x * 0.25 for x in range(1, int(dur * 4) + 1)]:
        for t in (at + d, at - d):
            if 0 < t < dur and not busy(t):
                return t
    return at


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


def translate(segments: list[dict], source: dict, lang: str, log=print, tick=lambda n: None, budget: list[int] | None = None, emoji: bool = False) -> list[str]:
    """One translated subtitle per source segment, in order. Batches keep earlier lines as context. `budget`: for a
    dubbed video, the most characters each line may have so that it can be SPOKEN in its time."""
    name = TARGETS[lang][1]
    system = (
        f"You translate video subtitles into natural, native {name} for viewers who do not understand the original. "
        "You get numbered subtitle lines in order, with their times. Translate the MEANING, the way a good human "
        "subtitler would: short, spoken, easy to read in the time shown - one line of about 40 characters where "
        f"possible, two at most. Keep names, numbers and units exact; write names of people and places the way {name} "
        "media writes them; keep a term consistent once you have chosen it. A short form or loanword the original's viewers use "
        f"but {name} viewers do not becomes the word {name} viewers actually use for that thing (Chinese \"PPT\" for a slide deck "
        "is \"slide\" in Vietnamese, not \"PPT\"). Speech recognition makes mistakes: when a "
        "line is garbled, use the lines around it to give what was most likely said, and never invent content. "
        "Translate SENTENCE BY SENTENCE, not line by line: the original often splits one sentence over two or three short "
        "lines, and translating each piece alone reads choppy and is hard to follow. When lines belong to one sentence (or "
        f"one breath of speech), write the whole thought once, in natural {name} word order, on the FIRST of those lines, and "
        f"put \"{CONT}\" (a lone plus sign) on each line it also covers; it stays on screen through all of them. Break where a "
        "speaker would pause: a written line is one sentence or a natural part of one, readable in two short rows at most - "
        "a long sentence is split at a natural pause into two written lines, never mid-phrase. A line that is a complete "
        "thought on its own stays its own line. "
        "Return exactly one item per input line with the same number `i`; an empty string only for noise that is not speech."
    ) + (" These lines are also SPOKEN as a voice-over in the same time as the original: each line shows its limit "
         "(max N chars) - stay within it, saying the gist naturally rather than every word; never cut a line off mid-thought. "
         "Lines joined with \"+\" are spoken as one: their limits add up. "
         "Write every word the way it is SAID: no shortened forms a listener would hear as letters (\"hệ điều hành\", never "
         "\"HĐH\"; \"thương mại điện tử\", never \"TMĐT\"; \"khoảng\", never \"kh.\") - only names that are themselves "
         "spoken as letters stay (AI, MCP, LLM, USB)." if budget else "") + (
        " The channel decorates its subtitles: when a line carries a clear feeling or action (crying, laughing, hushing, "
        "eating, love, surprise, sleep...), end it with ONE emoji that fits it exactly (😭, 😂, 🤫, 🍖, 💕, 😳, 💤...); "
        "plain lines get none - at most about half the lines. Never put an emoji inside a word or at the start." if emoji and not budget else "")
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
        # words came back as nothing (#145, 2026-12-22: 2 lines of 1,692 stood on screen with no translation): asked
        # once more, on their own, with the lines around them
        blank = [i for i in range(a, a + len(block)) if not out[i] and len(_INK.findall(segments[i]["text"])) >= 2]
        if blank:
            near = sorted({j for i in blank for j in range(max(0, i - 3), min(len(segments), i + 3))})
            res = llm.ask(system, "These lines were left without a translation. Each is spoken in the film: write it, or \"" + CONT + "\" only when the line right "
                          "before it already says it.\n\nAROUND THEM\n" + "\n".join(f"{j} {segments[j]['text']} => {out.get(j, '')}" for j in near)
                          + "\n\nTRANSLATE THESE LINES\n" + "\n".join(f"{i}{f' [max {budget[i]} chars]' if budget else ''} {segments[i]['text']}" for i in blank),
                          TRANSLATE_SCHEMA, max_tokens=4000)
            for item in res.get("lines") or []:
                if str(item.get("i")).isdigit() and int(item["i"]) in blank:
                    out[int(item["i"])] = str(item.get("t") or item.get("vi") or "").strip()
        tick(min(100, int(100 * (a + len(block)) / len(segments))))
    return tidy([out.get(i, "") for i in range(len(segments))])


CONT = "+"   # a translated line that is the line before it going on: one sentence over several source lines


def tidy(lines: list[str]) -> list[str]:
    """A "+" with no written line before it (the first, after noise, after a cut) is noise; a written line that is
    only a "+"-like mark of the model's is kept as it is."""
    out: list[str] = []
    for t in lines:
        t = str(t or "").strip()
        if t == CONT and not (out and out[-1]):
            t = ""
        out.append(t)
    return out


def groups(lines: list[str]) -> list[tuple[int, int]]:
    """(first, last) source line of each written line: a line and the "+" lines after it."""
    out: list[tuple[int, int]] = []
    for k, t in enumerate(tidy(lines)):
        if t == CONT:
            out[-1] = (out[-1][0], k)
        elif t:
            out.append((k, k))
    return out


def write_meta(lines: list[str], source: dict, ch: dict) -> dict:
    """The packaging of a translated video, with the words its viewers search by (app/seo.py)."""
    from .. import seo

    code = target(ch["config"])
    return seo.polish(_write_meta(lines, source, ch), ch, " ".join(x for x in lines if x and x != CONT), "zh" if code.startswith("zh") else code)


def _write_meta(lines: list[str], source: dict, ch: dict) -> dict:
    """Title, summary, tags and thumbnail text for the translated video, in the subtitle language."""
    name = TARGETS[target(ch["config"])][1]
    sample = " ".join(x for x in lines if x and x != CONT)[:6000]
    return llm.ask(
        f"You package a foreign video that the YouTube channel \"{ch['name']}\" republishes with {name} subtitles. "
        f"Everything you write is in natural {name}. `title`: 30-50 characters (60 at most), the hook in the first "
        "words, one concrete detail from the video, honest about what is shown; do not add a subtitle tag in brackets (it is "
        "added automatically). `title_options`: 4 other candidates. `summary`: ONE short, warm line (at most "
        "120 characters) in the tone of the channel that makes someone want to watch, as a fan would write it: not a "
        "report of the plot, no tool or maker names, no links, no hashtags. Episodes (one subtitle channel carries many kinds "
        "of video): only when the original title marks an episode or part (第3集, 第三集, EP3, Tập 3, Part 3, (3)...) or "
        "the video is plainly one part of a series, end the title with \" - Tập N\" using the original's own number; "
        "otherwise no episode or part number anywhere, in the title or the summary. A SEASON is not an episode (#143, "
        "第一季 with 合集 went up as 'Tập 1'): 第N季 / Season N ends the title with \" - Mùa N\", and a whole season or story in "
        "one video (合集, 全集, 完整版, or a season's title on one long film) adds \" (Trọn bộ)\". Write Tập, Mùa and Trọn bộ as "
        f"{name} viewers say them. The owner's title rules below, "
        "if any, come first. `tags`: 10-15 search phrases without '#'. "
        "`hashtags`: exactly 3 without '#'. `thumbnail_lines`: a hook of 2-5 words over 1-2 lines that does not repeat "
        "the title; `thumbnail_highlight`: the word in it that carries the punch. Three "
        f"short fixed labels, also in {name}: `source_label` (the word for 'Source'), `original_label` (for 'Original "
        "video'), `rights_note` (one sentence: subtitles made by this channel; all rights to the original video belong "
        "to its creator).",
        f"Original title: {source.get('title', '')}\nOriginal channel: {source.get('uploader', '')} ({source.get('platform', '')})\n"
        + (f"Channel niche: {ch['config']['niche']}\n" if ch["config"].get("niche") else "")
        + (f"The owner's rules for titles (follow them exactly; they come before the rules above): {ch['config']['title_rules']}\n" if str(ch["config"].get("title_rules") or "").strip() else "")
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
HOLD = 1.0   # seconds: a gap this short between two lines keeps the line (and its cover) up until the next one


def events(segments: list[dict], lines: list[str]) -> list[tuple[float, float, str]]:
    """(start, end, text) for every translated line; a line stays up long enough to be read."""
    out = []
    lines = list(lines)[: len(segments)]
    for k, last in groups(lines):   # a sentence over several source lines stays up through all of them
        seg, text = segments[k], re.sub(r"\s+", " ", lines[k]).strip()
        end = max(float(segments[last]["end"]), float(seg["start"]) + min(6.0, max(1.2, len(text) / 16)))
        if last + 1 < len(segments):  # never still on screen when the next line starts
            nxt = float(segments[last + 1]["start"])
            if nxt - end <= HOLD:   # a short gap is bridged (no flicker), as the cover over the source line is
                end = nxt - 0.04
            end = max(float(seg["start"]) + 0.1, min(end, nxt - 0.04))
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


def _cjk_font() -> str:
    return "Microsoft YaHei" if config.IS_WINDOWS else "Noto Sans CJK SC"


def _credit_text(line: str) -> str:
    """The credit line for the ASS file: Chinese / Japanese / Korean names (a Douyin author) in a font that has them,
    the rest in the subtitle font."""
    safe = line.replace("{", "(").replace("}", ")")
    return re.sub(r"([぀-ヿ㐀-鿿가-힯＀-￯]+)", lambda m: f"{{\\fn{_cjk_font()}}}{m.group(1)}{{\\fn}}", safe)


def line_boxes(cover: dict) -> list[tuple[float, float, list[int]]]:   # noqa: C901
    """(from, to, [x0, y0, x1, y1]) of each source line's own blur: the size of that line's letters with a small margin,
    shown while it is on screen and held over a short gap to the next line (no flicker). One fixed box for the whole video
    was as wide as the widest line ever read and as tall as the strip, a big grey band under a five-letter line (#70,
    2026-12-14: "hơi to và xấu"). Lines read before the line heights were kept (no y0/y1) take the strip's height."""
    W, H = cover["size"]
    band = cover.get("band") or [cover["box"][1], cover["box"][3]]
    segs = sorted(cover.get("segments") or [], key=lambda s: float(s["start"]))
    out = []
    for k, sg in enumerate(segs):
        y0, y1 = (sg["y0"], sg["y1"]) if "y0" in sg else band
        hl = max(8, y1 - y0)
        px, py = max(8, int(0.55 * hl)), max(5, int(0.32 * hl))
        a, b = float(sg["start"]), float(sg["end"])
        nxt = float(segs[k + 1]["start"]) if k + 1 < len(segs) else None
        if nxt is not None and nxt - b <= HOLD:
            b = nxt
        box = [int(sg["x0"]) - px, int(y0) - py, int(sg["x1"]) + px, int(y1) + py]
        over = cover.get("over")   # the translation laid on top: the plate covers it too (a solid plate)
        if over:
            size, cx, cy = over["size"], over["cx"], over["cy"]
            on = [(eb, t) for ea, eb, t in over["evs"] if ea < b and eb > a]
            texts = [t for _, t in on]
            if cover.get("only_text"):
                if not on:
                    continue   # no translation over this line: nothing to put a plate under
                rows = max(texts, key=len).replace("\\N", "\n").split("\n")
                tw = max(len(r) for r in rows) * size * 0.56 + size * 1.1
                th = len(rows) * size * 1.22 + size * 0.5
                b = max(eb for eb, _ in on)   # the plate goes with its line, not a frame later
                box = [int(cx - tw / 2), int(cy - th / 2), int(cx + tw / 2), int(cy + th / 2)]
                out.append((a, b, [max(0, box[0]), max(0, box[1]), min(W, box[2]), min(H, box[3])]))
                continue
            if on:   # the plate stays as long as its translation does: a line read longer than the source line
                # showed was left bare on the picture after the box went (#70, 2026-12-14)
                b = max(b, min(max(eb for eb, _ in on), nxt if nxt is not None else 1e9))
                rows = max(texts, key=len).replace("\\N", "\n").split("\n")
                tw = max(len(r) for r in rows) * size * 0.56 + size * 1.1
                th = len(rows) * size * 1.22 + size * 0.5
                box = [min(box[0], int(cx - tw / 2)), min(box[1], int(cy - th / 2)), max(box[2], int(cx + tw / 2)), max(box[3], int(cy + th / 2))]
        out.append((a, b, [max(0, box[0]), max(0, box[1]), min(W, box[2]), min(H, box[3])]))
    return out


def line_region(cover: dict) -> list[int]:
    """The part of the picture any line's blur can touch: blurred once, each line's box shown out of it."""
    boxes = [b for _, _, b in line_boxes(cover)] or [cover["box"]]
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    return [x0 // 2 * 2, y0 // 2 * 2, x0 // 2 * 2 + (x1 - x0 // 2 * 2) // 2 * 2, y0 // 2 * 2 + (y1 - y0 // 2 * 2) // 2 * 2]


def line_masks(cover: dict, folder: Path, dur: float) -> Path:
    """The moving shape of the blur: one picture per line (its own soft rounded box inside line_region), an empty one
    between lines -> folder/list.txt, an FFmpeg concat list like sub_pictures'."""
    import shutil

    from PIL import Image, ImageDraw, ImageFilter

    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    rx0, ry0, rx1, ry1 = line_region(cover)
    cw, ch = rx1 - rx0, ry1 - ry0
    Image.new("L", (cw, ch), 0).save(folder / "blank.png")
    rows, t = [], 0.0
    for n, (a, b, (x0, y0, x1, y1)) in enumerate(line_boxes(cover)):
        a, b = max(a, t), max(b, t)
        if a - t > 0.001:
            rows.append(("blank.png", a - t))
        plate = bool(cover.get("plate"))   # a solid plate: crisp, slightly rounded corners; a blur: a soft pill
        f = max(1, int((y1 - y0) * 0.03)) if plate else max(3, int((y1 - y0) * 0.18))
        m = Image.new("L", (cw, ch), 0)
        ImageDraw.Draw(m).rounded_rectangle([x0 - rx0 + f, y0 - ry0 + f, x1 - rx0 - f, y1 - ry0 - f],
                                            radius=max(2, int((y1 - y0) * 0.22) if plate else (y1 - y0 - 2 * f) // 2), fill=255)
        name = f"m{n:04d}.png"
        m.filter(ImageFilter.GaussianBlur(f / 2)).save(folder / name)
        if b - a > 0.001:
            rows.append((name, b - a))
        t = b
    rows.append(("blank.png", max(0.04, dur + 1 - t)))
    (folder / "list.txt").write_text("".join(f"file '{f}'\nduration {d:.3f}\n" for f, d in rows) + f"file '{rows[-1][0]}'\n", encoding="utf-8")
    return folder / "list.txt"


def lines_filter(cover: dict, w: int, h: int, mask_input: int) -> str:
    """FFmpeg filter graph [0:v] -> [v]: each source line hidden in its own box while it shows (the moving mask, input
    `mask_input`) - a solid plate (cover["plate"], a colour: the owner, 2026-12-14, "nền hẳn thay vì opacity") or the
    picture blurred and darkened - then scaled to the output size; the caller adds the subtitles after it."""
    x0, y0, x1, y1 = line_region(cover)
    cw, ch = x1 - x0, y1 - y0
    if cover.get("plate"):
        colour = "0x" + cover["plate"].lstrip("#")
        return (f"[0:v]null[base];color=c={colour}:s={cw}x{ch},format=yuva420p[b0];[{mask_input}:v]format=gray,scale={cw}:{ch}[m];"
                f"[b0][m]alphamerge[blur];[base][blur]overlay={x0}:{y0}:shortest=0:eof_action=pass,scale={w}:{h}")
    hs = sorted(b[3] - b[1] for _, _, b in line_boxes(cover))
    r = max(4, min(20, int(hs[len(hs) // 2] * 0.45) if hs else 12, ch // 2 - 1, cw // 2 - 1))
    cr = max(1, min(r // 2, ch // 4 - 1))
    return (f"[0:v]split=2[base][strip];[strip]crop={cw}:{ch}:{x0}:{y0},boxblur=luma_radius={r}:luma_power=3:chroma_radius={cr}:chroma_power=2,"
            f"eq=brightness=-0.10,format=yuva420p[b0];[{mask_input}:v]format=gray,scale={cw}:{ch}[m];[b0][m]alphamerge[blur];"
            f"[base][blur]overlay={x0}:{y0}:eof_action=pass,scale={w}:{h}")


SHORT_SAFE_BOTTOM = 0.78   # below this share of a vertical picture YouTube / Facebook draw their own text and buttons


def under_spot(cover: dict, w: int, h: int, sw: int, sh: int, size: int) -> dict:
    """subtitle_pos + subtitle_anchor for a translation under the source's usual line (output pixels); over it when two
    rows of text would not fit below."""
    segs = [s for s in cover.get("segments") or [] if "y0" in s] or [{"x0": cover["box"][0], "x1": cover["box"][2], "y0": cover["box"][1], "y1": cover["box"][3]}]
    med = lambda v: sorted(v)[len(v) // 2]  # noqa: E731
    cx = med([(s["x0"] + s["x1"]) / 2 for s in segs]) * w / sw
    top, bottom = med([s["y0"] for s in segs]) * h / sh, med([s["y1"] for s in segs]) * h / sh
    gap = max(4, int(size * 0.25))
    # a vertical video is watched as a Short: its title, channel name and buttons cover the bottom fifth of the picture
    # (Sử Vui #87, 2026-12-15: the line under the source's sat there, unseen on a phone), so it goes over the line instead
    floor = h * (SHORT_SAFE_BOTTOM if h > w else 0.985)
    if bottom + gap + 2.5 * size <= floor:
        return {"subtitle_pos": (round(cx), round(bottom + gap)), "subtitle_anchor": "top"}
    return {"subtitle_pos": (round(cx), round(top - gap)), "subtitle_anchor": "bottom"}


def source_colour(video: Path, cover: dict, samples: int = 6) -> str:
    """The colour of the source's own subtitle letters, '#rrggbb' ('' when it cannot be told): in a few lines' boxes,
    the colour much more common inside the box than in a ring round it (the picture behind)."""
    import numpy as np

    W, H = cover["size"]
    segs = [s for s in cover.get("segments") or [] if "y0" in s and s["end"] - s["start"] > 0.3]
    if not segs:
        return ""
    pick = [segs[int(i * len(segs) / min(samples, len(segs)))] for i in range(min(samples, len(segs)))]
    inside, ring, cnt, sums = np.zeros(4096), np.zeros(4096), np.zeros(4096), np.zeros((4096, 3))
    for sg in pick:
        hl = max(8, sg["y1"] - sg["y0"])
        x0, y0, x1, y1 = max(0, sg["x0"]), max(0, sg["y0"]), min(W, sg["x1"]), min(H, sg["y1"])
        X0, Y0, X1, Y1 = max(0, x0 - hl), max(0, y0 - hl // 2), min(W, x1 + hl), min(H, y1 + hl // 2)
        X1, Y1 = X0 + (X1 - X0) // 2 * 2, Y0 + (Y1 - Y0) // 2 * 2   # FFmpeg crops yuv pictures to even sizes
        if x1 <= x0 or y1 <= y0:
            continue
        p = subprocess.run([config.find_tool("ffmpeg"), "-v", "error", "-ss", f"{(sg['start'] + sg['end']) / 2:.2f}", "-i", str(video), "-frames:v", "1",
                            "-vf", f"crop={X1 - X0}:{Y1 - Y0}:{X0}:{Y0}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
        img = np.frombuffer(p.stdout, dtype=np.uint8)
        if p.returncode != 0 or img.size != (X1 - X0) * (Y1 - Y0) * 3:
            continue
        img = img.reshape(Y1 - Y0, X1 - X0, 3).astype(int)
        mask = np.zeros(img.shape[:2], bool)
        mask[y0 - Y0: y1 - Y0, x0 - X0: x1 - X0] = True
        q = (img[..., 0] // 16) * 256 + (img[..., 1] // 16) * 16 + img[..., 2] // 16
        inside += np.bincount(q[mask], minlength=4096) / max(1, mask.sum())
        ring += np.bincount(q[~mask], minlength=4096) / max(1, (~mask).sum())
        cnt += np.bincount(q[mask], minlength=4096)
        np.add.at(sums, q[mask], img[mask])
    score = inside - 1.5 * ring
    top = float(score.max())
    if top <= 0.02:
        return ""
    # letters are a fill inside a dark outline: of the colours that stand out, the fill is the light one (#75: the
    # black outline stood out most and the white letters were taken for black)
    near = [k for k in np.flatnonzero(score >= 0.35 * top) if cnt[k]]
    best = max(near, key=lambda k: (sums[k] / cnt[k]).sum())
    r, g, b = (sums[best] / cnt[best]).round().astype(int)
    return f"#{r:02x}{g:02x}{b:02x}"


def sub_spot(cover: dict) -> tuple[float, float]:
    """Where the translation sits (source pixels): the middle of the usual line, not of the region every line touches."""
    boxes = [b for _, _, b in line_boxes(cover)]
    if not boxes:
        x0, y0, x1, y1 = cover["box"]
        return (x0 + x1) / 2, (y0 + y1) / 2
    xs = sorted((b[0] + b[2]) / 2 for b in boxes)
    ys = sorted((b[1] + b[3]) / 2 for b in boxes)
    return xs[len(xs) // 2], ys[len(ys) // 2]


def cover_size(cover: dict) -> tuple[int, int]:
    x0, y0, x1, y1 = [int(v) for v in cover["box"]]
    return (x1 - x0) // 2 * 2, (y1 - y0) // 2 * 2


def cover_mask(cover: dict, out: Path) -> Path:
    """The blurred strip's shape: a rounded box whose edges fade out, so the cover reads as a soft patch, not a hard
    rectangle cut into the picture."""
    from PIL import Image, ImageDraw, ImageFilter

    cw, ch = cover_size(cover)
    f = max(3, int(ch * 0.15))
    m = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(m).rounded_rectangle([f, f, cw - 1 - f, ch - 1 - f], radius=max(2, (ch - 2 * f) // 2), fill=255)
    m.filter(ImageFilter.GaussianBlur(f / 2)).save(out)
    return out


def cover_filter(cover: dict, w: int, h: int, mask: str = "") -> str:
    """FFmpeg filter graph [0:v] -> [v]: the source's own subtitle strip blurred and darkened while it shows, then
    scaled to the output size; the caller adds the ASS subtitles after it. `mask`: a picture (in the working folder)
    giving the strip soft rounded edges (cover_mask)."""
    x0, y0, _, _ = [int(v) for v in cover["box"]]
    cw, ch = cover_size(cover)
    r = max(2, min(20, ch // 2 - 1))
    cr = max(1, min(r // 2, ch // 4 - 1))
    when = "+".join(f"between(t,{a:.2f},{b:.2f})" for a, b in cover["times"]) or "0"
    blur = f"[strip]crop={cw}:{ch}:{x0}:{y0},boxblur=luma_radius={r}:luma_power=3:chroma_radius={cr}:chroma_power=2,eq=brightness=-0.10"
    if mask:
        blur += f",format=yuva420p[b0];movie={mask},format=gray,scale={cw}:{ch}[m];[b0][m]alphamerge"
    return f"[0:v]split=2[base][strip];{blur}[blur];[base][blur]overlay={x0}:{y0}:enable='{when}',scale={w}:{h}"


def with_icon(text: str, icon: str) -> str:
    """The channel's own icon after a line the AI gave none (the owner: an icon that fits when there is one, else the channel's)."""
    from . import cutetext

    icon = (icon or "").strip()
    return text if not icon or cutetext.has_emoji(text) else f"{text} {icon}"


def sub_pictures(folder: Path, evs: list[tuple[float, float, str]], cfg: dict, w: int, h: int, dur: float,
                 center: tuple[int, int] | None, size: int, margin_v: int) -> Path:
    """Every subtitle drawn as a transparent w x h picture in the cute look, and the FFmpeg concat list that shows each
    for its time (an empty picture in between) -> folder/list.txt."""
    import shutil

    from PIL import Image

    from . import cutetext

    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    key = cfg.get("thumb_font") or ""
    path, _ = fonts.thumbnail_pick("vi", key)
    outline = cfg.get("thumb_outline") or cutetext.darker(cfg.get("thumb_color") or "#FF8DB8")
    Image.new("RGBA", (w, h), (0, 0, 0, 0)).save(folder / "blank.png")
    rows, t = [], 0.0
    for n, (a, b, text) in enumerate(evs):
        a, b = max(a, t), max(b, t)
        if a - t > 0.001:
            rows.append(("blank.png", a - t))
        name = f"l{n:04d}.png"
        cutetext.subtitle(with_icon(text, cfg.get("sub_icon") or ""), w, h, path, key, size, outline, center, margin_v).save(folder / name, optimize=False, compress_level=3)
        if b - a > 0.001:
            rows.append((name, b - a))
        t = b
    rows.append(("blank.png", max(0.04, dur + 1 - t)))
    body = "".join(f"file '{f}'\nduration {d:.3f}\n" for f, d in rows) + f"file '{rows[-1][0]}'\n"
    (folder / "list.txt").write_text(body, encoding="utf-8")
    return folder / "list.txt"


def burn(project: Path, video: Path, evs: list[tuple[float, float, str]], cfg: dict, credit_line: str, tick=lambda f: None, audio: Path | None = None,
         cover: dict | None = None) -> tuple[Path, float]:
    """source video + Vietnamese subtitles + the credit in a corner -> final.mp4 (original sound kept, or `audio`: the dub mix).
    `cover` {"box", "size", "segments"}: the source's own burned-in subtitles - blurred while they show, the
    translation laid exactly over them."""
    w, h, dur = probe(video)
    sw, sh = w, h
    if min(w, h) > 1080:  # keep uploads light: the short side at most 1080 (a vertical 1080x1920 stays as it is)
        k = 1080 / min(w, h)
        w, h = round(w * k / 2) * 2, round(h * k / 2) * 2
    w, h = w - w % 2, h - h % 2
    ass = project / "subs.ass"
    sub_cfg = {**cfg, "format": "short" if h > w else "long", "subtitle_style": "page"}
    if cover and cfg.get("sub_cover") == "under":
        # the owner, 2026-12-14: no plate, the source line left as it is, the translation just under it in the
        # source line's own colour (above it when there is no room below)
        sub_cfg.update(under_spot(cover, w, h, sw, sh, int(cfg.get("subtitle_size") or (w * 0.058 if h > w else h * 0.052))))
        colour = cfg.get("subtitle_color") or source_colour(video, cover)
        if colour:
            sub_cfg["subtitle_color"] = colour
        cover = None
    if cover:
        cx, cy = sub_spot(cover)
        sub_cfg["subtitle_pos"] = (round(cx * w / sw), round(cy * h / sh))
        if (cfg.get("sub_cover") or "solid") in ("solid", "text"):
            ssize = cfg.get("subtitle_size") or (w * 0.072 if h > w else h * 0.07) if cfg.get("sub_style") == "cute" else \
                cfg.get("subtitle_size") or (w * 0.058 if h > w else h * 0.052)
            cover = {**cover, "plate": cfg.get("sub_plate_color") or "#111318",
                     "over": {"evs": evs, "size": float(ssize) * sw / w, "cx": cx, "cy": cy},
                     # "text": the plate only as big as the translation, the source line left to show round it (the
                     # owner, 2026-12-14: "sub cứ background đủ chữ là đc, k cần che chữ TQ")
                     "only_text": cfg.get("sub_cover") == "text"}
        line_masks(cover, project / "cover_png", dur)
    code = target(cfg)
    family = fonts.sub_family(code) or TARGETS[code][3]  # the font made for this script, else a system font that has it
    if family:  # the channel's own subtitle font does not have this script
        sub_cfg["subtitle_font"] = family
    if code == "ja" and cfg.get("language") != "ja":
        sub_cfg["subtitle_font"] = fonts.pick("ja")[1]
    if not cfg.get("subtitle_size"):  # translated subtitles sit under someone else's picture: a little smaller than narration subs
        sub_cfg["subtitle_size"] = int((w * 0.058 if h > w else h * 0.052))
    cute = cfg.get("sub_style") == "cute"  # drawn as pictures in the thumbnail's look, emoji in colour (cutetext.py)
    subtitles.write_ass([] if cute else [(a, b, t) for a, b, t in evs], ass, sub_cfg, w, h)
    if cute:
        sub_pictures(project / "subs_png", evs, cfg, w, h, dur, sub_cfg.get("subtitle_pos"),
                     int(cfg.get("subtitle_size") or (w * 0.072 if h > w else h * 0.07)), int(h * (0.24 if h > w else 0.07)))
    if credit_line:  # small, top-left, for the whole video
        size = max(18, int(min(w, h) * 0.032))
        safe = _credit_text(credit_line)
        with open(ass, "a", encoding="utf-8") as f:
            f.write(f"Dialogue: 2,0:00:00.00,{subtitles._ts(dur + 1)},Sub,,0,0,0,,{{\\an7\\pos({int(w * 0.025)},{int(h * 0.03)})\\fs{size}\\b0\\bord{max(1, size // 14)}\\shad0\\1a&H30&\\3a&H60&}}{safe}\n")
    subtitles.write_srt([(a, b, t.replace("\\N", "\n")) for a, b, t in evs], project / "subs.srt")
    out = project / "final.mp4"
    tmp = project / "final.tmp.mp4"
    ff = config.find_tool("ffmpeg")
    sound = ["-i", str(audio)] if audio else []
    masks = 1 + bool(audio) + bool(cute)   # the input of the moving blur shape, after the sound and the subtitle pictures
    after = ["-f", "concat", "-safe", "0", "-i", "cover_png/list.txt"] if cover else []
    if cute:  # the subtitle pictures as one more input, laid over the (covered) picture
        sound += ["-f", "concat", "-safe", "0", "-i", "subs_png/list.txt"]
        k = 2 if audio else 1
        base = lines_filter(cover, w, h, masks) if cover else f"[0:v]scale={w}:{h}"
        picture = ["-filter_complex", f"{base}[vb];[{k}:v]format=rgba[sb];[vb][sb]overlay=0:0:eof_action=pass:format=auto,ass=subs.ass:fontsdir=../../fonts[v]",
                   "-map", "[v]", "-map", "1:a:0" if audio else "0:a?"]
    elif cover:
        picture = ["-filter_complex", lines_filter(cover, w, h, masks) + ",ass=subs.ass:fontsdir=../../fonts[v]", "-map", "[v]", "-map", "1:a:0" if audio else "0:a?"]
    else:
        picture = ["-filter_complex", f"[0:v]scale={w}:{h},ass=subs.ass:fontsdir=../../fonts[v]", "-map", "[v]", "-map", "1:a:0" if audio else "0:a?"]
    mark = Path(cfg.get("_watermark") or "")
    if cfg.get("_watermark") and mark.is_file():
        # the channel's badge (brand.py) top-right, over everything: the credit line holds the top-left corner
        shutil.copyfile(mark, project / "watermark.png")
        side = round(min(w, h) * 0.13)
        fc = picture[1]
        picture[1] = (fc[: -len("[v]")] + f"[vm];movie=watermark.png,scale=-1:{side},format=rgba,colorchannelmixer=aa=0.92[wm];"
                      f"[vm][wm]overlay=W-w-{round(w * 0.022)}:{round(h * 0.03)}[v]")
    cmd = [ff, "-y", "-v", "error", "-progress", "pipe:1", "-i", str(video), *sound, *after, *picture, *render._venc(20), "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "final.tmp.mp4"]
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
