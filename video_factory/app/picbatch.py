"""Lô: the owner picks several videos of the queue, the steps to run for all of them (Ảnh, Giọng, Tiếng động, Nhạc
nền, Dựng phim) and one machine (the rented GPU, this one, another one). Owner, 2026-12-19: "đến bước gen ảnh có thể
chọn nhiều video trong hàng đợi, sau đó chọn gen trên ... thì gen trên đó luôn, vẫn lần lượt"; "video 1 gen 1 ảnh, ảnh
đó vào review thì ảnh video 2 lại vào"; "tách ra giọng riêng, music riêng, fx riêng, lúc chọn chạy theo lô thì chọn
những option gì là được"; never a rented GPU waiting for a voice.

The steps chosen are let run ahead for each video (steps.py), on the batch's machine for the GPU ones; a video then
stops at the first step not chosen, as always. Two halves hold the videos until every one is there, so a rented
machine is taken once and never waits for a slower video:

  pictures  (Ảnh)  each video waits where its pictures begin (after its voices when Giọng is chosen too, else before
            them: pictures first) until all have arrived. The last one prepares every video with no GPU (the shared
            pictures' plan, the maps and charts), marks them and queues them; the queue runs them side by side and they
            take the machine in turns, one picture each (images.drawing_on who=). The rented machine is kept until the
            last picture.
            waiting -> preparing -> drawing -> done
  audio     (Tiếng động, Nhạc nền)  each video waits before its first chosen sound step until all have arrived (none
            of them holds a rented machine meanwhile: no GPU waits for a voice); then they run one after the other on
            the machine taken once. A video whose music was made already has it made again (the old file kept aside).
            waiting -> running

The state is one small file (data/picbatch.json): a restart in "preparing" prepares again (resume), in "drawing" the
queue runs the marked videos again, a held video waits at its stop.
"""
from __future__ import annotations

import json
import threading
import time

from . import config, db, gates

STATE = config.DATA / "picbatch.json"
_lock = threading.RLock()

STEPS = ("images", "voice", "sfx", "sound", "render")   # what a batch may run, in the pipeline's order
AUDIO = ("sfx", "sound")
GPU = ("images", "sfx", "sound")   # run on the batch's machine; the voice on the channel's own (an API needs none)
NAMES = {"images": "Ảnh", "voice": "Giọng", "sfx": "Tiếng động", "sound": "Nhạc nền", "render": "Dựng phim"}
DONE_STATUS = ("published", "scheduled", "uploading", "cancelled")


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


def _v(x: int) -> dict:
    return db.get_video(x) or {}


def _cfg(v: dict) -> dict:
    return (db.get_channel(v.get("channel_id") or 0) or {}).get("config") or {}


def _st(v: dict, step: str) -> dict:
    return ((v.get("meta") or {}).get("steps") or {}).get(step) or {}


def _per(b: dict, x: int) -> list[str]:
    return list((b.get("per") or {}).get(str(x)) or [])


# ---------------------------------------------------------------------------------------------- who may run what
def _kind_no(v: dict) -> str:
    """Why this video's channel cannot draw in a batch ("" = it can): only the plain drawn way, whose pictures need no
    voice, and no review stop between the script and the pictures."""
    from . import flowdraw, rig

    cfg = _cfg(v)
    if cfg.get("content_type") in ("vietsub", "audiostory") or cfg.get("picture_source") == "footage":
        return "kênh không vẽ ảnh"
    if flowdraw.on(cfg):
        return "kênh vẽ ảnh trên Google Flow (bằng tay)"
    if rig.on(cfg):
        return "kênh 3D/cắt ghép cần giọng trước khi dựng cảnh"
    if gates.on(cfg):
        return "kênh có bước duyệt ảnh mẫu/bảng cảnh"
    return ""


def fits(v: dict, step: str) -> str:
    """"" when the batch may run `step` for this video, else why not (said on the page)."""
    from . import steps

    if v.get("status") in DONE_STATUS:
        return "đã xong"
    if not steps.stepwise(v.get("meta") or {}):
        return "video cũ chạy liền, không có bước dừng"
    if step == "images":
        if _st(v, "images").get("done_at") or _st(v, "clips").get("started_at"):
            return "đã qua bước ảnh"
        if v.get("status") == "running" and (v.get("stage") or "") not in ("", "research", "script"):
            return "đang chạy bước sau kịch bản"
        return _kind_no(v)
    if step == "voice":
        return "đã đọc giọng" if _st(v, "voice").get("done_at") else ""
    if step in AUDIO and v.get("status") in ("running", "queued") and (v.get("stage") or "") in ("sfx", "sound", "render", "check", "thumbnail"):
        return "đang chạy bước âm thanh/dựng"
    if step == "sfx":
        if _cfg(v).get("sfx", True) is False:
            return "kênh tắt tiếng động"
        return "đã làm tiếng động" if _st(v, "sfx").get("done_at") or _st(v, "sound").get("done_at") else ""
    if step == "sound":   # made again when made already
        return ""
    if step == "render":
        return ""
    return "không có bước này"


def candidate(v: dict) -> str:
    """"" when the video's pictures may be drawn in a batch, else why not."""
    return fits(v, "images")


def _reached(v: dict, step: str) -> bool:
    """The video stopped where `step` begins (for the pictures: at its voices or its reference pictures too)."""
    m = v.get("meta") or {}
    wait = (m.get("step_wait") or {}).get("step")
    if step == "images":
        return v.get("status") == "refs" or (v.get("status") == "gate" and wait in ("voice", "images"))
    if step == "sfx" and wait == "sound" and not _st(v, "sfx").get("done_at"):
        return v.get("status") == "gate"   # the stop of the one sound step there was before the split: before both
    return v.get("status") == "gate" and wait == step


def waiting_past_script(v: dict) -> bool:
    return _reached(v, "images")


def _voiced(v: dict) -> bool:
    return bool(_st(v, "voice").get("done_at"))


def _first_audio(b: dict, x: int) -> str:
    return next((s for s in AUDIO if s in _per(b, x)), "")


# ---------------------------------------------------------------------------------------------- setting one up
def _voice_machine(cfg: dict) -> str:
    """The voice's machine: its API when the channel reads with one (no GPU), else the channel's own choice."""
    return _own_machine(cfg, "voice")


def _own_machine(cfg: dict, step: str) -> str:
    """Where a step runs that needs no GPU for this channel: its API (ElevenLabs, music from an API), else the
    channel's own choice."""
    from . import steps

    n = steps.needs(step, cfg, config.load_settings())
    if n.get("kinds") == ["api"] and n.get("api"):
        return f"api:{n['api']}"
    return steps.default_machine(cfg, step)


def _machine_for(b: dict, cfg: dict, step: str) -> str:
    """The batch's machine for a GPU step this channel runs on a GPU; its own for the others (sound effects from an
    API, music from the library or an API: no GPU is rented or kept for them)."""
    from . import steps

    if step in GPU:
        kinds = steps.needs(step, cfg, config.load_settings()).get("kinds") or []
        if steps.kind_of(b["machine"]) in kinds:
            return b["machine"]
    return _voice_machine(cfg) if step == "voice" else _own_machine(cfg, step)


def create(videos: list[int], machine: str = "rent", steps_: list[str] | None = None) -> dict:
    """The batch of these videos: the chosen steps (default: the pictures only) on `machine`."""
    from . import steps

    want = [s for s in STEPS if s in (steps_ or ["images"])]
    if not want:
        raise ValueError("Chọn ít nhất một bước cho lô.")
    if any(s in GPU for s in want) and not steps.valid_machine(machine):
        raise ValueError("Chọn máy cho lô.")
    with _lock:
        old = load()
        if old.get("state") in ("preparing", "drawing"):
            raise ValueError("Một lô đang vẽ ảnh: chờ nó xong (hoặc huỷ nó) rồi lập lô mới.")
        if (old.get("audio") or {}).get("state") == "waiting" and (old.get("audio") or {}).get("arrived"):
            raise ValueError("Một lô đang chờ đủ video để làm tiếng động/nhạc: huỷ nó trước khi lập lô mới.")
        if old.get("state") == "waiting" or (old.get("audio") or {}).get("state") == "waiting":
            _release(old)
        per, why = {}, []
        for x in dict.fromkeys(int(v) for v in videos):
            v = _v(x)
            if not v:
                why.append(f"#{x} không còn")
                continue
            got = [s for s in want if not fits(v, s)]
            no = [f"{NAMES[s]}: {fits(v, s)}" for s in want if fits(v, s)]
            if got:
                per[str(x)] = got
            if no:
                why.append(f"#{x} " + "; ".join(no))
        if not per:
            raise ValueError("Không video nào chạy được bước đã chọn" + (f" ({' · '.join(why)})" if why else "") + ".")
        vids = [int(x) for x in per]
        draw = [x for x in vids if "images" in per[str(x)]]
        audio = [x for x in vids if set(per[str(x)]) & set(AUDIO)]
        b = {"videos": vids, "steps": want, "per": per, "machine": machine, "at": time.time(), "skipped": why,
             "state": "waiting" if draw else "none", "draw": draw, "arrived": [],
             "audio": {"state": "waiting" if audio else "none", "videos": audio, "arrived": []}}
        _save(b)
    for x in vids:
        _let_run(x, b)
    with _lock:   # who is there already (with any that arrived on their own meanwhile)
        b = load()
        b["arrived"] = sorted(set(b.get("arrived") or []) | set(_waiting(b)))
        b["audio"]["arrived"] = sorted(set(b["audio"].get("arrived") or []) | {x for x in audio if _reached(_v(x), _first_audio(b, x))})
        _save(b)
    for x in vids:
        mine = b["per"][str(x)]
        db.log(x, f"Lô: {' · '.join(NAMES[s] for s in mine)} cùng {', '.join('#' + str(y) for y in vids if y != x) or 'video này thôi'}"
                  + (f", trên {steps.label(machine)}" if set(mine) & set(GPU) else "") + ".")
    if draw and b["arrived"] and not _left(b):
        threading.Thread(target=lambda: _start(b["arrived"][0], print), daemon=True, name="picbatch-start").start()
    elif audio and not draw:
        _audio_check()
    return b


def _let_run(x: int, b: dict) -> None:
    """The steps chosen for this video are let run ahead (not its pictures: those when the batch draws). A video
    stopped at one of them now goes on; one whose music was made already has it made again."""
    from . import jobs, steps

    v = _v(x)
    per = _per(b, x)
    cfg = _cfg(v)
    again = "sound" in per and bool(_st(v, "sound").get("done_at"))
    if again:
        proj = jobs.project_dir(x)
        for name in ("music.mp3", "mix.wav"):
            f = proj / name
            if f.exists():
                f.replace(proj / f"{f.stem}.before_batch{f.suffix}")
    with steps._lock:
        m = dict(_v(x).get("meta") or {})
        st = dict(m.get("steps") or {})
        if again:   # the music, the mix and what comes after them made again; the sound effects are kept
            for k in ("sound", "render", "thumb", "publish"):
                st.pop(k, None)
            if st.get("sfx"):
                st["sfx"] = {**st["sfx"], "done_at": st["sfx"].get("done_at") or time.time()}
        now = time.time()
        for k in per:
            if k == "images" or (st.get(k) or {}).get("done_at"):
                continue
            st[k] = {"machine": _machine_for(b, cfg, k), "confirmed_at": now, "auto": False, "by": "lô"}
        m["steps"] = st
        wait = (m.get("step_wait") or {}).get("step")
        # stopped at a chosen step that is not held for the others (the pictures' and the sound's first are held)
        go = bool(wait) and wait in per and wait != "images" and wait != _first_audio(b, x)
        if go or again:
            m.pop("step_wait", None)
        db.update_video(x, meta=m, **({"stage": "sound"} if again else {}))
    if again:
        db.log(x, "Lô: nhạc nền làm lại (bản cũ để riêng: music.before_batch.mp3), rồi trộn và dựng lại.")
    status = _v(x).get("status")
    if (go and status in ("gate", "error")) or (again and status not in ("running", "queued")):
        jobs.enqueue(x)   # (a finished film waiting to be published too: its music is made again)


def _release(b: dict) -> None:
    """A batch given up: its videos go on the usual way (each stops before its next step), none keeps a mark."""
    from . import jobs, steps

    held = set(b.get("arrived") or []) | set((b.get("audio") or {}).get("arrived") or []) | set(b.get("order") or [])
    for x in b.get("videos", []):
        v = _v(x)
        with steps._lock:
            m = dict(_v(x).get("meta") or {})
            changed = v.get("status") != "running" and bool(m.pop("pictures_first", None))
            st = dict(m.get("steps") or {})
            for k, e in list(st.items()):   # the batch's go for steps not begun: each stops at its stop again
                if (e or {}).get("by") == "lô" and not e.get("started_at") and not e.get("done_at"):
                    st.pop(k)
                    changed = True
            m["steps"] = st
            if changed:
                db.update_video(x, meta=m)
        if v.get("status") == "gate" and x in held and not m.get("step_wait"):
            jobs.enqueue(x)   # it waited for the batch: on to its next stop


def cancel() -> dict:
    with _lock:
        b = load()
        if b and active(b):
            if b.get("state") in ("waiting", "preparing", "drawing"):
                b["state"] = "cancelled"
            b["audio"] = {**(b.get("audio") or {}), "state": "cancelled"}
            b["ended"] = time.time()
            _save(b)
            _release(b)
        return b


def member(vid: int) -> bool:
    """The video's pictures are drawn by the batch (still to come or under way)."""
    b = load()
    return b.get("state") in ("waiting", "preparing", "drawing") and int(vid) in (b.get("draw") or [])


def pictures_before_voice(vid: int) -> bool:
    """The batch draws this video's pictures before its voices are read (Giọng not chosen, not read yet)."""
    b = load()
    return member(vid) and "voice" not in _per(b, int(vid)) and not _voiced(_v(int(vid)))


def holding(vid: int) -> bool:
    """The video waits for its batch (arrived, its half not begun): its run's stop must not queue it again."""
    b = load()
    a = b.get("audio") or {}
    return (b.get("state") in ("waiting", "preparing") and int(vid) in (b.get("arrived") or [])) \
        or (a.get("state") == "waiting" and int(vid) in (a.get("arrived") or []))


def drawing_now(vid: int) -> bool:
    b = load()
    return b.get("state") == "drawing" and int(vid) in (b.get("order") or [])


# ---------------------------------------------------------------------------------------------- the pictures' half
def _mark(vid: int, machine: str) -> None:
    """The video draws its pictures now, on the batch's machine (jobs: pictures_first)."""
    from . import steps

    with steps._lock:
        m = dict(_v(vid).get("meta") or {})
        m["pictures_first"] = True
        m["refs_done"] = True   # the batch is the owner's go for the pictures: no stop to ask for reference images
        st = dict(m.get("steps") or {})
        st["images"] = {"machine": machine, "confirmed_at": time.time(), "auto": False, "by": "lô"}
        m["steps"] = st
        m.pop("step_wait", None)
        db.update_video(vid, meta=m)


def _waiting(b: dict) -> list[int]:
    """The batch's drawing videos stopped where their pictures begin by now: they count as arrived."""
    return [x for x in b.get("draw", []) if _reached(_v(x), "images") and ("voice" not in _per(b, x) or _voiced(_v(x)))]


def _left(b: dict) -> list[int]:
    """The drawing videos still to arrive (a deleted, cancelled or failed one is not waited for)."""
    return [x for x in b.get("draw", []) if x not in (b.get("arrived") or []) and _v(x).get("status") not in ("cancelled", "error", None)]


def arrive(vid: int, log=print, prep=None) -> None:
    """A video of the batch reached its pictures. GateStop while others are still missing; the last one prepares
    every video (`prep(vid, log)`, no GPU), queues the others and returns: it draws first."""
    with _lock:
        b = load()
        if int(vid) not in b.get("draw", []):
            return
        if b.get("state") == "preparing" and int(vid) in (b.get("order") or []):
            log("Lô đang chuẩn bị: video này vào hàng vẽ khi chuẩn bị xong.")
            raise gates.GateStop("Chờ lô chuẩn bị xong.")
        if b.get("state") != "waiting":
            return
        b["arrived"] = sorted(set(b.get("arrived") or []) | {int(vid)} | set(_waiting(b)))
        left = _left(b)
        _save(b)
        if left:
            log(f"Lô: tới bước ảnh. Chờ {', '.join('#' + str(x) for x in left)} tới bước ảnh rồi vẽ cả lô một lần trên cùng máy.")
            raise gates.GateStop("Chờ đủ lô ảnh.")
    _start(int(vid), log, prep, going=True)


def _start(first: int, log=print, prep=None, going: bool = False, again: bool = False) -> None:
    """Every arrived video is prepared with no GPU, marked to draw on the batch's machine and queued (the `first` one
    goes on in its own run when `going`). The state says "preparing" meanwhile: no machine is rented yet."""
    with _lock:
        b = load()
        if b.get("state") not in (("waiting", "preparing") if again else ("waiting",)):
            return
        order = b.get("order") if again and b.get("order") else [first] + [x for x in b["draw"] if x != first and x in (b.get("arrived") or [])]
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
            note(f"Lô: chưa chuẩn bị trước được ({str(e)[:200]}); làm trong lúc vẽ.")
        _mark(x, b.get("machine") or "rent")
    with _lock:
        cur = load()
        if cur.get("state") != "preparing" or cur.get("at") != b.get("at"):   # cancelled meanwhile: let go again
            if cur.get("at") == b.get("at"):
                _release({**cur, "order": order})
            return
        for x in (order[1:] if going else order):   # queued before "drawing": a stopped one then is really stopped
            if _v(x).get("status") != "running":
                db.update_video(x, status="queued", error="")
        cur["state"] = "drawing"
        _save(cur)
    log(f"Lô đủ {len(order)} video: vẽ xen kẽ từng ảnh của {', '.join('#' + str(x) for x in order)} trên cùng một máy.")
    _wake()


def _wake() -> None:
    try:
        from . import jobs

        jobs._wake.set()
    except Exception:  # noqa: BLE001
        pass


def resume() -> None:
    """At start: a batch stopped while it was being prepared is prepared again (each step keeps what it made); one
    whose videos all stopped where their pictures begin meanwhile (run by a build before this one, say) begins; a
    sound half whose videos are all there begins."""
    b = load()
    if b.get("state") == "preparing" and b.get("order"):
        threading.Thread(target=lambda: _start(b["order"][0], print, again=True), daemon=True, name="picbatch-start").start()
        return
    if b.get("state") == "waiting":
        with _lock:
            b = load()
            b["arrived"] = sorted(set(b.get("arrived") or []) | set(_waiting(b)))
            _save(b)
        if b["arrived"] and not _left(b):
            threading.Thread(target=lambda: _start(b["arrived"][0], print), daemon=True, name="picbatch-start").start()
            return
    _audio_recheck()


_seen = {"at": 0.0}


def recheck() -> None:
    """The queue's look (every few seconds): a half whose missing videos failed, were cancelled or stopped meanwhile is
    not waited for (the pictures begin, the drawing ends, the sounds begin)."""
    if time.time() - _seen["at"] < 10:
        return
    _seen["at"] = time.time()
    b = load()
    if not active(b):
        return
    if b.get("state") == "drawing":
        drawn(None)
    elif b.get("state") == "waiting":
        resume()
        return
    _audio_recheck()


def _audio_recheck() -> None:
    b = load()
    a = b.get("audio") or {}
    if a.get("state") == "waiting":
        with _lock:
            b = load()
            a = b.get("audio") or {}
            a["arrived"] = sorted(set(a.get("arrived") or []) | {x for x in a.get("videos", []) if _reached(_v(x), _first_audio(b, x))})
            b["audio"] = a
            _save(b)
        if b.get("state") not in ("waiting", "preparing", "drawing"):   # the pictures first, when the batch draws
            _audio_check()


def drawing_left() -> bool:
    """The batch is drawing and one of its videos still waits or runs with its pictures to draw."""
    b = load()
    if b.get("state") != "drawing":
        return False
    for x in b.get("order") or []:
        v = _v(x)
        if v.get("status") in ("queued", "running") and (v.get("meta") or {}).get("pictures_first"):
            return True
    return False


def keeps_rental() -> bool:
    """The rented machine is the batch's and pictures are still to come on it: never given back meanwhile."""
    return (load().get("machine") or "rent") == "rent" and drawing_left()


def _finished(b: dict, x: int) -> bool:
    """Drawn, or out of the batch: failed, cancelled, stopped on the way (its pictures' checks, the owner)."""
    v = db.get_video(x)
    return x in (b.get("done") or []) or not v or v.get("status") not in ("queued", "running") \
        or not (v.get("meta") or {}).get("pictures_first")


def drawn(vid: int | None) -> bool:
    """A video of the batch has its pictures (None: none, a look whether the others are all out). True when it was the
    last: the pictures' half is over."""
    with _lock:
        b = load()
        if b.get("state") != "drawing" or (vid is not None and int(vid) not in (b.get("order") or [])):
            return False
        b.setdefault("done", [])
        if vid is not None and int(vid) not in b["done"]:
            b["done"].append(int(vid))
        last = all(_finished(b, x) for x in b["order"] if x != vid)
        if last:
            b["state"] = "done"
            b["drawn_at"] = time.time()
        _save(b)
    if last:
        for x in b["order"]:
            if x not in b["done"]:   # failed or cancelled in the batch: run again later without its mark
                _unmark(x)
        _audio_check()
    return last


def _unmark(vid: int) -> None:
    from . import steps

    with steps._lock:
        m = dict(_v(vid).get("meta") or {})
        if m.pop("pictures_first", None):
            db.update_video(vid, meta=m)


# ---------------------------------------------------------------------------------------------- the audio half
def _audio_left(b: dict) -> list[int]:
    a = b.get("audio") or {}
    return [x for x in a.get("videos", []) if x not in (a.get("arrived") or []) and _v(x).get("status") not in ("cancelled", "error", None)]


def audio_pending(vid: int) -> bool:
    """The video has sound steps in a batch whose audio half has not begun: it wants no rented machine yet (it may
    be reading its voices: a rented GPU never waits for that)."""
    a = load().get("audio") or {}
    return a.get("state") == "waiting" and int(vid) in (a.get("videos") or [])


def audio_arrive(vid: int, step: str, log=print) -> None:
    """The video reached a sound step. When it is its first chosen sound step and others of the batch are not there
    yet, it waits (GateStop); the last one to arrive queues the others and goes on: they run one after the other on
    the machine taken once."""
    with _lock:
        b = load()
        a = b.get("audio") or {}
        if a.get("state") != "waiting" or int(vid) not in (a.get("videos") or []) or _first_audio(b, int(vid)) != step:
            return
        a["arrived"] = sorted(set(a.get("arrived") or []) | {int(vid)})
        b["audio"] = a
        left = _audio_left(b)
        _save(b)
        if left:
            log(f"Lô: tới bước {NAMES[step]}. Chờ {', '.join('#' + str(x) for x in left)} tới nơi rồi làm tiếng động/nhạc cả lô một lần.")
            raise gates.GateStop("Chờ đủ lô tiếng động/nhạc.")
    _audio_go(log, int(vid))


def _audio_check() -> None:
    """Every video of the audio half is there already (set up with them waiting, or the last picture just drawn)."""
    b = load()
    a = b.get("audio") or {}
    if a.get("state") == "waiting" and a.get("arrived") and not _audio_left(b):
        _audio_go(print, 0)


def _audio_go(log, going: int) -> None:
    from . import jobs

    with _lock:
        b = load()
        a = b.get("audio") or {}
        if a.get("state") != "waiting":
            return
        a["state"] = "running"
        a["started"] = time.time()
        b["audio"] = a
        _save(b)
    for x in a.get("arrived") or []:
        if x != going and _v(x).get("status") == "gate":
            jobs.enqueue(x)
    log(f"Lô đủ {len(a.get('arrived') or [])} video: làm tiếng động/nhạc lần lượt trên cùng một máy.")
    _wake()


# ---------------------------------------------------------------------------------------------- the page
def choices() -> list[dict]:
    """Every video the page may offer, with why each step cannot run for it ("" = it can)."""
    out = []
    for v in db.list_videos():
        if v.get("status") in ("published", "cancelled"):
            continue
        out.append({"id": v["id"], "channel_id": v.get("channel_id"), "title": v.get("title") or v.get("topic") or "",
                    "status": v.get("status"), "wait": ((v.get("meta") or {}).get("step_wait") or {}).get("step") or "",
                    "fits": {s: fits(v, s) for s in STEPS}})
    return out


def active(b: dict | None = None) -> bool:
    b = load() if b is None else b
    return b.get("state") in ("waiting", "preparing", "drawing") or (b.get("audio") or {}).get("state") == "waiting"


def view() -> dict:
    """The batch for the page: its videos and how far each is; while none is under way, the videos it may take."""
    b = load()
    a = b.get("audio") or {}
    rows = [{"id": x, "title": _v(x).get("title") or _v(x).get("topic") or "", "status": _v(x).get("status"),
             "steps": _per(b, x), "arrived": x in (b.get("arrived") or []), "drawn": x in (b.get("done") or []),
             "audio_arrived": x in (a.get("arrived") or [])} for x in b.get("videos", [])]
    return {**b, "rows": rows, "active": active(b), "choices": [] if active(b) else choices(), "names": NAMES}
