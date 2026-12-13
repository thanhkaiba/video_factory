"""The owner's swipe review ("Duyệt nhanh", page #/duyet/<video>, static/deck.js): everything of one video that waits for
the owner's approval, one card at a time (the owner, 2026-12-12: "như Tinder"). Swipe left (← key, "← Duyệt") approves;
swipe right (→ key, "Có lỗi →") flags, with typed faults, the person, pins on the picture, a clip time and a note.

Where the cards come from (built on each GET, nothing cached):
  app   the app's own stop open (or stopped) for the scenes' pictures or the first clips (gates.py), one card per item.
        A flag is also the scene page's mark (scenereview.mark), so both pages and the stop see one truth; the stop is
        answered only by "Gửi bước này" once every card of it is decided (scenereview.approve), never by itself.
  h3    the H3 redo folder of a Flow episode (<flow dir>/h3v2): plan.json items whose start picture waits
        (<id>.cho_duyet.png) or whose clip (<id>.mp4) has no decision yet, and newer candidate pictures listed in that
        folder's pending.json: [{"id": "<plan id>", "file": "s056_1.s49.png", "verdict": "ok"|"bad"|"check", "why": "..."}].
  flow  Flow clips in <flow dir>/review.json entries with "pending": true ({"s085": {"pending": true, "verdict": ...,
        "why": ...}}). Entries without it are the owner's earlier notes, shown on that clip's cards.
A video's flow dir is meta["flow_dir"], set once from the page (project 47: D:/VideoFactory/flow_tap5).

Decisions: projects/<video>/review/deck.jsonl, append only. A card's key is its item and its file's version
("slot|file@mtime"): a picture or clip made again is a new card, shown beside the version decided before (a Flow/H3 file
is copied to review/deck_kept/ when decided; the app's own pictures are kept by jobs.keep_version). Undo appends
{"undo": key}. A note is learned for the channel only when the owner ticks "Học thành luật chung" (learn: true).

Media are served by GET /api/videos/<video>/deck/file?path=<root>/<rel> (root: proj, flow or cast), only inside that
video's own folders, pictures and clips only (thumbs.source), under the account and PIN rules of /api/videos/<video>."""
from __future__ import annotations

import json
import re
import shutil
import threading
import time
import urllib.parse
from pathlib import Path

from . import cast, config, db, gates, jobs, scenereview, sets, thumbs

GATE_STEPS = {"pictures": "images", "clips": "clips"}   # the stops whose items are scenes -> the scene page's step
SHEETS = (("", "Chính diện"), ("_left", "Bên trái"), ("_right", "Bên phải"), ("_back", "Sau lưng"), ("_body", "Toàn thân"))
NARRATOR = "Người dẫn chuyện"
_lock = threading.Lock()


# --- where a video's files are ----------------------------------------------------------------------------------------
def flow_dir(vid: int) -> Path | None:
    d = str((((db.get_video(vid) or {}).get("meta") or {}).get("flow_dir")) or "")
    p = Path(d) if d else None
    return p if p and p.is_dir() else None


def set_flow_dir(vid: int, path: str) -> str:
    """The Flow episode folder of this video ("" = none). Only a folder a Flow episode was made in: its clips.json or
    an H3 redo plan (h3v2/plan.json) must be there."""
    path = str(path or "").strip().strip('"')
    if path:
        p = Path(path)
        if not p.is_absolute() or not p.is_dir():
            raise ValueError("Không thấy thư mục này trên máy.")
        if not ((p / "clips.json").is_file() or (p / "h3v2" / "plan.json").is_file()):
            raise ValueError("Thư mục này không phải thư mục Flow của một tập (thiếu clips.json hoặc h3v2/plan.json).")
        path = p.resolve().as_posix()

    def change(m: dict) -> None:
        if path:
            m["flow_dir"] = path
        else:
            m.pop("flow_dir", None)
    scenereview._write(vid, change)
    return path


def _roots(vid: int) -> dict[str, Path]:
    v = db.get_video(vid) or {}
    out = {"proj": jobs.project_dir(vid)}
    fd = flow_dir(vid)
    if fd:
        out["flow"] = fd
    if v.get("channel_id"):
        out["cast"] = config.DATA / "cast" / str(v["channel_id"])
    return out


def file_of(vid: int, path: str) -> Path:
    """The file a card's address names ("flow/h3v2/s081_1.cho_duyet.png"). ValueError for anything outside the video's
    own folders, a stream name (':'), or not a picture or a clip; FileNotFoundError when it is gone."""
    key, _, rel = str(path or "").replace("\\", "/").partition("/")
    roots = _roots(vid)
    if key not in roots or not rel or ":" in rel:
        raise ValueError("Đường dẫn không hợp lệ.")
    return thumbs.source(roots[key], rel)


def thumb_of(vid: int, path: str, w) -> Path:
    """A small picture of a card's file, kept under the app's data (never inside a Flow folder or the cast folder)."""
    key, _, rel = str(path or "").replace("\\", "/").partition("/")
    roots = _roots(vid)
    if key not in roots or not rel or ":" in rel:
        raise ValueError("Đường dẫn không hợp lệ.")
    return thumbs.thumb(roots[key], rel, w, cache=config.DATA / "tmp" / "deck_thumbs" / f"{vid}_{key}")


def _addr(roots: dict[str, Path], f) -> str | None:
    """'flow/h3v2/x.png' for a file inside one of the roots, None otherwise."""
    if not f:
        return None
    try:
        f = Path(f).resolve()
    except OSError:
        return None
    for key, root in roots.items():
        try:
            return f"{key}/{f.relative_to(root.resolve()).as_posix()}"
        except ValueError:
            continue
    return None


def _url(vid: int, roots: dict, f, w: int | None = None) -> str | None:
    a = _addr(roots, f)
    if not a:
        return None
    try:
        t = int(Path(f).stat().st_mtime)
    except OSError:
        return None
    return f"/api/videos/{vid}/deck/file?path={urllib.parse.quote(a)}&t={t}" + (f"&w={w}" if w else "")


def _media(vid: int, roots: dict, f, label: str = "", w: int | None = None) -> dict | None:
    u = _url(vid, roots, f, w)
    if not u:
        return None
    kind = "clip" if Path(f).suffix.lower() in thumbs.CLIPS else "image"
    out = {"url": u, "kind": kind, "label": label}
    if kind == "clip":
        out["poster"] = _url(vid, roots, f, 640)
    return out


# --- the decisions ----------------------------------------------------------------------------------------------------
def _log(vid: int) -> Path:
    return jobs.project_dir(vid) / "review" / "deck.jsonl"


def records(vid: int) -> list[dict]:
    try:
        lines = _log(vid).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for ln in lines:
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if isinstance(r, dict):
            out.append(r)
    return out


def _append(vid: int, rec: dict) -> None:
    f = _log(vid)
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def decisions(vid: int) -> dict[str, dict]:
    """{card key: its decision}, undone ones left out."""
    out: dict[str, dict] = {}
    for r in records(vid):
        if r.get("undo"):
            out.pop(str(r["undo"]), None)
        elif r.get("key"):
            out[str(r["key"])] = r
    return out


def _last_of_slot(dec: dict[str, dict], slot: str, key: str) -> dict | None:
    """The latest decision about this item's earlier versions."""
    old = [r for r in dec.values() if r.get("slot") == slot and r.get("key") != key]
    return max(old, key=lambda r: r.get("at") or 0) if old else None


# --- the words on a card ----------------------------------------------------------------------------------------------
_TIME = [(r"\bearly morning\b", "sáng sớm"), (r"\blate afternoon\b", "chiều muộn"), (r"\bmorning\b", "buổi sáng"),
         (r"\b(noon|midday)\b", "buổi trưa"), (r"\bafternoon\b", "buổi chiều"), (r"\bevening\b", "buổi tối"),
         (r"\bdusk\b", "chập tối"), (r"\bsunset\b", "hoàng hôn"), (r"\bnight\b", "ban đêm"), (r"\bdawn\b", "rạng sáng"),
         (r"\bMonday\b", "thứ Hai"), (r"\bTuesday\b", "thứ Ba"), (r"\bWednesday\b", "thứ Tư"), (r"\bThursday\b", "thứ Năm"),
         (r"\bFriday\b", "thứ Sáu"), (r"\bSaturday\b", "thứ Bảy"), (r"\bSunday\b", "Chủ nhật"), (r"\bday (\d+)\b", r"ngày \1"),
         (r"\bnext day\b", "hôm sau")]


def time_vi(t: str) -> str:
    """The director's time of a scene ("day 1 Sunday evening") in the owner's words ("Ngày 1 · Chủ nhật · buổi tối")."""
    t = " ".join(str(t or "").split())
    if not t:
        return ""
    for a, b in _TIME:
        t = re.sub(a, b, t, flags=re.I)
    parts = [p for p in re.split(r"\s*(?=ngày \d|Chủ nhật|thứ |buổi |sáng sớm|chiều muộn|chập tối|hoàng hôn|ban đêm|rạng sáng|hôm sau)", t) if p.strip()]
    out = " · ".join(p.strip(" ,") for p in parts)
    return out[:1].upper() + out[1:]


def _who(name: str) -> str:
    return NARRATOR if str(name or "").strip().lower() in ("narrator", "người dẫn chuyện", "") else str(name)


def _context(scenes: list[dict], a: int, b: int, kind: str) -> dict:
    """What the director wanted in scenes a..b (1-based, both ends: a Flow clip's 'scenes' is a [first, last] range)."""
    scs = [scenes[i - 1] for i in range(a, b + 1) if 0 < i <= len(scenes)]
    tests = []
    for s in scs:
        for t in s.get("tests") or []:
            if isinstance(t, dict) and t.get("vi") and (kind == "clip" or t.get("on", "image") != "clip") and t["vi"] not in tests:
                tests.append(t["vi"])
    lines, narr = [], []
    for s in scs:
        text = str(s.get("spoken") or s.get("narration") or "").strip()
        if not text:
            continue
        if s.get("speakers"):
            lines.append({"who": ", ".join(str(x) for x in s["speakers"]), "text": text})
        else:
            narr.append(text)
    when = next((str((s.get("staged") or {}).get("time")) for s in scs if (s.get("staged") or {}).get("time")), "")
    want: list[str] = []
    for s in scs:
        for w in ((s.get("staged") or {}).get("want") or s.get("cast") or []):
            if isinstance(w, str) and w not in want:
                want.append(w)
    return {"tests": tests, "lines": lines, "narr": narr, "time": time_vi(when), "want": want}


def _people(vid: int, roots: dict, names: list[str], book: dict) -> list[str]:
    """The card's people as keys of `book` ({slug: {"name", "pics"}}); someone with no picture set is "?name"."""
    root = roots.get("cast")
    out, extras = [], 0
    for n in names:
        if re.fullmatch(r"[a-z][a-z0-9 ,.'()-]*", n):   # a walk-on the director described in English ("village man in the queue")
            extras += 1
            continue
        sl = cast.slug(n)
        if root and (root / f"{sl}.jpg").is_file():
            if sl not in book:
                book[sl] = {"name": n, "pics": [m for x, lab in SHEETS if (root / f"{sl}{x}.jpg").is_file()
                                                for m in [_media(vid, roots, root / f"{sl}{x}.jpg", lab, 960)] if m]}
            if sl not in out:
                out.append(sl)
        elif f"?{n}" not in out:
            out.append(f"?{n}")
    if extras:
        out.append(f"?{extras} người đóng phụ")
    return out


def _ai_words(h: dict, kind: str) -> tuple[str, str]:
    """The app's own AI checks of a scene, in the owner's words (scenereview._ai)."""
    if kind == "image" and h.get("pic_rejects"):
        if h.get("kept") is not None:
            return "check", f"AI loại ảnh này {h['pic_rejects']} lần, đang giữ bản tốt nhất ({h['kept']}/10): nên xem kỹ."
        return "ok", f"AI loại {h['pic_rejects']} lần rồi mới đạt."
    if kind == "clip" and h.get("clip_rejects"):
        return ("bad" if h.get("clip_still") else "ok"), f"AI loại clip {h['clip_rejects']} lần" + (", cảnh dùng ảnh tĩnh." if h.get("clip_still") else " rồi mới đạt.")
    return "", ""


# --- the cards --------------------------------------------------------------------------------------------------------
def _card(slot: str, f: Path, **kw) -> dict:
    v = int(f.stat().st_mtime)
    return {"key": f"{slot}|{f.name}@{v}", "slot": slot, "v": v, **kw}


def _app_cards(vid: int, v: dict, roots: dict, scenes: list[dict], book: dict) -> tuple[list[dict], dict | None]:
    meta = v.get("meta") or {}
    g = meta.get("gate") or {}
    step = GATE_STEPS.get(g.get("step") or "")
    if not step:
        return [], None
    ans = meta.get("gate_answer") or {}
    gate = {"step": g["step"], "page_step": step, "title": g.get("title") or gates.STEPS.get(g["step"], ""),
            "opened": g.get("opened"), "deadline": g.get("deadline"), "stopped": bool(g.get("stopped")),
            "answered": ans.get("step") == g["step"]}
    if gate["answered"]:   # sent: the run acts on it, nothing left to decide here
        return [], gate
    ai = scenereview._ai(vid)
    marks = (meta.get("redo") or {}).get(step) or {}
    root = roots["proj"]
    out = []
    for it in g.get("items") or []:
        base = gates.base_of(str(it.get("id"))).split("/")[0]
        if not base.isdigit() or int(base) >= len(scenes):
            continue
        i = int(base)
        kind = "image" if step == "images" else "clip"
        f = jobs.scene_files(vid, i)[1] if kind == "image" else jobs.clip_file(vid, i)
        if not f.is_file():
            continue
        c = _context(scenes, i + 1, i + 1, kind)
        verdict, why = _ai_words(ai.get(i) or {}, kind)
        card = _card(f"app:{step}:{i}", f, src="app", kind=kind, step=g["step"], page_step=step, i=i,
                     title=f"Cảnh {i + 1}", sub="Ảnh của cảnh" if kind == "image" else "Clip của cảnh",
                     media=_media(vid, roots, f), file=_addr(roots, f), verdict=verdict, why=why, scenes=[i + 1, i + 1],
                     time=c["time"], lines=c["lines"], narr=c["narr"], tests=c["tests"], people=_people(vid, roots, c["want"], book))
        if kind == "image":
            before = [x for x in scenereview._before_pictures(root, i, f) if not scenereview._same(x, f)]
            if before:
                card["before"] = _media(vid, roots, scenereview._newest(before), "Bản trước")
        else:
            pc = scenereview._newest(list((root / "motion" / "_flagged").glob(f"{i:03d}.*.mp4")))
            if pc:
                card["before"] = _media(vid, roots, pc, "Bản trước")
        for k, j in (("prev", i - 1), ("next", i + 1)):
            if 0 <= j < len(scenes):
                cf, pf = jobs.clip_file(vid, j), jobs.scene_files(vid, j)[1]
                m = _media(vid, roots, cf if cf.is_file() else pf, f"Cảnh {j + 1}")
                if m:
                    card[k] = m
        try:
            pl = sets.scene_plate(v["channel_id"], scenes[i]) if v.get("channel_id") else None
        except Exception:  # noqa: BLE001 - a card without its place picture
            pl = None
        if pl and pl.is_file():
            card["plate"] = _media(vid, roots, pl, "Ảnh nơi chốn", 960)
        mk = marks.get(str(i))
        if mk:
            card["mark"] = {"note": mk.get("note") or "", "at": mk.get("at") or 0}
        out.append(card)
    return out, gate


def _read(f: Path, default):
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _flow(fd: Path) -> dict:
    clips = {str(c.get("clip")): c for c in _read(fd / "clips.json", []) if isinstance(c, dict) and c.get("clip")}
    order = [str(p.get("id")) for p in (_read(fd / "final" / "timeline.json", {}) or {}).get("pieces") or [] if isinstance(p, dict)]
    return {"clips": clips, "order": order or list(clips), "review": _read(fd / "review.json", {}) or {}}


def _scene_range(clip: dict) -> tuple[int, int]:
    r = clip.get("scenes") or []
    try:
        return (int(r[0]), int(r[-1])) if r else (0, -1)
    except (TypeError, ValueError):
        return 0, -1


def _clip_context(clip: dict, scenes: list[dict], kind: str) -> dict:
    a, b = _scene_range(clip)
    c = _context(scenes, a, b, kind)
    if clip.get("lines"):
        c["lines"] = [{"who": _who(ln.get("who")), "text": str(ln.get("text") or "")} for ln in clip["lines"] if isinstance(ln, dict) and ln.get("text")]
        said = {ln["text"].strip() for ln in c["lines"]}
        c["narr"] = [t for t in c["narr"] if t.strip() not in said]
    c["scenes"] = [a, b] if a else []
    return c


def _neighbours(vid: int, roots: dict, fd: Path, fl: dict, clip_id: str) -> dict:
    out = {}
    order = fl["order"]
    i = order.index(clip_id) if clip_id in order else -1
    if i < 0:
        return out
    for k, j in (("prev", i - 1), ("next", i + 1)):
        if 0 <= j < len(order):
            m = _media(vid, roots, fd / "clips" / f"{order[j]}.mp4", f"{'Clip trước' if k == 'prev' else 'Clip sau'}: {order[j]}")
            if m:
                out[k] = m
    return out


def _kept(vid: int, slot: str, v, suffix: str) -> Path:
    return jobs.project_dir(vid) / "review" / "deck_kept" / f"{re.sub(r'[^A-Za-z0-9_.-]+', '_', slot)}.{v}{suffix}"


def _before(vid: int, roots: dict, dec: dict, slot: str, key: str, fallback: list[tuple[Path, str]]) -> dict | None:
    """The version decided before this one (kept when it was decided), else the first of `fallback` that is there."""
    last = _last_of_slot(dec, slot, key)
    if last and last.get("kept") and Path(last["kept"]).is_file():
        said = "bạn đã duyệt" if last.get("d") == "ok" else "bạn đã báo lỗi"
        m = _media(vid, roots, last["kept"], f"Bản trước ({said})")
        if m:
            if last.get("summary"):
                m["said"] = last["summary"]
            return m
    for f, label in fallback:
        if f and f.is_file():
            return _media(vid, roots, f, label)
    return None


def _newest(files) -> Path | None:
    files = [f for f in files if f.is_file()]
    return max(files, key=lambda f: f.stat().st_mtime) if files else None


def _h3_cards(vid: int, roots: dict, fd: Path, fl: dict, scenes: list[dict], dec: dict, book: dict) -> list[dict]:
    h3 = fd / "h3v2"
    plan = _read(h3 / "plan.json", [])
    if not isinstance(plan, list):
        return []
    pending = [e for e in _read(h3 / "pending.json", []) or [] if isinstance(e, dict) and e.get("id") and e.get("file")]
    people_of_cast = {cast.slug(c.get("name") or ""): c.get("name") for c in cast.load((db.get_video(vid) or {}).get("channel_id"))}
    out = []
    for p in plan:
        if not isinstance(p, dict) or not p.get("id"):
            continue
        pid, clip = str(p["id"]), fl["clips"].get(str(p.get("clip")), {})
        files: dict[str, dict] = {}
        if (h3 / f"{pid}.cho_duyet.png").is_file():
            files[f"{pid}.cho_duyet.png"] = {}
        if (h3 / f"{pid}.mp4").is_file():
            files[f"{pid}.mp4"] = {}
        for e in pending:
            name = Path(str(e["file"])).name
            if str(e["id"]) == pid and (h3 / name).is_file():
                files[name] = {"verdict": str(e.get("verdict") or ""), "why": str(e.get("why") or "")}
        names = []
        for person in p.get("people") or []:
            stem = Path(str((person or {}).get("sheet") or "")).stem
            stem = re.sub(r"_(body|left|right|back)$", "", stem)
            n = people_of_cast.get(stem) or (person or {}).get("name")
            if n and n not in names:
                names.append(n)
        for name, said in files.items():
            f = h3 / name
            kind = "clip" if f.suffix.lower() in thumbs.CLIPS else "image"
            c = _clip_context(clip, scenes, kind)
            slot = f"h3:{pid}:{kind}"
            card = _card(slot, f, src="h3", kind=kind, title=pid, sub="Ảnh mở đầu H3" if kind == "image" else "Clip H3",
                         media=_media(vid, roots, f), file=_addr(roots, f), verdict=said.get("verdict", ""), why=said.get("why", ""),
                         scenes=c["scenes"], time=c["time"], lines=c["lines"], narr=c["narr"], tests=c["tests"],
                         people=_people(vid, roots, names or c["want"], book), **_neighbours(vid, roots, fd, fl, str(p.get("clip"))))
            if kind == "image":
                fb = [(h3 / f"{pid}.ok.png", "Ảnh đang dùng") if name != f"{pid}.ok.png" else (None, ""),
                      (_newest((h3 / "_orig").glob(f"{pid}.ok.*.png")) if (h3 / "_orig").is_dir() else None, "Bản cũ")]
            else:
                fb = [(_newest((h3 / "_orig").glob(f"{pid}.*.mp4")) if (h3 / "_orig").is_dir() else None, "Bản trước")]
            b = _before(vid, roots, dec, slot, card["key"], fb)
            if b:
                card["before"] = b
            orig = _media(vid, roots, fd / "clips" / f"{p.get('clip')}.mp4", f"Bản Flow cũ của {p.get('clip')}")
            if orig:
                card["orig"] = orig
            if p.get("plate"):
                pl = _media(vid, roots, p["plate"], "Ảnh nơi chốn", 960)
                if pl:
                    card["plate"] = pl
            note = (fl["review"].get(str(p.get("clip"))) or {}) if isinstance(fl["review"], dict) else {}
            if isinstance(note, dict) and note.get("note") and not note.get("pending"):
                card["owner_note"] = str(note["note"])
            out.append(card)
    order = {k: n for n, k in enumerate(fl["order"])}
    # the start pictures first (an H3 clip is made from them), then the clips; each in film order
    out.sort(key=lambda c: (c["kind"] != "image", order.get(c["title"].split("_")[0], 9999), c["title"]))
    return out


def _flow_cards(vid: int, roots: dict, fd: Path, fl: dict, scenes: list[dict], dec: dict, book: dict) -> list[dict]:
    out = []
    rv = fl["review"] if isinstance(fl["review"], dict) else {}
    for cid, e in rv.items():
        if not (isinstance(e, dict) and e.get("pending")):
            continue
        clip = fl["clips"].get(str(cid), {})
        f = fd / str(clip.get("file") or f"clips/{cid}.mp4")
        if not f.is_file():
            continue
        c = _clip_context(clip, scenes, "clip")
        slot = f"flow:{cid}"
        card = _card(slot, f, src="flow", kind="clip", title=str(cid), sub="Clip Flow", media=_media(vid, roots, f), file=_addr(roots, f),
                     verdict=str(e.get("verdict") or ""), why=str(e.get("why") or ""), scenes=c["scenes"], time=c["time"],
                     lines=c["lines"], narr=c["narr"], tests=c["tests"], people=_people(vid, roots, c["want"], book),
                     **_neighbours(vid, roots, fd, fl, str(cid)))
        old = fd / "clips" / "_orig"
        b = _before(vid, roots, dec, slot, card["key"], [(_newest(old.glob(f"{cid}*.mp4")) if old.is_dir() else None, "Bản trước")])
        if b:
            card["before"] = b
        if e.get("note"):
            card["owner_note"] = str(e["note"])
        out.append(card)
    order = {k: n for n, k in enumerate(fl["order"])}
    out.sort(key=lambda c: order.get(c["title"], 9999))
    return out


def build(vid: int) -> dict:
    """Every card of the video, decided ones included (marked), in the order the owner should see them: the app's open
    stop first (the rented GPU may be waiting), then the H3 start pictures, the H3 clips, the Flow clips."""
    v = db.get_video(vid)
    if not v:
        raise KeyError("Không có video này")
    roots = _roots(vid)
    scenes = (jobs.load_storyboard(vid) or {}).get("scenes") or []
    dec = decisions(vid)
    book: dict[str, dict] = {}
    cards, gate = _app_cards(vid, v, roots, scenes, book)
    fd = roots.get("flow")
    if fd:
        fl = _flow(fd)
        cards += _h3_cards(vid, roots, fd, fl, scenes, dec, book)
        cards += _flow_cards(vid, roots, fd, fl, scenes, dec, book)
    for c in cards:
        d = dec.get(c["key"])
        mk = c.pop("mark", None)
        if c["src"] == "app" and mk and (not d or (mk.get("at") or 0) > (d.get("at") or 0) + 1):
            # marked on the scene page (or marked again there after the swipe): that is the owner's word
            d = {"d": "loi", "summary": mk.get("note") or "", "from": "scenes", "at": mk.get("at")}
        if d:
            c["decided"] = {k: d.get(k) for k in ("d", "summary", "chips", "who", "note", "learn", "at", "from") if d.get(k) not in (None, "", [])}
    send = None
    if gate and not gate["answered"]:
        mine = [c for c in cards if c["src"] == "app"]
        send = {"step": gate["page_step"], "total": len(mine), "left": sum(1 for c in mine if not c.get("decided")),
                "flagged": sum(1 for c in mine if (c.get("decided") or {}).get("d") == "loi")}
    return {"id": vid, "title": v.get("title") or v.get("topic") or "", "cards": cards, "people": book, "gate": gate, "send": send,
            "flow_dir": str(fd or ""), "decided": sum(1 for c in cards if c.get("decided"))}


# --- deciding ---------------------------------------------------------------------------------------------------------
CHIPS = 12          # at most this many fault chips are kept
_ROWS = ("phía trên", "ở giữa", "phía dưới")
_COLS = ("bên trái", "chính giữa", "bên phải")


def _where(p: dict) -> str:
    x, y = float(p.get("x", .5)), float(p.get("y", .5))
    return f"{_ROWS[min(2, int(y * 3))]} {_COLS[min(2, int(x * 3))]}".replace("ở giữa chính giữa", "chính giữa")


def summary(rec: dict) -> str:
    """A flag in the owner's words, as one note for the pipeline and the operator: "Sai tuổi (Bà Tư). Chỗ sai: phía
    trên bên phải. Từ giây 1.2 đến 2.0. <the owner's note>"."""
    parts = []
    chips, who = rec.get("chips") or [], rec.get("who") or []
    if chips:
        parts.append(", ".join(chips) + (f" ({', '.join(who)})" if who else ""))
    elif who:
        parts.append("Lỗi ở " + ", ".join(who))
    if rec.get("pins"):
        parts.append("Chỗ sai: " + "; ".join(_where(p) for p in rec["pins"]))
    if rec.get("t") is not None:
        parts.append(f"Từ giây {float(rec['t']):.1f}" + (f" đến {float(rec['t2']):.1f}" if rec.get("t2") is not None else ""))
    if rec.get("note"):
        parts.append(str(rec["note"]))
    return ". ".join(parts)[:500]


def _clean(body: dict) -> dict:
    d = "ok" if body.get("d") == "ok" else "loi"
    rec = {"d": d}
    if d == "loi":
        rec["chips"] = [" ".join(str(x).split())[:60] for x in (body.get("chips") or []) if str(x).strip()][:CHIPS]
        rec["who"] = [" ".join(str(x).split())[:60] for x in (body.get("who") or []) if str(x).strip()][:8]
        pins = []
        for p in (body.get("pins") or [])[:12]:
            try:
                pins.append({"x": round(min(1.0, max(0.0, float(p["x"]))), 3), "y": round(min(1.0, max(0.0, float(p["y"]))), 3)})
            except (KeyError, TypeError, ValueError):
                continue
        rec["pins"] = pins
        for k in ("t", "t2"):
            try:
                if body.get(k) is not None:
                    rec[k] = round(max(0.0, float(body[k])), 2)
            except (TypeError, ValueError):
                pass
        rec["note"] = " ".join(str(body.get("note") or "").split())[:500]
        rec["learn"] = bool(body.get("learn"))
        if not (rec["chips"] or rec["who"] or rec["pins"] or rec["note"] or "t" in rec):
            raise ValueError("Chọn ít nhất một lỗi, ghim một chỗ hoặc ghi vài chữ.")
        rec["summary"] = summary(rec)
    return rec


def decide(vid: int, key: str, body: dict, mark=None, by: str = "") -> dict:
    """The owner's decision on one card. `key` must still be a card now (the file not made again meanwhile: LookupError
    otherwise). An app card's flag is also the scene page's mark, through mark(step, i, what, note, off, learn) - the
    app passes its own route, so the clip step takes a clip flag at once as from the scene page."""
    with _lock:
        card = next((c for c in build(vid)["cards"] if c["key"] == key), None)
        if not card:
            raise LookupError("Mục này vừa được làm lại hoặc không còn chờ duyệt: tải lại để xem bản mới.")
        rec = {"key": key, "slot": card["slot"], "src": card["src"], "kind": card["kind"], "file": card.get("file"), "v": card["v"],
               **_clean(body), "at": time.time(), **({"by": by} if by else {})}
        if card["src"] == "app":
            step, i, what = card["page_step"], card["i"], "image" if card["kind"] == "image" else "clip"
            marks = scenereview.redo(vid, step)
            if rec["d"] == "loi":
                (mark or _mark)(step, i, what, rec["summary"], False, rec["learn"])
            elif i in marks:   # approved here after a mark on the scene page: the mark is taken back (and kept for undo)
                rec["unmarked"] = marks[i]
                (mark or _mark)(step, i, what, "", True, False)
        elif card.get("file"):
            try:   # the decided version kept: a remade file overwrites it, and the next card shows it as "before"
                src = file_of(vid, card["file"])
                dst = _kept(vid, card["slot"], card["v"], src.suffix)
                if not dst.exists():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
                rec["kept"] = str(dst)
            except (OSError, ValueError):
                pass
        _append(vid, rec)
        return rec


def _mark(step: str, i: int, what: str, note: str, off: bool, learn: bool):   # (tests; the app passes its route)
    raise RuntimeError("mark() not given")


def undo(vid: int, mark=None) -> dict | None:
    """Take back the owner's last decision still standing. Returns it (its card is shown again), None when none."""
    with _lock:
        dec = decisions(vid)
        if not dec:
            return None
        last = max(dec.values(), key=lambda r: r.get("at") or 0)
        if last.get("src") == "app" and last.get("slot", "").startswith("app:"):
            _, step, i = last["slot"].split(":")
            what = "image" if last.get("kind") == "image" else "clip"
            if last.get("d") == "loi":
                (mark or _mark)(step, int(i), what, "", True, False)
            elif last.get("unmarked"):
                um = last["unmarked"]
                (mark or _mark)(step, int(i), (um.get("what") or [what])[0], um.get("note") or "", False, bool(um.get("learn")))
        _append(vid, {"undo": last["key"], "at": time.time()})
        return last
