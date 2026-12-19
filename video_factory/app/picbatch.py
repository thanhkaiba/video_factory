"""Lô ảnh: the owner picks several videos of the queue and one machine (the rented GPU, this one, another one) and
their pictures are drawn there one video after the other (owner, 2026-12-19: "đến bước gen ảnh có thể chọn nhiều video
trong hàng đợi, sau đó chọn gen trên ... thì gen trên đó luôn, vẫn lần lượt"; "1 lần thuê ... gen ảnh xong hết thì
audio, sound, music tính sau").

  create(videos, machine, music)  the batch is set up; the videos already waiting past their script have arrived,
                   and when every one has, the batch starts at once. `music`: videos already drawn whose music is made
                   again in the second half on the batch's machine (#129, its music made on a CPU when the 4090 was off)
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

States: waiting -> preparing -> drawing -> done (or cancelled). The state is one small file (data/picbatch.json): a
restart in "preparing" prepares again (resume), in "drawing" the queue runs the marked videos again.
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
    """The video stopped after its approved script, before its pictures (its voices, the reference pictures): it can
    join a batch at once."""
    m = v.get("meta") or {}
    if v.get("status") == "refs":
        return True
    return v.get("status") == "gate" and (m.get("step_wait") or {}).get("step") in ("voice", "images")


def _cfg(v: dict) -> dict:
    return (db.get_channel(v.get("channel_id") or 0) or {}).get("config") or {}


def _kind_no(v: dict) -> str:
    """Why this video's channel cannot draw in a batch ("" = it can): only the plain drawn way, whose pictures need no
    voice, and no review stop between the script and the pictures."""
    from . import rig, steps

    cfg = _cfg(v)
    if not steps.stepwise(v.get("meta") or {}):
        return "video cũ chạy liền, không có bước dừng"
    if cfg.get("content_type") in ("vietsub", "audiostory") or cfg.get("picture_source") == "footage":
        return "kênh không vẽ ảnh"
    if rig.on(cfg):
        return "kênh 3D/cắt ghép cần giọng trước khi dựng cảnh"
    if gates.on(cfg):
        return "kênh có bước duyệt ảnh mẫu/bảng cảnh"
    return ""


def candidate(v: dict) -> str:
    """"" when the video may join a batch to be drawn, else why not (said on the page)."""
    if v.get("status") in ("published", "scheduled", "uploading", "cancelled", "review"):
        return "đã xong"
    m = v.get("meta") or {}
    st = (m.get("steps") or {}).get("images") or {}
    if st.get("done_at") or ((m.get("steps") or {}).get("clips") or {}).get("started_at"):
        return "đã qua bước ảnh"
    if v.get("status") == "running" and (v.get("stage") or "") not in ("", "research", "script"):
        return "đang chạy bước sau kịch bản"
    return _kind_no(v)


def music_candidate(v: dict) -> str:
    """"" when the video's music may be made again in the batch's second half: its pictures drawn, not running."""
    from . import steps

    if v.get("status") in ("published", "scheduled", "uploading", "cancelled", "running", "queued"):
        return "đang chạy hoặc đã đăng"
    m = v.get("meta") or {}
    if not steps.stepwise(m) or not ((m.get("steps") or {}).get("images") or {}).get("done_at"):
        return "chưa vẽ xong ảnh"
    return ""


def _waiting(b: dict) -> list[int]:
    """The batch's videos stopped past their script by now (an approved one that stopped at its voices on its own,
    say): they count as arrived."""
    return [x for x in b.get("videos", []) if waiting_past_script(db.get_video(x) or {})]


def _left(b: dict) -> list[int]:
    """The batch's videos still to arrive (a deleted, cancelled or failed one is not waited for)."""
    return [x for x in b.get("videos", []) if x not in (b.get("arrived") or [])
            and (db.get_video(x) or {}).get("status") not in ("cancelled", "error", None)]


def create(videos: list[int], machine: str = "rent", music: list[int] | None = None, then: bool = True) -> dict:
    """The batch of these videos on `machine`; the videos of `music` have their music made again after the pictures.
    `then` False: pictures only, the machine given back after them; each video waits at its voices for the owner
    (owner, 2026-12-19, with 0.86 $ left on Vast). When every video has already arrived, the batch begins at once (a
    thread: no run has to reach it)."""
    from . import steps

    if not steps.valid_machine(machine):
        raise ValueError("Chọn máy vẽ ảnh cho lô.")
    vids, why, again = [], [], []
    for x in dict.fromkeys(int(v) for v in videos):
        v = db.get_video(x)
        no = candidate(v) if v else "không còn"
        (why.append(f"#{x} {no}") if no else vids.append(x))
    for x in dict.fromkeys(int(v) for v in music or []):
        if x in vids:
            continue
        v = db.get_video(x)
        no = music_candidate(v) if v else "không còn"
        if no:
            why.append(f"#{x} (nhạc) {no}")
        else:
            again.append(x)
    if not vids:
        raise ValueError("Không có video nào vẽ ảnh được" + (f" ({'; '.join(why)})" if why else "") + ".")
    with _lock:
        old = load()
        if old.get("state") in ("preparing", "drawing"):
            raise ValueError("Một lô ảnh đang chạy: chờ nó xong (hoặc huỷ nó) rồi lập lô mới.")
        if old.get("state") == "waiting":
            _release(old)
        arrived = [x for x in vids if waiting_past_script(db.get_video(x) or {})]
        b = {"videos": vids, "music": again if then else [], "then": bool(then), "machine": machine, "state": "waiting",
             "arrived": arrived, "at": time.time(), "skipped": why}
        _save(b)
    for v in vids:
        db.log(v, f"Lô ảnh: vẽ ảnh xen kẽ trên {steps.label(machine)} cùng {', '.join('#' + str(x) for x in vids if x != v) or 'video này thôi'}; "
                  + ("vẽ xong cả lô thì làm giọng, tiếng động và nhạc." if then else "chỉ vẽ ảnh: xong thì trả máy, giọng, tiếng động và nhạc chờ bạn."))
    for v in again:
        db.log(v, f"Lô ảnh: nhạc của video này được làm lại trên {steps.label(machine)} sau khi lô vẽ xong ảnh, rồi dựng lại phim.")
    if arrived and not _left(b):
        threading.Thread(target=lambda: _start(arrived[0], print), daemon=True, name="picbatch-start").start()
    return b


def _release(b: dict) -> None:
    """A batch given up: its videos go on the usual way (each stops before its voices), none keeps the batch's marks."""
    from . import jobs, steps

    for x in b.get("videos", []):
        v = db.get_video(x) or {}
        with steps._lock:
            m = dict((db.get_video(x) or {}).get("meta") or {})
            if m.pop("pictures_first", None) and v.get("status") != "running":
                db.update_video(x, meta=m)
        if v.get("status") == "gate" and x in (b.get("arrived") or []) and not m.get("step_wait"):
            jobs.enqueue(x)   # it waited for the batch: on to its voices' stop


def cancel() -> dict:
    with _lock:
        b = load()
        if b and b.get("state") not in ("done", "cancelled"):
            b["state"] = "cancelled"
            b["ended"] = time.time()
            _save(b)
            _release(b)
        return b


def member(vid: int) -> bool:
    b = load()
    return b.get("state") in ("waiting", "preparing", "drawing") and int(vid) in b.get("videos", [])


def holding(vid: int) -> bool:
    """The video waits for the batch (arrived, not yet started): its run's stop must not queue it again."""
    b = load()
    return b.get("state") in ("waiting", "preparing") and int(vid) in (b.get("arrived") or [])


def drawing_now(vid: int) -> bool:
    """The batch draws now and this video is one of those it draws."""
    b = load()
    return b.get("state") == "drawing" and int(vid) in (b.get("order") or [])


def _mark(vid: int, machine: str) -> None:
    """The video draws its pictures first, on the batch's machine; its voices wait (jobs: pictures_first)."""
    from . import steps

    with steps._lock:
        m = dict((db.get_video(vid) or {}).get("meta") or {})
        m["pictures_first"] = True
        m["refs_done"] = True   # the batch is the owner's go for the pictures: no stop to ask for reference images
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
        if int(vid) not in b.get("videos", []):
            return
        if b.get("state") == "preparing" and int(vid) in (b.get("order") or []):
            log("Lô ảnh đang chuẩn bị: video này vào hàng vẽ khi chuẩn bị xong.")
            raise gates.GateStop("Chờ lô ảnh chuẩn bị xong.")
        if b.get("state") != "waiting":
            return
        b["arrived"] = sorted(set(b.get("arrived") or []) | {int(vid)} | set(_waiting(b)))
        left = _left(b)
        _save(b)
        if left:
            log(f"Lô ảnh: kịch bản đã duyệt. Chờ {', '.join('#' + str(x) for x in left)} tới bước ảnh rồi vẽ cả lô "
                "một lần trên cùng máy.")
            raise gates.GateStop("Chờ đủ lô ảnh.")
    _start(int(vid), log, prep, going=True)


def _start(first: int, log=print, prep=None, going: bool = False, again: bool = False) -> None:
    """Every arrived video is prepared with no GPU, marked to draw first on the batch's machine and queued (the
    `first` one goes on in its own run when `going`). The state says "preparing" meanwhile: no machine is rented yet."""
    with _lock:
        b = load()
        if b.get("state") not in (("waiting", "preparing") if again else ("waiting",)):
            return
        order = b.get("order") if again and b.get("order") else [first] + [x for x in b["videos"] if x != first and x in (b.get("arrived") or [])]
        b.update(state="preparing", order=order, started=time.time())
        _save(b)
    if prep is None:
        from .jobs import _pic_prep as prep
    for x in order:   # everything that needs no GPU first: no rented minute waits for Claude or a chart
        def note(m, x=x):
            db.log(x, m)
        try:
            prep(x, note)
        except Exception as e:  # noqa: BLE001 - made in the run instead, as without a batch
            note(f"Lô ảnh: chưa chuẩn bị trước được ({str(e)[:200]}); làm trong lúc vẽ.")
        _mark(x, b.get("machine") or "rent")
    with _lock:
        cur = load()
        if cur.get("state") != "preparing" or cur.get("at") != b.get("at"):   # cancelled meanwhile
            return
        cur["state"] = "drawing"
        _save(cur)
    for x in (order[1:] if going else order):
        if (db.get_video(x) or {}).get("status") != "running":
            db.update_video(x, status="queued", error="")
    log(f"Lô ảnh đủ {len(order)} video: vẽ xen kẽ từng ảnh của {', '.join('#' + str(x) for x in order)} trên cùng một máy; "
        "vẽ xong cả lô thì làm giọng, tiếng động và nhạc.")
    try:
        from . import jobs

        jobs._wake.set()
    except Exception:  # noqa: BLE001
        pass


def resume() -> None:
    """At start: a batch stopped while it was being prepared is prepared again (each step keeps what it made)."""
    b = load()
    if b.get("state") == "preparing" and b.get("order"):
        threading.Thread(target=lambda: _start(b["order"][0], print, again=True), daemon=True, name="picbatch-start").start()


def drawing_left() -> bool:
    """The batch is drawing and one of its videos still waits or runs with its pictures to draw."""
    b = load()
    if b.get("state") != "drawing":
        return False
    for x in b.get("order") or []:
        v = db.get_video(x) or {}
        if v.get("status") in ("queued", "running") and (v.get("meta") or {}).get("pictures_first"):
            return True
    return False


def goes_on() -> bool:
    """After the pictures, the batch goes on to the voices, sound and music by itself (else: pictures only)."""
    return load().get("then") is not False


def keeps_rental() -> bool:
    """The rented machine is the batch's and pictures are still to come on it: never given back meanwhile."""
    return (load().get("machine") or "rent") == "rent" and drawing_left()


AFTER = ("voice", "clips", "sound", "render")   # the second half: voices, any clips, sound and music, then the film


def _finished(b: dict, x: int) -> bool:
    v = db.get_video(x)
    return x in (b.get("done") or []) or not v or v.get("status") in ("cancelled", "error") \
        or not (v.get("meta") or {}).get("pictures_first")


def drawn(vid: int) -> bool:
    """A video of the batch has its pictures. When it is the last, the batch's second half starts: every video's
    voices, sound and music are confirmed (sound on the batch's machine) and each video goes back to the queue, one
    after the other, while the machine is still up; the music videos too. True when this was the last."""
    with _lock:
        b = load()
        if b.get("state") != "drawing" or int(vid) not in (b.get("order") or []):
            return False
        b.setdefault("done", [])
        if int(vid) not in b["done"]:
            b["done"].append(int(vid))
        last = all(_finished(b, x) for x in b["order"])
        if last:
            b["state"] = "done"
            b["ended"] = time.time()
        _save(b)
    if last:
        machine = b.get("machine") or "rent"
        for x in b["order"]:
            if x not in b["done"]:   # failed or cancelled in the batch: run again later without its mark
                _unmark(x)
        if b.get("then") is False:   # pictures only: each waits at its voices' stop for the owner
            return last
        for x in b["done"]:
            _go_on(x, machine)
        for x in b.get("music") or []:
            try:
                _music_again(x, machine)
            except Exception as e:  # noqa: BLE001 - the batch's own videos go on whatever happens to it
                db.log(x, f"Lô ảnh: chưa làm lại nhạc được ({str(e)[:200]}).")
    return last


def _unmark(vid: int) -> None:
    from . import steps

    with steps._lock:
        m = dict((db.get_video(vid) or {}).get("meta") or {})
        if m.pop("pictures_first", None):
            db.update_video(vid, meta=m)


def _confirm(m: dict, cfg: dict, machine: str, names, fresh: bool = False) -> dict:
    from . import steps

    st = dict(m.get("steps") or {})
    for k in names:
        if fresh or not (st.get(k) or {}).get("confirmed_at"):
            st[k] = {"machine": machine if k in ("clips", "sound") else steps.default_machine(cfg, k), "confirmed_at": time.time(),
                     "auto": False, "by": "lô ảnh"}
    return st


def _go_on(vid: int, machine: str) -> None:
    """The video's voices, sound and music (and its film) run without a stop: queued again if it waits already."""
    from . import steps

    v = db.get_video(vid) or {}
    with steps._lock:
        m = dict((db.get_video(vid) or {}).get("meta") or {})
        m["steps"] = _confirm(m, _cfg(v), machine, AFTER)
        m.pop("step_wait", None)
        m.pop("pictures_first", None)
        db.update_video(vid, meta=m)
    if (db.get_video(vid) or {}).get("status") == "gate":   # stopped earlier: queued now (the one stopping now: its run's stop does it)
        from . import jobs

        jobs.enqueue(vid)


def _music_again(vid: int, machine: str) -> None:
    """A drawn video's music made again on the batch's machine, then its film again: the old music is put aside (the
    music director's plan is kept), its sound, render and thumbnail steps start over; its sound effects are kept."""
    from . import jobs, steps

    v = db.get_video(vid) or {}
    if music_candidate(v):
        return
    proj = jobs.project_dir(vid)
    for name in ("music.mp3", "mix.wav"):
        f = proj / name
        if f.exists():
            f.replace(proj / f"{f.stem}.before_batch{f.suffix}")
    with steps._lock:
        m = dict((db.get_video(vid) or {}).get("meta") or {})
        st = dict(m.get("steps") or {})
        for k in ("sound", "render", "thumb", "publish"):
            st.pop(k, None)
        m["steps"] = _confirm({"steps": st}, _cfg(v), machine, ("sound", "render"), fresh=True)
        m.pop("step_wait", None)
        db.update_video(vid, meta=m, stage="sound")
    db.log(vid, "Lô ảnh: làm lại nhạc nền trên máy của lô, rồi dựng lại phim.")
    jobs.enqueue(vid)


def choices() -> list[dict]:
    """Every video the page may offer: to draw in a batch (`why` "" = it can) or to have its music made again."""
    out = []
    for v in db.list_videos():
        if v.get("status") in ("published", "cancelled"):
            continue
        out.append({"id": v["id"], "channel_id": v.get("channel_id"), "title": v.get("title") or v.get("topic") or "",
                    "status": v.get("status"), "why": candidate(v), "music_why": music_candidate(v), "ready": waiting_past_script(v)})
    return out


def view() -> dict:
    """The batch for the page: its videos and how far each is; while none is under way, the videos it may take."""
    b = load()
    rows = [{"id": x, "title": (db.get_video(x) or {}).get("title") or (db.get_video(x) or {}).get("topic") or "",
             "status": (db.get_video(x) or {}).get("status"), "arrived": x in (b.get("arrived") or []),
             "drawn": x in (b.get("done") or [])} for x in b.get("videos", [])]
    music = [{"id": x, "title": (db.get_video(x) or {}).get("title") or ""} for x in b.get("music") or []]
    active = b.get("state") in ("waiting", "preparing", "drawing")
    return {**b, "rows": rows, "music_rows": music, "choices": [] if active else choices()}
