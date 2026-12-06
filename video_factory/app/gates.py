"""Owner review stops in the middle of a video, while the rented GPU stays up and waits (channel setting owner_gates).

The owner's way of working (Rơm Vàng, 2026-12-06): the video stops four times - the characters' picture sets, the
main places and objects, the scenes' pictures with their voices, the first two clips. Each time the page shows the
whole batch: one note per item, "Duyệt và đi tiếp" or "Dừng". A note is acted on (that item made again with it, and
learned for the channel) and the video goes on: nothing is shown twice. Unanswered for gate_minutes (10), or "Dừng":
the video stops at that gate and the rented GPU is given back; an answer given later starts it again from there.

State, in the video's meta:
  gate         {"step", "title", "items": [...], "opened", "deadline", "stopped"}   the open (or stopped) gate
  gate_answer  {"step", "action": "go"|"stop", "notes": {item id: text}, "at"}     written by the page
  gates_done   {step: {"notes": {...}, "applied": bool}}                            answered gates
  next_gate    {"step", "title", "at"}                                              estimate for the page's countdown
"""
from __future__ import annotations

import time

from . import config, db

POLL = 2   # seconds between looks at the owner's answer
STEPS = {"cast": "Bộ ảnh nhân vật", "places": "Địa điểm và đồ vật chính", "pictures": "Ảnh các cảnh và lồng tiếng",
         "clips": "Hai clip đầu"}


class GateStop(Exception):
    """The owner pressed Dừng, or did not answer in time: the video waits at this gate, the GPU is given back."""


class Again(Exception):
    """The owner's notes dropped some parts: the run goes over the video again (what is kept is skipped) and goes on."""


def on(cfg: dict) -> bool:
    return bool(cfg.get("owner_gates"))


def minutes() -> float:
    return float(config.get("gate_minutes") or 10)


def _meta(vid: int) -> dict:
    return dict((db.get_video(vid) or {}).get("meta") or {})


def _save(vid: int, **kw) -> None:
    m = _meta(vid)
    for k, v in kw.items():
        if v is None:
            m.pop(k, None)
        else:
            m[k] = v
    db.update_video(vid, meta=m)


def done(vid: int, step: str) -> dict | None:
    """The owner's answer to this gate when it was given and already acted on (None: still to be asked or acted on)."""
    g = (_meta(vid).get("gates_done") or {}).get(step)
    return g if g and g.get("applied") else None


def applied(vid: int, step: str) -> None:
    m = _meta(vid)
    gd = dict(m.get("gates_done") or {})
    if step in gd:
        gd[step] = {**gd[step], "applied": True}
        _save(vid, gates_done=gd)


def expect(vid: int, step: str, seconds: float) -> None:
    """When the next gate should open (the page counts down to it)."""
    _save(vid, next_gate={"step": step, "title": STEPS.get(step, step), "at": time.time() + max(0.0, seconds)})


def ask(vid: int, step: str, items: list[dict], log, check=lambda: None, step_text=lambda t: None) -> dict:
    """Open the gate and wait for the owner. Returns {"notes": {id: text}} once they press "Duyệt và đi tiep" (notes may
    be empty). Raises GateStop on "Dừng" or after gate_minutes without an answer. An answer given while the video was
    stopped at this gate is taken at once. `check` is called while waiting (a cancel ends the wait)."""
    m = _meta(vid)
    prev = (m.get("gates_done") or {}).get(step)
    if prev:   # answered before (the fixes not acted on yet: the caller does it now)
        return prev
    ans = m.get("gate_answer") or {}
    if ans.get("step") == step and ans.get("action") == "go":
        return _accept(vid, step, ans)
    now = time.time()
    _save(vid, gate={"step": step, "title": STEPS.get(step, step), "items": items, "opened": now,
                     "deadline": now + 60 * minutes(), "stopped": False}, gate_answer=None, next_gate=None)
    db.notify(vid, "review", f"Đến lượt bạn duyệt: {STEPS.get(step, step)} ({len(items)} mục). Máy GPU đang chờ, "
                             f"tự dừng sau {minutes():g} phút nếu chưa duyệt.")
    log(f"Chờ bạn duyệt: {STEPS.get(step, step)} ({len(items)} mục) - máy GPU giữ lại tối đa {minutes():g} phút.")
    deadline = now + 60 * minutes()
    while True:
        check()
        ans = _meta(vid).get("gate_answer") or {}
        if ans.get("step") == step and ans.get("action") == "go":
            return _accept(vid, step, ans)
        if ans.get("step") == step and ans.get("action") == "stop":
            _stopped(vid, step, "bạn bấm Dừng")
            raise GateStop(f"Bạn bấm Dừng ở bước duyệt {STEPS.get(step, step)}.")
        left = deadline - time.time()
        if left <= 0:
            _stopped(vid, step, f"quá {minutes():g} phút chưa duyệt")
            raise GateStop(f"Quá {minutes():g} phút chưa duyệt {STEPS.get(step, step)}: video dừng ở đây, trả máy GPU.")
        try:
            step_text(f"Chờ bạn duyệt: {STEPS.get(step, step)} · tự dừng sau {int(left // 60)}:{int(left % 60):02d}")
        except Exception:  # noqa: BLE001
            pass
        time.sleep(POLL)


def stop(vid: int, step: str, items: list[dict], log, fix, check=lambda: None, step_text=lambda t: None) -> None:
    """One review stop: nothing to show = no stop. Approved as it is = go on. Notes = `fix(notes)` drops and notes the
    parts they are about (returns a short text for the log), the gate counts as done (the remade parts are not shown
    again: the owner's rule) and Again is raised so the run makes them anew and goes on by itself."""
    if not items:
        return
    g = ask(vid, step, items, log, check, step_text)
    if g.get("applied"):
        return
    notes = g.get("notes") or {}
    what = fix(notes) if notes else ""
    applied(vid, step)
    if notes:
        raise Again(what or f"{len(notes)} mục")


def _accept(vid: int, step: str, ans: dict) -> dict:
    notes = {str(k): " ".join(str(v or "").split())[:500] for k, v in (ans.get("notes") or {}).items() if str(v or "").strip()}
    m = _meta(vid)
    gd = dict(m.get("gates_done") or {})
    gd[step] = {"notes": notes, "applied": False, "at": time.time()}
    _save(vid, gates_done=gd, gate=None, gate_answer=None)
    return gd[step]


def _stopped(vid: int, step: str, why: str) -> None:
    m = _meta(vid)
    g = dict(m.get("gate") or {})
    g.update(stopped=True, why=why)
    _save(vid, gate=g, gate_answer=None)


def answer(vid: int, action: str, notes: dict) -> dict:
    """The page's answer to the open (or stopped) gate. Returns {"step", "resume": bool}: resume = the video was
    stopped at this gate and must be queued again."""
    m = _meta(vid)
    g = m.get("gate") or {}
    if not g:
        raise ValueError("Video này không có bước nào đang chờ duyệt.")
    if action not in ("go", "stop"):
        raise ValueError("action phải là go hoặc stop")
    _save(vid, gate_answer={"step": g["step"], "action": action, "notes": notes or {}, "at": time.time()})
    return {"step": g["step"], "resume": bool(g.get("stopped")) and action == "go"}


def reset(vid: int) -> None:
    """A video made again from its start: every gate is asked again."""
    _save(vid, gate=None, gate_answer=None, gates_done=None, next_gate=None)
