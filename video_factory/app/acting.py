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

# each slider's range here (AdvancedLivePortrait's own, a little inside). The owner on the first try, 2026-12-10: "mặt
# cũng k có cảm xúc" - a strong note at three quarters of a narrowed range hardly showed on a drawn face; and its eyes
# slider closes narrow drawn eyes early (Bà Tư's "half-lidded" at -6 shut them)
RANGE = {"smile": (-.8, 1.3), "eyes": (-10.0, 6.0), "eyebrow": (-10.0, 15.0), "wink": (0.0, 15.0), "pupil_y": (-12.0, 10.0),
         "mouth": (0.0, 40.0), "eee": (-12.0, 12.0), "woo": (-12.0, 12.0)}
SPEAKER_MOUTH = 12.0   # a speaker's mouth set open under their words (a shout, a laugh): their lips still move on it

SCHEMA = {"type": "object", "properties": {"faces": {"type": "array", "items": {"type": "object", "properties": {
    "scene": {"type": "integer"}, "who": {"type": "string"}, **{k: {"type": "number"} for k in RANGE}},
    "required": ["scene", "who", *RANGE], "additionalProperties": False}}}, "required": ["faces"], "additionalProperties": False}

SYSTEM = (
    "You set the expression of drawn faces animated by LivePortrait, from a film director's note on each face. The "
    "sliders are ComfyUI-AdvancedLivePortrait's expression editor, in its units, within these ranges here: "
    + ", ".join(f"{k} {lo:g} to {hi:g}" for k, (lo, hi) in RANGE.items()) + ". "
    "smile: + smiles/grins/laughs, - a downturned mouth (sad, sour, stern); eyes: - narrows the eyes (drawn eyes are "
    "often narrow already: -3 hooded or half-lidded, -6 narrowed with suspicion or glee, -9 squeezed to slits by a "
    "laugh), + opens them wide (surprise, alarm, eagerness); eyebrow: + raises the brows (surprise, worry, pleading), - "
    "draws them down and together (anger, a frown, knotted brows, impatience); wink: one eye shut; pupil_y: - eyes look "
    "down, + up; mouth: opens the jaw (a laugh, a shout, a gasp; for one who speaks in the scene it is how far open "
    "their mouth is set under their words, a shout or a laugh only); eee: lips stretched wide or pressed (+), woo: lips "
    "pushed out (+). Everything not in the note is 0. Play it as an animator does for a drawn face seen small on "
    "screen: a strong note goes to the end of its range, a mild one to half of it, so the feeling reads at a glance. "
    "Where the face looks sideways is not yours (it comes from where they stand): only up/down. "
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
            if any(who.startswith(str(x)) or str(x).startswith(who) for x in sc.get("speakers") or []) and "mouth" in s:
                s["mouth"] = min(s["mouth"], SPEAKER_MOUTH)   # their words move the mouth: only set a little open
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
