"""Lô ảnh: the owner picks several videos of the queue and one machine (the rented GPU, this one, another one) and
their pictures are drawn there one video after the other (owner, 2026-12-19: "đến bước gen ảnh có thể chọn nhiều video
trong hàng đợi, sau đó chọn gen trên ... thì gen trên đó luôn, vẫn lần lượt"; "1 lần thuê ... gen ảnh xong hết thì
audio, sound, music tính sau").

  create(videos, machine)  the batch is set up; the videos already waiting past their script have arrived, and when
                   every one has, the batch starts at once
  arrive(vid)      called by a video's run once its script is approved, where its voices would be read: it waits there
                   (GateStop) until every video of the batch has arrived. The last one to arrive prepares all of them
                   with no GPU (the shared pictures' plan, the maps and charts), marks them `pictures_first` with their
                   pictures' step on the batch's machine, queues the others and goes on: one rental, drawn back to back
  (drawing)        the queue runs the batch's videos side by side; they take the machine in turns, one picture each
                   (images.drawing_on who=): while one video's picture is being checked, the next video's is drawn
  drawing_left()   the queue keeps the rented machine while a video of the batch still has pictures to draw
  drawn(vid)       a video's pictures are done: it waits for the batch. The last one drawn starts the second half:
                   every video's voices, sound and music (and its film) on the machine still up, one video after the
                   other; each then stops at its thumbnail as usual

The state is one small file (data/picbatch.json), so a restart picks the batch up where it was.
"""
from __future__ import annotations

import json
import threading
import time

from . import config, db, gates

STATE = config.DATA / "picbatch.json"
_lock = threading.RLock()


def load() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - no batch
        return {}


def _save(b: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(STATE)


def waiting_past_script(v: dict) -> bool:
    """The video stopped after its approved script, before or at its pictures (its voices, the storyboard, the
    reference pictures): it can join a batch at once."""
    m = v.get("meta") or {}
    if v.get("status") == "refs":
        return True
    return v.get("status") == "gate" and (m.get("step_wait") or {}).get("step") in ("voice", "frame", "images")


def candidate(v: dict) -> str:
    """"" when the video may join a batch, else why not (said on the page)."""
    if v.get("status") in ("published", "scheduled", "uploading", "cancelled", "review"):
        return "đã xong"
    m = v.get("meta") or {}
    st = (m.get("steps") or {}).get("images") or {}
    if st.get("done_at") or ((m.get("steps") or {}).get("clips") or {}).get("started_at"):
        return "đã qua bước ảnh"
    if v.get("status") == "running" and (v.get("stage") or "") not in ("", "research", "script"):
        return "đang chạy bước sau kịch bản"
    return ""


def create(videos: list[int], machine: str = "rent", start=None) -> dict:
    """The batch of these videos on `machine`. `start(b)` is called (in a thread) when every video has already
    arrived: the batch begins without waiting for a run to reach it."""
    from . import steps

    if not steps.valid_machine(machine):
        raise ValueError("Chọn máy vẽ ảnh cho lô.")
    vids, why = [], []
    for x in dict.fromkeys(int(v) for v in videos):
        v = db.get_video(x)
        if not v:
            continue
        no = candidate(v)
        if no:
            why.append(f"#{x} {no}")
        else:
            vids.append(x)
    if not vids:
        raise ValueError("Không có video nào vẽ ảnh được" + (f" ({'; '.join(why)})" if why else "") + ".")
    with _lock:
        b = load()
        if b.get("state") == "drawing" and any((db.get_video(x) or {}).get("status") in ("queued", "running") for x in b.get("videos", [])):
            raise ValueError("Một lô ảnh đang vẽ: chờ nó xong rồi lập lô mới.")
        arrived = [x for x in vids if waiting_past_script(db.get_video(x) or {})]
        b = {"videos": vids, "machine": machine, "state": "waiting", "arrived": arrived, "at": time.time(), "skipped": why}
        _save(b)
    for v in vids:
        db.log(v, f"Lô ảnh: vẽ ảnh xen kẽ trên {steps.label(machine)} cùng {', '.join('#' + str(x) for x in vids if x != v) or 'video này thôi'}; "
                  "vẽ xong cả lô thì làm giọng, tiếng động và nhạc.")
    if len(arrived) == len(vids):
        threading.Thread(target=lambda: _start(vids[0], print, start), daemon=True, name="picbatch-start").start()
    return b


def cancel() -> dict:
    with _lock:
        b = load()
        if b:
            b["state"] = "cancelled"
            b["ended"] = time.time()
            _save(b)
        return b


def member(vid: int) -> bool:
    b = load()
    return b.get("state") in ("waiting", "drawing") and int(vid) in b.get("videos", [])


def _mark(vid: int, machine: str) -> None:
    """The video draws its pictures first, on the batch's machine; its voices wait (jobs: pictures_first)."""
    from . import steps

    with steps._lock:
        m = dict((db.get_video(vid) or {}).get("meta") or {})
        m["pictures_first"] = True
        m["refs_done"] = True   # the batch is the owner's go for the pictures: no stop to ask for reference images
        if steps.stepwise(m):
            st = dict(m.get("steps") or {})
            st["images"] = {"machine": machine, "confirmed_at": time.time(), "auto": False, "by": "lô ảnh"}
            m["steps"] = st
            m.pop("step_wait", None)
        db.update_video(vid, meta=m)


def arrive(vid: int, log=print, prep=None) -> None:
    """A video of the batch reached its voices with its script approved. GateStop while others are still missing;
    the last one prepares every video (`prep(vid, log)`, no GPU), queues the others and returns: it draws first."""
    with _lock:
        b = load()
        if b.get("state") != "waiting" or int(vid) not in b.get("videos", []):
            return
        b["arrived"] = sorted(set(b.get("arrived") or []) | {int(vid)})
        left = [x for x in b["videos"] if x not in b["arrived"] and (db.get_video(x) or {}).get("status") not in ("cancelled", "error", None)]
        _save(b)
        if left:
            log(f"Lô ảnh: kịch bản đã duyệt. Chờ {', '.join('#' + str(x) for x in left)} tới bước ảnh rồi vẽ cả lô "
                "một lần trên cùng máy.")
            raise gates.GateStop("Chờ đủ lô ảnh.")
    _start(int(vid), log, prep, going=True)


def _start(first: int, log=print, prep=None, going: bool = False) -> None:
    """Every video of the batch is prepared with no GPU, marked to draw first on the batch's machine and queued (the
    `first` one goes on in its own run when `going`)."""
    with _lock:
        b = load()
        if b.get("state") != "waiting":
            return
        b["state"] = "drawing"
        b["started"] = time.time()
        _save(b)
    order = [first] + [x for x in b["videos"] if x != first and x in b.get("arrived", [])]
    if prep is None:
        from .jobs import _pic_prep as prep
    for x in order:   # everything that needs no GPU first: no rented minute waits for Claude or a chart
        def note(m, x=x):
            db.log(x, m)
        try:
            prep(x, note)
        except gates.GateStop:
            raise
        except Exception as e:  # noqa: BLE001 - made in the run instead, as without a batch
            note(f"Lô ảnh: chưa chuẩn bị trước được ({str(e)[:200]}); làm trong lúc vẽ.")
        _mark(x, b.get("machine") or "rent")
    for x in (order[1:] if going else order):
        db.update_video(x, status="queued", error="")
    log(f"Lô ảnh đủ {len(order)} video: vẽ xen kẽ từng ảnh của {', '.join('#' + str(x) for x in order)} trên cùng một máy; "
        "vẽ xong cả lô thì làm giọng, tiếng động và nhạc.")
    try:
        from . import jobs

        jobs._wake.set()
    except Exception:  # noqa: BLE001
        pass


def drawing_left() -> bool:
    """The batch is drawing and one of its videos still waits or runs with its pictures to draw."""
    b = load()
    if b.get("state") != "drawing":
        return False
    for x in b.get("videos", []):
        v = db.get_video(x) or {}
        if v.get("status") in ("queued", "running") and (v.get("meta") or {}).get("pictures_first"):
            return True
    return False


AFTER = ("voice", "sound", "render")   # the batch's second half: each video's voices, sound and music, then its film


def drawn(vid: int) -> bool:
    """A video of the batch has its pictures. When it is the last, the batch's second half starts: every video's
    voices, sound and music are confirmed (sound on the batch's machine) and each video goes back to the queue, one
    after the other, while the machine is still up. True when this was the last."""
    with _lock:
        b = load()
        if b.get("state") != "drawing" or int(vid) not in b.get("videos", []):
            return False
        b.setdefault("done", [])
        if int(vid) not in b["done"]:
            b["done"].append(int(vid))
        last = all(x in b["done"] or (db.get_video(x) or {}).get("status") in ("cancelled", "error") for x in b["videos"])
        if last:
            b["state"] = "done"
            b["ended"] = time.time()
        _save(b)
    if last:
        for x in b["done"]:
            _go_on(x, b.get("machine") or "rent")
    return last


def _go_on(vid: int, machine: str) -> None:
    """The video's voices, sound and music (and its film) run without a stop: queued again if it waits already."""
    from . import steps

    v = db.get_video(vid) or {}
    ch = db.get_channel(v.get("channel_id") or 0) or {}
    cfg = ch.get("config") or {}
    with steps._lock:
        m = dict((db.get_video(vid) or {}).get("meta") or {})
        if not steps.stepwise(m):
            return
        st = dict(m.get("steps") or {})
        for k in AFTER:
            if not (st.get(k) or {}).get("confirmed_at"):
                st[k] = {"machine": machine if k == "sound" else steps.default_machine(cfg, k), "confirmed_at": time.time(),
                         "auto": False, "by": "lô ảnh"}
        m["steps"] = st
        m.pop("step_wait", None)
        db.update_video(vid, meta=m)
    if (db.get_video(vid) or {}).get("status") == "gate":   # stopped earlier: queued now (the one stopping now: its run's stop does it)
        from . import jobs

        jobs.enqueue(vid)


def view() -> dict:
    b = load()
    if not b:
        return {}
    rows = []
    for x in b.get("videos", []):
        v = db.get_video(x) or {}
        rows.append({"id": x, "title": v.get("title") or v.get("topic") or "", "status": v.get("status"),
                     "arrived": x in (b.get("arrived") or []), "drawn": x in (b.get("done") or [])})
    return {**b, "rows": rows}
