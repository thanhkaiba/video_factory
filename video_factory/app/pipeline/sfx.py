"""Free sound effects from the web, chosen by a sound editor.

Source: Openverse (api.openverse.org), which indexes Freesound and Wikimedia Commons. Only sounds released
into the public domain (CC0 / public domain mark) are taken, so they can be used in a monetised video without
attribution; what was used is still written to data/sfx/web/credits.json.

A sound is never taken just because the search returned it. For every cue the candidates (title, tags,
length) are shown to the AI sound editor together with the line of the story, and it either picks the one
that IS that sound or rejects them all - a scene without an effect is better than a scene with the wrong one.
Then the machine LISTENS (listen(), CLAP on this machine's GPU): each of the editor's picks is heard and compared
with the wanted sound and with what it must not be (music, a voice, a game effect, beeps...); only a recording that
clearly is the wanted sound is used, and a sound heard alone (the narrator waits for it) must be surer still. A
machine with nothing to listen with (no CLAP) STOPS the sound step and says so: no sound is used unheard.
The chosen file is then cut to start on the sound itself, cleaned (no rumble, no harsh top, no click) and brought to
a common loudness - by its average, so a long sound is never as loud as the voice.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import time
from pathlib import Path

from .. import config, costs, http, llm, proc, providers
from ..preflight_steps import PreflightError

API = "https://api.openverse.org/v1/audio/"
_STOP = set(
    "a an the of on in at to by from with and then into onto over under up down out off as is are its it that this "
    "slow slowly quick quickly heavy heavily soft softly loud loudly quiet quietly distant far near single one two three "
    "four several few firm short long old new small big large little very once twice sudden suddenly sound sounds noise".split()
)


class SfxError(RuntimeError):
    pass


class NoEars(SfxError, PreflightError):
    """This machine cannot listen to sound effects: the sound step stops (a plain stop, not a fault to work around)."""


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


def _openverse(q: str, page: int = 1) -> list[dict]:
    results = _get(API, {"q": q, "license": "cc0,pdm", "page_size": 20, "page": page}).get("results") or []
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
    rows = [{**x, "path": str(PACK / x["file"])} for x in _json(PACK / "index.json", []) if x.get("file")] + _json(_store() / "credits.json", []) + _own_files()
    # sounds the old model made are not offered again once the far better one is here: made anew instead
    if mm_ready() or any(g["source"] == "stable-audio-3" for g in _generators()):
        rows = [x for x in rows if x.get("source") != "stable-audio-open"]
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


def _own_files() -> list[dict]:
    """Sounds the owner copied into data/sfx (named after what they are, e.g. door_slam.mp3)."""
    folder = config.DATA / "sfx"
    if not folder.exists():
        return []
    memo_file = _store() / "own.json"
    memo, rows, changed = _json(memo_file, {}), [], False
    for p in folder.iterdir():
        if p.suffix.lower() not in (".mp3", ".wav", ".ogg", ".m4a", ".flac") or not p.is_file():
            continue
        key = f"{p.name}:{int(p.stat().st_mtime)}"
        if key not in memo:
            try:
                memo[key] = round(proc.media_duration(p), 1)
            except Exception:  # noqa: BLE001 - an unreadable file is not offered
                memo[key] = 0.0
            changed = True
        title = re.sub(r"[_\-]+", " ", p.stem)
        rows.append({"id": f"own_{p.stem}", "title": title, "tags": [], "seconds": memo[key], "path": str(p), "source": "own", "license": "own"})
    if changed:
        memo_file.write_text(json.dumps(memo), encoding="utf-8")
    return rows


QUERY_SCHEMA = {
    "type": "object",
    "properties": {"cues": {"type": "array", "items": {"type": "object", "properties": {
        "cue": {"type": "integer"}, "queries": {"type": "array", "items": {"type": "string"}}},
        "required": ["cue", "queries"], "additionalProperties": False}}},
    "required": ["cues"], "additionalProperties": False,
}


def queries(cues: list[dict]) -> dict[str, list[str]]:
    """{wanted sound: search phrases} written by the AI the way a sound librarian searches Freesound: the names such a
    recording really has in a library, not the first words of the director's sentence ("four slow clanging strikes on
    a hanging iron bar" is filed as "metal pipe hit", "rail strike", "iron bar clang"). {} without an AI."""
    if not cues or not llm.ready("writer"):
        return {}
    listing = "\n".join(f"CUE {k}: {c['want']}" + (" (a long background bed for a place)" if c.get("ambience") else "") + (f"\n  story line: {c['line'][:160]}" if c.get("line") else "") for k, c in enumerate(cues))
    try:
        got = llm.ask_as("sound", 
            "You search free sound-effect libraries (Freesound, Wikimedia Commons) for a film's sound editor. For each wanted "
            "sound write 4 search phrases of 2-3 English words each, best first, the way such recordings are really titled "
            "and tagged there: the object and the action in plain library words ('metal pipe hit', 'wood knock', 'bamboo "
            "stick tap', 'rice pouring', 'paper rustle'), then a near equivalent that sounds the same when the exact thing "
            "is not in a Western library (a Vietnamese village gong made of a hanging rail or shell: 'rail strike', 'metal "
            "bar clang', 'gong hit'; a bamboo walking stick: 'wooden cane tap'), then one wider phrase. For a background bed: the "
            "place's air as libraries name it ('night crickets ambience', 'rural morning birds', 'farm yard ambience'). Never a count, "
            "an adjective of mood or a place name; never 'sound' or 'effect'. The story line may be in another language: "
            "it is only there so you know what is happening.",
            listing, QUERY_SCHEMA, role="writer", max_tokens=3000,
        )
    except llm.QuotaError:
        raise
    except Exception:  # noqa: BLE001 - the words of the description are searched instead, as before
        return {}
    out: dict[str, list[str]] = {}
    for r in got.get("cues") or []:
        try:
            c = cues[int(r["cue"])]
        except (KeyError, TypeError, ValueError, IndexError):
            continue
        qs = [" ".join(_words(q)[:4]) for q in r.get("queries") or [] if isinstance(q, str)]
        qs = [q for q in dict.fromkeys(qs) if q][:5]
        if qs:
            out[c["want"]] = qs
    return out


def search(text: str, ambience: bool = False, limit: int = 8, deeper: bool = False, phrases: list[str] | None = None) -> list[dict]:
    """Public-domain sounds for a description from the web: Freesound (with a key) or Openverse, then
    Wikimedia Commons. Answers are remembered on disk, so the same search is never sent twice.
    `phrases`: the librarian's search phrases for it (queries); else the words of the description.
    `deeper`: the second try when nothing found the first time was right - other words of the description and the
    next page of results."""
    words = _words(text)
    if not words and not phrases:
        return []
    fits = lambda x: _fits(x, ambience)
    found: dict[str, dict] = {}
    cache_file = _store() / "search.json"
    cache = _json(cache_file, {})
    key = providers.key_for(providers.get("freesound") or {"key": "freesound"})
    if phrases:   # the librarian's phrases first (the next page of each when looking deeper), then the plain words
        tries = [(p.split(), 2 if deeper else 1) for p in phrases] + ([(words[:3], 1)] if deeper and words else [])
    elif deeper:
        tries = [(words[1:3], 1), (words[-2:], 1), (words[:2], 2), ([words[0], words[-1]], 1), (words[:1], 1)]
    else:
        tries = [(words[:3], 1), (words[:2], 1)]
    for q, page in dict.fromkeys((" ".join(t), pg) for t, pg in tries if t):
        ck = q if page == 1 else f"{q} #p{page}"
        got = cache.get(ck) or []
        if ck not in cache:
            got = (_ask("freesound", _freesound, q, key) if key else []) if page == 1 else []
            if not got:  # no Freesound key (or it did not answer): the library that needs no account
                got = _ask("openverse", _openverse, q, page)
            if len([x for x in got if fits(x)]) < 3:
                got = got + _ask("wikimedia", _commons, q)
            if got or all(t <= time.time() for t in _throttled.values()):  # an empty answer caused by a refusal is not remembered
                cache[ck] = got
                cache_file.write_text(json.dumps(dict(list(cache.items())[-400:]), ensure_ascii=False), encoding="utf-8")
        for x in got:
            if fits(x):
                found.setdefault(x["id"], x)
        if len(found) >= (12 if phrases else 8 if deeper else 4):
            break
    return list(found.values())[:max(limit, 12) if phrases else limit]


PICK_SCHEMA = {
    "type": "object",
    "properties": {"picks": {"type": "array", "items": {"type": "object", "properties": {
        "cue": {"type": "integer"}, "choices": {"type": "array", "items": {"type": "integer"}}, "why": {"type": "string"},
    }, "required": ["cue", "choices", "why"], "additionalProperties": False}}},
    "required": ["picks"], "additionalProperties": False,
}


def choose(cues: list[dict]) -> dict[int, list[dict]]:
    """cues: [{want, line, seconds, ambience, candidates}] -> {cue number: up to 3 candidates, best first}. The sound
    editor ranks the ones that clearly are the sound (the machine then listens to them); with no AI configured the
    closest title is the only one, and only when it shares real words with the cue."""
    out: dict[int, list[dict]] = {}
    if llm.ready("writer"):
        listing = []
        for k, c in enumerate(cues):
            rows = "\n".join(f"    {n + 1}. \"{x['title']}\" - {x['seconds']} s - tags: {', '.join(x['tags']) or '-'}" for n, x in enumerate(c["candidates"]))
            what = "background bed for a place (loops quietly under the whole stretch)" if c["ambience"] else f"effect, heard for about {c['seconds']:.1f} s" + (" ALONE while the narrator is silent" if c.get("beat") else "")
            listing.append(f"CUE {k}: wanted sound: {c['want']}\n  use: {what}\n  line of the story: {c.get('line') or '-'}\n  candidates:\n{rows}")
        try:
            got = llm.ask_as("sound", 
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
                "recording with no sudden events and no speech. `choices`: up to THREE candidate numbers that clearly are "
                "that sound, best first (each will be listened to before use), or an empty list when none is. `why`: a few words.",
                "\n\n".join(listing), PICK_SCHEMA, role="writer", max_tokens=4000,
            )
            for p in got.get("picks") or []:
                try:
                    k = int(p["cue"])
                    ns = [int(x) for x in (p.get("choices") if p.get("choices") is not None else [p.get("choice")]) if x is not None]
                except (KeyError, TypeError, ValueError):
                    continue
                if 0 <= k < len(cues):
                    got_k = [cues[k]["candidates"][n - 1] for n in dict.fromkeys(ns) if 1 <= n <= len(cues[k]["candidates"])][:3]
                    if got_k:
                        out[k] = got_k
            return out
        except llm.QuotaError:
            raise
        except Exception:  # noqa: BLE001 - fall through to the careful match by words
            out = {}
    for k, c in enumerate(cues):
        want = set(_words(c["want"]))
        best = max(c["candidates"], key=lambda x: len(want & set(_words(x["title"] + " " + " ".join(x["tags"])))), default=None)
        if best and len(want & set(_words(best["title"]))) >= min(2, len(want)):
            out[k] = [best]
    return out


# ---------------------------------------------------------------- listening
# What a sound effect must not be, unless the wanted sound itself says so (a wanted "electronic beep" keeps beeps).
NOT_EFFECT = ["music", "people talking", "a video game or cartoon sound effect", "electronic beeps", "static noise", "a crowd cheering",
              "birds singing", "rain falling", "an engine running", "wind blowing", "an animal",
              # sounds easily taken for one another (a heartbeat for footsteps on stairs): each must beat its look-alikes
              "a heartbeat", "a drum beat", "footsteps", "knocking on a door", "running water", "a bell ringing", "paper rustling"]
NOT_BED = ["music", "people talking", "a loud bang", "electronic beeps", "a video game sound effect", "a siren"]
P_EFFECT, P_ALONE, COS_MIN = 0.45, 0.62, 0.15   # how sure the listener must be: for an effect, for one heard alone
_EARS: dict = {}


def _negatives(want: str, ambience: bool) -> list[str]:
    have = _stems(want)
    return [x for x in (NOT_BED if ambience else NOT_EFFECT) if not (_stems(x) & have)]


def _probe(py: Path) -> bool:
    try:
        r = subprocess.run([str(py), "-c", "import torch, transformers; from transformers import ClapModel"], stdin=subprocess.DEVNULL, capture_output=True, timeout=600)
        return r.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def clap_home() -> Path:
    """The listener's own small environment (torch + transformers), installed by "sfx_clap" on a machine that has no
    other engine to borrow one from (a PC whose GPU work is all rented)."""
    return config.TOOLS / "engines" / "clap"


def no_ears_reason() -> str:
    """Why this machine cannot listen to sound effects, in the owner's words ('' when it can)."""
    import socket

    if ears():
        return ""
    who = "Máy " + (str(config.get("cloud_worker_name") or "").strip() or socket.gethostname() or "này")
    if config.get("sfx_listen") is False:
        return f"{who} đang tắt nghe thử tiếng động (sfx_listen): bật lại, hoặc tắt tiếng động của kênh."
    return (f"{who} chưa có CLAP để nghe tiếng động: chọn tiếng mà không nghe thì sai tiếng. Vào Hệ thống → "
            "\"Cài tai nghe tiếng động (CLAP)\", hoặc tắt tiếng động của kênh.")


def ears() -> Path | None:
    """A Python on this machine that can run the listener (an engine's own, with torch and transformers), or None."""
    if config.get("sfx_listen") is False:
        return None
    if "py" in _EARS and time.time() - _EARS.get("at", 0) < 3600:
        return _EARS["py"]
    cands: list[Path] = [clap_home() / ".venv" / ("Scripts/python.exe" if config.IS_WINDOWS else "bin/python")]
    try:
        from ..setup import comfy

        if comfy.python_exe():
            cands.append(Path(comfy.python_exe()))
    except Exception:  # noqa: BLE001
        pass
    for name in ("musicgen", "vieneu", "f5", "f5vi", "vietsub", "voxcpm", "kokoro"):
        v = config.TOOLS / "engines" / name / ".venv"
        cands.append(v / ("Scripts/python.exe" if config.IS_WINDOWS else "bin/python"))
    seen_file = _store() / "ears.json"
    seen = _json(seen_file, {})
    found = None
    for py in cands:
        if not py.exists():
            continue
        was = seen.get(str(py)) or {}
        if was.get("ok") is False and time.time() - float(was.get("at") or 0) < 3 * 86400:
            continue
        ok = bool(was.get("ok")) or _probe(py)
        seen[str(py)] = {"ok": ok, "at": time.time()}
        if ok:
            found = py
            break
    seen_file.write_text(json.dumps(seen), encoding="utf-8")
    _EARS.update(py=found, at=time.time())
    return found


def ears_known() -> bool:
    """Has a Python that can run the listener been found on this machine (cheap: what ears() found before)?"""
    if _EARS.get("py"):
        return True
    return any((r or {}).get("ok") for r in _json(_store() / "ears.json", {}).values())


def _peer() -> str | None:
    from .. import peerjob

    return None if config.rented() else peerjob.target()


def listen(items: list[dict], log=print) -> dict | None:
    """items: [{key, path, want, ambience}] -> {key: {p, cos} or {error}}; None only for no items. A machine that cannot
    listen, or a listener that does not run, STOPS the sound step (SfxError): a sound never goes into a video unheard
    (the owner, 2026-12-09: the 1660 had no CLAP and the sounds were picked by their names alone). The video's sound
    step on another of the owner's machines (app/steps.py): it listens there."""
    if not items:
        return None
    peer = _peer()
    if peer is not None:
        from .. import gpu_remote, peerjob

        try:
            return gpu_remote.listen(items, peerjob.box(peer, "listen"))
        except Exception as e:  # noqa: BLE001 - not heard there: the step stops, as when this machine cannot listen
            raise NoEars(f"Máy {'phụ' if peer == '*' else peer} chưa nghe thử được tiếng động ({str(e)[:200]}).") from e
    py = ears()
    if not py:
        raise NoEars(no_ears_reason())
    work = _store() / "listen"
    work.mkdir(exist_ok=True)
    job = {"ffmpeg": config.find_tool("ffmpeg"), "model": config.get("sfx_listen_model") or "laion/clap-htsat-unfused",
           "cache": str(config.TOOLS / "engines" / "clap" / "hf"), "out": str(work / "scores.json"),
           "items": [{"key": it["key"], "path": it["path"], "want": it["want"], "negatives": _negatives(it["want"], it.get("ambience", False)),
                      "start": 1.0 if it.get("ambience") else 0.0, "seconds": 10.0 if it.get("ambience") else 6.0} for it in items]}
    (work / "job.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    (work / "scores.json").unlink(missing_ok=True)
    p = subprocess.Popen([str(py), str(config.ENGINE_WORKERS / "clap_worker.py"), str(work / "job.json")], stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    tail: list[str] = []
    try:
        with proc.tracked(p):   # killed at once when the video is cancelled
            for line in p.stdout:
                if line.strip() and not line.startswith("DONE "):
                    tail = (tail + [line.strip()])[-8:]
        p.wait(timeout=1800)
    except BaseException:
        p.kill()
        raise
    proc.check()
    scores = _json(work / "scores.json", None)
    if p.returncode != 0 or not isinstance(scores, dict):
        _EARS.clear()   # looked for again next time (an engine may have been repaired meanwhile)
        raise NoEars("CLAP không nghe thử được tiếng động (" + (" ".join(tail)[-200:] or f"mã lỗi {p.returncode}")
                       + "): dừng bước âm thanh thay vì chọn tiếng mà không nghe.")
    return scores


def _level(path: Path) -> tuple[float, float]:
    """(mean, peak) level of a file in dB."""
    p = subprocess.run([config.find_tool("ffmpeg"), "-hide_banner", "-nostats", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace")
    m, x = re.search(r"mean_volume: ([-\d.]+)", p.stderr), re.search(r"max_volume: ([-\d.]+)", p.stderr)
    if not m or not x:
        raise SfxError("file âm thanh tải về không đọc được")
    return float(m.group(1)), float(x.group(1))


# --- sounds that were MADE (through an API key, or on this machine): kept in the library with their tags ----------
# The sound models this machine may have, best first: Stability's model made for sound effects (Stable Audio 3 Small-SFX,
# 2026: far more lifelike, 8 steps at CFG 1, so what must not be heard cannot be said in a negative prompt), then Stable
# Audio Open 1.0. One that fails here (a ComfyUI too old for it) is left for the rest of the run and the next one is used.
GENERATORS = [
    {"source": "stable-audio-3", "workflow": "sfx_stable_audio_3.json", "seconds": 120.0,
     "files": (("checkpoints", "stable_audio_3_small_sfx.safetensors"), ("text_encoders", "t5gemma_b_b_ul2.safetensors")),
     "fx": ", realistic sound effect, clean close recording", "bed": ", realistic ambient field recording, continuous natural background"},
    {"source": "stable-audio-open", "workflow": "sfx_stable_audio_open.json", "seconds": 47.0,
     "files": (("checkpoints", "stable-audio-open-1.0.safetensors"), ("text_encoders", "t5_base.safetensors")),
     "fx": ", sound effect, clean close recording, no music, no voices", "bed": ", ambient field recording, continuous background, no music, no voices"},
]
_GEN_FAILED: dict[str, float] = {}   # source -> until when it is not tried again
GEN_WORKFLOW = GENERATORS[-1]["workflow"]
GEN_MAX = 40          # sounds made for one video at most
GEN_SECONDS = 47.0    # the longest sound kept for reuse is judged against this


def _generators() -> list[dict]:
    """The sound models installed on this machine, best first."""
    if config.rented() or _peer() is not None:   # "GPU thuê" / another machine: MMAudio only (no Stable Audio there)
        return []
    try:
        from ..setup import comfy

        if not comfy.installed():
            return []
        base = comfy.models_dir()
    except Exception:  # noqa: BLE001
        return []
    return [g for g in GENERATORS if (config.WORKFLOWS / g["workflow"]).exists() and _GEN_FAILED.get(g["source"], 0) < time.time()
            and all((base / f / n).exists() for f, n in g["files"])]


def _gen_id(want: str, ambience: bool) -> str:
    return "gen_" + hashlib.sha1((("bed:" if ambience else "fx:") + " ".join(sorted(_stems(want)))).encode("utf-8")).hexdigest()[:12]


def keep(src: Path, want: str, ambience: bool, source: str, made_from: str = "") -> dict:
    """A sound made for `want` goes into the library (data/sfx/web) with its tags, so the same request - from any
    channel, by the library or by a generator - finds it on this machine instead of being made (and paid for) again.
    made_from: the picture it was made from - one sound per picture, two scenes asking the same words do not share it."""
    store = _store()
    gid = _gen_id(want, ambience) if not made_from else "gen_" + hashlib.sha1(f"{want}|{made_from}".encode("utf-8")).hexdigest()[:12]
    dst = store / f"{gid}.mp3"
    if Path(src).resolve() != dst.resolve():
        shutil.copyfile(src, dst)
    try:
        seconds = round(proc.media_duration(dst), 1)
    except Exception:  # noqa: BLE001
        seconds = 0.0
    row = {"id": gid, "title": want.strip(), "creator": "", "license": "generated", "source": source, "page": "", "url": "", "seconds": seconds,
           "tags": list(dict.fromkeys(_words(want)))[:12], "ambience": ambience, "wants": [want], "path": str(dst), "at": int(time.time())}
    credits = store / "credits.json"
    rows = [r for r in _json(credits, []) if r.get("id") != gid] + [row]
    credits.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return row


def kept(want: str, ambience: bool, seconds: float = 0.0) -> dict | None:
    """The sound already made for this description (the same words, give or take a few), long enough for the cue."""
    w = _stems(want)
    best = None
    for r in _json(_store() / "credits.json", []):
        if r.get("license") != "generated" or bool(r.get("ambience")) != ambience or not r.get("path") or not Path(r["path"]).exists():
            continue
        h = _stems(r.get("title", ""))
        if not w or not h or float(r.get("seconds") or 0) < min(seconds, GEN_SECONDS) * 0.7:
            continue
        j = len(w & h) / len(w | h)
        if j >= 0.6 and (best is None or j > best[0]):
            best = (j, r)
    return best[1] if best else None


def _drop(row: dict) -> None:
    """A made sound the listener did not hear as what it was made for: out of the library."""
    credits = _store() / "credits.json"
    credits.write_text(json.dumps([r for r in _json(credits, []) if r.get("id") != row.get("id")], ensure_ascii=False, indent=1), encoding="utf-8")
    Path(row.get("path") or "").unlink(missing_ok=True) if row.get("path") else None


def can_make() -> bool:
    """Is a sound model (Stable Audio 3 or Open, through ComfyUI) on this machine?"""
    return bool(_generators())


# --- MMAudio: sounds made from the scene's own picture or AI clip ------------------------------------------------
# It hears what the picture shows (a yard in the open, a kitchen, a man striking an iron bar) and, from a clip, when
# things happen in it; the description says which sound is wanted. Its own environment (tools/engines/mmaudio).
MM_VARIANT = "large_44k_v2"
MM_SURE = 0.85    # a found sound heard this surely as the wanted one is not made again by MMAudio to compare
MM_NEG = "music, melody, singing, speech, talking, voices, narration, low quality, distortion, noise"


def mm_home() -> Path:
    return config.TOOLS / "engines" / "mmaudio"


def mm_python() -> Path:
    return mm_home() / ".venv" / ("Scripts/python.exe" if config.IS_WINDOWS else "bin/python")


def mm_ready() -> bool:
    """MMAudio installed here with its weights (fetched when it was installed), and not failing in this run (with "GPU
    thuê": on the rented machine)."""
    if config.rented() or _peer() is not None:
        return _GEN_FAILED.get("mmaudio", 0) < time.time()
    return (mm_python().exists() and (mm_home() / "weights" / f"mmaudio_{config.get('mmaudio_variant') or MM_VARIANT}.pth").exists()
            and _GEN_FAILED.get("mmaudio", 0) < time.time())


def mm_run(items: list[dict], log=print) -> dict:
    """items: [{key, prompt, negative, seconds, video, image, seed, out(.wav)}] -> {key: {ok} | {error}}: one MMAudio
    process for all of them (the model is loaded once). Raises SfxError when MMAudio itself does not run."""
    if config.rented():   # "GPU thuê": the same sounds made on the rented GPU, each written to its "out"
        from .. import gpu_remote, rent

        try:
            rent.ensure(log, {"sfx"})   # MMAudio's weights may still be coming in the background
            return gpu_remote.sfx(items, config.get("mmaudio_variant") or MM_VARIANT)
        except rent.RentError as e:
            raise SfxError(f"MMAudio trên GPU thuê không chạy được: {e}") from e
        except (gpu_remote.GpuError, http.HttpError) as e:
            raise SfxError(f"MMAudio trên GPU thuê không chạy được: {e}") from e
    peer = _peer()
    if peer is not None:   # the video's sound step on another of the owner's machines (app/peerjob.py)
        from .. import gpu_remote, peerjob

        try:
            return gpu_remote.sfx(items, config.get("mmaudio_variant") or MM_VARIANT, box=peerjob.box(peer, "sfx"))
        except (peerjob.PeerError, ValueError, gpu_remote.GpuError, http.HttpError) as e:
            raise SfxError(f"MMAudio trên máy {'phụ' if peer == '*' else peer} không chạy được: {e}") from e
    work = _store() / "mmaudio"
    work.mkdir(parents=True, exist_ok=True)
    result = work / "result.json"
    result.unlink(missing_ok=True)
    job = {"home": str(mm_home()), "variant": config.get("mmaudio_variant") or MM_VARIANT, "steps": 25, "cfg": 4.5, "items": items, "result": str(result)}
    (work / "job.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    try:   # the picture models leave the card first: MMAudio needs ~8 GB of it
        from ..setup import comfy

        comfy.free_memory()
    except Exception:  # noqa: BLE001
        pass
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "HF_HOME": str(mm_home() / "hf")}
    p = subprocess.Popen([str(mm_python()), str(config.ENGINE_WORKERS / "mmaudio_worker.py"), str(work / "job.json")], stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=env, cwd=str(mm_home()))
    tail: list[str] = []
    import threading

    # a stuck model must not hold the video: the first load (and a first download) gets 20 minutes, each sound 90 seconds
    limit = threading.Timer(1200 + 90 * len(items), p.kill)
    limit.daemon = True
    limit.start()
    try:
        with proc.tracked(p):   # killed at once when the video is cancelled
            for line in p.stdout:
                if line.strip() and not line.startswith("DONE "):
                    tail = (tail + [line.strip()])[-8:]
        p.wait(timeout=60)
    except BaseException:
        p.kill()
        raise
    finally:
        limit.cancel()
    proc.check()
    got = _json(result, None)
    if p.returncode != 0 or not isinstance(got, dict):
        raise SfxError("MMAudio không chạy được: " + (" ".join(tail)[-300:] or f"mã lỗi {p.returncode}"))
    return got


def _picture(c: dict) -> dict:
    pic = c.get("picture") or {}
    return {"video": str(pic.get("video") or ""), "image": str(pic.get("image") or "")}


def _mm_made(cues: list[dict], keys: list[int], out: dict[int, Path], log, heard: dict) -> None:
    """Each cue's sound made by MMAudio from its scene's picture, listened to, and used where it is heard as the wanted
    sound MORE surely than what the libraries gave (or where they gave nothing)."""
    keys = keys[:GEN_MAX]
    if not keys:   # every effect already heard as surely right: nothing to make (an empty list sent to the rented GPU
        return     # was refused, and MMAudio then counted as broken for six hours, the places' beds too)
    work = _store() / "mmaudio"
    work.mkdir(parents=True, exist_ok=True)
    items = []
    for k in keys:
        c = cues[k]
        items.append({"key": str(k), "prompt": c["want"].strip().rstrip("."), "negative": MM_NEG, "seed": random.randint(1, 2**31 - 1),
                      "seconds": 10.0 if c.get("ambience") else min(10.0, max(2.0, float(c["seconds"]) + 1.0)),
                      **({} if c.get("ambience") else _picture(c)), "out": str(work / f"{k}.wav")})
    try:
        res = mm_run(items, log)
    except SfxError as e:
        _GEN_FAILED["mmaudio"] = time.time() + 6 * 3600
        log(f"{str(e)[:300]} - dùng tiếng tìm được trong thư viện.")
        return
    made: list[tuple[int, dict, dict]] = []
    for k in keys:
        c, wav = cues[k], work / f"{k}.wav"
        if not (res.get(str(k)) or {}).get("ok") or not wav.exists():
            continue
        mp3 = wav.with_suffix(".mp3")
        try:
            proc.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(wav), "-b:a", "192k", str(mp3)])
            pic = _picture(c)
            made.append((k, c, keep(mp3, c["want"], bool(c.get("ambience")), "mmaudio", pic["video"] or pic["image"])))
        except Exception as e:  # noqa: BLE001
            log(f"Bỏ tiếng MMAudio \"{c['want'][:50]}\": {str(e)[:120]}")
        finally:
            wav.unlink(missing_ok=True)
            mp3.unlink(missing_ok=True)
    errs = [str((res.get(str(k)) or {}).get("error") or "") for k in keys if (res.get(str(k)) or {}).get("error")]
    if not made:
        log(f"MMAudio chưa tạo được tiếng nào ({(errs or ['không rõ lỗi'])[0][:200]}).")
        return
    scores = listen([{"key": f"m{t}", "path": row["path"], "want": c["want"], "ambience": c.get("ambience", False)} for t, (_, c, row) in enumerate(made)], log)
    won = new = 0
    for t, (k, c, row) in enumerate(made):
        s = (scores or {}).get(f"m{t}") or {}
        if scores is not None:
            need = P_ALONE if c.get("beat") else P_EFFECT
            if "error" in s or float(s.get("p") or 0) < need or float(s.get("cos") or 0) < COS_MIN:
                _drop(row)
                continue
            if k in out and float(s.get("p") or 0) <= float((heard.get(k) or {}).get("p") or 0) + 0.02:
                continue   # the library's recording is heard as surely: it stays (the made one stays in the library)
        elif k in out:
            continue       # nothing to compare with: what was found stays
        try:
            was = k in out
            out[k] = shape(Path(row["path"]), Path(c["out"]), c["seconds"], c.get("ambience", False), c.get("hits"), c.get("space"))
            heard[k] = s or None
            won += was
            new += not was
        except SfxError as e:
            log(f"Bỏ qua tiếng \"{c['want'][:50]}\": {e}")
    log(f"MMAudio tạo {len(made)} tiếng theo hình của cảnh: {new} tiếng cho cảnh chưa có, {won} tiếng nghe đúng hơn bản tìm trên mạng nên được thay"
        + (f" ({len(errs)} tiếng lỗi)." if errs else "."))


def make(want: str, seconds: float, ambience: bool, log=print) -> dict:
    """One sound made on this machine from its description, kept in the library. Returns its library row."""
    from ..setup import comfy
    from . import images

    comfy.ensure_running(log)
    gens = _generators()
    if not gens:
        raise SfxError("chưa có model tiếng động trên máy")
    last: Exception | None = None
    for g in gens:
        cap = min(g["seconds"], 47.0) if ambience else g["seconds"]
        length = min(cap, max(20.0, seconds)) if ambience else min(cap, max(3.0, seconds + 1.0))
        prompt = want.strip().rstrip(".") + (g["bed"] if ambience else g["fx"])
        wf = images.build_workflow(g["workflow"], {"%PROMPT%": prompt, "%NEGATIVE%": "music, melody, singing, speech, talking, low quality, distortion",
                                                   "%SEED%": random.randint(1, 2**31 - 1), "%SECONDS%": float(round(length, 1))})
        try:
            data = images.comfy_run(wf, "audio", timeout=900)
        except images.ImageError as e:   # this model does not run here (ComfyUI too old for it...): the next one
            last = e
            if len(gens) > 1:
                _GEN_FAILED[g["source"]] = time.time() + 6 * 3600
                log(f"Model tiếng động {g['source']} chưa chạy được trên máy ({str(e)[:120]}): dùng {gens[-1]['source']}.")
            continue
        if len(data) < 2000:
            last = SfxError("model tiếng động không trả về âm thanh")
            continue
        tmp = _store() / f"{_gen_id(want, ambience)}.mp3"
        tmp.write_bytes(data)
        return keep(tmp, want, ambience, g["source"])
    raise last or SfxError("model tiếng động không trả về âm thanh")


def _made(cues: list[dict], left: list[int], out: dict[int, Path], log, heard: dict | None = None) -> None:
    """The cues nothing in the libraries fits: each sound is made on this machine, then LISTENED to like any other -
    only one heard as the wanted sound is used and stays in the library."""
    from . import images

    made: list[tuple[int, dict, dict]] = []
    for k in left[:GEN_MAX]:
        c = cues[k]
        try:
            made.append((k, c, make(c["want"], c["seconds"], c.get("ambience", False), log)))
        except (SfxError, images.ImageError) as e:
            log(f"Chưa tạo được tiếng \"{c['want'][:50]}\" trên máy: {str(e)[:160]}")
            if not made:   # the model itself is not answering: no point in asking for the rest
                return
    if not made:
        return
    scores = listen([{"key": f"g{t}", "path": row["path"], "want": c["want"], "ambience": c.get("ambience", False)} for t, (_, c, row) in enumerate(made)], log)
    good = 0
    for t, (k, c, row) in enumerate(made):
        s = None
        if scores is not None:
            s = scores.get(f"g{t}") or {}
            need = P_ALONE if c.get("beat") else P_EFFECT
            if "error" in s or float(s.get("p") or 0) < need or float(s.get("cos") or 0) < COS_MIN:
                _drop(row)
                continue
        try:
            out[k] = shape(Path(row["path"]), Path(c["out"]), c["seconds"], c.get("ambience", False), c.get("hits"), c.get("space"))
            good += 1
            if heard is not None and s:
                heard[k] = s
        except SfxError as e:
            log(f"Bỏ qua tiếng \"{c['want'][:50]}\": {e}")
    log(f"Tạo tiếng động trên máy ({made[0][2].get('source') or 'Stable Audio'}): {len(made)} tiếng, giữ {good} tiếng nghe đúng và lưu vào thư viện.")


def fetch(cand: dict, out: Path, seconds: float, ambience: bool) -> Path:
    """Download the chosen sound (kept in data/sfx/web), cut it to start on the sound itself, bring it to the
    level every effect shares, and write it to `out`."""
    return shape(raw_file(cand, ambience), out, seconds, ambience)


def raw_file(cand: dict, ambience: bool = False) -> Path:
    """The recording itself on this machine: a file of the pack or the owner's, or downloaded once into data/sfx/web."""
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
    return raw


# --- counted hits: "four slow strikes on the iron bar", "tapping twice" ---------------------------------------------
# No library recording and no sound model keeps a count: a recording of someone tapping taps ten times, a recording of a
# bell strikes when it likes, and an effect is cut to its few seconds wherever that falls. So a counted sound is found
# (or made) as ONE hit, cut at the end of that hit, and laid down the asked number of times at a steady pace.
_NUM = {"once": 1, "one": 1, "single": 1, "twice": 2, "thrice": 3, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
        **{str(k): k for k in range(2, 9)}}
_HIT_WORDS = r"(?:times|strikes?|knocks?|taps?|raps?|clangs?|blows?|hits?|thumps?|claps?|beats?|bangs?|chimes?|tolls?|strokes?|thuds?|slaps?|stomps?|pounds?)"
_STRUCK = re.compile(r"\b(tap|knock|strik|struck|clang|rap|hit|thump|thud|clap|bang|chime|toll|beat|stomp|slap|pound|gong|kẻng|gõ)", re.I)
_METAL = re.compile(r"clang|iron|metal|steel|bell|gong|chime|toll|anvil|rail|kẻng|pot|pan|bowl", re.I)


def counted(want: str) -> dict | None:
    """{n, single, spacing, tail} for a struck sound asked for a number of times (one to eight), else None. `single`: the
    same sound described as one hit, for the search, the listener and the sound model."""
    w = " ".join(str(want or "").lower().split())
    if not _STRUCK.search(w):   # a rooster crowing twice is two crows, each longer than a hit: left as it is
        return None
    m = (re.search(r"\b(once|twice|thrice)\b", w)
         or re.search(rf"\b(one|single|two|three|four|five|six|seven|eight|[2-8])\s+(?:[a-z-]+\s+){{0,2}}?{_HIT_WORDS}\b", w))
    if not m or _NUM.get(m.group(1), 0) < 1:
        return None
    n = _NUM[m.group(1)]
    slow = bool(re.search(r"\bslow(ly)?\b", w))
    single = w[:m.start()] + re.sub(rf"^{m.group(1)}\s*(times\b)?", "", w[m.start():m.end()]) + w[m.end():]
    single = re.sub(r"\b(slow(ly)?|then silence|then stopping)\b", "", single)
    single = re.sub(r"\s+", " ", re.sub(r"\s+,", ",", single)).strip(" ,") + ", a single hit"
    metal = bool(_METAL.search(w))
    return {"n": n, "single": single, "spacing": (1.4 if slow else 0.9) if metal else (0.7 if slow else 0.34),
            "tail": 1.8 if metal else 0.4}


def _first_hit(wav: Path, cap: float) -> float:
    """Where the first hit of a recording ends (seconds; the recording starts on it): before the next hit starts, at
    most `cap`. Read from the loudness every 10 ms: the next hit is a rise back above half the peak after a fall."""
    import array
    import wave

    with wave.open(str(wav), "rb") as f:
        rate, ch, data = f.getframerate(), f.getnchannels(), array.array("h", f.readframes(f.getnframes()))
    step = max(1, rate // 100) * ch   # 10 ms of interleaved samples
    env = [max((abs(x) for x in data[k:k + step]), default=0) for k in range(0, len(data), step)]
    if not env or max(env) == 0:
        return cap
    peak, low = max(env[:30] or env), False
    for k, e in enumerate(env):
        if k < 6:
            continue
        if e < 0.2 * peak:
            low = True
        elif low and e >= 0.45 * peak:
            return max(0.08, min(cap, k / 100 - 0.01))
    return min(cap, len(env) / 100)


def _lay_hits(single: Path, out: Path, hits: dict) -> None:
    """The one hit laid down hits["n"] times, hits["spacing"] seconds apart (each rings on under the next)."""
    n, gap = int(hits["n"]), float(hits["spacing"])
    chain = f"[0:a]asplit={n}" + "".join(f"[s{k}]" for k in range(n)) + ";"
    chain += "".join(f"[s{k}]adelay={int(k * gap * 1000)}:all=1[d{k}];" for k in range(n))
    chain += "".join(f"[d{k}]" for k in range(n)) + f"amix=inputs={n}:normalize=0:duration=longest[m]"
    subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(single), "-filter_complex", chain, "-map", "[m]", "-c:a", "pcm_s16le", str(out)],
                   stdin=subprocess.DEVNULL, check=True, capture_output=True)


# --- where the sound is: near or far, in a room, a large hall or the open air ----------------------------------------
# A library recording is made close to the microphone in a dead room. Laid as it is, the village kẻng across the yard
# sounds as if struck beside the listener's ear, and a knock in a kitchen has no kitchen around it: that is what makes it
# sound pasted on. So every effect is placed: a far sound loses its top and its level and comes mostly as echo; a sound
# indoors gets the reverberation of a room of that size.
_FAR = re.compile(r"\b(distant|distance|far|far-?off|faint|faintly|across (the|a|an) \w+|from outside|outside the|down the (lane|road|path)|"
                  r"echoing|ringing out|carrying|over the (fields?|village|yard))\b", re.I)
_CLOSE = re.compile(r"\b(close|hand|hands|palm|finger|fingers|pen|nib|page|pages|paper|book|notebook|ledger|abacus|teapot|teacup|cup|bowl|"
                    r"spoon|chopsticks?|on (a|the) table|in (her|his) hands?|lighter|match|matches|coin|coins)\b", re.I)
_HALL = re.compile(r"\b(granary|storehouse|store ?room|warehouse|hall|barn|temple|pagoda|church|meeting house|communal house|"
                   r"đình|cave|tunnel|corridor|stairwell|gymnasium|factory)\b", re.I)
_ROOM = re.compile(r"\b(kitchen|room|bedroom|hut|cottage|interior|indoors?|inside|house|home|cabin|shop|office|classroom|attic|"
                   r"veranda|loft|bathroom|cellar)\b", re.I)
_OPEN = re.compile(r"\b(yard|courtyard|field|fields|paddy|plot|road|lane|path|street|outside|outdoors?|village|market|riverbank|river|"
                   r"pond|well|gate|stall|garden|forest|hill|beach|square|threshing floor|dyke|dike|open air)\b", re.I)
_INSIDE = re.compile(r"\b(inside|interior|indoors)\b", re.I)
# things that are out of doors and usually some way off, whatever room the scene is in (a rooster heard from a kitchen)
_OUT_THERE = re.compile(r"\b(rooster|cock|crowing|dogs? bark|barking|buffalo|cows?|thunder|church bell)\b", re.I)


def _room_of(text: str) -> str | None:
    if _OPEN.search(text) and not _INSIDE.search(text):
        return "open"
    if _HALL.search(text):
        return "large"
    if _ROOM.search(text) or _INSIDE.search(text):
        return "small"
    return None


def space_of(want: str, picture: str = "", place: str = "", look: str = "") -> dict:
    """{"dist": "close" | "near" | "far", "room": "small" | "large" | "open"} for an effect: the distance from what the
    director said about the sound; the place from the sound's own words ("in the granary"), else the scene's named place
    ("the cooperative granary yard") and its look, else the picture."""
    w = str(want or "")
    if _OUT_THERE.search(w):
        return {"dist": "far", "room": "open"}
    dist = "far" if _FAR.search(w) else "close" if _CLOSE.search(w) else "near"
    room = next((r for r in (_room_of(str(t or "")) for t in (w, place, look, picture)) if r), "open")
    return {"dist": dist, "room": room}


# (reverberation time s, how much of it is heard, its top) per room; a far sound hears more of the room than of itself
_ROOMS = {"small": (0.45, 0.8, 5500), "large": (1.7, 0.7, 4000), "open": (0.9, 0.25, 3500)}
_DIST = {"close": (0.0, 0.6, 12000, 0.0), "near": (-2.0, 1.0, 9000, 0.0), "far": (-8.0, 2.0, 3200, 180.0)}   # dB, wet x, lowpass, highpass


def _ir(room: str) -> Path:
    """The impulse response of a room of that kind (made once on this machine): decaying noise, darker as it fades."""
    rt, _, top = _ROOMS[room]
    f = _store() / f"ir_{room}_v1.wav"
    if not f.exists():
        decay = f"exp(-6.9*t/{rt})"
        # an open place answers late and sparsely (a wall or a house across the yard), a room at once
        start = "gte(t,0.06)*" if room == "open" else ""
        subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-f", "lavfi", "-i",
                        f"aevalsrc='{start}(random(1)*2-1)*{decay}|{start}(random(2)*2-1)*{decay}':s=48000:d={rt:.2f}",
                        "-af", f"lowpass=f={top},afade=t=out:st={rt * 0.8:.2f}:d={rt * 0.2:.2f}", "-c:a", "pcm_s16le", str(f)],
                       stdin=subprocess.DEVNULL, check=True, capture_output=True)
    return f


def _place(cut: Path, space: dict) -> float:
    """Put the sound where it is (space_of): its distance (top, bottom, level) and the room around it, in place.
    Returns the level change in dB the distance asks for (applied with the loudness, which would otherwise undo it)."""
    room = space.get("room") if space.get("room") in _ROOMS else "open"
    db, wet_x, low, high = _DIST.get(space.get("dist") or "near", _DIST["near"])
    rt, wet, _ = _ROOMS[room]
    wet = min(0.9, wet * wet_x)
    tone = f"lowpass=f={low}" + (f",highpass=f={high:.0f}" if high else "")
    placed = cut.with_suffix(".placed.wav")
    # afir gives the echo alone: the sound itself (dry) and its echo (wet) are mixed here
    graph = (f"[0:a]{tone},apad=pad_dur={rt + 0.2:.2f},asplit[d][s];[1:a]aresample=48000[ir];"
             f"[s][ir]afir=gtype=none:irnorm=2,volume={wet:.2f}[w];[d][w]amix=inputs=2:normalize=0:duration=longest,alimiter=limit=0.95[o]")
    try:
        subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(cut), "-i", str(_ir(room)), "-filter_complex", graph,
                        "-map", "[o]", "-c:a", "pcm_s16le", str(placed)], stdin=subprocess.DEVNULL, check=True, capture_output=True)
        placed.replace(cut)
    except (subprocess.CalledProcessError, OSError):   # the sound stays dry rather than being lost
        placed.unlink(missing_ok=True)
        return 0.0
    return db


def shape(raw: Path, out: Path, seconds: float, ambience: bool, hits: dict | None = None, space: dict | None = None) -> Path:
    """Cut to start on the sound, cleaned (no rumble under 70 Hz, no harsh top over 12 kHz, no click at the start),
    brought to a common loudness by its average (a long sound is never as loud as the voice; the peak is capped).
    hits (see counted): only the first hit of the recording is kept, laid down the asked number of times.
    space (see space_of): the effect is placed at its distance and in its room."""
    ff = config.find_tool("ffmpeg")
    out.parent.mkdir(parents=True, exist_ok=True)
    cut = out.with_suffix(".cut.wav")
    # a bed skips the first second (handling noise) and keeps a long stretch; an effect starts exactly where
    # the sound starts, so it lands on the moment the director placed it
    trim = f"atrim=start=1:end={1 + max(20.0, seconds):.1f},asetpts=PTS-STARTPTS" if ambience else f"silenceremove=start_periods=1:start_threshold=-42dB,atrim=0:{max(1.0, seconds, (hits or {}).get('tail', 0)):.1f}"
    clean = "highpass=f=70,lowpass=f=12000" + ("" if ambience else ",afade=t=in:d=0.015")
    try:
        subprocess.run([ff, "-y", "-v", "error", "-i", str(raw), "-af", trim + "," + clean + ",aresample=48000", "-ac", "2", "-c:a", "pcm_s16le", str(cut)], stdin=subprocess.DEVNULL, check=True, capture_output=True)
        if hits and not ambience:
            one, laid = out.with_suffix(".one.wav"), out.with_suffix(".laid.wav")
            try:
                end = _first_hit(cut, float(hits["tail"]))
                fade = min(0.25, end / 3)
                subprocess.run([ff, "-y", "-v", "error", "-i", str(cut), "-af", f"atrim=0:{end:.3f},afade=t=out:st={end - fade:.3f}:d={fade:.3f}",
                                "-c:a", "pcm_s16le", str(one)], stdin=subprocess.DEVNULL, check=True, capture_output=True)
                if int(hits["n"]) > 1:
                    _lay_hits(one, laid, hits)
                    laid.replace(cut)
                else:
                    one.replace(cut)
            finally:
                one.unlink(missing_ok=True)
                laid.unlink(missing_ok=True)
        extra = 0.0
        if space and not ambience:
            extra = _place(cut, space)
        mean, peak = _level(cut)
        # beds and effects alike by their average level (effects a little louder), the peak never past -6 dB: an effect
        # used to be pushed to its peak, so a long sound came out as loud as the narrator
        gain = min(-24.0 - mean, -6.0 - peak) if ambience else min(-21.0 - mean + extra, -6.0 - peak, 30.0)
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


def _forget(cand: dict, want: str) -> None:
    """A sound the listener found NOT to be what it was once chosen for: it is no longer offered for that."""
    credits = _store() / "credits.json"
    rows = _json(credits, [])
    for r in rows:
        if r.get("id") == cand.get("id") and want in (r.get("wants") or []):
            r["wants"] = [w for w in r["wants"] if w != want]
            credits.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
            return


def _round(cues: list[dict], left: list[int], lookup, out: dict[int, Path], log, heard: dict | None = None) -> None:
    """One pass of the sound editor over the cues still open, with candidates from `lookup`: the editor ranks the
    ones that clearly are the sound, the machine listens to them, and the best one it hears as that sound is used."""
    todo = []
    for k in left:
        c = cues[k]
        cands = lookup(c["want"], c.get("ambience", False))
        if c.get("beat"):  # heard alone: it must last
            cands = [x for x in cands if x["seconds"] >= c["seconds"] - 0.5]
        cands = [x for x in cands if x["id"] not in (c.get("tried") or [])]   # already heard (and turned down) for this cue
        if cands:
            todo.append((k, {**c, "candidates": cands}))
    if not todo:
        return
    picks = choose([c for _, c in todo])
    tries: list[tuple[int, dict, dict, Path]] = []
    for n, (k, c) in enumerate(todo):
        for cand in picks.get(n) or []:
            cues[k].setdefault("tried", []).append(cand["id"])
            try:
                tries.append((k, c, cand, raw_file(cand, c.get("ambience", False))))
            except SfxError as e:
                log(f"Bỏ qua một bản của tiếng \"{c['want'][:50]}\": {e}")
    if not tries:
        return
    scores = listen([{"key": f"{k}:{t}", "path": str(raw), "want": c["want"], "ambience": c.get("ambience", False)} for t, (k, c, _, raw) in enumerate(tries)], log)
    best: dict[int, tuple] = {}
    for t, (k, c, cand, raw) in enumerate(tries):
        s = (scores or {}).get(f"{k}:{t}") or {}   # (listen() raises rather than return nothing for these tries)
        need = P_ALONE if c.get("beat") else P_EFFECT
        if "error" in s or float(s.get("p") or 0) < need or float(s.get("cos") or 0) < COS_MIN:
            _forget(cand, c["want"])
            continue
        if k not in best or s["p"] > best[k][0]:
            best[k] = (float(s["p"]), cand, raw, s)
    for k, (p, cand, raw, s) in best.items():
        c = cues[k]
        try:
            out[k] = shape(raw, Path(c["out"]), c["seconds"], c.get("ambience", False), c.get("hits"), c.get("space"))
            _remember(cand, c["want"])
            if heard is not None:
                heard[k] = s
        except SfxError as e:
            log(f"Bỏ qua tiếng \"{c['want'][:50]}\": {e}")
    if scores is not None:
        lost = [cues[k]["want"] for k in dict.fromkeys(k for k, *_ in tries) if k not in best]
        if lost:
            log(f"Nghe thử: bỏ {len(lost)} tiếng không đúng là tiếng cần ({'; '.join(w[:40] for w in lost[:4])}).")


def find(cues: list[dict], log=print, heard: dict | None = None) -> dict[int, Path]:
    """cues: [{want, line, seconds, ambience, beat, out}] -> {cue number: file ready for the mix}.
    The sounds on this machine come first (the pack shipped with the app, and everything downloaded or made for
    earlier videos); the web is only asked for what is still missing; what is still missing after that is made on
    this machine when it has the sound model. Never raises for a missing sound: a cue nothing fits simply gets no file.

    With "GPU thuê" the web is not searched: what the library on this machine has is used (chosen and listened to here,
    as always), and only the sounds still missing go to MMAudio on the rented GPU, made from the scene's picture; each one
    made is kept here with its words (keep), so a later video asking for the same sound finds it and the GPU makes only
    what the library still lacks."""
    out: dict[int, Path] = {}
    heard = heard if heard is not None else {}
    if cues and _peer() is None and not ears():   # never chosen by name alone: the step stops and says why (preflight_steps.music); on a peer it listens there
        raise NoEars(no_ears_reason())
    _round(cues, list(range(len(cues))), local, out, log, heard)
    here = len(out)
    left = [k for k in range(len(cues)) if k not in out]
    if left and enabled() and not config.rented():
        qs = queries([cues[k] for k in left])   # searched as a sound librarian would, not by the first words of the cue
        _round(cues, left, lambda text, amb: search(text, amb, phrases=qs.get(text)), out, log, heard)
        left = [k for k in range(len(cues)) if k not in out]
        if left:   # still missing (nothing right was found, or nothing was heard as right): other words, the next page
            _round(cues, left, lambda text, amb: search(text, amb, deeper=True, phrases=qs.get(text)), out, log, heard)
        if len(out) == here and all(t > time.time() for k, t in _throttled.items() if k != "freesound"):
            log("Thư viện tiếng động miễn phí trên mạng đang giới hạn lượt tìm (nhập API key Freesound miễn phí ở trang Kết nối để có hạn mức lớn hơn).")
    got = len(out)
    if mm_ready():   # every effect not already heard as surely right is also made from its picture; the better one is used
        _mm_made(cues, [k for k in range(len(cues)) if not cues[k].get("ambience") and (k not in out or float((heard.get(k) or {}).get("p") or 0) < MM_SURE)], out, log, heard)
    left = [k for k in range(len(cues)) if k not in out]
    if left and can_make():
        _made(cues, left, out, log, heard)
    elif left and mm_ready():   # a place's bed nothing fits, and no other maker here (effects were tried just above)
        beds = [k for k in left if cues[k].get("ambience")]
        if beds:
            _mm_made(cues, beds, out, log, heard)
    skipped = len(cues) - len(out)
    if cues:
        log(f"Biên tập âm thanh: {here} tiếng có sẵn trên máy, {got - here} tiếng tải mới (CC0)" + (f", {len(out) - got} tiếng tạo trên máy" if len(out) > got else "")
            + (f", bỏ {skipped} tiếng vì không có bản nào đúng." if skipped else "."))
    return out
