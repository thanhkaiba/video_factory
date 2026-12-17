"""A video's timeline: its shots in order, each with what the viewer will see and hear, and the owner's verdict on it.

The owner, 2026-12-13: the script comes out into a tool like a video editor, a timeline with the sketches; once approved
the prompts go to Flow (or are copied by hand) and each picture is uploaded onto its slot; the sound joins the timeline,
then the clips replace the pictures; export, YouTube, Facebook and a manual post at the end. The timeline is the one
place all of that lives, so nothing about a video is spread over loose folders again (Tập 5 was).

data/projects/<id>/timeline.json:
    shots[]   id, scenes, dur, lines[{scene, at, dur, text, who, narr, wav}], prompt{picture, motion, flow}, sketch,
              picture{cur, versions[{file, from, at, note}]}, clip{cur, versions[{file | parts[], from, at}], stale},
              sound{own, gain, mute[[a, b]]}, ok{picture, clip}: "ok" | "bad" | "", note
    music{file, level, duck}, sfx[{at, file, gain}], finish{...}, publish{...}, flow{dir, url}
Every file a version names stays where it was made or was copied to data/projects/<id>/timeline/ (an upload, an edit):
a version is never overwritten, so the owner can always step back.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import time
import wave
from pathlib import Path

from . import config

FPS = 24
SIZE = (1280, 720)
_lock = threading.RLock()

FINISH = {   # what the export puts over the pictures and under them; the preview on the page draws the same
    "watermark": {"on": True, "file": "", "x": 0.022, "y": 0.035, "h": 0.15, "opacity": 0.94},
    "subs": {"on": True, "burn": False, "size": 0.052, "y": 0.92, "chars": 42, "talk": "#FFD75E"},   # chars: a cue's longest; talk: dialogue colour
    "color": {"bright": 0.0, "contrast": 1.0, "sat": 1.0, "warm": 0.0, "grain": 0.0},
    "narr_lufs": -16.0, "loud": -14.0,
    "pace_max": 6.0,   # a shot longer than this many seconds is marked on the timeline (the reference channel cuts every ~3 s)
}


# the rows of the editor, top to bottom as drawn: what is higher covers what is lower (owner, 2026-12-13: "ảnh 1 dòng
# riêng, video 1 dòng riêng ... chồng ảnh hay video lên trên ... nút lock từng dòng"). A hidden row is left out of the
# export too (hiding Video shows the pictures under the clips); a locked row cannot be changed.
TRACKS = ("ov2", "ov1", "vid", "pic", "fx", "voice", "sfx", "music")


def _file(vid: int) -> Path:
    return config.DATA / "projects" / str(vid) / "timeline.json"


def work(vid: int) -> Path:
    """Where the timeline keeps what it makes: uploads, edits, thumbnails, pieces, exports."""
    d = config.DATA / "projects" / str(vid) / "timeline"
    d.mkdir(parents=True, exist_ok=True)
    return d


_LEN: dict[str, float] = {}


def seconds(f: Path | str) -> float:
    """How long a sound or video file plays (0 when it cannot be read); remembered until the file changes (the page
    asks for every clip's length each time it loads)."""
    f = Path(f)
    if not f.is_file():
        return 0.0
    st = f.stat()
    key = f"{f}|{st.st_size}|{st.st_mtime_ns}"
    if not _LEN:
        try:
            _LEN.update(json.loads((config.DATA / "timeline_lengths.json").read_text(encoding="utf-8")))
        except (OSError, ValueError):
            _LEN["_"] = 0.0
    if key not in _LEN:
        _LEN[key] = _seconds(f)
        try:   # kept on disk: the first page load after a restart does not probe a hundred clips again
            tmp = config.DATA / "timeline_lengths.json.tmp"
            tmp.write_text(json.dumps(_LEN), encoding="utf-8")
            tmp.replace(config.DATA / "timeline_lengths.json")
        except OSError:
            pass
    return _LEN[key]


def _seconds(f: Path) -> float:
    if f.suffix.lower() == ".wav":
        try:
            with wave.open(str(f)) as w:
                return w.getnframes() / float(w.getframerate())
        except (wave.Error, EOFError):
            pass
    try:
        r = subprocess.run([config.find_tool("ffprobe") or "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                           capture_output=True, text=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return float(r.stdout.strip() or 0)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return 0.0


def guess_seconds(text: str) -> float:
    """A line not yet spoken: about 4.5 syllables (Vietnamese words) a second, never under 2 s."""
    return max(2.0, len(re.findall(r"\w+", text or "")) / 4.5 + 0.4)


# ---------------------------------------------------------------- load / save

def load(vid: int) -> dict | None:
    f = _file(vid)
    if not f.exists():
        return None
    return json.loads(f.read_text(encoding="utf-8"))


def _hist(vid: int, kind: str) -> Path:
    d = work(vid) / "history" / kind
    d.mkdir(parents=True, exist_ok=True)
    return d


def save(vid: int, doc: dict, undoable: bool = True) -> None:
    """Written whole to a side file first: a crash mid-write never leaves half a timeline. The timeline as it was goes
    on the undo list first (the last 200), and anything undone before is forgotten, as in every editor."""
    with _lock:
        f = _file(vid)
        f.parent.mkdir(parents=True, exist_ok=True)
        if undoable and f.exists():
            u = _hist(vid, "undo")
            shutil.copyfile(f, u / f"{time.time_ns()}.json")
            for old in sorted(u.glob("*.json"))[:-200]:
                old.unlink(missing_ok=True)
            for old in _hist(vid, "redo").glob("*.json"):
                old.unlink(missing_ok=True)
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(f)


def undo(vid: int, redo: bool = False) -> bool:
    """One step back (or forward again). False when there is nothing to undo."""
    with _lock:
        src, dst = (_hist(vid, "redo"), _hist(vid, "undo")) if redo else (_hist(vid, "undo"), _hist(vid, "redo"))
        snaps = sorted(src.glob("*.json"))
        if not snaps:
            return False
        f = _file(vid)
        shutil.copyfile(f, dst / f"{time.time_ns()}.json")
        snaps[-1].replace(f)
        return True


def _migrate(doc: dict) -> None:
    """Older timelines kept one music file and a list of effects: now every sound is an item on its own track
    (music, sfx), each with its place, trim, level and fades, and the picture effects have a track of their own."""
    if "audio" not in doc:
        items = []
        mu = doc.get("music") or {}
        if mu.get("file"):
            items.append({"id": "m1", "track": "music", "file": mu["file"], "at": 0.0, "cut_in": 0.0, "dur": 0.0, "gain": float(mu.get("level", 0.16)),
                          "duck": float(mu.get("duck", 0.45)), "fade_in": 2.0, "fade_out": 4.0, "name": Path(mu["file"]).name})
        for k, e in enumerate(doc.get("sfx") or [], 1):
            items.append({"id": f"x{k}", "track": "sfx", "file": e["file"], "at": float(e["at"]), "cut_in": 0.0, "dur": 0.0, "gain": float(e.get("gain", 1.0)),
                          "duck": 1.0, "fade_in": 0.0, "fade_out": 0.0, "name": Path(e["file"]).name})
        doc["audio"] = items
    doc.pop("music", None)
    doc.pop("sfx", None)
    doc.setdefault("fx", [])
    doc.setdefault("overlays", [])
    tr = doc.setdefault("tracks", {})
    for k in TRACKS:
        tr.setdefault(k, {"lock": False, "hide": False})
    for s in doc.get("shots") or []:
        s.setdefault("cut_in", 0.0)


def get(vid: int) -> dict:
    """The video's timeline, made from its storyboard (and its Flow folder, when it has one) the first time."""
    with _lock:
        doc = load(vid)
        if doc is None:
            doc = build(vid)
            _migrate(doc)
            save(vid, doc, undoable=False)
        _migrate(doc)
        for k, v in FINISH.items():   # settings added after the timeline was made
            if isinstance(v, dict):
                doc.setdefault("finish", {}).setdefault(k, {})
                for kk, vv in v.items():
                    doc["finish"][k].setdefault(kk, vv)
            else:
                doc.setdefault("finish", {}).setdefault(k, v)
        return doc


def storyboard(vid: int) -> dict:
    f = config.DATA / "projects" / str(vid) / "storyboard.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"scenes": []}


# ---------------------------------------------------------------- made from the script

def _sketch(vid: int, scene: int) -> str:
    f = config.DATA / "projects" / str(vid) / "sketch" / f"{scene - 1:03d}.png"
    return str(f) if f.exists() else ""


def _who(sc: dict) -> str:
    sp = [s for s in (sc.get("speakers") or []) if s]
    return sp[0] if sp else "narrator"


def _version(file: str | Path, src: str, note: str = "") -> dict:
    return {"file": str(file), "from": src, "at": time.time(), "note": note}


def _shot(sid: str, scenes: list[int], sb: dict, vid: int) -> dict:
    sc = sb.get("scenes") or []
    first = sc[scenes[0] - 1] if 0 < scenes[0] <= len(sc) else {}
    return {"id": sid, "scenes": scenes, "dur": 0.0, "lines": [],
            "prompt": {"picture": " ".join((sc[n - 1].get("image_prompt") or "") for n in scenes if 0 < n <= len(sc)).strip(),
                       "motion": " ".join((sc[n - 1].get("video_prompt") or "") for n in scenes if 0 < n <= len(sc)).strip(), "flow": ""},
            "sketch": _sketch(vid, scenes[0]), "place": first.get("place") or "", "chapter": first.get("chapter") or "",
            "picture": {"cur": -1, "versions": []}, "clip": {"cur": -1, "versions": [], "stale": False},
            "sound": {"own": False, "gain": 1.0, "mute": []}, "ok": {"picture": "", "clip": ""}, "note": ""}


def channel_size(vid: int) -> list[int]:
    """1920x1080 (Full HD, for YouTube VP9 sharpness on 2D line art) for a real landscape channel unless configured
    to 720p; synthetic test videos without a channel row keep fast 1280x720."""
    from . import db
    import sqlite3
    try:
        v = db.get_video(vid) or {}
        ch = db.get_channel(int(v.get("channel_id") or 0)) if v.get("channel_id") else None
    except sqlite3.Error:
        ch = None
    if not ch:
        return list(SIZE)
    cfg = ch.get("config") or {}
    if cfg.get("format") == "short":
        return [1080, 1920]
    if str(cfg.get("video_resolution") or "1080p") == "720p":
        return [1280, 720]
    return [1920, 1080]


def channel_finish(vid: int) -> dict:
    """The finish a new timeline starts from: the channel's own choices (its badge, subtitles burned into the picture
    when the channel has subtitles on), the defaults for the rest. Tập 5 went out bare because this read FINISH alone."""
    from . import db

    import sqlite3

    fin = json.loads(json.dumps(FINISH))
    try:
        v = db.get_video(vid) or {}
        ch = db.get_channel(int(v.get("channel_id") or 0)) if v.get("channel_id") else None
    except sqlite3.Error:   # no database (a timeline made outside the app): the defaults
        ch = None
    cfg = (ch or {}).get("config") or {}
    if "watermark" in cfg:
        fin["watermark"]["on"] = bool(cfg["watermark"])
    if "subtitle_enabled" in cfg:
        fin["subs"]["on"] = fin["subs"]["burn"] = bool(cfg["subtitle_enabled"])
    return fin


def build(vid: int, flow_dir: str | Path | None = None) -> dict:
    """The first timeline of a video. With a Flow folder (app.flow_pack's clips.json, stills.json, prompts/, clips/) one
    shot per Flow clip or still, in scene order; without, one shot per scene. Lines carry their recorded voice when
    there is one (data/projects/<id>/audio/NNN.wav), and the shot lasts as long as they do."""
    sb = storyboard(vid)
    scenes = sb.get("scenes") or []
    audio = config.DATA / "projects" / str(vid) / "audio"
    images = config.DATA / "projects" / str(vid) / "images"
    shots: list[dict] = []
    fd = Path(flow_dir) if flow_dir else None
    if fd and (fd / "clips.json").exists():
        for c in json.loads((fd / "clips.json").read_text(encoding="utf-8")):
            s = _shot(c["clip"], list(c.get("scenes") or [int(c["clip"][1:])]), sb, vid)
            s["lines"] = [{"scene": l.get("scene"), "at": float(l.get("at") or 0), "dur": float(l.get("seconds") or 0), "text": l.get("text") or "",
                           "who": l.get("who") or "", "narr": l.get("who") == "narrator", "wav": l.get("wav") or ""} for l in c.get("lines") or []]
            s["dur"] = float(c.get("trim") or c.get("seconds") or 0)
            pf = fd / "prompts" / f"{c['clip']}.txt"
            s["prompt"]["flow"] = pf.read_text(encoding="utf-8") if pf.exists() else ""
            mp4 = fd / "clips" / f"{c['clip']}.mp4"
            if mp4.exists():
                s["clip"] = {"cur": 0, "versions": [_version(mp4, "flow")], "stale": False}
                s["sound"]["own"] = True   # a Flow clip speaks its people's lines itself
                if c.get("narrated"):
                    s["sound"]["flow_narrated"] = True   # Flow already spoke the narrator line inside this clip
                # the whole clip plays: Flow speaks the lines at its own pace, and a cut at the planned length (trim)
                # cut Tập 5's s055 "Người ta không thấy. Mình thấy." after its first half (owner, 2026-12-13)
                s["dur"] = max(s["dur"], _seconds(mp4))
            # the shot lasts until its narration is read: a longer line ran on over the next clip's own sound
            s["dur"] = max([s["dur"]] + [l["at"] + _seconds(Path(l["wav"])) + 0.15 for l in s["lines"] if l["narr"] and l["wav"] and Path(l["wav"]).exists()])
            shots.append(s)
        stills = json.loads((fd / "stills.json").read_text(encoding="utf-8")) if (fd / "stills.json").exists() else []
        have = {s["id"] for s in shots}
        for st in stills:
            if st["still"] in have:
                continue
            s = _shot(st["still"], [int(st["scene"])], sb, vid)
            s["lines"] = [] if st.get("silent") or not st.get("text") else \
                [{"scene": st["scene"], "at": 0.0, "dur": float(st.get("seconds") or 0), "text": st.get("text") or "", "who": "narrator",
                  "narr": True, "wav": st.get("wav") or ""}]
            s["dur"] = float(st.get("seconds") or 0)
            s["prompt"]["picture"] = st.get("picture") or s["prompt"]["picture"]
            png = fd / "stills" / f"{st['still']}.png"
            if png.exists():
                s["picture"] = {"cur": 0, "versions": [_version(png, "flow")]}
            mp4 = fd / "clips" / f"{st['still']}.mp4"
            if mp4.exists():
                s["clip"] = {"cur": 0, "versions": [_version(mp4, "flow")], "stale": False}
                s["sound"]["own"] = True
            shots.append(s)
        shots.sort(key=lambda s: s["scenes"][0])
    else:
        for n, sc in enumerate(scenes, 1):
            s = _shot(f"c{n:03d}", [n], sb, vid)
            wav = audio / f"{n - 1:03d}.wav"
            text = (sc.get("spoken") or sc.get("narration") or "").strip()
            who = _who(sc)
            d = seconds(wav) if wav.exists() else guess_seconds(text)
            if sc.get("silent"):
                d = float(sc.get("silent_s") or 2.5)
            elif text:
                s["lines"] = [{"scene": n, "at": 0.0, "dur": round(d, 3), "text": text, "who": who, "narr": who == "narrator",
                               "wav": str(wav) if wav.exists() else ""}]
            s["dur"] = round(d + float(sc.get("pause") or 0), 3)
            img = images / f"{n - 1:03d}.png"
            if img.exists():
                s["picture"] = {"cur": 0, "versions": [_version(img, "app")]}
            shots.append(s)
    for s in shots:   # a shot is never shorter than what is said in it
        end = max([l["at"] + (l["dur"] or 0) for l in s["lines"]] or [0])
        s["dur"] = round(max(s["dur"], end, 1.0), 3)
    url = ""
    if fd and (fd / "flow_project.txt").exists():
        url = (fd / "flow_project.txt").read_text(encoding="utf-8").split()[0]
    return {"version": 1, "video": vid, "fps": FPS, "size": channel_size(vid), "shots": shots,
            "music": {"file": "", "level": 0.16, "duck": 0.45}, "sfx": [], "finish": channel_finish(vid),
            "publish": {"title": sb.get("title") or "", "description": sb.get("description") or "", "tags": sb.get("tags") or [],
                        "privacy": "private", "youtube_id": "", "facebook_id": ""},
            "flow": {"dir": str(fd) if fd else "", "url": url}, "made": time.time()}


# ---------------------------------------------------------------- reading it

def layout(doc: dict) -> float:
    """Each shot's start (whole frames, as the export cuts them); returns the total length."""
    fps = doc.get("fps") or FPS
    t = 0.0
    for s in doc["shots"]:
        s["start"] = round(t, 4)
        t += max(1, round(float(s["dur"]) * fps)) / fps
    return t


def current(s: dict, kind: str) -> dict | None:
    k = s.get(kind) or {}
    v = k.get("versions") or []
    i = k.get("cur", -1)
    return v[i] if 0 <= i < len(v) else None


TOP = {"x": 0.55, "y": 0.05, "scale": 0.4, "opacity": 1.0}   # where the upper layer of a two-layer shot starts


def _picture_file(s: dict) -> tuple[str, str] | None:
    p = current(s, "picture")
    if p:
        return "picture", p["file"]
    if s.get("sketch") and Path(s["sketch"]).exists():
        return "sketch", s["sketch"]
    return None


def layers(s: dict, doc: dict | None = None) -> list[str]:
    """What a shot shows, bottom to top: "clip" and/or "picture" (the picture row holds the sketch until a picture is
    drawn). The owner's choice (`s["layers"]`: one of them, or both, one over the other); unset: the clip, else the
    picture (owner, 2026-12-13: a shot made of a clip sits on the Video row, one made of a picture on the Ảnh row, one
    made of both on both). A hidden row drops its layer; a shot left with nothing shows the other one."""
    has = {"clip": bool(current(s, "clip")), "picture": bool(_picture_file(s))}
    want = s.get("layers")
    if want is None:
        want = ["clip"] if has["clip"] else ["picture"]
    out = [k for k in want if has.get(k)]
    if doc:
        tr = doc.get("tracks") or {}
        hidden = {"clip": (tr.get("vid") or {}).get("hide"), "picture": (tr.get("pic") or {}).get("hide")}
        kept = [k for k in out if not hidden[k]]
        if not kept and out:
            kept = [k for k in ("picture", "clip") if has[k] and not hidden[k]][:1]
        out = kept
    return out


def media(s: dict, doc: dict | None = None) -> tuple[str, dict | str | None]:
    """The shot's bottom layer: ("clip", version) or ("picture" | "sketch", file), or ("none", None)."""
    L = layers(s, doc)
    if not L:
        return "none", None
    if L[0] == "clip":
        return "clip", current(s, "clip")
    return _picture_file(s)


def top(s: dict, doc: dict | None = None) -> tuple[str, dict | str, dict] | None:
    """The shot's upper layer, when it shows two: (kind, media, place {x, y, scale, opacity} in parts of the frame)."""
    L = layers(s, doc)
    if len(L) < 2:
        return None
    place = dict(TOP, **(s.get("top") or {}))
    if L[1] == "clip":
        return "clip", current(s, "clip"), place
    k, f = _picture_file(s)
    return k, f, place


def files_of(doc: dict) -> set[str]:
    """Every file the timeline points at: the only ones its page may fetch."""
    out = set()
    for s in doc["shots"]:
        if s.get("sketch"):
            out.add(s["sketch"])
        for l in s.get("lines") or []:
            if l.get("wav"):
                out.add(l["wav"])
        for kind in ("picture", "clip"):
            for v in (s.get(kind) or {}).get("versions") or []:
                if v.get("file"):
                    out.add(v["file"])
                for p in v.get("parts") or []:
                    for k in ("file", "image", "asrc"):
                        if p.get(k):
                            out.add(str(p[k]))
    wm = (doc.get("finish") or {}).get("watermark", {}).get("file")
    if wm:
        out.add(wm)
    for e in (doc.get("audio") or []) + (doc.get("overlays") or []):
        out.add(e["file"])
    return {str(Path(f)) for f in out}


def shot(doc: dict, sid: str) -> dict:
    for s in doc["shots"]:
        if s["id"] == sid:
            return s
    raise KeyError(sid)


# ---------------------------------------------------------------- changing it

def add_version(vid: int, sid: str, kind: str, src: Path, made_by: str, note: str = "", copy: bool = True) -> dict:
    """A new picture or clip for a shot, made current. A new picture leaves the shot's clip stale: it was filmed from
    the old one (the owner decides whether to film it again: that costs credits)."""
    with _lock:
        doc = get(vid)
        s = shot(doc, sid)
        file = Path(src)
        if copy:
            d = work(vid) / ("pics" if kind == "picture" else "clips")
            d.mkdir(exist_ok=True)
            n = len((s.get(kind) or {}).get("versions") or [])
            file = d / f"{sid}_{n + 1:02d}_{made_by}{Path(src).suffix.lower() or '.png'}"
            shutil.copyfile(src, file)
        k = s.setdefault(kind, {"cur": -1, "versions": []})
        k["versions"].append(_version(file, made_by, note))
        k["cur"] = len(k["versions"]) - 1
        s.setdefault("ok", {})[kind] = ""
        if kind == "picture" and current(s, "clip"):
            s["clip"]["stale"] = True
            s["ok"]["clip"] = ""   # the clip shows the old picture: approved again only once it is filmed anew
        if kind == "clip":
            s["clip"]["stale"] = False
            if "clip" not in (s.get("layers") or ["clip"]):   # the owner brought a clip for this shot: it is shown
                s.pop("layers", None)
            if made_by == "upload":
                s["sound"]["own"] = True
        save(vid, doc)
        return s


def change(vid: int, sid: str, what: dict) -> dict:
    """The owner's verdicts and choices on one shot: ok{picture|clip}, note, cur{picture|clip}, dur, sound."""
    with _lock:
        doc = get(vid)
        s = shot(doc, sid)
        for kind, v in (what.get("ok") or {}).items():
            if kind in ("picture", "clip") and v in ("ok", "bad", ""):
                s.setdefault("ok", {})[kind] = v
                if kind == "clip" and v == "ok":
                    s["clip"]["stale"] = False
        if "note" in what:
            s["note"] = str(what["note"])[:2000]
        for kind, v in (what.get("notes") or {}).items():   # the owner's words on the picture, on the clip
            if kind in ("picture", "clip"):
                s.setdefault("notes", {})[kind] = str(v)[:2000]
        for kind, i in (what.get("cur") or {}).items():
            vs = (s.get(kind) or {}).get("versions") or []
            if kind in ("picture", "clip") and -1 <= int(i) < len(vs):
                if kind == "picture" and int(i) != s[kind]["cur"] and current(s, "clip"):
                    s["clip"]["stale"] = True
                    if s.get("ok", {}).get("clip") == "ok":
                        s["ok"]["clip"] = ""
                s[kind]["cur"] = int(i)
                s.setdefault("ok", {})[kind] = ""
        if what.get("dur"):
            end = max([l["at"] + (l["dur"] or 0) for l in s["lines"]] or [0])
            s["dur"] = round(max(float(what["dur"]), end, 0.5), 3)
        for k in ("own", "gain"):
            if k in (what.get("sound") or {}):
                s["sound"][k] = what["sound"][k]
        save(vid, doc)
        return s


def set_finish(vid: int, what: dict) -> dict:
    """Watermark, subtitles, colour, loudness, music, publishing words: only the known keys, of the right kind."""
    with _lock:
        doc = get(vid)
        for k, v in (what.get("finish") or {}).items():
            if k in FINISH and isinstance(FINISH[k], dict) and isinstance(v, dict):
                for kk, vv in v.items():
                    if kk in FINISH[k] and isinstance(vv, type(FINISH[k][kk])) or (isinstance(FINISH[k].get(kk), float) and isinstance(vv, int)):
                        doc["finish"][k][kk] = vv
            elif k in FINISH and isinstance(v, (int, float)):
                doc["finish"][k] = float(v)
        for k, v in (what.get("publish") or {}).items():
            if k in ("title", "description", "privacy", "publish_at") and isinstance(v, str):
                doc["publish"][k] = v
            if k == "tags" and isinstance(v, list):
                doc["publish"]["tags"] = [str(t) for t in v][:40]
        save(vid, doc)
        return doc


def chapters(doc: dict) -> list[tuple[float, str]]:
    """The video's chapters for YouTube's description: where each script chapter starts. YouTube shows them only when
    the first is at 0:00, there are three or more and each lasts 10 s or more: otherwise none."""
    layout(doc)
    out: list[tuple[float, str]] = []
    for s in doc["shots"]:
        name = (s.get("chapter") or "").strip()
        if name and (not out or out[-1][1] != name):
            out.append((s["start"], name))
    if not out:
        return []
    out[0] = (0.0, out[0][1])
    ends = [b for b, _ in out[1:]] + [layout(doc)]
    if len(out) < 3 or any(e - a < 10 for (a, _), e in zip(out, ends)):
        return []
    return out


def with_chapters(desc: str, ch: list[tuple[float, str]]) -> str:
    """The description with its chapter list put in (an earlier one, a block of "m:ss name" lines, replaced)."""
    def stamp(t: float) -> str:
        t = int(t)
        return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"
    block = "\n".join(f"{stamp(a)} {n}" for a, n in ch)
    lines = (desc or "").split("\n")
    keep = [l for l in lines if not re.match(r"^\s*\d{1,2}:\d{2}(:\d{2})?\s+\S", l)]
    while keep and not keep[-1].strip():
        keep.pop()
    return ("\n".join(keep) + "\n\n" if keep else "") + block


def judged(s: dict) -> str:
    """What the owner's verdict on a shot is about: its clip when the shot shows one, else its picture."""
    return "clip" if "clip" in layers(s) else "picture"


def summary(doc: dict) -> dict:
    """How far the video is: shots with a picture, a clip, the owner's ok, stale clips."""
    n = len(doc["shots"])
    pic = sum(1 for s in doc["shots"] if current(s, "picture") or current(s, "clip"))
    clip = sum(1 for s in doc["shots"] if current(s, "clip"))
    ok = sum(1 for s in doc["shots"] if (s.get("ok") or {}).get(judged(s)) == "ok")
    bad = sum(1 for s in doc["shots"] if "bad" in (s.get("ok") or {}).values())
    stale = sum(1 for s in doc["shots"] if (s.get("clip") or {}).get("stale"))
    return {"shots": n, "with_picture": pic, "with_clip": clip, "ok": ok, "bad": bad, "stale": stale}


# ---------------------------------------------------------------- editing, as in a video editor (owner, 2026-12-13:
# "nhạc, sound effect, effect tách riêng ra, có cả tính năng đặt các trim point hay duplicate nữa, tham khảo các top
# editor"): trim a shot's head and tail, split it at the playhead, duplicate, delete, move; sound items (music, effects)
# placed, trimmed, levelled and faded on their own tracks; picture effects (dip to black, flash, a title) on theirs.
# Every change can be undone (save keeps the history).

FX_KINDS = ("fade_in", "fade_out", "dip", "flash", "text")


def src_len(s: dict) -> float | None:
    """How long the shot's media runs before trimming: a clip's length (its parts together), None for a still picture
    (it lasts as long as it is asked to)."""
    m = current(s, "clip")
    if not m or "clip" not in layers(s):
        return None
    if m.get("parts"):
        return sum(float(p["dur"]) for p in m["parts"])
    n = seconds(m["file"])
    return n or None


def visible_lines(s: dict) -> list[dict]:
    """The shot's lines as they fall after its trim: times from the shot's start, those cut away left out (a line cut
    in the middle keeps its part: `skip` says how much of its recording is cut off the front)."""
    cut = float(s.get("cut_in") or 0)
    out = []
    for i, l in enumerate(s.get("lines") or []):
        a = float(l["at"]) - cut
        d = float(l.get("dur") or 0)
        if a + d <= 0.05 or a >= float(s["dur"]) - 0.05:
            continue
        out.append(dict(l, at=max(0.0, a), dur=min(d + min(0.0, a), float(s["dur"]) - max(0.0, a)), skip=max(0.0, -a), i=i))
    return out


def audio_len(e: dict) -> float:
    """How long a sound item plays: its own length after its trim, unless it was given one."""
    if float(e.get("dur") or 0) > 0:
        return float(e["dur"])
    return max(0.0, seconds(e["file"]) - float(e.get("cut_in") or 0))


def _new_id(taken: set, base: str) -> str:
    for k in range(2, 999):
        n = f"{base}_{k}"
        if n not in taken:
            return n
    raise ValueError("hết tên")


def edit(vid: int, op: str, a: dict) -> dict:
    """One editing step on the timeline; returns the timeline after it."""
    import copy

    with _lock:
        doc = get(vid)
        shots = doc["shots"]
        ids = {x["id"] for x in shots}
        tr = doc["tracks"]
        row = {"audio_set": None, "audio_dup": None, "audio_del": None}.get(op, "")
        if op.startswith("audio_"):
            e0 = next((x for x in doc["audio"] if x["id"] == a.get("id")), None)
            row = (e0 or {}).get("track") or "sfx"
        elif op.startswith("fx_"):
            row = "fx"
        elif op.startswith("ov_"):
            e0 = next((x for x in doc["overlays"] if x["id"] == a.get("id")), None)
            row = f"ov{(e0 or {}).get('lane', 1)}"
        elif op in ("trim", "split", "dup", "delete", "move", "layers", "motion"):
            row = "pic" if tr["pic"]["lock"] else "vid"
        if row and tr.get(row, {}).get("lock"):
            raise ValueError("Dòng này đang khoá: mở khoá để sửa")
        if op == "track":
            k = a.get("track")
            if k not in TRACKS:
                raise ValueError("Không có dòng này")
            for f in ("lock", "hide"):
                if f in a:
                    tr[k][f] = bool(a[f])
        elif op == "motion":
            s = next((x for x in shots if x["id"] == a.get("sid")), None)
            if s is None:
                raise KeyError(a.get("sid"))
            from .pipeline.tlrender import MOTIONS

            if a.get("motion") not in MOTIONS:
                raise ValueError("Không có kiểu chuyển động này")
            s["motion"] = a["motion"]
        elif op == "layers":
            s = next((x for x in shots if x["id"] == a.get("sid")), None)
            if s is None:
                raise KeyError(a.get("sid"))
            if "layers" in a:
                L = [k for k in dict.fromkeys(a["layers"] or []) if k in ("clip", "picture")]
                if not L:
                    raise ValueError("Cảnh phải hiện ít nhất ảnh hoặc video")
                s["layers"] = L
            if isinstance(a.get("top"), dict):
                t0 = dict(TOP, **(s.get("top") or {}))
                for k in ("x", "y", "scale", "opacity"):
                    if k in a["top"]:
                        t0[k] = round(float(a["top"][k]), 4)
                t0["scale"] = min(2.0, max(0.05, t0["scale"]))
                t0["opacity"] = min(1.0, max(0.0, t0["opacity"]))
                s["top"] = t0
        elif op in ("trim", "split", "dup", "delete", "move"):
            i = next((k for k, x in enumerate(shots) if x["id"] == a.get("sid")), None)
            if i is None:
                raise KeyError(a.get("sid"))
            s = shots[i]
            total0 = layout(doc)
            end0 = s["start"] + max(1, round(float(s["dur"]) * (doc.get("fps") or FPS))) / (doc.get("fps") or FPS)
            full = src_len(s)
            if op == "trim":
                cut = max(0.0, float(a.get("cut_in", s.get("cut_in") or 0)))
                dur = max(0.2, float(a.get("dur", s["dur"])))
                if full:
                    cut = min(cut, max(0.0, full - 0.2))
                    dur = min(dur, full - cut)
                s["cut_in"], s["dur"] = round(cut, 3), round(dur, 3)
            elif op == "split":
                at = float(a["at"])
                if not 0.2 <= at <= float(s["dur"]) - 0.2:
                    raise ValueError("Đặt đầu phát vào giữa cảnh để cắt")
                b = copy.deepcopy(s)
                b["id"] = _new_id(ids, s["id"])
                b["cut_in"] = round(float(s.get("cut_in") or 0) + at, 3)
                b["dur"] = round(float(s["dur"]) - at, 3)
                s["dur"] = round(at, 3)
                shots.insert(i + 1, b)
            elif op == "dup":
                b = copy.deepcopy(s)
                b["id"] = _new_id(ids, s["id"])
                shots.insert(i + 1, b)
            elif op == "delete":
                if len(shots) == 1:
                    raise ValueError("Không xoá cảnh cuối cùng")
                shots.pop(i)
            elif op == "move":
                to = max(0, min(len(shots) - 1, int(a["to"])))
                shots.insert(to, shots.pop(i))
            # ripple: sounds, effects and layers after the changed shot move with the shots, so a ring stays on its
            # telephone when a shot before it is trimmed (a reorder keeps the length: nothing moves)
            delta = layout(doc) - total0
            if op != "move" and abs(delta) > 1e-6:
                for e in doc["audio"] + doc["fx"] + doc["overlays"]:
                    if float(e["at"]) >= end0 - 1e-3:
                        e["at"] = round(max(0.0, float(e["at"]) + delta), 3)
        elif op in ("audio_set", "audio_dup", "audio_del"):
            e = next((x for x in doc["audio"] if x["id"] == a.get("id")), None)
            if e is None:
                raise KeyError(a.get("id"))
            if op == "audio_set":
                for k in ("at", "cut_in", "dur", "gain", "duck", "fade_in", "fade_out"):
                    if k in a:
                        e[k] = round(max(0.0, float(a[k])), 3)
                if a.get("track") in ("music", "sfx"):
                    e["track"] = a["track"]
                n = seconds(e["file"])
                if n:
                    e["cut_in"] = min(e["cut_in"], max(0.0, n - 0.1))
                    if e["dur"]:
                        e["dur"] = min(e["dur"], n - e["cut_in"])
            elif op == "audio_dup":
                b = dict(e, id=_new_id({x["id"] for x in doc["audio"]}, e["id"]), at=round(e["at"] + audio_len(e), 3))
                doc["audio"].append(b)
            else:
                doc["audio"].remove(e)
        elif op in ("fx_add", "fx_set", "fx_dup", "fx_del"):
            if op == "fx_add":
                if a.get("kind") not in FX_KINDS:
                    raise ValueError("Không có hiệu ứng này")
                taken = {x["id"] for x in doc["fx"]}
                n = next(k for k in range(1, 9999) if f"f{k}" not in taken)
                doc["fx"].append({"id": f"f{n}", "kind": a["kind"], "at": round(max(0.0, float(a.get("at", 0))), 3),
                                  "dur": round(max(0.1, float(a.get("dur", 1.0))), 3), "text": str(a.get("text") or "")[:200],
                                  "y": float(a.get("y", 0.4)), "size": float(a.get("size", 0.08))})
            else:
                e = next((x for x in doc["fx"] if x["id"] == a.get("id")), None)
                if e is None:
                    raise KeyError(a.get("id"))
                if op == "fx_set":
                    for k in ("at", "dur", "y", "size"):
                        if k in a:
                            e[k] = round(max(0.0 if k != "dur" else 0.1, float(a[k])), 3)
                    if "text" in a:
                        e["text"] = str(a["text"])[:200]
                    if a.get("kind") in FX_KINDS:
                        e["kind"] = a["kind"]
                elif op == "fx_dup":
                    taken = {x["id"] for x in doc["fx"]}
                    doc["fx"].append(dict(e, id=_new_id(taken, e["id"]), at=round(e["at"] + e["dur"], 3)))
                else:
                    doc["fx"].remove(e)
        elif op in ("ov_set", "ov_dup", "ov_del"):
            e = next((x for x in doc["overlays"] if x["id"] == a.get("id")), None)
            if e is None:
                raise KeyError(a.get("id"))
            if op == "ov_set":
                for k, lo, hi in (("at", 0, 1e6), ("dur", 0.1, 1e6), ("cut_in", 0, 1e6), ("x", -1, 1), ("y", -1, 1), ("scale", 0.05, 2.0),
                                  ("opacity", 0, 1), ("gain", 0, 2)):
                    if k in a:
                        e[k] = round(min(hi, max(lo, float(a[k]))), 4)
                if a.get("lane") in (1, 2, "1", "2"):
                    lane = int(a["lane"])
                    if tr[f"ov{lane}"]["lock"]:
                        raise ValueError("Dòng đó đang khoá")
                    e["lane"] = lane
                if e["kind"] == "video":
                    n = seconds(e["file"])
                    if n:
                        e["cut_in"] = min(e["cut_in"], max(0.0, n - 0.1))
                        e["dur"] = min(e["dur"], n - e["cut_in"])
            elif op == "ov_dup":
                doc["overlays"].append(dict(e, id=_new_id({x["id"] for x in doc["overlays"]}, e["id"]), at=round(e["at"] + e["dur"], 3)))
            else:
                doc["overlays"].remove(e)
        else:
            raise ValueError(f"Không biết thao tác {op}")
        save(vid, doc)
        return doc


def add_overlay(vid: int, src: Path, at: float, name: str = "", lane: int = 1) -> dict:
    """A picture or a clip laid over the shots (picture-in-picture, a logo, an insert) from `at`: a third of the frame
    wide in the top-right corner to start; the owner drags and scales it on the player."""
    with _lock:
        doc = get(vid)
        if doc["tracks"][f"ov{lane}"]["lock"]:
            raise ValueError("Dòng chồng này đang khoá")
        d = work(vid) / "overlays"
        d.mkdir(exist_ok=True)
        dst = d / f"{time.strftime('%Y%m%d_%H%M%S')}_{Path(name or src.name).name}"
        shutil.copyfile(src, dst)
        video = dst.suffix.lower() in (".mp4", ".mov", ".webm", ".m4v")
        dur = (seconds(dst) or 3.0) if video else 3.0
        taken = {x["id"] for x in doc["overlays"]}
        n = next(k for k in range(1, 9999) if f"o{k}" not in taken)
        doc["overlays"].append({"id": f"o{n}", "kind": "video" if video else "image", "file": str(dst), "name": Path(name or src.name).name,
                                "lane": lane, "at": round(max(0.0, at), 3), "dur": round(dur, 3), "cut_in": 0.0,
                                "x": 0.62, "y": 0.05, "scale": 0.34, "opacity": 1.0, "gain": 0.0})
        save(vid, doc)
        return doc


def add_audio(vid: int, src: Path, track: str, at: float, name: str = "") -> dict:
    """A sound file put on the music or effects track at `at` seconds, copied into the timeline's folder."""
    with _lock:
        doc = get(vid)
        d = work(vid) / "audio"
        d.mkdir(exist_ok=True)
        dst = d / f"{time.strftime('%Y%m%d_%H%M%S')}_{Path(name or src.name).name}"
        shutil.copyfile(src, dst)
        taken = {x["id"] for x in doc["audio"]}
        pre = "m" if track == "music" else "x"
        n = next(k for k in range(1, 9999) if f"{pre}{k}" not in taken)
        doc["audio"].append({"id": f"{pre}{n}", "track": track, "file": str(dst), "at": round(max(0.0, at), 3), "cut_in": 0.0, "dur": 0.0,
                             "gain": 0.16 if track == "music" else 1.0, "duck": 0.45 if track == "music" else 1.0,
                             "fade_in": 1.0 if track == "music" else 0.0, "fade_out": 2.0 if track == "music" else 0.0, "name": Path(name or src.name).name})
        save(vid, doc)
        return doc
