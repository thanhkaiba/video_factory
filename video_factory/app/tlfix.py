"""A fault the owner marks on a shot's picture or clip, and the prompts rewritten to fix it (owner, 2026-12-13: "duyệt
hay không duyệt thì chuột phải vào image hay video của cảnh, rồi comment, sau đó AI support gen lại hoặc cho prompt
flow tự đi mà paste").

    rewrite(vid, sid, kind, note)   the picture director (llm role "visual") reads the shot's lines, its prompts, the
                                    owner's words and the picture itself, and writes the prompts again: only what fixes
                                    the fault changes; also one short edit instruction for Flow's free picture edit.
                                    Kept on the shot as s["fix"]; nothing is drawn or filmed by it.
    apply(vid, sid)                 the rewritten prompts become the shot's prompts; the Flow prompt file
                                    (prompts/<shot>.txt) is written anew, the old one kept in prompts/_orig/.
"""
from __future__ import annotations

import shutil
import tempfile
import time
from pathlib import Path

from . import timeline as T

SCHEMA = {
    "type": "object",
    "properties": {
        "picture": {"type": "string", "description": "the picture prompt, rewritten"},
        "motion": {"type": "string", "description": "the motion prompt, rewritten"},
        "flow": {"type": "string", "description": "the full Flow (video) prompt, rewritten; empty when the shot has none"},
        "edit": {"type": "string", "description": "one short English instruction that fixes the fault by editing the current picture; empty when an edit cannot fix it"},
        "why": {"type": "string", "description": "one short Vietnamese sentence for the owner: what was changed and why"},
    },
    "required": ["picture", "motion", "flow", "edit", "why"],
}

SYSTEM = """You are the picture director of a Vietnamese story channel. The owner looked at one shot and marked a fault.
Rewrite the shot's prompts so the next picture or clip does not have that fault.
- Change only what fixes the fault. Keep every other word that is right: the people, their names, clothes, ages and
  faces, the place, the light, the action, the camera.
- Say what must be seen, in positive words. The image models ignore negatives ("no extra hand" makes a hand); write
  what is there instead ("both hands rest on the counter").
- Keep each prompt about as long as it was, in the language it was written in.
- Check the owner's words against the script lines: the story decides what is right.
- `edit`: when the fault can be fixed by editing the current picture (a wrong colour, an object to add or take away,
  clothes, hair, a gaze), one short English instruction for an image editor, naming the thing and where it is.
  Empty when the picture must be drawn again (wrong people, wrong place, wrong framing).
- `why`: one short sentence in Vietnamese for the owner."""


def _image(doc: dict, s: dict, kind: str) -> Path | None:
    """The picture the owner judged: the shot's picture, or a frame from the middle of its clip."""
    from .pipeline import tlrender

    if kind == "picture":
        p = T.current(s, "picture")
        if p:
            return Path(p["file"])
        return Path(s["sketch"]) if s.get("sketch") else None
    d = Path(tempfile.mkdtemp(prefix="vf_fix_"))
    try:
        T.layout(doc)
        return tlrender.thumb_frame(doc, s["start"] + float(s["dur"]) / 2, d / "frame")
    except (ValueError, RuntimeError):
        return None


def rewrite(vid: int, sid: str, kind: str, note: str, log=print) -> dict:
    from . import llm

    doc = T.get(vid)
    s = T.shot(doc, sid)
    pr = s.get("prompt") or {}
    lines = "\n".join(f"- {'Narrator' if l.get('narr') else l.get('who') or '?'}: {l.get('text')}" for l in s.get("lines") or [])
    img = _image(doc, s, kind)
    ask = (f"Shot {sid} (scenes {', '.join(str(x) for x in s.get('scenes') or [])}), place: {s.get('place') or '?'}, chapter: {s.get('chapter') or '?'}.\n"
           f"Script lines in this shot:\n{lines or '(none)'}\n\n"
           f"The owner judged the {'clip' if kind == 'clip' else 'picture'} and wrote (Vietnamese): {note}\n\n"
           f"Picture prompt:\n{pr.get('picture') or '(none)'}\n\nMotion prompt:\n{pr.get('motion') or '(none)'}\n\nFlow prompt:\n{pr.get('flow') or '(none)'}\n\n"
           + ("The attached image is what the owner judged." if img else "No image is available."))
    log("AI đang đọc lỗi và viết lại prompt...")
    got = llm.ask_as("visual", SYSTEM, ask, SCHEMA, images=[img] if img else None, max_tokens=8000)
    fix = {k: str(got.get(k) or "").strip() for k in SCHEMA["properties"]}
    if not pr.get("flow"):
        fix["flow"] = ""
    fix.update(kind=kind, note=note, at=int(time.time()), old={k: pr.get(k) or "" for k in ("picture", "motion", "flow")})
    with T._lock:
        d = T.get(vid)
        T.shot(d, sid)["fix"] = fix
        T.save(vid, d)
    log(fix["why"] or "Đã viết lại prompt")
    return fix


def apply(vid: int, sid: str) -> dict:
    with T._lock:
        doc = T.get(vid)
        s = T.shot(doc, sid)
        fix = s.get("fix")
        if not fix:
            raise ValueError("Cảnh này chưa có prompt AI viết lại")
        pr = s.setdefault("prompt", {})
        s.setdefault("prompt_history", []).append({"at": int(time.time()), **{k: pr.get(k) or "" for k in ("picture", "motion", "flow")}})
        for k in ("picture", "motion", "flow"):
            if fix.get(k):
                pr[k] = fix[k]
        fd = Path((doc.get("flow") or {}).get("dir") or "")
        pf = fd / "prompts" / f"{sid}.txt"
        if fd.parts and fix.get("flow") and pf.parent.is_dir():
            if pf.exists():   # never deleted: the old prompt goes to _orig/
                (pf.parent / "_orig").mkdir(exist_ok=True)
                shutil.copyfile(pf, pf.parent / "_orig" / f"{sid}_{time.strftime('%Y%m%d_%H%M%S')}.txt")
            pf.write_text(fix["flow"], encoding="utf-8")
        fix["applied"] = int(time.time())
        T.save(vid, doc)
        return s
