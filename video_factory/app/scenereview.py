"""The owner's review of a video, scene by scene, at each step's stop (the owner, 2026-12-09: "trang trong quá trình gen
phải tập trung vào những gì người xem duyệt: giọng, ảnh, clip, tiếng động - từng cảnh, với lời của cảnh").

One page (/review/<video>?step=voice|images|clips|sound|final, static/scenes.js) reads a compact list of the scenes
from GET /api/videos/<video>/scenes?step=...: each scene's Vietnamese words and who says them, the files to play or
look at (with a small picture for the list: thumbs.py), the version before (a redrawn picture, a remade clip, an older
take), what the AI checks said, and the owner's marks. Nothing for the owner's eyes is in English or about money:
what the AI checker wrote (in English) is kept under `tech`, shown folded.

The owner's "làm lại" marks are kept in the video's meta, for the step's pipeline to act on:
    meta["redo"][step] = {"<scene index>": {"what": ["image"|"clip"|"voice"|"sound"], "note": "...", "at": t[, "learn": true]}}
At a review stop that is open (gates.py) "Duyệt" hands the marks to the stop as its notes (the stop's own fix acts on
them) and empties them; with no stop open they stay for the pipeline (redo() reads them, taken() clears them).
meta["review_ok"][step] = when the owner approved that step."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import db, gates, jobs

STEPS = {"voice": "Giọng đọc", "images": "Ảnh các cảnh", "clips": "Clip", "sound": "Tiếng động", "final": "Bản dựng cuối"}
WHAT = {"image": "vẽ lại ảnh", "clip": "làm lại clip", "voice": "đọc lại giọng", "sound": "đổi tiếng động"}
STEP_WHAT = {"voice": ("voice",), "images": ("image",), "clips": ("clip",), "sound": ("sound",),
             "final": ("image", "clip", "voice", "sound")}
# the review stops (gates.STEPS) a step's page answers; a stop named like the step itself (one added later) too
GATE_OF = {"voice": ("voice", "pictures"), "images": ("pictures", "images"), "clips": ("clips",), "sound": ("sound",), "final": ()}
THUMB_W = 480

_PIC = re.compile(r"^Cảnh (\d+): ảnh bị loại \((.*)\), (sửa chỗ sai|sinh lại|giữ lần thử tốt nhất \((\d+)/10\))", re.S)
_CLIP = re.compile(r"^Cảnh (\d+): clip AI (bị loại|vẫn sai) \((.*)\)", re.S)


def step_of(step: str) -> str:
    step = str(step or "").strip().lower()
    return {"image": "images", "pictures": "images", "clip": "clips", "sfx": "sound", "voices": "voice"}.get(step, step) if step else "final"


def _rel(root: Path, f: Path) -> str:
    return f.relative_to(root).as_posix()


def _file(vid: int, root: Path, f: Path, thumb: bool = False) -> dict | None:
    """{url, at[, thumb]} of a project file, None when it is not there."""
    try:
        st = f.stat()
    except OSError:
        return None
    rel, t = _rel(root, f), int(st.st_mtime)
    out = {"url": f"/files/{vid}/{rel}?t={t}", "at": t}
    if thumb:
        out["thumb"] = f"/thumb/{vid}/{rel}?w={THUMB_W}&t={t}"
    return out


def _newest(files: list[Path]) -> Path | None:
    files = [f for f in files if f.is_file()]
    return max(files, key=lambda f: f.stat().st_mtime) if files else None


def _same(a: Path, b: Path) -> bool:
    try:
        return a.stat().st_size == b.stat().st_size and a.read_bytes() == b.read_bytes()
    except OSError:
        return False


def _before_pictures(root: Path, i: int, img: Path) -> list[Path]:
    """Every earlier picture of scene i: kept versions, the one put aside, rejected tries (alt_bad/, *_before*)."""
    n = f"{i:03d}"
    out = []
    d = img.parent / "versions" / n
    if d.is_dir():
        out += list(d.glob("*.png"))
    out += [img.parent / "old" / f"{n}.png"]
    out += list(img.parent.glob(f"{n}.try*.png")) + list(img.parent.glob(f"{n}*_before*.png"))
    ab = root / "alt_bad"
    if ab.is_dir():   # (NNN_b...: the second angle's rejects, not this picture's)
        out += [f for f in ab.glob(f"{n}_*.png") if not f.name.startswith(f"{n}_b")]
    return [f for f in out if f.is_file()]


def _ai(vid: int) -> dict[int, dict]:
    """What the AI checks said of each scene, from the video's log: pictures rejected (how many times, kept with a
    fault and its score), clips rejected, clips given up for a still."""
    out: dict[int, dict] = {}
    with db.conn() as c:
        rows = c.execute("SELECT ts, msg FROM logs WHERE video_id=? AND msg LIKE 'Cảnh %' ORDER BY id", (vid,)).fetchall()
    for r in rows:
        msg = r["msg"] or ""
        m = _PIC.match(msg)
        if m:
            h = out.setdefault(int(m.group(1)) - 1, {})
            h["pic_rejects"] = h.get("pic_rejects", 0) + 1
            h["pic_why"] = m.group(2)[:400]
            if m.group(4) is not None:
                h.update(kept=int(m.group(4)), kept_at=r["ts"])
            else:
                h.pop("kept", None)
                h.pop("kept_at", None)
            continue
        m = _CLIP.match(msg)
        if m:
            h = out.setdefault(int(m.group(1)) - 1, {})
            h["clip_rejects"] = h.get("clip_rejects", 0) + 1
            h["clip_why"] = m.group(3)[:400]
            h["clip_still"] = m.group(2) == "vẫn sai"
    return out


def _spans(root: Path) -> list:
    try:
        return json.loads((root / "scenes_at.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _found(root: Path) -> dict:
    try:
        return json.loads((root / "sfx" / "found.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _owner_notes(root: Path, i: int) -> str:
    try:
        return str(json.loads((root / "review" / f"{i:03d}.json").read_text(encoding="utf-8")).get("comment") or "")
    except (OSError, ValueError):
        return ""


def _gate(meta: dict, step: str) -> dict | None:
    g = meta.get("gate") or {}
    if not g or (g.get("step") not in GATE_OF.get(step, ()) and g.get("step") != step):
        return None
    ans = meta.get("gate_answer") or {}
    return {**{k: g.get(k) for k in ("step", "title", "opened", "deadline", "stopped")},
            "answered": ans.get("step") == g.get("step") and ans.get("action") == "go"}   # sent, the run not there yet


def build(vid: int, step: str = "final") -> dict:
    """The page's whole list for one step (every step lists every scene with what it has: the page filters)."""
    step = step_of(step)
    if step not in STEPS:
        raise ValueError("Bước không có: voice, images, clips, sound hoặc final.")
    v = db.get_video(vid)
    if not v:
        raise KeyError("Không có video này")
    meta = v.get("meta") or {}
    root = jobs.project_dir(vid)
    sb = jobs.load_storyboard(vid) or {}
    scenes = sb.get("scenes") or []
    ai = _ai(vid)
    spans = _spans(root) if (root / "final.mp4").exists() else []
    found = _found(root)
    redo = ((meta.get("redo") or {}).get(step) or {})
    try:
        waiting, taken = jobs.clip_flags(vid)
    except Exception:  # noqa: BLE001
        waiting, taken = {}, {}
    old_voice = sorted((d for d in root.glob("audio_old*") if d.is_dir()), key=lambda d: d.stat().st_mtime, reverse=True)
    rows = []
    for i, sc in enumerate(scenes):
        audio, img = jobs.scene_files(vid, i)
        clip, n = root / "motion" / f"{i:03d}.mp4", f"{i:03d}"
        row = {"i": i, "text": sc.get("narration") or sc.get("spoken") or "", "who": [str(s) for s in sc.get("speakers") or []],
               "chapter": sc.get("chapter") or ""}
        row["voice"] = _file(vid, root, audio)
        pv = _newest([d / f"{n}.wav" for d in old_voice])
        if pv and row["voice"]:
            row["voice_before"] = _file(vid, root, pv)
        row["picture"] = _file(vid, root, img, thumb=True)
        before = [f for f in _before_pictures(root, i, img) if not (img.exists() and _same(f, img))]
        if before:
            row["picture_before"] = _file(vid, root, _newest(before), thumb=True)
            row["versions"] = len(before)
        alt = jobs.alt_file(vid, i)
        if alt.exists():
            row["second"] = _file(vid, root, alt, thumb=True)
        planned = bool(sc.get("video_prompt")) and str(sc.get("clip") or "motion") != "still"
        row["clip"] = _file(vid, root, clip) if clip.exists() else None
        if row["clip"]:
            row["clip"]["poster"] = row["picture"]["thumb"] if row["picture"] else f"/thumb/{vid}/motion/{n}.mp4?w={THUMB_W}&t={row['clip']['at']}"
        row["clip_planned"] = planned or bool(row["clip"])
        pc = _newest(list((root / "motion" / "_flagged").glob(f"{n}.*.mp4")))
        if pc:
            row["clip_before"] = _file(vid, root, pc)
        if i in waiting or i in taken:
            row["clip_remaking"] = True
        sfx = root / "sfx" / f"{n}.mp3"
        got = found.get(str(i)) or {}
        if not sfx.exists() and got.get("path"):
            p = Path(got["path"])
            sfx = p if p.is_file() and root.resolve() in p.resolve().parents else sfx
        row["sound_wanted"] = bool(sc.get("sfx"))
        row["sound"] = _file(vid, root, sfx) if row["sound_wanted"] else None
        if row["sound"]:
            row["sound"]["pos"] = round(float(sc.get("sfx_at") or 0), 2)   # where in the line it falls (0 start, 1 end)
        sb_ = root / "sfx" / "before_listen" / f"{n}.mp3"
        if sb_.exists() and row["sound"]:
            row["sound_before"] = _file(vid, root, sb_)
        if i < len(spans) and len(spans[i]) > 1:
            row["at"], row["dur"] = round(float(spans[i][0]), 2), round(float(spans[i][1]), 2)
        h = ai.get(i) or {}
        check = {}
        if h.get("pic_rejects"):
            check["pic_rejects"] = h["pic_rejects"]
            # kept with a fault: the best try was kept and no picture made after it
            if h.get("kept") is not None and row["picture"] and row["picture"]["at"] <= h["kept_at"] + 5:
                check["kept"] = h["kept"]
        if h.get("clip_rejects"):
            check["clip_rejects"] = h["clip_rejects"]
            if h.get("clip_still") and not row["clip"]:
                check["clip_still"] = True
        if sc.get("image_fault") and row["picture"] and "kept" not in check and h.get("pic_rejects"):
            check["fault"] = True
        if check:
            row["check"] = check
        tech = {k: v for k, v in (("pic_why", h.get("pic_why")), ("clip_why", h.get("clip_why")), ("sound_words", sc.get("sfx"))) if v}
        if tech:
            row["tech"] = tech
        cid = v.get("channel_id")
        why = stale(cid, sc, img, clip, audio)
        if why:
            row["stale"] = why
        pics = (len(before) + 1 if row["picture"] else len(before)) if row["picture"] or before else 0
        pics = max(pics, int(h.get("pic_rejects") or 0) + (1 if row["picture"] else 0))
        clips = len(list((root / "motion" / "_flagged").glob(f"{n}.*.mp4"))) + (1 if row["clip"] else 0)
        clips = max(clips, int(h.get("clip_rejects") or 0) + (1 if row["clip"] else 0))
        row["budget"] = budget(sc, pics, clips)
        note = _owner_notes(root, i)
        if note:
            row["owner_note"] = note
        mark = redo.get(str(i))
        if mark:
            row["redo"] = mark
        rows.append({k: v for k, v in row.items() if not (v is None or v is False or v == "" or v == [])} | {"i": i, "text": row["text"]})
    final = _file(vid, root, root / "final.mp4")
    return {"id": vid, "title": v.get("title") or v.get("topic") or "", "status": v.get("status"), "now": v.get("step") or "",
            "step": step, "step_title": STEPS[step], "steps": STEPS, "what": {k: WHAT[k] for k in STEP_WHAT[step]},
            "gate": _gate(meta, step), "approved": (meta.get("review_ok") or {}).get(step) or 0,
            "final": final, "redo_count": len(redo), "scenes": rows}


# --- what changed under a scene, and how many draws it is worth (after Toonflow's review flow, the owner 2026-12-17:
# "làm theo họ"): a thing upstream changed marks what was made from it "cần xem lại" - nothing is made again by itself,
# the owner decides; and each kind of scene has a number of draws past which drawing again is not the fix
SLACK = 2   # seconds: a file written in the same breath as what it is made from is not older than it
BUDGET = {"chinh": 8, "phu": 3, "kho": 12}   # Toonflow's draw budgets: hero 4-8, filler 2-3, hard 6-12 (the top of each)
KIND_VI = {"chinh": "cảnh chính", "phu": "cảnh phụ", "kho": "cảnh khó"}


def kind_of(sc: dict) -> str:
    """kho: three or more named people in view (wrong faces, people moving seats); phu: a filler - an insert, a wide
    or establishing look, or nobody speaking on screen; chinh: a line said in view (the faces the story is about)."""
    st = sc.get("staged") or {}
    frame = str(st.get("frame") or sc.get("shot") or "").lower()
    in_view = [f for f in sc.get("layout") or [] if isinstance(f, dict) and f.get("who")] or (sc.get("cast") or [])
    if len(in_view) >= 3:
        return "kho"
    if frame in ("insert", "establishing", "wide", "none") or not (sc.get("speakers") or []):
        return "phu"
    return "chinh"


def _mtime(f) -> float:
    try:
        return f.stat().st_mtime if f and f.is_file() else 0.0
    except OSError:
        return 0.0


def stale(cid: int | None, sc: dict, img: Path, clip: Path, voice: Path) -> list[str]:
    """Why what a scene has was made from something that has changed since (each a Vietnamese line for the owner)."""
    out = []
    pic = _mtime(img)
    if pic and cid:
        from . import cast, sets
        for name in sc.get("cast") or []:
            n = (sc.get("cast_as") or {}).get(name, name)
            if max(_mtime(cast.portrait(cid, n)), _mtime(cast.body(cid, n))) > pic + SLACK:
                out.append(f"ảnh nhân vật {name} đã đổi sau khi vẽ ảnh cảnh này")
        try:
            plate = sets.scene_plate(cid, sc)
        except Exception:  # noqa: BLE001 - a scene without a place picture
            plate = None
        if plate is not None and _mtime(plate) > pic + SLACK:
            out.append(f"ảnh địa điểm {sc.get('place') or ''} đã đổi sau khi vẽ ảnh cảnh này".replace("  ", " "))
    cl = _mtime(clip)
    if cl and pic > cl + SLACK:
        out.append("clip làm từ ảnh cũ: ảnh cảnh đã vẽ lại sau đó")
    if cl and sc.get("speakers") and _mtime(voice) > cl + SLACK:
        out.append("lời thoại đã đọc lại sau khi làm clip (khẩu hình có thể lệch)")
    return out


def budget(sc: dict, pictures: int, clips: int) -> dict:
    """The scene's kind, its draw budget, and how many pictures and clips it has had (the one in use counted)."""
    k = kind_of(sc)
    cap = BUDGET[k]
    return {"kind": KIND_VI[k], "cap": cap, "pictures": pictures, "clips": clips, "over": max(pictures, clips) > cap}


# --- the owner's marks ------------------------------------------------------------------------------------------------
def _write(vid: int, change) -> dict:
    """change(meta) under the stops' lock (the page's answer to a stop and the waiting run both write the meta)."""
    with gates._lock:
        v = db.get_video(vid) or {}
        m = dict(v.get("meta") or {})
        out = change(m)
        db.update_video(vid, meta=m)
        return out


def mark(vid: int, step: str, i: int, what: list[str] | str | None, note: str = "", off: bool = False,
         learn: bool = False) -> dict:
    """The owner marks scene i to be made again at this step (off: the mark taken back). learn: the owner ticked "Học
    thành luật chung" (the note becomes a rule for the channel's later pictures/clips; never without it). Returns the
    step's marks."""
    step = step_of(step)
    if step not in STEPS:
        raise ValueError("Bước không có.")
    n = len((jobs.load_storyboard(vid) or {}).get("scenes") or [])
    if not 0 <= int(i) < n:
        raise IndexError("Không có cảnh này")
    allowed = STEP_WHAT[step]
    want = [w for w in ([what] if isinstance(what, str) else what or []) if w in allowed] or [allowed[0]]
    note = " ".join(str(note or "").split())[:500]

    def change(m: dict) -> dict:
        redo = dict(m.get("redo") or {})
        mine = dict(redo.get(step) or {})
        if off:
            mine.pop(str(i), None)
        else:
            mine[str(i)] = {"what": want, "note": note, "at": time.time(), **({"learn": True} if learn else {})}
        if mine:
            redo[step] = mine
        else:
            redo.pop(step, None)
        if redo:
            m["redo"] = redo
        else:
            m.pop("redo", None)
        return mine
    return _write(vid, change)


def redo(vid: int, step: str) -> dict[int, dict]:
    """The owner's marks waiting at a step, for the pipeline: {scene index: {"what": [...], "note": "..."}}."""
    m = ((db.get_video(vid) or {}).get("meta") or {}).get("redo") or {}
    return {int(k): v for k, v in (m.get(step_of(step)) or {}).items() if str(k).isdigit()}


def taken(vid: int, step: str, scenes: list[int] | None = None) -> None:
    """The pipeline acted on these marks (None: all of the step's): off the page, kept in redo_done (the last 30)."""
    step = step_of(step)

    def change(m: dict) -> None:
        redo = dict(m.get("redo") or {})
        mine = dict(redo.get(step) or {})
        gone = {k: mine.pop(k) for k in list(mine) if scenes is None or int(k) in scenes}
        if gone:
            m["redo_done"] = [*(m.get("redo_done") or []), {"step": step, "at": time.time(), "scenes": gone}][-30:]
        if mine:
            redo[step] = mine
        else:
            redo.pop(step, None)
        if redo:
            m["redo"] = redo
        else:
            m.pop("redo", None)
    _write(vid, change)


def gate_notes(gate_step: str, marks: dict) -> dict[str, str]:
    """The marks as a stop's notes (gates.py): the pictures' stop reads "i" / "i/voice", the clips' stop "i", a stop
    added later "i/<what>". A mark without words still asks for the scene again."""
    out = {}
    for k, mk in marks.items():
        note = str(mk.get("note") or "").strip() or "Chủ kênh đánh dấu cảnh này sai: làm lại."
        for w in mk.get("what") or []:
            if gate_step == "clips":
                if w == "clip":
                    out[str(k)] = note
            elif gate_step == "pictures":
                if w in ("image", "voice"):
                    out[f"{k}/{w}"] = note
            else:
                out[f"{k}/{w}"] = note
    return out


def gate_learn(gate_step: str, marks: dict) -> list[str]:
    """The keys of gate_notes() whose mark the owner asked to learn for the channel."""
    return sorted(k for k in gate_notes(gate_step, {i: mk for i, mk in marks.items() if mk.get("learn")}))


def approve(vid: int, step: str) -> dict:
    """The owner approves the step. A stop open for it is answered "go" with the marks as its notes (they are then
    the stop's to act on); otherwise the marks stay for the pipeline. Returns {"gate": stop or None, "notes": n,
    "resume": the video was stopped there and must be queued again, "left": marks still waiting}."""
    step = step_of(step)
    if step not in STEPS:
        raise ValueError("Bước không có.")
    v = db.get_video(vid) or {}
    meta = v.get("meta") or {}
    g = _gate(meta, step)
    marks = (meta.get("redo") or {}).get(step) or {}
    got = {"gate": None, "notes": 0, "resume": False}
    if g:
        notes = gate_notes(g["step"], marks)
        ans = gates.answer(vid, "go", notes, g["step"], g.get("opened"), learn=gate_learn(g["step"], marks))
        got = {"gate": g["step"], "notes": len(notes), "resume": ans["resume"]}
        if notes:
            taken(vid, step, [int(k) for k in marks])

    def change(m: dict) -> None:
        m["review_ok"] = {**(m.get("review_ok") or {}), step: time.time()}
    _write(vid, change)
    got["left"] = len(redo(vid, step))
    return got
