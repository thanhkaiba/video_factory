"""Owner review stops in the middle of a video, while the rented GPU stays up and waits (channel setting owner_gates).

The owner's way of working (Rơm Vàng, 2026-12-06): the video stops four times - the characters' picture sets, the
main places and objects, the scenes' pictures with their voices, the first two clips. Each time the page shows the
whole batch: one note per item, "Duyệt và đi tiếp" or "Dừng". A note is acted on (that item made again with it; learned
for the channel only when the owner ticks "Học thành luật chung") and the video goes on. An item is not shown twice,
but an item made again is a new item: its id carries its file's version (item_id). Unanswered for gate_minutes (10), or "Dừng":
the video stops at that gate and the rented GPU is given back; an answer given later starts it again from there.

State, in the video's meta:
  gate         {"step", "title", "items": [...], "opened", "deadline", "stopped"}   the open (or stopped) gate
  gate_answer  {"step", "action": "go"|"stop", "notes": {item id: text}, "at"[, "learn": [keys]]}  written by the page
  gates_done   {step: {"notes": {...}, "applied": bool[, "learn": [keys]]}}         answered gates
  next_gate    {"step", "title", "at"}                                              estimate for the page's countdown
"""
from __future__ import annotations

import threading
import time

from . import config, db

POLL = 2   # seconds between looks at the owner's answer
STEPS = {"board": "Kịch bản hình ảnh", "previz": "Dựng thử nhân vật vào cảnh", "cast": "Bộ ảnh nhân vật", "places": "Địa điểm và đồ vật chính", "pictures": "Ảnh các cảnh và lồng tiếng",
         "clips": "Hai clip đầu"}


class GateStop(Exception):
    """The owner pressed Dừng, or did not answer in time: the video waits at this gate, the GPU is given back."""


class Again(Exception):
    """The owner's notes dropped some parts: the run goes over the video again (what is kept is skipped) and goes on."""


def on(cfg: dict) -> bool:
    """The sets flow (characters' sets, places, the director's blocking) with its four stops; gates_auto alone (the
    owner reviews nothing) keeps the flow and passes every stop at once."""
    return bool(cfg.get("owner_gates") or cfg.get("gates_auto"))


def auto(vid: int) -> bool:
    """The video's channel has the stops pass by themselves (channel setting gates_auto; Rơm Vàng's owner, 2026-12-07:
    'I review nothing more' - the picture and clip checks by the AI stand in)."""
    v = db.get_video(vid) or {}
    if video_auto(v):   # the video's own auto switch (app/steps.py): nobody looks until it is done
        return True
    ch = db.get_channel(v["channel_id"]) if v.get("channel_id") else None
    return bool(((ch or {}).get("config") or {}).get("gates_auto"))


def video_auto(v: dict) -> bool:
    """The video runs its remaining steps by itself (app/steps.py, meta steps_auto): every review stop passes too. The
    channel's gates_auto passes the review stops inside a step, never the stops before the steps."""
    m = (v or {}).get("meta") or {}
    return isinstance(m.get("steps"), dict) and bool((m.get("steps_auto") or {}).get("on"))


def minutes() -> float:
    """How long a stop holds the rented GPU: the owner's 10 minutes, kept under the rented box's own idle timer
    (gpu_idle_minutes, the box deletes itself when nothing asks it anything for that long)."""
    want = float(config.get("gate_minutes") or 10)
    box = float(config.get("gpu_idle_minutes") or 20)
    return max(1.0, min(want, box - 3))


_lock = threading.RLock()   # the page's answer and the waiting run both write the video's meta


def _meta(vid: int) -> dict:
    return dict((db.get_video(vid) or {}).get("meta") or {})


def _save(vid: int, **kw) -> None:
    with _lock:
        m = _meta(vid)
        for k, v in kw.items():
            if v is None:
                m.pop(k, None)
            else:
                m[k] = v
        db.update_video(vid, meta=m)


def item_id(base, f) -> str:
    """A stop item's id with the version of its file ("12@1765432100"). A picture drawn again after the owner's note is
    a new item and is asked about again: with the bare scene number it was already in gates_seen, and the redone
    pictures went on to the clips unseen (review of the swipe page, 2026-12-12)."""
    try:
        return f"{base}@{int(f.stat().st_mtime)}"
    except OSError:
        return str(base)


def base_of(key: str) -> str:
    """A note's key without the version: '12@1765432100/image' -> '12/image', '12@1765432100' -> '12'."""
    k, sl, kind = str(key).partition("/")
    return k.split("@")[0] + sl + kind


def _was_shown(key: str, seen: set[str], answered: float) -> bool:
    if key in seen:
        return True
    base, _, ver = key.partition("@")
    # a stop answered before the ids carried the file's version: its bare ids still cover the files not made since
    return bool(ver) and ver.isdigit() and base in seen and int(ver) <= answered


def learnable(vid: int, step: str) -> set[str]:
    """The keys of the notes at this stop the owner asked to learn for the whole channel ("Học thành luật chung"). A
    note is about its own scene only unless asked: every note learned channel-wide made scene-only words into rules
    every later picture was checked against (the 'avoid wall clocks' accident)."""
    return set(((_meta(vid).get("gates_done") or {}).get(step) or {}).get("learn") or [])


def done(vid: int, step: str) -> dict | None:
    """The owner's answer to this gate when it was given and already acted on (None: still to be asked or acted on)."""
    g = (_meta(vid).get("gates_done") or {}).get(step)
    return g if g and g.get("applied") else None


def shown(vid: int, step: str) -> set[str]:
    """The ids of every item the owner was shown and approved at this gate, in any run of the video (only those are
    kept as approved; a new item - a scene added when a trial becomes the whole episode - is asked about)."""
    return set((_meta(vid).get("gates_seen") or {}).get(step) or [])


def applied(vid: int, step: str) -> None:
    with _lock:
        gd = dict(_meta(vid).get("gates_done") or {})
        if step in gd:
            gd[step] = {**gd[step], "applied": True}
            _save(vid, gates_done=gd)


def expect(vid: int, step: str, seconds: float) -> None:
    """When the next gate should open (the page counts down to it). None when the stops pass by themselves: the page
    showed 'next review in 80 minutes' to an owner who reviews nothing (Tập 4, 2026-12-07)."""
    if auto(vid):
        _save(vid, next_gate=None)
        return
    _save(vid, next_gate={"step": step, "title": STEPS.get(step, step), "at": time.time() + max(0.0, seconds)})


def _idle_run(idle, ev: threading.Event, log) -> None:
    try:
        idle(ev)
    except Exception as e:  # noqa: BLE001 - work done while waiting is a head start, done again later if it failed
        log(f"Việc làm tranh thủ lúc chờ duyệt chưa xong ({str(e)[:200]}): làm tiếp sau.")


def ask(vid: int, step: str, items: list[dict], log, check=lambda: None, step_text=lambda t: None, idle=None,
        hold: bool = False) -> dict:
    """Open the gate and wait for the owner. Returns {"notes": {id: text}, "ids": [...]} once they press "Duyệt và đi
    tiếp" (notes may be empty). Raises GateStop on "Dừng" or after minutes() without an answer. An answer given while
    the video was stopped at this gate is taken at once. `check` is called while waiting (a cancel ends the wait).
    `idle(ev)` is work for the rented card while the owner looks (the voices, the sounds): run beside the wait, it must
    stop between its pieces once `ev` is set; the answer is acted on only after it has (nothing else touches the
    storyboard meanwhile)."""
    m = _meta(vid)
    prev = (m.get("gates_done") or {}).get(step)
    if prev:   # answered before (the fixes not acted on yet: the caller does it now)
        return prev
    if hold:
        # a stop that waits as long as the owner likes (the storyboard, before any picture: the owner, 2026-12-08 "tôi
        # duyệt thì mới tiếp đến bước gen ảnh"): never passed by gates_auto, no GPU held - the video stops here at once
        # and the owner's answer on the page queues it again
        ans, g = m.get("gate_answer") or {}, m.get("gate") or {}
        if ans.get("step") == step and g.get("step") == step and ans.get("action") == "go":
            return _accept(vid, step, ans)
        if video_auto(db.get_video(vid) or {}):   # the video's auto switch (never the channel's gates_auto): passed
            ids = [str(it.get("id")) for it in items]
            with _lock:
                m = _meta(vid)
                gd = dict(m.get("gates_done") or {})
                gd[step] = {"notes": {}, "ids": ids, "applied": False, "at": time.time(), "auto": True}
                seen = dict(m.get("gates_seen") or {})
                seen[step] = sorted(set(seen.get(step) or []) | set(ids))
                _save(vid, gates_done=gd, gates_seen=seen, gate=None, gate_answer=None, next_gate=None)
            log(f"{STEPS.get(step, step)} ({len(ids)} mục): video đang tự chạy, không dừng chờ duyệt.")
            return gd[step]
        if not (g.get("step") == step and g.get("stopped")):
            _save(vid, gate={"step": step, "title": STEPS.get(step, step), "items": items, "opened": time.time(),
                             "deadline": 0, "stopped": True, "why": "chờ bạn duyệt"}, gate_answer=None, next_gate=None)
            db.notify(vid, "review", f"Đến lượt bạn duyệt: {STEPS.get(step, step)} ({len(items)} cảnh). Video chờ đến khi "
                                     f"bạn duyệt, không giữ máy GPU.")
        raise GateStop(f"Chờ bạn duyệt {STEPS.get(step, step)} ({len(items)} cảnh) trước khi vẽ ảnh.")
    if auto(vid):   # the owner reviews nothing: passed at once (the AI's checks of each picture and clip are the review)
        ids = [str(it.get("id")) for it in items]
        with _lock:
            m = _meta(vid)
            gd = dict(m.get("gates_done") or {})
            gd[step] = {"notes": {}, "ids": ids, "applied": False, "at": time.time(), "auto": True}
            seen = dict(m.get("gates_seen") or {})
            seen[step] = sorted(set(seen.get(step) or []) | set(ids))
            _save(vid, gates_done=gd, gates_seen=seen, gate=None, gate_answer=None, next_gate=None)
        log(f"{STEPS.get(step, step)} ({len(ids)} mục): chủ kênh không duyệt bước này, AI kiểm thay - đi tiếp.")
        return gd[step]
    ans = m.get("gate_answer") or {}
    g = m.get("gate") or {}
    if ans.get("step") == step and g.get("step") == step:   # answered while the video was stopped (or the app restarted)
        if ans.get("action") == "go":
            return _accept(vid, step, ans)
        _stopped(vid, step, "bạn bấm Dừng")
        raise GateStop(f"Bạn bấm Dừng ở bước duyệt {STEPS.get(step, step)}.")
    now = time.time()
    wait = minutes()
    # the same stop still open (the app restarted while the owner looked): kept as the page shows it, with a fresh
    # wait, so an answer typed on that page still counts
    same = g.get("step") == step and not g.get("stopped") and g.get("opened")
    _save(vid, gate={"step": step, "title": STEPS.get(step, step), "items": items, "opened": g["opened"] if same else now,
                     "deadline": now + 60 * wait, "stopped": False}, **({} if same else {"gate_answer": None}), next_gate=None)
    if not same:
        db.notify(vid, "review", f"Đến lượt bạn duyệt: {STEPS.get(step, step)} ({len(items)} mục). Máy GPU đang chờ, "
                                 f"tự dừng sau {wait:g} phút nếu chưa duyệt.")
    log(f"Chờ bạn duyệt: {STEPS.get(step, step)} ({len(items)} mục) - máy GPU giữ lại tối đa {wait:g} phút.")
    deadline = now + 60 * wait
    ev, worker = threading.Event(), None
    if idle:
        worker = threading.Thread(target=_idle_run, args=(idle, ev, log), daemon=True, name=f"gate-idle-{vid}")
        worker.start()
    try:
        return _wait(vid, step, wait, deadline, check, step_text)
    finally:
        ev.set()
        if worker:
            worker.join()


def _wait(vid: int, step: str, wait: float, deadline: float, check, step_text) -> dict:
    while True:
        check()
        with _lock:
            ans = _meta(vid).get("gate_answer") or {}
            if ans.get("step") == step and ans.get("action") == "go":
                return _accept(vid, step, ans)
            if ans.get("step") == step and ans.get("action") == "stop":
                _stopped(vid, step, "bạn bấm Dừng")
                raise GateStop(f"Bạn bấm Dừng ở bước duyệt {STEPS.get(step, step)}.")
            left = deadline - time.time()
            if left <= 0:   # under the lock: an answer that comes now finds the gate stopped and queues the video
                _stopped(vid, step, f"quá {wait:g} phút chưa duyệt")
                raise GateStop(f"Quá {wait:g} phút chưa duyệt {STEPS.get(step, step)}: video dừng ở đây, trả máy GPU.")
        try:
            step_text(f"Chờ bạn duyệt: {STEPS.get(step, step)} · tự dừng sau {int(left // 60)}:{int(left % 60):02d}")
        except Exception:  # noqa: BLE001
            pass
        time.sleep(POLL)


def stop(vid: int, step: str, items: list[dict], log, fix, check=lambda: None, step_text=lambda t: None, idle=None) -> None:
    """One review stop: nothing to show = no stop. Approved as it is = go on. Notes = `fix(notes)` drops and notes the
    parts they are about (returns a short text for the log), the gate counts as done (the remade parts are not shown
    again: the owner's rule) and Again is raised so the run makes them anew and goes on by itself."""
    m = _meta(vid)
    gd = (m.get("gates_done") or {}).get(step)
    if not (gd and not gd.get("applied")):   # (answered, notes not acted on yet: act on them now, below)
        seen = shown(vid, step)
        answered = float(gd.get("at") or 0) if gd else float("inf")
        items = [it for it in items if not _was_shown(str(it.get("id")), seen, answered)]
        if not items:
            return
        if gd:   # passed before, now with items never shown: asked again, about those only
            with _lock:
                d = dict(_meta(vid).get("gates_done") or {})
                d.pop(step, None)
                _save(vid, gates_done=d)
    g = ask(vid, step, items, log, check, step_text, idle)
    if g.get("applied"):
        return
    notes = g.get("notes") or {}
    what = fix(notes) if notes else ""
    applied(vid, step)
    if notes:
        raise Again(what or f"{len(notes)} mục")


def _accept(vid: int, step: str, ans: dict) -> dict:
    with _lock:
        m = _meta(vid)
        ids = [str(it.get("id")) for it in (m.get("gate") or {}).get("items") or []]
        notes = {str(k): " ".join(str(v or "").split())[:500] for k, v in (ans.get("notes") or {}).items() if str(v or "").strip()}
        gd = dict(m.get("gates_done") or {})
        gd[step] = {"notes": notes, "ids": ids, "applied": False, "at": time.time()}
        teach = sorted(str(k) for k in ans.get("learn") or [] if str(k) in notes)
        if teach:
            gd[step]["learn"] = teach
        seen = dict(m.get("gates_seen") or {})
        seen[step] = sorted(set(seen.get(step) or []) | set(ids))
        _save(vid, gates_done=gd, gates_seen=seen, gate=None, gate_answer=None)
        return gd[step]


def _stopped(vid: int, step: str, why: str) -> None:
    with _lock:
        g = dict(_meta(vid).get("gate") or {})
        g.update(stopped=True, why=why)
        _save(vid, gate=g, gate_answer=None)


def answer(vid: int, action: str, notes: dict, step: str = "", opened: float | None = None, learn=None) -> dict:
    """The page's answer to the open (or stopped) gate. `step` and `opened` say which gate the page showed: an answer
    to a gate that has since closed is refused (a stale page must not approve the next one unseen). `learn`: the keys
    of the notes to learn for the whole channel (none unless the owner ticked it). Returns {"step", "resume": bool}:
    resume = the video was stopped at this gate and must be queued again."""
    if action not in ("go", "stop"):
        raise ValueError("action phải là go hoặc stop")
    with _lock:
        g = _meta(vid).get("gate") or {}
        if not g:
            raise ValueError("Video này không có bước nào đang chờ duyệt.")
        if (step and step != g.get("step")) or (opened is not None and abs(float(opened) - float(g.get("opened") or 0)) > 0.01):
            raise LookupError("Trang đang hiện một bước duyệt đã qua: tải lại để thấy bước hiện tại.")
        _save(vid, gate_answer={"step": g["step"], "action": action, "notes": notes or {}, "at": time.time(),
                                **({"learn": sorted(str(k) for k in learn)} if learn else {})})
        return {"step": g["step"], "resume": bool(g.get("stopped")) and action == "go"}


def again(vid: int, step: str) -> None:
    """The owner's notes on a stop that waits (hold) were acted on: the stop is asked again, with what changed."""
    with _lock:
        m = _meta(vid)
        d = dict(m.get("gates_done") or {})
        d.pop(step, None)
        _save(vid, gates_done=d)


def clear(vid: int) -> None:
    """The video stopped for another reason (cancelled, an error, the AI quota): no gate is left open on the page."""
    with _lock:
        g = _meta(vid).get("gate") or {}
        if g and not g.get("stopped"):
            _save(vid, gate=None, gate_answer=None)


def reset(vid: int) -> None:
    """A video made again from its start: every gate is asked again."""
    _save(vid, gate=None, gate_answer=None, gates_done=None, gates_seen=None, next_gate=None)
