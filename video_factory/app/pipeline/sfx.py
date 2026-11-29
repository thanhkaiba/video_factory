"""Free sound effects from the web, chosen by a sound editor.

Source: Openverse (api.openverse.org), which indexes Freesound and Wikimedia Commons. Only sounds released
into the public domain (CC0 / public domain mark) are taken, so they can be used in a monetised video without
attribution; what was used is still written to data/sfx/web/credits.json.

A sound is never taken just because the search returned it. For every cue the candidates (title, tags,
length) are shown to the AI sound editor together with the line of the story, and it either picks the one
that IS that sound or rejects them all - a scene without an effect is better than a scene with the wrong one.
The chosen file is then cut to start on the sound itself and brought to a common level.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path

from .. import config, costs, http, llm, providers

API = "https://api.openverse.org/v1/audio/"
_STOP = set(
    "a an the of on in at to by from with and then into onto over under up down out off as is are its it that this "
    "slow slowly quick quickly heavy heavily soft softly loud loudly quiet quietly distant far near single one two three "
    "four several few firm short long old new small big large little very once twice sudden suddenly sound sounds noise".split()
)


class SfxError(RuntimeError):
    pass


def enabled() -> bool:
    v = config.get("sfx_web")
    return True if v is None else bool(v)


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z]+", text.lower()) if w not in _STOP and len(w) > 2]


_throttled = {"openverse": 0.0, "wikimedia": 0.0, "freesound": 0.0}  # a source that said "too many requests" is left alone until this time


def _store() -> Path:
    d = config.DATA / "sfx" / "web"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _get(url: str, params: dict, headers: dict | None = None) -> dict:
    return json.loads(http.request(url, params=params, headers={"User-Agent": "sfx-client/1.0", **(headers or {})}, timeout=30))


def _ask(source: str, fn, *args) -> list[dict]:
    """One library, asked politely: a source that fails or says "too many requests" is left alone for a
    while (the free allowance without an account is small) and the others are still tried."""
    if _throttled[source] > time.time():
        return []
    try:
        return fn(*args)
    except (http.HttpError, ValueError, KeyError, TypeError) as e:
        wait = re.search(r"available in (\d+) seconds", str(e))
        _throttled[source] = time.time() + (min(86400, int(wait.group(1))) if wait else 900 if "429" in str(e) else 120)
        return []


def _openverse(q: str) -> list[dict]:
    results = _get(API, {"q": q, "license": "cc0,pdm", "page_size": 20}).get("results") or []
    return [{"id": r["id"], "title": str(r.get("title") or "")[:90], "seconds": round((r.get("duration") or 0) / 1000, 1), "url": r.get("url") or "",
             "tags": [t.get("name", "") for t in (r.get("tags") or [])][:10], "creator": r.get("creator") or "", "license": r.get("license") or "",
             "page": r.get("foreign_landing_url") or "", "source": r.get("source") or "openverse"} for r in results]


def _freesound(q: str, key: str) -> list[dict]:
    """Freesound's own search, for owners who entered a (free) Freesound API key: a far larger daily allowance."""
    costs.add_api("freesound", 1)
    got = _get("https://freesound.org/apiv2/search/text/", {"query": q, "filter": 'license:"Creative Commons 0"', "fields": "id,name,tags,duration,previews,username,url", "page_size": 20, "token": key})
    return [{"id": f"fs_{r['id']}", "title": str(r.get("name") or "")[:90], "seconds": round(float(r.get("duration") or 0), 1), "url": (r.get("previews") or {}).get("preview-hq-mp3") or "",
             "tags": (r.get("tags") or [])[:10], "creator": r.get("username") or "", "license": "cc0", "page": r.get("url") or "", "source": "freesound"} for r in got.get("results") or []]


def _commons(q: str) -> list[dict]:
    """Wikimedia Commons: needs no account. Only files marked CC0 or public domain are kept."""
    got = _get("https://commons.wikimedia.org/w/api.php", {
        "action": "query", "format": "json", "generator": "search", "gsrsearch": "filetype:audio " + q, "gsrnamespace": 6, "gsrlimit": 20,
        "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiextmetadatafilter": "LicenseShortName|Artist"})
    out = []
    for page in ((got.get("query") or {}).get("pages") or {}).values():
        ii = (page.get("imageinfo") or [{}])[0]
        lic = str(((ii.get("extmetadata") or {}).get("LicenseShortName") or {}).get("value") or "")
        if "midi" in str(ii.get("mime")) or not re.match(r"(?i)^(cc0|public domain|pd\b)", lic) or (ii.get("size") or 0) > 30_000_000:
            continue
        title = re.sub(r"^File:|\.\w{2,4}$", "", page.get("title") or "")
        out.append({"id": f"wm_{page.get('pageid')}", "title": title[:90], "seconds": round(float(ii.get("duration") or 0), 1), "url": ii.get("url") or "", "tags": [],
                    "creator": re.sub(r"<[^>]+>", "", str(((ii.get("extmetadata") or {}).get("Artist") or {}).get("value") or ""))[:60], "license": lic,
                    "page": ii.get("descriptionurl") or "", "source": "wikimedia"})
    return out


PACK = config.BUNDLE / "sfx_pack"  # a starter library shipped with the app (index.json + files)


def _stems(text: str) -> set[str]:
    """Words reduced to a rough root, so "knocks", "knocking" and "knock" count as the same word."""
    return {re.sub(r"(ing|ed|es|s)$", "", w) if len(w) > 4 else w for w in _words(text)}


def _fits(x: dict, ambience: bool) -> bool:
    return bool(x.get("url") or x.get("path")) and (8 <= x["seconds"] <= 600 if ambience else 0.4 <= x["seconds"] <= 45)


def local(text: str, ambience: bool = False, limit: int = 6) -> list[dict]:
    """Sounds already on this machine that fit a description: the pack shipped with the app and everything
    downloaded for earlier videos (each remembers the cues it was chosen for). No network involved."""
    want = _stems(text)
    if not want:
        return []
    rows = [{**x, "path": str(PACK / x["file"])} for x in _json(PACK / "index.json", []) if x.get("file")] + _json(_store() / "credits.json", [])
    scored = []
    for x in rows:
        if bool(x.get("ambience", ambience)) != ambience or not _fits(x, ambience):
            continue
        have = _stems(" ".join([x.get("title", ""), " ".join(x.get("tags") or []), " ".join(x.get("wants") or [])]))
        n = len(want & have)
        if n >= min(2, len(want)):
            scored.append((n / len(want), x))
    scored.sort(key=lambda t: -t[0])
    seen, out = set(), []
    for _, x in scored:
        if x["id"] not in seen:
            seen.add(x["id"])
            out.append(x)
    return out[:limit]


def search(text: str, ambience: bool = False, limit: int = 8) -> list[dict]:
    """Public-domain sounds for a description from the web: Freesound (with a key) or Openverse, then
    Wikimedia Commons. Answers are remembered on disk, so the same search is never sent twice."""
    words = _words(text)
    if not words:
        return []
    fits = lambda x: _fits(x, ambience)
    found: dict[str, dict] = {}
    cache_file = _store() / "search.json"
    cache = _json(cache_file, {})
    key = providers.key_for(providers.get("freesound") or {"key": "freesound"})
    for q in dict.fromkeys(" ".join(t) for t in (words[:3], words[:2]) if t):
        got = cache.get(q) or []
        if q not in cache:
            got = _ask("freesound", _freesound, q, key) if key else []
            if not got:  # no Freesound key (or it did not answer): the library that needs no account
                got = _ask("openverse", _openverse, q)
            if len([x for x in got if fits(x)]) < 3:
                got = got + _ask("wikimedia", _commons, q)
            if got or all(t <= time.time() for t in _throttled.values()):  # an empty answer caused by a refusal is not remembered
                cache[q] = got
                cache_file.write_text(json.dumps(dict(list(cache.items())[-400:]), ensure_ascii=False), encoding="utf-8")
        for x in got:
            if fits(x):
                found.setdefault(x["id"], x)
        if len(found) >= 4:
            break
    return list(found.values())[:limit]


PICK_SCHEMA = {
    "type": "object",
    "properties": {"picks": {"type": "array", "items": {"type": "object", "properties": {
        "cue": {"type": "integer"}, "choice": {"type": "integer"}, "why": {"type": "string"},
    }, "required": ["cue", "choice", "why"], "additionalProperties": False}}},
    "required": ["picks"], "additionalProperties": False,
}


def choose(cues: list[dict]) -> dict[int, dict]:
    """cues: [{want, line, seconds, ambience, candidates}] -> {cue number: chosen candidate}. The sound editor
    decides; with no AI configured the closest title wins, and only when it shares real words with the cue."""
    out: dict[int, dict] = {}
    if llm.ready("writer"):
        listing = []
        for k, c in enumerate(cues):
            rows = "\n".join(f"    {n + 1}. \"{x['title']}\" - {x['seconds']} s - tags: {', '.join(x['tags']) or '-'}" for n, x in enumerate(c["candidates"]))
            what = "background bed for a place (loops quietly under the whole stretch)" if c["ambience"] else f"effect, heard for about {c['seconds']:.1f} s" + (" ALONE while the narrator is silent" if c.get("beat") else "")
            listing.append(f"CUE {k}: wanted sound: {c['want']}\n  use: {what}\n  line of the story: {c.get('line') or '-'}\n  candidates:\n{rows}")
        try:
            got = llm.ask(
                "You are the sound editor of a narrated story video. For each cue you are given the sound the director "
                "asked for, the line it belongs to, and candidate recordings found in a free library (you see their "
                "title, length and tags, not the audio). Choose the ONE candidate that is clearly that sound, or 0 "
                "when none is. Rules: a wrong sound is worse than no sound, so choose 0 whenever the best candidate "
                "is only loosely related, is a different thing (a doorbell is not a knock), is a mix of several "
                "events, sounds like music, a voice, a game or a cartoon effect, or is described as synthetic or "
                "processed when the story needs a real-world sound. Prefer a clean, single, close recording whose "
                "title names exactly the action; for an effect prefer a short one (the first seconds are what is "
                "used, so a long field recording where the sound may come late is a bad choice); for a sound that "
                "plays alone it must last at least as long as stated; for a background bed prefer a long, steady "
                "recording with no sudden events and no speech. `why`: a few words.",
                "\n\n".join(listing), PICK_SCHEMA, role="writer", max_tokens=4000,
            )
            for p in got.get("picks") or []:
                try:
                    k, n = int(p["cue"]), int(p["choice"])
                except (KeyError, TypeError, ValueError):
                    continue
                if 0 <= k < len(cues) and 1 <= n <= len(cues[k]["candidates"]):
                    out[k] = cues[k]["candidates"][n - 1]
            return out
        except llm.QuotaError:
            raise
        except Exception:  # noqa: BLE001 - fall through to the careful match by words
            out = {}
    for k, c in enumerate(cues):
        want = set(_words(c["want"]))
        best = max(c["candidates"], key=lambda x: len(want & set(_words(x["title"] + " " + " ".join(x["tags"])))), default=None)
        if best and len(want & set(_words(best["title"]))) >= min(2, len(want)):
            out[k] = best
    return out


def _level(path: Path) -> tuple[float, float]:
    """(mean, peak) level of a file in dB."""
    p = subprocess.run([config.find_tool("ffmpeg"), "-hide_banner", "-nostats", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace")
    m, x = re.search(r"mean_volume: ([-\d.]+)", p.stderr), re.search(r"max_volume: ([-\d.]+)", p.stderr)
    if not m or not x:
        raise SfxError("file âm thanh tải về không đọc được")
    return float(m.group(1)), float(x.group(1))


def fetch(cand: dict, out: Path, seconds: float, ambience: bool) -> Path:
    """Download the chosen sound (kept in data/sfx/web), cut it to start on the sound itself, bring it to the
    level every effect shares, and write it to `out`."""
    store = _store()
    ext = Path(str(cand.get("url") or "").split("?")[0]).suffix.lower()
    raw = store / f"{cand['id']}{ext if ext in ('.mp3', '.ogg', '.oga', '.wav', '.flac', '.opus', '.m4a') else '.mp3'}"
    if cand.get("path") and Path(cand["path"]).exists():
        raw = Path(cand["path"])
    elif not raw.exists() or raw.stat().st_size < 500:
        try:
            data = http.request(cand["url"], headers={"User-Agent": "sfx-client/1.0"}, timeout=90)
        except http.HttpError as e:
            raise SfxError(f"không tải được tiếng động: {str(e)[:120]}") from e
        if len(data) < 500 or len(data) > 40_000_000:
            raise SfxError("file tiếng động tải về không hợp lệ")
        tmp = raw.with_suffix(".part")
        tmp.write_bytes(data)
        tmp.replace(raw)
        credits = store / "credits.json"
        rows = [r for r in _json(credits, []) if r.get("id") != cand["id"]]
        rows.append({**{k: cand.get(k, "") for k in ("id", "title", "creator", "license", "source", "page", "url", "seconds", "tags")}, "ambience": ambience, "wants": []})
        credits.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    ff = config.find_tool("ffmpeg")
    out.parent.mkdir(parents=True, exist_ok=True)
    cut = out.with_suffix(".cut.wav")
    # a bed skips the first second (handling noise) and keeps a long stretch; an effect starts exactly where
    # the sound starts, so it lands on the moment the director placed it
    shape = f"atrim=start=1:end={1 + max(20.0, seconds):.1f},asetpts=PTS-STARTPTS" if ambience else f"silenceremove=start_periods=1:start_threshold=-42dB,atrim=0:{max(1.0, seconds):.1f}"
    try:
        subprocess.run([ff, "-y", "-v", "error", "-i", str(raw), "-af", shape + ",aresample=48000", "-ac", "2", "-c:a", "pcm_s16le", str(cut)], stdin=subprocess.DEVNULL, check=True, capture_output=True)
        mean, peak = _level(cut)
        gain = min(-24.0 - mean, -6.0 - peak) if ambience else min(-3.0 - peak, 30.0)  # beds by average level, effects by their peak
        subprocess.run([ff, "-y", "-v", "error", "-i", str(cut), "-af", f"volume={gain:.1f}dB", "-c:a", "libmp3lame", "-q:a", "3", str(out)], stdin=subprocess.DEVNULL, check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        raise SfxError("không xử lý được file tiếng động tải về") from e
    finally:
        cut.unlink(missing_ok=True)
    if not out.exists() or out.stat().st_size < 300:
        raise SfxError("file tiếng động sau xử lý bị rỗng")
    return out


def _remember(cand: dict, want: str) -> None:
    """Note what a downloaded sound was chosen for, so the same request finds it on this machine next time."""
    credits = _store() / "credits.json"
    rows = _json(credits, [])
    for r in rows:
        if r.get("id") == cand["id"] and want not in (r.get("wants") or []):
            r["wants"] = [*(r.get("wants") or []), want][-12:]
            credits.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
            return


def _round(cues: list[dict], left: list[int], lookup, out: dict[int, Path], log) -> None:
    """One pass of the sound editor over the cues still open, with candidates from `lookup`."""
    todo = []
    for k in left:
        c = cues[k]
        cands = lookup(c["want"], c.get("ambience", False))
        if c.get("beat"):  # heard alone: it must last
            cands = [x for x in cands if x["seconds"] >= c["seconds"] - 0.5]
        if cands:
            todo.append((k, {**c, "candidates": cands}))
    if not todo:
        return
    picks = choose([c for _, c in todo])
    for n, (k, c) in enumerate(todo):
        cand = picks.get(n)
        if not cand:
            continue
        try:
            out[k] = fetch(cand, Path(c["out"]), c["seconds"], c.get("ambience", False))
            _remember(cand, c["want"])
        except SfxError as e:
            log(f"Bỏ qua tiếng \"{c['want'][:50]}\": {e}")


def find(cues: list[dict], log=print) -> dict[int, Path]:
    """cues: [{want, line, seconds, ambience, beat, out}] -> {cue number: file ready for the mix}.
    The sounds on this machine come first (the pack shipped with the app, and everything downloaded for
    earlier videos); the web is only asked for what is still missing. Never raises for a missing sound:
    a cue nothing fits simply gets no file."""
    out: dict[int, Path] = {}
    _round(cues, list(range(len(cues))), local, out, log)
    here = len(out)
    left = [k for k in range(len(cues)) if k not in out]
    if left and enabled():
        _round(cues, left, search, out, log)
        if len(out) == here and all(t > time.time() for k, t in _throttled.items() if k != "freesound"):
            log("Thư viện tiếng động miễn phí trên mạng đang giới hạn lượt tìm (nhập API key Freesound miễn phí ở trang Kết nối để có hạn mức lớn hơn).")
    skipped = len(cues) - len(out)
    if cues:
        log(f"Biên tập âm thanh: {here} tiếng có sẵn trên máy, {len(out) - here} tiếng tải mới (CC0)" + (f", bỏ {skipped} tiếng vì không có bản nào đúng." if skipped else "."))
    return out
