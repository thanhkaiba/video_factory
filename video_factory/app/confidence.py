"""How sure the director is that a scene comes out right the first time: no picture to draw again, no clip to make
again - in one number, with the known traps of the picture model and the clip model it was checked against.

The owner, 2026-12-09: "đạo diễn cũng nên có icon tự tin bao nhiêu % là cảnh đó không cần vẽ lại, đã pass hết các
pattern dễ lỗi của model vẽ và clip chưa".

The number is counted, not guessed: the channel's own videos that were drawn and reviewed (each scene that had to be
drawn again keeps `image_fault`, each clip made again `clip_fault`) give how often scenes of each kind came back -
Tập 4: hands close-ups 9 of 16, night and lamp light 31 of 97, two people 5 of 34. The scene's kinds are put together
(log-odds, damped: they overlap), then what the staging still shows as a risk (sets.risks), the words the picture
model is known to draw wrong, and the clip traps (owner_clip_faults, Tập 4's clip run) raise it. Nothing here is
written to the storyboard: it is read every time from what the scene is now.
"""
from __future__ import annotations

import json
import math
import re
import time
from pathlib import Path

DAMP = 0.7          # the kinds overlap (a hands shot is often a lamp-lit one): each counts for less than its full odds
SMOOTH = 8          # a kind seen a few times only leans toward the channel's average
TRAP = 1.8          # how much one known trap still present raises the odds of a redraw
EASE = 0.75         # a check not done yet (words read against the lessons, the 3D layout) raises them: the counts come
                    # from videos that had them all, so a check done is already in them
PRIOR = {           # Tập 4 (181 scenes, drawn and reviewed 2026-12-07/08), for a channel with nothing of its own yet
    "base": (40, 181),
    "shot": {"hands": (9, 16), "object": (5, 11), "pov": (4, 8), "establishing": (3, 8), "medium": (9, 49),
             "close": (3, 36), "over_shoulder": (3, 22), "low_angle": (1, 14), "wide": (3, 12), "aerial": (0, 3)},
    "people": {0: (8, 22), 1: (27, 125), 2: (5, 34)},
    "dark": {True: (31, 97), False: (9, 84)},
    "props": {True: (12, 38), False: (28, 143)},
    "clip": {"still": (30, 123), "motion": (8, 20), "lipsync": (2, 38)},
}
CLIP_PRIOR = {"still": (3, 123), "lipsync": (2, 38), "motion": (1, 20)}

_DARK = re.compile(r"\b(?:night|lamp|lamps|lantern|dusk|dark|candle|oil light|moonlight|torch)\b")
_SELF_MOVE = re.compile(r"\b(?:falls?|flies|flying|rolls?|jumps?|bounces?|lands?|drops?|slides?|tips? over|topples?)\b")
_ON_GROUND = re.compile(r"\b(?:on the ground|on the earth|on the bricks|on the mat|lying on|on the floor|in the mud)\b")
_STRANGERS = re.compile(r"\b(?:yard|lane|road|field|fields|market|river|bank|village|square|landing)\b")
_TEXT = re.compile(r"\b(?:banknotes?|letters?|writing|written|sign|signboard|ledger|numbers?|newspaper|calendar)\b")


def _rate(fault: int, n: int, base: float) -> float:
    return (fault + SMOOTH * base) / (n + SMOOTH)


def _logit(p: float) -> float:
    p = min(max(p, 1e-3), 1 - 1e-3)
    return math.log(p / (1 - p))


def words(sc: dict) -> str:
    return " ".join(str(sc.get(k) or "") for k in ("staged_prompt", "image_prompt")).lower()


def kinds(sc: dict) -> dict:
    """The scene's kinds the counts are kept by."""
    w = words(sc)
    return {"shot": str(sc.get("shot") or ""), "people": min(len(sc.get("cast") or []), 2),
            "dark": bool(_DARK.search(w)), "props": bool(sc.get("props")), "clip": str(sc.get("clip") or "still")}


# --- the channel's own counts ---------------------------------------------------------------------------------------
_counts: dict[int, tuple[float, dict]] = {}


def counts(cid: int | None) -> dict:
    """{kind: {value: (redrawn, scenes)}} from the channel's videos drawn and reviewed, Tập 4's when it has none;
    kept 10 minutes."""
    hit = _counts.get(cid or 0)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    out: dict = {"base": [0, 0], "shot": {}, "people": {}, "dark": {}, "props": {}, "clip": {}, "clipf": {}}
    try:
        from . import db, jobs

        for v in db.list_videos():
            if cid and v.get("channel_id") != cid:
                continue
            f = jobs.project_dir(v["id"]) / "storyboard.json"
            if not f.exists() or '"image_fault"' not in f.read_text(encoding="utf-8", errors="ignore"):
                continue   # never drawn and reviewed: says nothing about what comes back
            for sc in (json.loads(f.read_text(encoding="utf-8")).get("scenes") or []):
                bad = bool(sc.get("image_fault"))
                out["base"][0] += bad
                out["base"][1] += 1
                for k, val in kinds(sc).items():
                    c = out[k].setdefault(val, [0, 0])
                    c[0] += bad
                    c[1] += 1
                c = out["clipf"].setdefault(str(sc.get("clip") or "still"), [0, 0])
                c[0] += bool(sc.get("clip_fault"))
                c[1] += 1
    except Exception:  # noqa: BLE001 - Tập 4's counts
        out["base"] = [0, 0]
    if out["base"][1] < 60:   # too few scenes of its own yet
        out = {**{k: v for k, v in PRIOR.items()}, "clipf": CLIP_PRIOR}
    _counts[cid or 0] = (time.time(), out)
    return out


# --- one scene ------------------------------------------------------------------------------------------------------
def scene(sb: dict, i: int, cid: int | None = None, lessons: list[str] | None = None, never: list[str] | None = None,
          made: set[int] | None = None) -> dict:
    """{"pct": how sure (0-100) the scene needs no new picture and no new clip, "image": pct, "clip": pct or None,
    "checks": [{"ok": bool, "what": ...}]} - each known trap and each check, passed or not."""
    from . import learn, sets

    sc = (sb.get("scenes") or [])[i]
    c = counts(cid)
    base = c["base"][0] / max(1, c["base"][1])
    k = kinds(sc)
    lo = _logit(base)
    checks: list[dict] = []
    for name, val in k.items():
        got = c.get(name, {}).get(val)
        if got and got[1]:
            r = _rate(got[0], got[1], base)
            lo += DAMP * (_logit(r) - _logit(base))
            if name == "shot" and got[1] >= 6 and r > base * 1.6:
                checks.append({"ok": False, "what": f"Kiểu khung này hay phải vẽ lại ({got[0]}/{got[1]} cảnh trước)"})
            if name == "dark" and val and r > base * 1.3:
                checks.append({"ok": False, "what": f"Cảnh tối, có đèn: model hay vẽ sai ánh sáng ({got[0]}/{got[1]} cảnh trước)"})
    w = words(sc)
    # what the staging still shows as wrong (too many people, faces too small, sizes, a speaker turned away...)
    try:
        risk = sets.risks(sb, i)
    except Exception:  # noqa: BLE001
        risk = []
    for r in risk:
        lo += math.log(TRAP)
        checks.append({"ok": False, "what": r[0].upper() + r[1:]})
    # the words the channel never wants (drainpipes, glass windows) and writing the model turns into nonsense
    bad = [n for n in never or [] if n and learn.named({"avoid": n}, w)]
    if bad:
        lo += math.log(TRAP)
        checks.append({"ok": False, "what": "Lời tả có thứ kênh cấm: " + ", ".join(bad[:3])})
    else:
        checks.append({"ok": True, "what": "Không có thứ kênh cấm (ống máng, cửa kính…)"})
    if _TEXT.search(w):
        lo += math.log(TRAP) / 2
        checks.append({"ok": False, "what": "Có chữ/số trong hình: model vẽ chữ dễ thành vô nghĩa"})
    # what the model keeps adding in a scene like this, met by the words learned against it (learn.fixes)
    rules = [r for r in sb.get("learned") or [] if r.get("instead") and learn._calls_for(r, w) and not learn.named(r, w)]
    if rules:
        checks.append({"ok": True, "what": "Đã chặn lỗi model hay mắc ở cảnh kiểu này: " + "; ".join(r["avoid"] for r in rules[:2])})
    # the place picture of the scene's own state (night, the pen pulled down) - once the places are drawn
    try:
        ps = sets.plate_state(cid, sc) if cid else None
    except Exception:  # noqa: BLE001
        ps = None
    if ps and ps["file"] and ps["file"].exists():
        if ps["exact"]:
            checks.append({"ok": True, "what": f"Đúng ảnh nền: {ps['want']}"})
        else:
            lo += math.log(TRAP) * 1.5
            checks.append({"ok": False, "what": f"Chưa có ảnh nền {ps['want']}: model sẽ nhận ảnh {ps['have'] or 'khác'}"})
    for name, part in sets.parts_of(cid, sc) if cid else []:
        ok = sets.pic(cid, name, part).exists()
        checks.append({"ok": ok, "what": f"Đã có ảnh {sets.VIEW_VI[part]} của {name}" if ok else f"Chưa vẽ trước {sets.VIEW_VI[part]} của {name}"})
        if not ok:
            lo += math.log(TRAP)
    # the checks done before the drawing
    st = sc.get("staged") or {}
    checks.append({"ok": bool(st.get("camera")), "what": "Đã dàn trên sơ đồ mặt bằng (vị trí người, góc máy)" if st.get("camera") else "Chưa dàn trên sơ đồ mặt bằng"})
    if not st.get("camera"):
        lo -= math.log(EASE)
    if made is not None and (sc.get("shot") or "") not in ("hands", "object"):
        ok = i in made
        checks.append({"ok": ok, "what": "Đã dựng bối cảnh 3D bằng Blender cho góc máy này" if ok else "Chưa dựng bối cảnh 3D"})
        if not ok:
            lo -= math.log(EASE)
    if lessons is not None:
        try:
            from .preflight import _mark

            ok = sc.get("brief_ok") == _mark(sc, lessons)
        except Exception:  # noqa: BLE001
            ok = False
        checks.append({"ok": ok, "what": f"Đã soát lời tả với {len(lessons)} bài học của kênh" if ok else "Chưa soát lời tả với các bài học của kênh"})
        if not ok:
            lo -= math.log(EASE)
    # the director's tests (app/scenetests.py): shown, not scored yet - no video has been checked with them to learn from
    try:
        from . import scenetests

        n = len(scenetests.of(sc, "image")) + len(scenetests.of(sc, "clip"))
        checks.append({"ok": bool(n), "what": f"Đạo diễn đã viết {n} bài kiểm tra, bước soát chấm từng bài" if n else "Chưa có bài kiểm tra của đạo diễn"})
    except Exception:  # noqa: BLE001
        pass
    p_img = 1 / (1 + math.exp(-lo))

    # the clip: what the clip model gets wrong (Tập 4's clip run, owner_clip_faults)
    p_clip = None
    clip = k["clip"]
    if clip in ("motion", "lipsync"):
        got = c.get("clipf", {}).get(clip) or CLIP_PRIOR.get(clip) or (1, 20)
        cb = sum(x[0] for x in c.get("clipf", {}).values()) / max(1, sum(x[1] for x in c.get("clipf", {}).values()))
        lc = _logit(_rate(got[0], got[1], max(cb, .02)))
        vp = str(sc.get("video_prompt") or "").lower()
        traps = []
        moving = str(sc.get("motion") or "").lower() not in ("", "static", "none", "still")
        if clip == "lipsync":
            traps.append((moving, "Máy quay đứng yên khi nhép miệng", "Máy quay di chuyển khi nhép miệng: khung dễ nhảy giữa chừng"))
            traps.append((len(sc.get("speakers") or []) > 1, "Một người nói trong cảnh", "Nhiều người nói trong một cảnh nhép miệng"))
        else:
            traps.append((bool(_SELF_MOVE.search(vp)) and not re.search(r"\bhands?\b|throws?|tosses|pushes|kicks", vp),
                          "Không có đồ vật tự chuyển động", "Đồ vật chuyển động mà không có tay ai: Wan dễ cho nó tự bay"))
            traps.append((bool(_ON_GROUND.search(vp + " " + w)), "Không có đồ để dưới đất", "Đồ để dưới đất: Wan hay làm nó biến mất"))
            traps.append((k["shot"] in ("wide", "establishing", "aerial") and bool(_STRANGERS.search(w)),
                          "Nền không quá rộng", "Nền rộng ngoài trời: Wan hay thêm người lạ đi qua"))
        for bad_, ok_text, bad_text in traps:
            checks.append({"ok": not bad_, "what": bad_text if bad_ else ok_text})
            if bad_:
                lc += math.log(TRAP)
        p_clip = 1 / (1 + math.exp(-lc))
    sure = (1 - p_img) * (1 - (p_clip or 0))
    return {"pct": round(100 * sure), "image": round(100 * (1 - p_img)), "clip": None if p_clip is None else round(100 * (1 - p_clip)),
            "checks": checks}


def video(vid: int, ch: dict | None) -> list[dict]:
    """Every scene of a video: scene() with what the channel learned and which 3D layouts are made."""
    from . import blockout, jobs, learn
    from .pipeline import images

    sb = jobs.load_storyboard(vid) or {}
    cid = (ch or {}).get("id")
    try:
        lessons = learn.brief_lessons(cid) if cid else []
    except Exception:  # noqa: BLE001
        lessons = []
    try:
        never = learn.local_never(ch) if ch else []
    except Exception:  # noqa: BLE001
        never = []
    made: set[int] = set()
    try:
        w, h = images.size_for(((ch or {}).get("config") or {}).get("format") or "16:9")
        for i, sc in enumerate(sb.get("scenes") or []):
            j = blockout.scene_ref_job(sb, sc, w, h)
            if j and Path(j["out"]).exists():
                made.add(i)
    except Exception:  # noqa: BLE001
        made = set()
    out = []
    for i in range(len(sb.get("scenes") or [])):
        try:
            out.append(scene(sb, i, cid, lessons, never, made))
        except Exception:  # noqa: BLE001 - a scene that cannot be read shows no number
            out.append(None)
    return out
