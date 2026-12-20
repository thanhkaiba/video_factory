"""A video stops before each of its steps (the owner, 2026-12-09): Chủ đề -> Kịch bản -> Giọng -> Dựng khung -> Ảnh ->
Clip -> Tiếng động -> Nhạc nền -> Ghép video -> Thumbnail+Short -> Đăng. At each stop the owner sees what the step before made,
picks the machine for the next one (this machine, one of his other machines by name, the rented GPU, or the API the
channel uses for it) and presses "Chạy bước này". A video in auto mode (its own switch, off by default) runs the steps
left one after another on machines chosen ahead (the channel's Xưởng by default), with nobody looking in between.

State, in the video's meta (a restart resumes from it; a confirmed step's finished work is never made again, the
pipeline's own files say what is done):
  steps        {step: {"machine", "confirmed_at", "auto", "done_at"}}    one entry per step the owner (or auto) let run;
               a video has this key from its first run on (older videos, begun before the stops, run as before)
  steps_auto   {"on", "at", "machines": {step: machine}}                  the video's auto mode
  step_wait    {"step", "at", "why"}                                       the stop the video waits at now

A machine is "local" (this machine), "rent" (the rented GPU), "peer:<name>" (another of the owner's machines on the
tailnet, app/peers.py) or "api:<provider>" (the channel's API for that step; it is where the API is, not a choice).
"""
from __future__ import annotations

import threading
import time

from . import config, db, gates

# "sfx" and "sound" (the music, and the mix) are steps of their own (owner, 2026-12-19: "tách ra giọng riêng, music
# riêng, fx riêng"): each may run on its own machine, in a batch of its own (picbatch.py)
# (the voices after the pictures: the owner, 2026-12-20 - jobs.voice_after_pictures)
ORDER = ["topic", "script", "frame", "images", "voice", "clips", "sfx", "sound", "render", "thumb", "publish"]
TITLE = {"topic": "Chủ đề", "script": "Kịch bản", "voice": "Giọng", "frame": "Dựng khung", "images": "Ảnh", "clips": "Clip",
         "sfx": "Tiếng động", "sound": "Nhạc nền", "render": "Ghép video", "thumb": "Thumbnail+Short", "publish": "Đăng"}
# what each step makes, said at the next stop ("Bước trước đã làm: ...")
MADE = {"topic": "chủ đề và tư liệu", "script": "kịch bản", "voice": "giọng đọc các cảnh", "frame": "dàn cảnh và kịch bản hình ảnh",
        "images": "ảnh các cảnh", "clips": "clip động", "sfx": "tiếng động các cảnh", "sound": "nhạc nền", "render": "video đã ghép",
        "thumb": "thumbnail (và Short)", "publish": "video đã đăng"}
# the channel's Xưởng key ("where") a step's machine is written to, for config.use_step and everything under it
WHERE_KEY = {"voice": "voice", "images": "image", "clips": "clip", "sfx": "music", "sound": "music", "thumb": "image"}
# the stages of app/estimate.py a step's time and money come from
EST = {"topic": ["research"], "script": ["script"], "voice": ["voice"], "frame": [], "images": ["images"],
       "clips": ["clips", "lipsync"], "sfx": [], "sound": ["sound"], "render": ["render"], "thumb": ["thumbnail"], "publish": ["upload"]}
# the pipeline's stage (videos.stage) -> the step it belongs to
STAGE_STEP = {"research": "topic", "script": "script", "voice": "voice", "frame": "frame", "refs": "images", "images": "images",
              "sheets": "images", "handoff": "images", "clips": "clips", "sfx": "sfx", "sound": "sound", "render": "render",
              "thumbnail": "thumb", "upload": "publish", "short": "publish"}
GPU_STEPS = ("voice", "images", "clips", "sfx", "sound", "thumb")   # the steps whose machine is a real choice
# the scene-by-scene review page (scenereview.py, /review/<video>?step=) of what a step made
REVIEW = {"voice": "voice", "images": "images", "clips": "clips", "sfx": "sound", "sound": "sound", "render": "final"}
# the step of app/preflight_steps.py checked at a step's stop, on the machine chosen for it
PRE = {"voice": "voice", "images": "image", "clips": "clip", "sfx": "music", "sound": "music", "render": "render", "thumb": "image"}


class StepStop(gates.GateStop):
    """The video waits before a step for the owner to pick its machine and press "Chạy bước này" (no GPU is held)."""


_lock = threading.RLock()


def _meta(vid: int) -> dict:
    return dict((db.get_video(vid) or {}).get("meta") or {})


def _save(vid: int, **kw) -> dict:
    with _lock:
        m = _meta(vid)
        for k, v in kw.items():
            if v is None:
                m.pop(k, None)
            else:
                m[k] = v
        db.update_video(vid, meta=m)
        return m


def stepwise(meta: dict | None) -> bool:
    """Does this video stop before its steps? (Every video from its first run on; one begun before the stops existed
    runs as it always did.)"""
    return isinstance((meta or {}).get("steps"), dict)


def auto_on(meta: dict | None) -> bool:
    return bool(((meta or {}).get("steps_auto") or {}).get("on"))


def video_auto(vid: int) -> bool:
    """The video runs its remaining steps by itself (its own switch): its review stops pass too, nobody looks."""
    m = _meta(vid)
    return stepwise(m) and auto_on(m)


def begin(vid: int, auto: bool = False, machines: dict | None = None, by: str = "tạo video") -> dict:
    """The video stops before its steps from now on. Creating it is the owner's go for its first steps: the topic and
    the script (owner, 2026-12-09: "Bấm create xong nó chỉ vào hàng đợi để viết kịch bản thôi"); it stops before
    the voice."""
    now = time.time()
    try:
        cfg = (db.get_channel((db.get_video(vid) or {}).get("channel_id")) or {}).get("config") or {}
    except Exception:  # noqa: BLE001
        cfg = {}
    with _lock:
        m = _meta(vid)
        st = dict(m.get("steps") or {})
        st.setdefault("topic", {"machine": "local", "confirmed_at": now, "auto": False, "by": by})
        st.setdefault("script", {"machine": default_machine(cfg, "script"), "confirmed_at": now, "auto": False, "by": by})
        kw = {"steps": st}
        if not (auto or machines) and cfg.get("steps_auto"):   # the channel runs every step by itself, on its own machines
            auto = True
        if auto or machines:
            kw["steps_auto"] = {"on": bool(auto), "at": now, "machines": _clean_machines(machines)}
        return _save(vid, **kw)


def adopt(vid: int, fresh: bool) -> dict:
    """At the start of a run: a video that has not begun anything yet (no research, no script) and has no steps yet
    gets them (made by any path: the new-video dialog, a book's next episode, a crawl)."""
    m = _meta(vid)
    if stepwise(m) or not fresh:
        return m
    return begin(vid, by="bắt đầu chạy")


def _clean_machines(machines: dict | None) -> dict:
    out = {}
    for k, v in dict(machines or {}).items():
        if k in ORDER and valid_machine(str(v or "")):
            out[k] = str(v)
    return out


def valid_machine(m: str) -> bool:
    if m in ("local", "rent"):
        return True
    kind, _, name = m.partition(":")
    return kind in ("peer", "api") and bool(name.strip()) and len(name) <= 80


def kind_of(machine: str) -> str:
    return machine.partition(":")[0] if machine else ""


def default_machine(cfg: dict, step: str) -> str:
    """The channel's Xưởng for a step (its "where"): this machine unless it says the rented GPU or the other machines."""
    from . import config

    wk = WHERE_KEY.get(step)
    if not wk:
        return "local"
    w = config.step_where(cfg, wk)
    if w == "rent":
        return "rent"
    if w == "peer":
        pick = str(((cfg.get("where_peer") or {}) if isinstance(cfg.get("where_peer"), dict) else {}).get(wk) or "")
        return f"peer:{pick}" if pick else "peer:*"
    if not w and step == "voice":
        # voices read through a paid API (ElevenLabs, ...) need no GPU: this machine sends them, never a rented one
        # taken for it (2026-12-19: RO/PL's voices defaulted to "GPU thuê" on a machine that rents its GPU work)
        from .pipeline import tts

        try:
            if tts._provider(tts.engine_for(cfg)):
                return "local"
        except Exception:  # noqa: BLE001 - an unknown engine: as before
            pass
    if not w and config.step_rented(cfg, wk):
        # a channel that has its work done on the owner's own machine (where_peer) does not rent for the steps it
        # left to the machine's choice: they go to that machine too (2026-12-20: JP #138's pictures and render were
        # on the 4090, its music defaulted to "GPU thuê" and a Vast 4090 was rented unasked)
        wp = cfg.get("where_peer") if isinstance(cfg.get("where_peer"), dict) else {}
        where = cfg.get("where") if isinstance(cfg.get("where"), dict) else {}
        own = [str(wp.get(k) or "") for k, v in where.items() if v == "peer" and wp.get(k)]
        if own:
            return f"peer:{own[0]}"
        if cfg.get("render_peer"):
            return f"peer:{cfg['render_peer']}"
        return "rent"
    return "local"


def chosen(meta: dict, step: str) -> str:
    """The machine the step runs on: confirmed, else the auto mode's, else ""."""
    st = (meta.get("steps") or {}).get(step) or {}
    if st.get("confirmed_at"):
        return str(st.get("machine") or "local")
    if auto_on(meta):
        ms = (meta.get("steps_auto") or {}).get("machines") or {}
        return str(ms.get(step) or (ms.get("sound") if step == "sfx" else "") or "")   # (one sound step before the split)
    return ""


def confirmed(meta: dict, step: str) -> bool:
    return bool(((meta.get("steps") or {}).get(step) or {}).get("confirmed_at"))


def allowed(meta: dict | None, step: str) -> bool:
    """May the step's work start now? (no side effects: for work done ahead of the video, outside its run)"""
    meta = meta or {}
    return not stepwise(meta) or confirmed(meta, step) or auto_on(meta)


def apply(cfg: dict, step: str, machine: str) -> dict:
    """The step's machine written into the channel's config the video's thread works with (in place: the pipeline
    keeps using the same dict), so config.use_step and everything under it run the step there."""
    wk = WHERE_KEY.get(step)
    kind = kind_of(machine)
    if step == "voice" and kind == "api":
        name = machine.partition(":")[2]
        if name and name != tts_engine_of(cfg):   # read with ElevenLabs on this machine, each character a new voice
            cfg["tts_engine"] = name
            cfg["voice_api"] = True
            cfg["tts_voice"] = ""   # the narrator is the channel's ElevenLabs one (voicedesign.narrator)
            cfg["where"] = {**(cfg.get("where") if isinstance(cfg.get("where"), dict) else {}), "voice": "local"}
        return cfg
    if not wk or kind not in ("local", "rent", "peer"):
        return cfg
    where = dict(cfg.get("where") or {}) if isinstance(cfg.get("where"), dict) else {}
    where[wk] = kind
    cfg["where"] = where
    picks = dict(cfg.get("where_peer") or {}) if isinstance(cfg.get("where_peer"), dict) else {}
    name = machine.partition(":")[2] if kind == "peer" else ""
    if name and name != "*":
        picks[wk] = name
    else:
        picks.pop(wk, None)
    cfg["where_peer"] = picks
    return cfg


def tts_engine_of(cfg: dict) -> str:
    from .pipeline import tts

    return tts.engine_for(cfg)


def effective(cfg: dict, meta: dict) -> dict:
    """The channel's config with this video's machines, for what looks at the video from outside its run (what the
    rented GPU must have). A step not let run yet counts as this machine's: nothing is rented for a step the owner has
    not said where to run (it rents when it comes). Two steps on one key (the pictures and the thumbnail): the rented
    GPU when either is there."""
    out = dict(cfg)
    if not stepwise(meta):
        return out
    for wk in dict.fromkeys(WHERE_KEY.values()):
        picks = [chosen(meta, s) for s in ORDER if WHERE_KEY.get(s) == wk and chosen(meta, s)]
        m = "rent" if any(kind_of(x) == "rent" for x in picks) else (picks[-1] if picks else "local")
        step = next(s for s in ORDER if WHERE_KEY.get(s) == wk)
        apply(out, step, m if kind_of(m) in ("local", "rent", "peer") else "local")
    return out


def _mark_done_before(st: dict, step: str, now: float) -> None:
    for k in ORDER[:ORDER.index(step)]:
        if (st.get(k) or {}).get("confirmed_at") and not st[k].get("done_at"):
            st[k] = {**st[k], "done_at": now}


def _nothing_to_draw(vid: int | None, step: str) -> bool:
    """The thumbnail step with its picture already there (drawn on Flow and pushed from the panel: #129, 2026-12-19):
    only the text is laid on and the Short cut from the film, which any machine does."""
    return bool(vid) and step == "thumb" and (config.PROJECTS / str(vid) / "thumb_bg.png").exists()


def voice_unchosen(cfg: dict) -> str:
    """The channel's narrator voice was never chosen, where an empty choice falls back to the engine's own default (2026-12-19:
    RO/PL were read by ElevenLabs' default, an American woman, their 'calm deep Polish lektor' description never used;
    JP by the first AivisSpeech voice, a cute young girl, for business news). The step waits for the owner instead."""
    from .pipeline import tts

    if cfg.get("tts_voice") or cfg.get("voice_api"):
        return ""
    try:
        eng = tts.engine_for(cfg)
        silent_default = bool(tts._provider(eng)) or eng in ("aivis", "voicevox")
    except Exception:  # noqa: BLE001
        return ""
    return ("Kênh chưa chọn giọng đọc: chọn giọng người kể ở trang kênh (nghe thử trước), "
            "không để engine tự lấy giọng mặc định") if silent_default else ""


def problems(step: str, cfg: dict, machine: str, vid: int | None = None) -> list[str]:
    """What the chosen machine lacks to run `step` (app/preflight_steps.py): this machine's part checked here, a peer's
    on the peer itself. [] = it can run. `cfg` is the channel's config (the machine is applied to a copy of it)."""
    from . import preflight_steps

    if _nothing_to_draw(vid, step):
        return []
    if step == "voice":
        miss = voice_unchosen(cfg)
        if miss:
            return [miss]
    ps = PRE.get(step)
    if not ps:
        return []
    kind = kind_of(machine)
    c = apply(dict(cfg), step, machine)
    out = preflight_steps.check(ps, c, kind if kind in ("rent", "peer") else "local")
    if kind == "peer":
        from . import peerjob

        out += peerjob.preflight(machine.partition(":")[2], ps, c)
    if vid and step in ("sfx", "sound") and (config.PROJECTS / str(vid) / "music.mp3").exists():
        # the music is made already and is kept: what making it needs is not asked again (#129, 2026-12-20: stopped
        # for "Nhạc: thiếu model ACE-Step" on a re-render whose music.mp3 was there)
        out = [x for x in out if not str(x).startswith("Nhạc")]
    return list(dict.fromkeys(out))


def before(vid: int, step: str, cfg: dict, log=lambda m: None) -> str:
    """The pipeline is about to start `step`. Confirmed (or the video is in auto mode): what the step needs is checked
    on its machine (preflight_steps), then the machine is put into `cfg` and its name returned. Not confirmed, or the
    machine lacks something: the video stops here and waits for the owner (StepStop). Videos without steps run on."""
    m = _meta(vid)
    if not stepwise(m):
        return ""
    old = (m.get("steps") or {}).get("sound") or {}
    if step == "sfx" and not (m.get("steps") or {}).get("sfx") and old.get("confirmed_at") and old.get("by") != "lô":
        # let run before the sound effects were a step of their own (one "Tiếng động/Nhạc" step): the same go for both
        with _lock:
            st = dict(_meta(vid).get("steps") or {})
            st["sfx"] = {k: x for k, x in st["sound"].items() if k in ("machine", "confirmed_at", "auto", "by")}
            _save(vid, steps=st)
        m = _meta(vid)
    cur = (m.get("steps") or {}).get(step) or {}
    if not cur.get("started_at") and (cur.get("confirmed_at") or auto_on(m)):
        # checked at the stop, once: a step taken up again after a restart is not stopped for what it no longer needs
        machine = str(cur.get("machine") or "local") if cur.get("confirmed_at") else (chosen(m, step) or default_machine(cfg, step))
        got = problems(step, cfg, machine, vid)
        if got:
            msg = f"Bước {TITLE[step]} chưa chạy được trên {label(machine)}: " + "; ".join(got)
            log(msg + ". Chọn máy khác hoặc cài cho đủ rồi bấm Chạy bước này.")
            with _lock:
                st = dict(_meta(vid).get("steps") or {})
                st[step] = {"machine": machine, "refused_at": time.time()}
                _save(vid, steps=st, step_wait={"step": step, "at": time.time(), "problems": got, "machine": machine}, next_gate=None)
            v = db.get_video(vid) or {}
            db.notify(vid, "step", f"{v.get('title') or v.get('topic') or f'Video {vid}'}: {msg}"[:300], link=f"#/v/{vid}")
            raise StepStop(msg)
    with _lock:
        m = _meta(vid)
        st = dict(m.get("steps") or {})
        now = time.time()
        cur = st.get(step) or {}
        if cur.get("confirmed_at"):
            machine = str(cur.get("machine") or "local")
        elif auto_on(m):
            machine = chosen(m, step) or default_machine(cfg, step)
            st[step] = {"machine": machine, "confirmed_at": now, "auto": True}
            log(f"Tự chạy: bước {TITLE[step]} chạy trên {label(machine)} (không dừng chờ duyệt).")
        else:
            _mark_done_before(st, step, now)
            wait = m.get("step_wait") or {}
            if wait.get("step") != step:
                _stop_note(vid, step, _save(vid, steps=st, step_wait={"step": step, "at": now}, next_gate=None))
            raise StepStop(f"Dừng trước bước {TITLE[step]}: chờ bạn chọn máy và bấm Chạy bước này.")
        _mark_done_before(st, step, now)
        st[step] = {**st[step], "started_at": st[step].get("started_at") or now}
        _save(vid, steps=st, step_wait=None)
    apply(cfg, step, machine)
    return machine


def _prev(step: str) -> str:
    i = ORDER.index(step)
    return ORDER[i - 1] if i else ""


def done(vid: int, step: str) -> None:
    """The step's work is finished (the next stop says so)."""
    with _lock:
        m = _meta(vid)
        st = dict(m.get("steps") or {})
        if step in st and not st[step].get("done_at"):
            st[step] = {**st[step], "done_at": time.time()}
            _save(vid, steps=st)


def wait_at(vid: int, step: str) -> None:
    """Mark a stop the video waits at without stopping a run (the publishing stop: the video sits in review)."""
    with _lock:
        m = _meta(vid)
        if not stepwise(m) or confirmed(m, step):
            return
        st = dict(m.get("steps") or {})
        _mark_done_before(st, step, time.time())
        _save(vid, steps=st, step_wait={"step": step, "at": time.time()})


def passes(vid: int, step: str) -> bool:
    """A step with no run of its own to stop (publishing): may it go now? Auto mode records its go."""
    with _lock:
        m = _meta(vid)
        if not stepwise(m) or confirmed(m, step):
            return True
        if auto_on(m):
            st = dict(m.get("steps") or {})
            st[step] = {"machine": chosen(m, step) or "local", "confirmed_at": time.time(), "started_at": time.time(), "auto": True}
            _save(vid, steps=st, step_wait=None)
            return True
        return False


def confirm(vid: int, step: str, machine: str) -> dict:
    """The owner pressed "Chạy bước này" on the stop the page showed. Returns {"step", "resume"}: resume = the video
    waits stopped at this step and must be queued again. LookupError: the page showed a stop that is no longer open."""
    if step not in ORDER:
        raise ValueError("Không có bước này.")
    if not valid_machine(machine):
        raise ValueError("Chọn máy chạy bước này.")
    with _lock:
        m = _meta(vid)
        if not stepwise(m):
            raise ValueError("Video này bắt đầu trước khi có các bước dừng: nó chạy liền như cũ.")
        wait = (m.get("step_wait") or {}).get("step")
        failed = _failed_at(vid, m) == step
        if wait != step and not failed:
            raise LookupError("Trang đang hiện một bước đã qua: tải lại để thấy bước hiện tại.")
        st = dict(m.get("steps") or {})
        st[step] = {"machine": machine, "confirmed_at": time.time(), "auto": False}
        _save(vid, steps=st, step_wait=None)
    v = db.get_video(vid) or {}
    return {"step": step, "resume": v.get("status") == "gate" or failed}   # (failed: queued again, on the machine chosen now)


def _failed_at(vid: int, m: dict) -> str:
    """The step a video stopped on with an error: confirmed, started, never done. Its machine may be chosen again (#129,
    2026-12-19: its sound step failed on the 4090, which then went off; the page could not move it to this machine)."""
    v = db.get_video(vid) or {}
    if v.get("status") not in ("error", "cancelled"):
        return ""
    st = m.get("steps") or {}
    for k in ORDER:
        s = st.get(k) or {}
        if s.get("confirmed_at") and not s.get("done_at") and k not in ("topic", "script"):
            return k
    return ""


def set_auto(vid: int, on: bool, machines: dict | None = None) -> dict:
    """The video's auto switch. Turned on while the video waits at a stop: that step runs at once (on its auto machine).
    Returns {"auto", "resume"}."""
    with _lock:
        m = _meta(vid)
        if not stepwise(m):
            raise ValueError("Video này bắt đầu trước khi có các bước dừng: nó chạy liền như cũ.")
        cur = dict(m.get("steps_auto") or {})
        mach = {**(cur.get("machines") or {}), **_clean_machines(machines)}
        kw = {"steps_auto": {"on": bool(on), "at": time.time(), "machines": mach}}
        wait = (m.get("step_wait") or {}).get("step")
        resume = False
        if on and wait and wait != "publish":
            st = dict(m.get("steps") or {})
            st[wait] = {"machine": mach.get(wait) or "", "confirmed_at": time.time(), "auto": True}
            kw.update(steps=st, step_wait=None)
            resume = True
        _save(vid, **kw)
    if resume:   # the machine of the step the video waited at: the channel's when auto mode named none
        with _lock:
            m = _meta(vid)
            st = dict(m.get("steps") or {})
            if not st[wait].get("machine"):
                ch = db.get_channel((db.get_video(vid) or {}).get("channel_id") or 0) or {}
                st[wait] = {**st[wait], "machine": default_machine(ch.get("config") or {}, wait)}
                _save(vid, steps=st)
    v = db.get_video(vid) or {}
    return {"auto": bool(on), "resume": resume and v.get("status") == "gate", "step": wait if resume else ""}


def waiting_confirmed(vid: int) -> bool:
    """The owner confirmed the step in the moment the stop was being made: the run's stop handler queues it again.
    Never while a review stop waits for the owner (the storyboard): later steps confirmed ahead must not queue it
    again and again (2026-12-10: a trial with every step confirmed ran up to the storyboard stop ~80 times a minute)."""
    m = _meta(vid)
    if (m.get("gate") or {}).get("stopped") and not (m.get("gate_answer") or {}).get("action") == "go":
        return False
    return stepwise(m) and not m.get("step_wait") and any(
        (s or {}).get("confirmed_at") and not (s or {}).get("started_at") and not (s or {}).get("done_at")
        for k, s in (m.get("steps") or {}).items() if k != "topic")


def reset(vid: int) -> None:
    """A video made again from its start: every step is asked again (its auto switch stays as the owner left it)."""
    m = _meta(vid)
    if stepwise(m):
        _save(vid, steps={}, step_wait=None)


# --- what the page shows --------------------------------------------------------------------------------------------
def label(machine: str, me: str = "") -> str:
    kind, _, name = machine.partition(":")
    if kind == "local":
        return f"Máy này ({me})" if me else "Máy này"
    if kind == "rent":
        return "GPU thuê"
    if kind == "peer":
        return "máy phụ bất kỳ đang rảnh" if name in ("", "*") else name
    if kind == "api":
        return "ElevenLabs API (giọng mới cho từng vai)" if name.startswith("elevenlabs") else f"API {name}"
    return machine or "chưa chọn"


def applies(step: str, cfg: dict, settings: dict) -> bool:
    """Does the channel have this step at all (the director's staging and the clips are not every channel's)?"""
    img = cfg.get("image_provider") or settings.get("image_backend") or "comfyui"
    if step == "frame":
        return bool(cfg.get("owner_gates") or cfg.get("gates_auto")) and img == "comfyui"
    if step == "clips":
        return int(cfg.get("ai_clips") or 0) > 0 and img == "comfyui"
    if step == "sfx":
        return cfg.get("sfx", True) is not False
    return True


def needs(step: str, cfg: dict, settings: dict) -> dict:
    """What a step runs on: {"kinds": machine kinds that can run it, "engine": what runs, "api": provider id or "",
    "peer_job": the peer job kinds it sends (an older peer cannot take them)}."""
    from .pipeline import tts

    img = cfg.get("image_provider") or settings.get("image_backend") or "comfyui"
    music = cfg.get("music_provider") or cfg.get("music_backend") or settings.get("music_backend") or "comfyui"
    if step in ("topic", "script", "frame", "render", "publish"):
        return {"kinds": ["local"], "engine": "", "api": "", "peer_job": []}
    if step == "voice":
        engine = tts.engine_for(cfg)
        if engine == "voxcpm":
            el = voice_api(cfg)   # ElevenLabs as well, with a new voice designed for each character (voicedesign.py)
            return {"kinds": ["local", "peer", "rent"] + (["api"] if el else []), "engine": "voxcpm", "api": el, "peer_job": ["tts"]}
        if tts._provider(engine) or engine == "openai":
            return {"kinds": ["api"], "engine": engine, "api": engine, "peer_job": []}
        return {"kinds": ["local"], "engine": engine, "api": "", "peer_job": []}
    if step in ("images", "thumb"):
        if img == "comfyui":
            return {"kinds": ["local", "peer", "rent"], "engine": "comfyui", "api": "", "peer_job": []}
        if img in ("placeholder", "flow"):   # flow: drawn by the Playwright tool on this machine's Chrome
            return {"kinds": ["local"], "engine": img, "api": "", "peer_job": []}
        return {"kinds": ["api"], "engine": img, "api": img, "peer_job": []}
    if step == "clips":
        return {"kinds": ["local", "peer", "rent"], "engine": "wan", "api": "", "peer_job": []}
    if step == "sfx":
        if cfg.get("sfx_api"):
            return {"kinds": ["local"], "engine": "sfx_api", "api": "", "peer_job": []}
        return {"kinds": ["local", "peer", "rent"], "engine": "mmaudio", "api": "", "peer_job": ["sfx", "listen"]}
    if step == "sound":
        if music not in ("comfyui", "library", "none"):
            return {"kinds": ["api"], "engine": music, "api": music, "peer_job": []}
        if music != "comfyui":   # a library track or none: only the mix, here
            return {"kinds": ["local"], "engine": music, "api": "", "peer_job": []}
        return {"kinds": ["local", "peer", "rent"], "engine": music, "api": "", "peer_job": ["music"]}
    return {"kinds": ["local"], "engine": "", "api": "", "peer_job": []}


def voice_api(cfg: dict) -> str:
    """The ElevenLabs voice engine the voice step may run on instead of the channel's own (owner, 2026-12-09: "thêm
    option chạy bằng ElevenLabs API"): its provider id when its key is there, else ""."""
    from . import providers

    pid = str(cfg.get("voice_api_engine") or "elevenlabs_v4")
    try:
        p = providers.get(pid)
        return pid if p and p.get("driver") == "elevenlabs" and providers.key_for(p) else ""
    except Exception:  # noqa: BLE001 - no key: no option
        return ""


def here_can() -> dict:
    """What this machine has installed for each engine (files only: cheap)."""
    from . import peerjob

    return peerjob.can()


def _local_installed(need: dict, can: dict) -> bool | None:
    e = need["engine"]
    if e == "voxcpm":
        return can.get("voxcpm")
    if e in ("comfyui", "wan"):
        return can.get("comfy")
    if e == "mmaudio":
        return can.get("mmaudio")
    return None


def options(step: str, cfg: dict, settings: dict, here: dict, around: list[dict], rent: dict, est=None, me: str = "",
            pre=None) -> list[dict]:
    """The machines that may run `step`, each with what is known: online and free, the engine installed there, what it
    lacks for the step (preflight), and the estimate (hours, money) for this step there. Pure: `here` = here_can(),
    `around` = peers.scan() rows, `rent` = {"enabled", "live"}, `est(where) -> {"hours", "usd", "gpu_usd", "api_usd"}`
    (None: no estimate), `pre(machine) -> [problems]` (None: not checked)."""
    need = needs(step, cfg, settings)
    rows = []

    def put(mid: str, kind: str, **kw) -> None:
        row = {"id": mid, "kind": kind, "label": label(mid, me), "ok": True, "online": True, "free": True,
               "installed": None, "why": "", "hours": None, "usd": None, "problems": []}
        row.update(kw)
        if pre and row["ok"]:
            try:
                row["problems"] = list(pre(mid) or [])
            except Exception:  # noqa: BLE001 - a check that breaks never hides a machine
                row["problems"] = []
            if row["problems"]:
                row.update(ok=False, why="; ".join(row["problems"]))
        if est and row["ok"] and kind in ("local", "peer", "rent"):
            try:
                row.update({k: v for k, v in (est(kind) or {}).items() if k in ("hours", "usd", "gpu_usd", "api_usd")})
            except Exception:  # noqa: BLE001 - an option without numbers is still an option
                pass
        elif est and kind == "api":
            try:
                row.update({k: v for k, v in (est("local") or {}).items() if k in ("hours", "usd", "gpu_usd", "api_usd")})
            except Exception:  # noqa: BLE001
                pass
        rows.append(row)

    if "api" in need["kinds"]:
        put(f"api:{need['api']}", "api", installed=True)
    if "local" in need["kinds"]:
        inst = _local_installed(need, here)
        put("local", "local", installed=inst, ok=inst is not False,
            why="" if inst is not False else f"chưa cài {need['engine']} trên máy này")
    if "peer" in need["kinds"]:
        for p in around:
            can = p.get("can") or {}
            jobs_ok = int(p.get("jobs") or 0) >= 1
            why = ""
            if need["peer_job"] and not jobs_ok:
                why = "máy này chạy bản cũ, chưa nhận được việc giọng/tiếng: cần cập nhật"
            inst = None
            if need["engine"] == "voxcpm":
                inst = can.get("voxcpm") if can else None
            elif need["engine"] in ("comfyui", "wan"):
                inst = bool(can.get("comfy", True)) if can else True
            elif need["engine"] == "mmaudio":
                inst = can.get("mmaudio") if can else None
            if inst is False and not why:
                why = f"chưa cài {need['engine']}"
            if not p.get("free") and not why:
                why = p.get("why") or "đang bận"
            put(f"peer:{p.get('name')}", "peer", online=True, free=bool(p.get("free")), installed=inst,
                ok=not why, why=why, gpu=str(p.get("gpu") or ""))
        if not around:
            rows.append({"id": "peer:*", "kind": "peer", "label": "Máy phụ", "ok": False, "online": False, "free": False,
                         "installed": None, "why": "không thấy máy nào khác đang bật", "hours": None, "usd": None})
    if "rent" in need["kinds"]:
        on = bool(rent.get("enabled"))
        put("rent", "rent", online=bool(rent.get("live")), installed=True, ok=on,
            why="" if on else "chưa cài đặt GPU thuê (khoá Vast/R2)")
    return rows


def _est_fn(step: str, cfg: dict, ctx: tuple, rent_live: bool):
    """est(where) for options(): this step's rows of app/estimate.py with the step moved to `where`."""
    from . import estimate

    plan, hist, settings, prices = ctx
    wk = WHERE_KEY.get(step)

    def one(where: str) -> dict:
        c = dict(cfg)
        if wk:
            c["where"] = {**(cfg.get("where") if isinstance(cfg.get("where"), dict) else {}), wk: where}
        e = estimate.estimate(c, plan, hist, settings, prices)
        rows = [r for r in e["steps"] if r["stage"] in EST.get(step, [])]
        sec = sum(r["sec"] for r in rows)
        gpu = sum(r.get("gpu_usd") or 0 for r in rows)
        api = sum((r.get("api_usd") or 0) + (r.get("ai_usd") or 0) for r in rows)
        if where == "rent" and rows and not rent_live:   # the rented machine still has to boot for this step
            boot = float(e["rent"].get("boot_min") or 0) * 60
            sec += boot
            gpu += boot / 3600 * float(e["rent"].get("price") or 0)
        return {"hours": round(sec / 3600, 2), "gpu_usd": round(gpu, 2), "api_usd": round(api, 2), "usd": round(gpu + api, 2)}
    return one


def _context(vid: int, cfg: dict) -> tuple:
    from . import estimate

    hist, settings, prices = estimate._context()
    v = db.get_video(vid) or {}
    plan = estimate._plan_of(cfg, vid, settings)
    if plan is None:
        plan = estimate.typical_plan(cfg, [], hist["videos"], v.get("channel_id"), settings)
    return plan, {**hist, "cid": v.get("channel_id")}, settings, prices


def _step_state(step: str, meta: dict, v: dict, cfg: dict, settings: dict) -> str:
    st = (meta.get("steps") or {}).get(step) or {}
    wait = (meta.get("step_wait") or {}).get("step")
    if wait == step:
        return "waiting"
    if not applies(step, cfg, settings):
        return "skip"
    if st.get("done_at"):
        return "done"
    if st.get("confirmed_at"):
        cur = STAGE_STEP.get(v.get("stage") or "")
        if v.get("status") in ("running", "queued") and (cur == step or not cur):
            return "running" if v.get("status") == "running" else "queued"
        if cur and ORDER.index(cur) > ORDER.index(step):
            return "done"
        return "confirmed"
    if step == "publish" and v.get("status") in ("published", "scheduled"):
        return "done"
    later = ORDER[ORDER.index(step) + 1:]
    if any(((meta.get("steps") or {}).get(k) or {}).get("confirmed_at") for k in later):
        return "skip"   # the video went past it without it (nothing to do there for this video)
    return "todo"


def review_link(vid: int, step: str) -> dict | None:
    """Where the owner looks at what a step made: the scene-by-scene page (scenereview.py) for what it lists."""
    if step in REVIEW:
        return {"label": "Duyệt " + MADE[step] + " từng cảnh", "href": f"#/review/{vid}?step={REVIEW[step]}"}
    if step == "frame":
        return {"label": "Xem kịch bản hình ảnh", "href": f"#/review/{vid}/board"}
    if step in ("topic", "script", "thumb"):
        return {"label": "Xem " + MADE[step], "href": ""}   # on the video's own window
    return None


def rkey(step: str) -> str:
    """The key a step's approval is kept under in meta["review_ok"] (the scene page's step where it has one)."""
    return REVIEW.get(step, step)


def approve(vid: int, step: str) -> dict:
    """The owner approved what `step` made, at the stop after it: the panel then asks for the next step's machine
    (owner, 2026-12-09: review first, the machine after). Nothing runs."""
    if step not in ORDER:
        raise ValueError("Không có bước này.")
    with _lock:
        m = _meta(vid)
        ok = dict(m.get("review_ok") or {})
        ok[rkey(step)] = time.time()
        return _save(vid, review_ok=ok)


def _words(t: str) -> int:
    return len(str(t or "").split())


def summary(vid: int, step: str) -> dict:
    """What `step` made, as the stop after it shows it for review: the topic and why, the script's title, hook and
    chapters, a few pictures, the final video. Plain Vietnamese only (no prompts)."""
    from . import jobs

    v = db.get_video(vid) or {}
    meta = v.get("meta") or {}
    proj = jobs.project_dir(vid)
    try:
        sb = jobs.load_storyboard(vid) or {}
    except Exception:  # noqa: BLE001
        sb = {}
    scenes = sb.get("scenes") or []
    files = lambda rel: f"/files/{vid}/{rel}"   # noqa: E731
    thumb = lambda rel, w=480: f"/thumb/{vid}/{rel}?w={w}"   # noqa: E731
    out: dict = {"step": step}
    if step == "topic":
        notes = str(v.get("notes") or "")
        why = str(meta.get("topic_why") or "")
        if not why and "Đạo diễn đề xuất chủ đề này vì:" in notes:
            why = notes.split("Đạo diễn đề xuất chủ đề này vì:", 1)[1].strip().splitlines()[0]
        try:
            outline = (proj / "research.txt").read_text(encoding="utf-8")
        except OSError:
            outline = ""
        out.update(topic=v.get("topic") or "", why=why, outline=outline.strip()[:2500], has_outline=bool(outline.strip()))
    elif step == "script":
        chapters: list[dict] = []
        for sc in scenes:
            c = str(sc.get("chapter") or "").strip()
            if c and (not chapters or chapters[-1]["title"] != c):
                chapters.append({"title": c, "scenes": 0})
            if chapters:
                chapters[-1]["scenes"] += 1
        words = sum(_words(sc.get("narration")) for sc in scenes)
        out.update(title=sb.get("title") or v.get("title") or "", hook=sb.get("hook_text") or "",
                   about=(str(sb.get("description") or "").splitlines() or [""])[0][:400], chapters=chapters[:12],
                   scenes=len(scenes), minutes=round(words / 150, 1) if words else None)
    elif step == "frame":
        out.update(scenes=len(scenes), places=len(sb.get("places") or []))
    elif step in ("images", "clips"):
        pics = []
        for i, sc in enumerate(scenes):
            rel = f"images/{i:03d}.png"
            if step == "clips" and not (proj / "motion" / f"{i:03d}.mp4").exists():
                continue
            if (proj / rel).exists():
                pics.append(thumb(rel))
            if len(pics) >= 8:
                break
        out.update(pics=pics, scenes=len(scenes),
                   clips=sum(1 for i in range(len(scenes)) if (proj / "motion" / f"{i:03d}.mp4").exists()))
    elif step in ("voice", "sfx", "sound"):
        out.update(scenes=len(scenes))
    elif step == "render":
        if (proj / "final.mp4").exists():
            out.update(video=files("final.mp4") + f"?t={int((proj / 'final.mp4').stat().st_mtime)}")
    elif step == "thumb":
        if (proj / "thumbnail.jpg").exists():
            out.update(thumb=files("thumbnail.jpg") + f"?t={int((proj / 'thumbnail.jpg').stat().st_mtime)}")
        if (proj / "teaser.mp4").exists():
            out.update(short=files("teaser.mp4"))
    return out


def _last_run(meta: dict, step: str) -> str:
    """The step before `step` that this video really ran (a step the channel does not have is passed over)."""
    st = meta.get("steps") or {}
    for k in reversed(ORDER[:ORDER.index(step)]):
        if (st.get(k) or {}).get("confirmed_at"):
            return k
    return ""


def _stop_note(vid: int, step: str, meta: dict) -> None:
    """The bell at a step's stop: 'Tập 5: xong Giọng — chọn máy cho bước Dựng khung'. A review: the step before has a
    scene page the owner has not approved yet."""
    v = db.get_video(vid) or {}
    prev = _last_run(meta, step)
    name = v.get("title") or v.get("topic") or f"Video {vid}"
    review = bool(prev) and not (meta.get("review_ok") or {}).get(rkey(prev))
    db.notify(vid, "review" if review else "step",
              f"{name}: " + (f"xong {TITLE[prev]} — " if prev else "") + f"chọn máy cho bước {TITLE[step]}", link=f"#/v/{vid}")


def approved(vid: int, review_step: str) -> dict:
    """The owner approved a step's work on the scene page (scenereview.approve, review_step: voice/images/clips/sound/
    final) while the video waits at the stop after that step: the next step runs on the machine the panel would pick
    (the chosen or the channel's one), as "Chạy bước này" would. Returns {"step", "resume"} ({} when it waits elsewhere)."""
    m = _meta(vid)
    wait = (m.get("step_wait") or {}).get("step")
    if not stepwise(m) or not wait or wait == "publish":
        return {}
    prev = _last_run(m, wait)
    if REVIEW.get(prev) != review_step:
        return {}
    ch = db.get_channel((db.get_video(vid) or {}).get("channel_id") or 0) or {}
    machine = chosen(m, wait) or default_machine(ch.get("config") or {}, wait)   # (a lack of it stops it at its stop again)
    try:
        return confirm(vid, wait, machine)
    except (LookupError, ValueError):
        return {}


def _safe_summary(vid: int, step: str) -> dict:
    if not step:
        return {}
    try:
        return summary(vid, step)
    except Exception:  # noqa: BLE001 - the stop still shows without it
        return {"step": step}


def view(vid: int, with_options: bool = True) -> dict:
    """The video's step panel: every step with its state and machine, the stop it waits at (with the machines that
    may run it), and the auto switch with what the rest will cost."""
    from . import config, peers

    v = db.get_video(vid)
    if not v:
        raise KeyError("Không có video này")
    meta = v.get("meta") or {}
    ch = db.get_channel(v["channel_id"]) or {"config": {}}
    cfg = dict(ch["config"])
    settings = config.load_settings()
    me = peers.card_name()
    out = {"video": vid, "stepwise": stepwise(meta), "auto": dict(meta.get("steps_auto") or {"on": False, "machines": {}}),
           "status": v.get("status"), "steps": [], "waiting": None}
    if cfg.get("content_type") in ("vietsub", "audiostory"):
        out["stepwise"] = False
    for step in ORDER:
        st = (meta.get("steps") or {}).get(step) or {}
        m = chosen(meta, step) or (default_machine(cfg, step) if step in GPU_STEPS else "local")
        state = _step_state(step, meta, v, cfg, settings)
        out["steps"].append({"key": step, "title": TITLE[step], "state": state,
                             "machine": m, "machine_label": label(m, me), "auto": bool(st.get("auto")),
                             "confirmed_at": st.get("confirmed_at"), "done_at": st.get("done_at")})
        if cfg.get("rig3d") and step in ("images", "clips"):   # the 3D way: the step's parts, each counted
            from . import rig

            out["steps"][-1]["parts"] = rig.parts(config.PROJECTS / str(vid) / "rig", step, v.get("stage") or "", state)
    wait = (meta.get("step_wait") or {}).get("step")
    failed = "" if wait else _failed_at(vid, meta)   # a step that failed: its machine can be chosen again (confirm)
    wait = wait or failed
    ctx = None
    if with_options and out["stepwise"]:
        try:
            ctx = _context(vid, cfg)
        except Exception:  # noqa: BLE001 - the panel without numbers
            ctx = None
    rentinfo = _rent_info()
    around = []
    if with_options and out["stepwise"]:
        try:
            around = [p for p in peers.scan() if p.get("lend")]
        except Exception:  # noqa: BLE001
            around = []
    here = here_can() if with_options else {}
    if wait:
        prev = _last_run(meta, wait) or _prev(wait)
        opts = options(wait, cfg, settings, here, around, rentinfo,
                       _est_fn(wait, cfg, ctx, rentinfo["live"]) if ctx else None, me,
                       pre=lambda mid, s=wait: problems(s, cfg, mid, vid)) if with_options else []
        if _nothing_to_draw(vid, wait):   # no image model needed: this machine does it
            for o in opts:
                if o["kind"] == "local":
                    o.update(ok=True, why="", problems=[])
        pick = chosen(meta, wait) or default_machine(cfg, wait)
        if pick == "peer:*":
            pick = next((o["id"] for o in opts if o["kind"] == "peer" and o["ok"]), pick)
        out["waiting"] = {"step": wait, "title": TITLE[wait], "at": (meta.get("step_wait") or {}).get("at"), "failed": bool(failed),
                          "refused": {"machine": (meta.get("step_wait") or {}).get("machine") or "",
                                      "problems": list((meta.get("step_wait") or {}).get("problems") or [])},
                          "prev": {"step": prev, "title": TITLE.get(prev, ""), "made": MADE.get(prev, ""),
                                   "review": review_link(vid, prev) if prev else None,
                                   "approved": bool((meta.get("review_ok") or {}).get(rkey(prev))) if prev else True,
                                   "summary": _safe_summary(vid, prev),
                                   "marks": len(((meta.get("redo") or {}).get(REVIEW.get(prev, "")) or {}))},
                          "options": opts, "default": pick}
    if with_options and out["stepwise"] and ctx:
        out["remaining"] = remaining(vid, cfg, meta, ctx, rentinfo["live"], settings)
    out["options"] = {}
    if with_options and out["stepwise"]:   # the machines each step left may run on (auto mode's choices)
        for step in ORDER:
            if step in GPU_STEPS and _step_state(step, meta, v, cfg, settings) in ("todo", "waiting"):
                out["options"][step] = [{"id": o["id"], "label": o["label"], "ok": o["ok"], "why": o["why"]}
                                        for o in options(step, cfg, settings, here, around, rentinfo, None, me)]
    return out


def remaining(vid: int, cfg: dict, meta: dict, ctx: tuple, rent_live: bool, settings: dict) -> dict:
    """What the steps not run yet will take on the machines auto mode would use: hours and money, and the warning."""
    from . import estimate

    plan, hist, settings_, prices = ctx
    v = db.get_video(vid) or {}
    left = [s for s in ORDER if _step_state(s, meta, v, cfg, settings) in ("todo", "waiting")]
    c = dict(cfg)
    for s in left:
        m = chosen(meta, s) or default_machine(cfg, s)
        if kind_of(m) in ("local", "rent", "peer"):
            apply(c, s, m)
    e = estimate.estimate(c, plan, hist, settings_, prices)
    stages = {x for s in left for x in EST.get(s, [])}
    rows = [r for r in e["steps"] if r["stage"] in stages or (r["stage"] == "rent_boot" and not rent_live)]
    hours = round(sum(r["sec"] for r in rows) / 3600, 1)
    gpu = round(sum(r.get("gpu_usd") or 0 for r in rows), 2)
    api = round(sum((r.get("api_usd") or 0) + (r.get("ai_usd") or 0) for r in rows), 2)
    names = ", ".join(TITLE[s] for s in left) or "không còn bước nào"
    warn = (f"Tự chạy hết: {names} chạy liền nhau, không dừng, không ai duyệt ở giữa (kể cả các bước duyệt ảnh, clip, "
            f"kịch bản hình ảnh). Ước tính ~{hours} giờ, GPU thuê ~${gpu:.2f}, API/AI ~${api:.2f}.")
    return {"steps": left, "hours": hours, "gpu_usd": gpu, "api_usd": api, "usd": round(gpu + api, 2), "warning": warn}


def _rent_info() -> dict:
    try:
        from . import rent

        return {"enabled": bool(rent.enabled()), "live": bool(rent.live())}
    except Exception:  # noqa: BLE001
        return {"enabled": False, "live": False}
