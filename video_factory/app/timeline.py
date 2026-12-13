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
    "subs": {"on": True, "burn": False, "size": 0.052, "y": 0.92},
    "color": {"bright": 0.0, "contrast": 1.0, "sat": 1.0, "warm": 0.0},
    "narr_lufs": -16.0, "loud": -14.0,
}


def _file(vid: int) -> Path:
    return config.DATA / "projects" / str(vid) / "timeline.json"


def work(vid: int) -> Path:
    """Where the timeline keeps what it makes: uploads, edits, thumbnails, pieces, exports."""
    d = config.DATA / "projects" / str(vid) / "timeline"
    d.mkdir(parents=True, exist_ok=True)
    return d


def seconds(f: Path | str) -> float:
    """How long a sound or video file plays (0 when it cannot be read)."""
    f = Path(f)
    if not f.is_file():
        return 0.0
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


def save(vid: int, doc: dict) -> None:
    """Written whole to a side file first: a crash mid-write never leaves half a timeline."""
    with _lock:
        f = _file(vid)
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(f)


def get(vid: int) -> dict:
    """The video's timeline, made from its storyboard (and its Flow folder, when it has one) the first time."""
    with _lock:
        doc = load(vid)
        if doc is None:
            doc = build(vid)
            save(vid, doc)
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
            shots.append(s)
        stills = json.loads((fd / "stills.json").read_text(encoding="utf-8")) if (fd / "stills.json").exists() else []
        have = {s["id"] for s in shots}
        for st in stills:
            if st["still"] in have:
                continue
            s = _shot(st["still"], [int(st["scene"])], sb, vid)
            s["lines"] = [{"scene": st["scene"], "at": 0.0, "dur": float(st.get("seconds") or 0), "text": st.get("text") or "", "who": "narrator",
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
            if text:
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
    return {"version": 1, "video": vid, "fps": FPS, "size": list(SIZE), "shots": shots,
            "music": {"file": "", "level": 0.16, "duck": 0.45}, "sfx": [], "finish": json.loads(json.dumps(FINISH)),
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


def media(s: dict) -> tuple[str, dict | str | None]:
    """What the viewer sees in a shot: its clip, else its picture, else its sketch, else nothing."""
    c = current(s, "clip")
    if c:
        return "clip", c
    p = current(s, "picture")
    if p:
        return "picture", p["file"]
    if s.get("sketch") and Path(s["sketch"]).exists():
        return "sketch", s["sketch"]
    return "none", None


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
    for k in ((doc.get("music") or {}).get("file"), (doc.get("finish") or {}).get("watermark", {}).get("file")):
        if k:
            out.add(k)
    for e in doc.get("sfx") or []:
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
        if kind == "clip":
            s["clip"]["stale"] = False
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
        if "note" in what:
            s["note"] = str(what["note"])[:2000]
        for kind, i in (what.get("cur") or {}).items():
            vs = (s.get(kind) or {}).get("versions") or []
            if kind in ("picture", "clip") and -1 <= int(i) < len(vs):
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
        for k, v in (what.get("music") or {}).items():
            if k in ("level", "duck") and isinstance(v, (int, float)):
                doc["music"][k] = float(v)
            if k == "file" and isinstance(v, str):
                doc["music"]["file"] = v
        for k, v in (what.get("publish") or {}).items():
            if k in ("title", "description", "privacy") and isinstance(v, str):
                doc["publish"][k] = v
            if k == "tags" and isinstance(v, list):
                doc["publish"]["tags"] = [str(t) for t in v][:40]
        save(vid, doc)
        return doc


def summary(doc: dict) -> dict:
    """How far the video is: shots with a picture, a clip, the owner's ok, stale clips."""
    n = len(doc["shots"])
    pic = sum(1 for s in doc["shots"] if current(s, "picture") or current(s, "clip"))
    clip = sum(1 for s in doc["shots"] if current(s, "clip"))
    ok = sum(1 for s in doc["shots"] if (s.get("ok") or {}).get("clip" if current(s, "clip") else "picture") == "ok")
    bad = sum(1 for s in doc["shots"] if "bad" in (s.get("ok") or {}).values())
    stale = sum(1 for s in doc["shots"] if (s.get("clip") or {}).get("stale"))
    return {"shots": n, "with_picture": pic, "with_clip": clip, "ok": ok, "bad": bad, "stale": stale}
