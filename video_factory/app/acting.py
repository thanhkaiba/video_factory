"""The director's acting, played on the cut-out faces.

The storyboard already says how each face acts in each scene (`acting`: "roaring laughter, mouth wide open, eyes
squeezed to slits"; "dry and calm, a small knowing smile, hooded eyes half-lidded"), written by the director with the
script. The cut-out way showed none of it: only the speaker's face moved (their words), every other face was the sheet's
still picture - the owner, 2026-12-10: "1 số người xung quanh sẽ đứng như tượng hay là sẽ có biểu cảm và cử động",
then "theo đúng ý đạo diễn".

Here each note becomes LivePortrait's expression sliders (ComfyUI-AdvancedLivePortrait's units, as the talking-face
worker takes them: engine_workers/talk_worker.py calc_fe), once per video by the AI, kept in the scene
(`face_sliders`, redone when the notes change). Where a face looks is not the AI's: it comes from the staging (who
they face), app/cutout_scene.py."""
from __future__ import annotations

import hashlib
import json

# each slider's range here: the drawn face keeps its own character (the owner chose "buồn vừa", a light mood, on Tập 4)
RANGE = {"smile": (-.6, 1.0), "eyes": (-12.0, 4.0), "eyebrow": (-10.0, 10.0), "wink": (0.0, 12.0), "pupil_y": (-12.0, 8.0),
         "mouth": (0.0, 40.0), "eee": (-10.0, 10.0), "woo": (-10.0, 10.0)}

SCHEMA = {"type": "object", "properties": {"faces": {"type": "array", "items": {"type": "object", "properties": {
    "scene": {"type": "integer"}, "who": {"type": "string"}, **{k: {"type": "number"} for k in RANGE}},
    "required": ["scene", "who", *RANGE], "additionalProperties": False}}}, "required": ["faces"], "additionalProperties": False}

SYSTEM = (
    "You set the expression of drawn faces animated by LivePortrait, from a film director's note on each face. The "
    "sliders are ComfyUI-AdvancedLivePortrait's expression editor, in its units, within these ranges here: "
    + ", ".join(f"{k} {lo:g} to {hi:g}" for k, (lo, hi) in RANGE.items()) + ". "
    "smile: + smiles/grins/laughs, - a downturned mouth (sad, sour); eyes: - narrows the eyes (-12 squeezed to slits, "
    "-6 hooded or half-lidded), + opens them wide (surprise); eyebrow: + raises the brows (surprise, worry), - draws "
    "them down and together (anger, a frown, knotted brows); wink: one eye shut; pupil_y: - eyes look down, + up; mouth: "
    "opens the jaw (a laugh, a shout, a gasp) - only for a face that does NOT speak in the scene (a speaker's mouth "
    "follows their words: give 0); eee: lips stretched wide/pressed (+), woo: lips pushed out (+). Everything not in the "
    "note is 0. A strong note goes to about three quarters of its range, a mild one to a quarter: the drawn face keeps "
    "its own character. Where the face looks sideways is not yours (it comes from where they stand): only up/down. "
    "Give one entry for every (scene, who) asked, the same scene number and name.")


def _of(sc: dict) -> str:
    return hashlib.sha1(json.dumps([sc.get("acting") or {}, sc.get("speakers") or []], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]


def clamp(sliders: dict) -> dict:
    out = {}
    for k, (lo, hi) in RANGE.items():
        try:
            v = float(sliders.get(k) or 0)
        except (TypeError, ValueError):
            v = 0.0
        if abs(v) > 1e-6:
            out[k] = round(min(hi, max(lo, v)), 3)
    return out


def notes(sc: dict) -> dict[str, str]:
    a = sc.get("acting") or {}
    return {str(k): str(v) for k, v in a.items() if str(v or "").strip()} if isinstance(a, dict) else {}


def set_faces(sb: dict, scenes: list[int] | None = None, ask=None, log=lambda m: None) -> int:
    """Every scene's acting notes turned into sliders (`face_sliders`: {who: sliders}), the scenes whose notes changed
    only, in one AI call. Returns how many faces were set."""
    from .pipeline import script

    todo = []
    for i in scenes if scenes is not None else range(len(sb.get("scenes") or [])):
        sc = sb["scenes"][i]
        n = notes(sc)
        if n and (sc.get("face_sliders") or {}).get("_of") != _of(sc):
            todo.append((i, sc, n))
    if not todo:
        return 0
    ask_ = ask or script._ask
    rows = [{"scene": i, "who": who, "note": note, "speaks": any(who.startswith(str(s)) or str(s).startswith(who) for s in sc.get("speakers") or [])}
            for i, sc, n in todo for who, note in n.items()]
    got = ask_(SYSTEM, json.dumps({"faces": rows}, ensure_ascii=False), SCHEMA, max_tokens=8000)
    by = {(int(x.get("scene", -1)), str(x.get("who") or "")): clamp(x) for x in got.get("faces") or []}
    k = 0
    for i, sc, n in todo:
        face = {"_of": _of(sc)}
        for who in n:
            s = by.get((i, who))
            if s is None:
                continue
            if any(who.startswith(str(x)) or str(x).startswith(who) for x in sc.get("speakers") or []):
                s.pop("mouth", None)   # their words move the mouth
            face[who] = s
            k += 1
        sc["face_sliders"] = face
    log(f"Đạo diễn: nét mặt của {k} người trong {len(todo)} cảnh chuyển thành biểu cảm cho mặt cắt giấy.")
    return k


def sliders(sc: dict, who: str) -> dict:
    """The sliders of `who` in this scene ({} when the director wrote nothing for them)."""
    f = sc.get("face_sliders") or {}
    if who in f:
        return dict(f[who])
    return next((dict(v) for k, v in f.items() if k != "_of" and (who.startswith(k) or k.startswith(who))), {})
