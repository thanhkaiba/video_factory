"""Background worker: runs one video at a time through the pipeline.

Every stage writes its result into data/projects/<id>/ and is skipped when the
file already exists, so a failed or edited video resumes where it stopped.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import os
import shutil
import subprocess
import re
import threading
import time
import traceback
from pathlib import Path

from . import blockout, cast, config, costs, db, erase_note, figure_style, flowdraw, gates, languages, layout, learn, license, llm, outro, picbatch, preflight_steps, proc, redraws, reuse, rig, sets, steps, voicedesign
from .pipeline import book, fonts, images, music, render, script, subtitles, thumbnail, tts, vietsub, videocheck, youtube, sfx, facebook, visref
from .proc import media_duration, run

VOICE_LEAD = 0.15
SCENE_GAP = 0.35
_wake = threading.Event()
_cancel: set[int] = set()
# Clips the owner flags while they are still being made (the video page shows each clip as it is done): taken by the
# clip step and made again on the same machine (a rented GPU is still up then). _clips_open: videos in that step now;
# a flag that comes after it is over goes to the review of the finished video instead (the page keeps it).
_flag_lock = threading.Lock()
_clips_open: set[int] = set()
_clip_flags: dict[int, dict[int, str]] = {}
_clip_taken: dict[int, dict[int, str]] = {}   # flagged clips the step took and is making again (the page shows it)
_clip_watch: dict[int, float] = {}   # when the page last looked at a video's clips: the owner is watching them now


def _flags_file(vid: int) -> Path:
    return project_dir(vid) / "clip_flags.json"


def _save_flags(vid: int) -> None:
    """The flags waiting for the clip step, on disk (caller holds _flag_lock): a job that stops on an error lost every
    flag held only in memory (Tập 4, 2026-12-09) - the next run of the clip step takes them from here."""
    try:
        flags = _clip_flags.get(vid) or {}
        if flags:
            _flags_file(vid).write_text(json.dumps({str(k): v for k, v in flags.items()}, ensure_ascii=False), encoding="utf-8")
        else:
            _flags_file(vid).unlink(missing_ok=True)
    except OSError:
        pass


def _load_flags(vid: int) -> dict[int, str]:
    try:
        return {int(k): str(v) for k, v in json.loads(_flags_file(vid).read_text(encoding="utf-8")).items()}
    except (OSError, ValueError, AttributeError):
        return {}


def flag_clip(vid: int, i: int, note: str, off: bool = False) -> bool:
    """True = it will be made again in the clip step running now; False = that step is over (or not reached)."""
    with _flag_lock:
        if vid not in _clips_open:
            return False
        flags = _clip_flags.setdefault(vid, {})
        if off:
            flags.pop(i, None)
        else:
            flags[i] = note
        _save_flags(vid)
        return True


def clip_flags(vid: int) -> tuple[dict[int, str], dict[int, str]]:
    """(flags waiting for the clip step, flags it took and made / is making again)."""
    with _flag_lock:
        return dict(_clip_flags.get(vid, {})), dict(_clip_taken.get(vid, {}))


from . import fullspeed as _fullspeed  # noqa: E402

_fullspeed.install()   # (also for a video run outside the app: its FFmpeg and voices at full speed)
Cancelled = proc.Cancelled  # raised inside the worker when a video is cancelled or the queue is put on hold

_worker = {"ident": 0, "vid": 0}  # the video in its GPU steps (script to music) and its thread (0 = none)
# Videos past their GPU steps (rendering, checking, handing over to the upload): {video id: thread}. The next video starts
# its GPU steps meanwhile; at most one render at a time, and at most two videos at once.
_tails: dict[int, int] = {}
_on_peer: set[int] = set()   # tails whose render runs on another of the owner's machines (peerrender): this one is free
_render_lock = threading.Lock()


def _ident_of(vid: int) -> int:
    return _worker["ident"] if _worker["vid"] == vid else _tails.get(vid, 0)


def busy() -> list[int]:
    """Every video being worked on right now: the one in its GPU steps first, then the ones finishing."""
    return ([_worker["vid"]] if _worker["vid"] else []) + [v for v in list(_tails) if v != _worker["vid"]]


def gpu_done(vid: int) -> None:
    """Called by the pipeline once this video needs the GPU no more (pictures, voice, music all made): it goes on
    rendering in its own thread and the next video may start."""
    if config.get("overlap_jobs") is False or _worker["vid"] != vid:   # the machine's setting (on unless turned off)
        return
    _tails[vid] = _worker["ident"]
    _worker.update(vid=0, ident=0)
    _wake.set()
_stopping: dict[int, dict] = {}  # video id -> {"since", "wait"} while a cancel is taking effect


def _voice_peer(cfg: dict) -> str:
    """The other machine a channel's voice step runs on ("" = this one): a Vietsub film's words are read there too."""
    return str((cfg.get("where_peer") or {}).get("voice") or "") if (cfg.get("where") or {}).get("voice") == "peer" else ""


def _render_peer(machine: str, vmeta: dict, cfg: dict) -> str:
    """The machine that renders the video when it is another of the owner's: the render step's machine ("peer:<name>"),
    else the video's or the channel's render_peer (the owner, 2026-12-20: "đẩy sang 4090 dựng"); "" = this one."""
    from . import steps

    if steps.kind_of(machine) == "peer":
        name = machine.partition(":")[2]
    else:
        name = str((vmeta or {}).get("render_peer") or (cfg or {}).get("render_peer") or "")
    return "" if name in ("", "*", "local") else name


def project_dir(vid: int) -> Path:
    p = config.PROJECTS / str(vid)
    p.mkdir(parents=True, exist_ok=True)
    return p


def load_storyboard(vid: int) -> dict | None:
    f = project_dir(vid) / "storyboard.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


_sb_lock = threading.Lock()


def save_storyboard(vid: int, sb: dict) -> None:
    path = project_dir(vid) / "storyboard.json"
    tmp = path.with_suffix(".json.tmp")
    with _sb_lock:   # the voices are read beside the pictures (_voices_beside): two threads save the same storyboard
        for k in range(20):
            try:
                text = json.dumps(sb, ensure_ascii=False, indent=2)
                break
            except RuntimeError:   # the other thread changed it while it was written out: again
                if k == 19:
                    raise
                time.sleep(.05)
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)  # a reader (the API polls this file) never sees half of it


# a video's voices read in a thread of their own while its pictures are drawn: the voices go to ElevenLabs or this
# machine's CPU, the pictures to the GPUs, and the rented cards never wait for a voice (the owner, 2026-12-18: #129's
# 4090 and 5070 stood idle while 158 lines were read and paced)
_voices_bg: dict[int, dict] = {}


def _voices_beside(vid: int, cfg: dict, read, log) -> None:
    _join_voices(vid)
    box: dict = {}
    llm_ctx = dict(getattr(llm._ctx, "__dict__", {}))

    def go() -> None:
        llm._ctx.__dict__.update(llm_ctx)
        config.use_step(cfg, "voice")   # the voice step's place, in this thread only
        try:
            read()
        except BaseException as e:  # noqa: BLE001 - given to the video's thread where it waits for the voices
            box["error"] = e

    box["thread"] = threading.Thread(target=go, daemon=True, name=f"voices-{vid}")
    _voices_bg[vid] = box
    box["thread"].start()
    log("Giọng đọc chạy song song với bước vẽ ảnh: máy GPU không phải chờ.")


def _join_voices(vid: int, quiet: bool = False) -> None:
    """Wait for the voices read beside the pictures; their failure is the video's (not when it ends anyway: quiet)."""
    box = _voices_bg.get(vid)
    if not box:
        return
    box["thread"].join()
    _voices_bg.pop(vid, None)
    if "error" in box and not quiet:
        raise box["error"]


def clip_file(vid: int, i: int) -> Path:
    d = project_dir(vid) / "motion"
    d.mkdir(exist_ok=True)
    return d / f"{i:03d}.mp4"


# Wan invents what a picture leaves room for: on a wide or establishing shot, or a picture with nobody in it, people walk
# into the empty lanes, yards and doorways (Tập 3 of Rơm Vàng: 50 of 66 clips rejected, nearly all for strangers who
# came in). Those scenes keep their still with a camera move; a clip is made where people already fill the picture.
WAN_SKIP_SHOTS = ("wide", "establishing", "aerial")
HELPER_REST = 300   # s a helper that failed a picture is given none (draw_pipelined.draw_one)
HELPER_BLIP = 15    # s ... when it still answers: one request lost on the way


def motion_picks(scenes: list[dict], eligible: list[int], limit: int, existing: set[int]) -> list[int]:
    """Reuse paid clips. Spread the remaining budget over the story, favouring turns and acting."""
    if limit <= 0:
        return []
    if len(eligible) <= limit:
        return eligible
    chosen = [i for i in eligible if i in existing][:limit]
    candidates = [i for i in eligible if i not in existing]
    slots = limit - len(chosen)
    for k in range(slots):
        section = candidates[k*len(candidates)//slots:(k+1)*len(candidates)//slots]
        def rank(i):
            sc = scenes[i]
            return (sc.get("tension") == "peak", i < 3, sc.get("clip") == "lipsync",
                    bool(sc.get("silent") or sc.get("speakers")), -len(sc.get("layout") or []))
        chosen.append(max(section, key=rank))
    return sorted(chosen)


def wan_fits(sc: dict) -> bool:
    return bool(sc.get("cast")) and str(sc.get("shot") or "") not in WAN_SKIP_SHOTS


def fit_motion(vid: int, sb: dict, scenes: list[dict], todo: list[int], log) -> list[int]:
    """Before any clip is made: each clip's motion words read against its final picture, and rewritten for it when they
    name what the picture does not have (a redraw changes a picture after the director wrote its motion: Tập 4 scenes
    65 and 135 went to the GPU moving a lamp and a basket that were not there). The scenes rewritten."""
    from .threads import Pool as ThreadPoolExecutor

    def one(i: int):
        pic = scene_files(vid, i)[1]
        if not scenes[i].get("video_prompt") or not pic.exists():
            return i, True, "", ""
        try:
            return (i, *script.motion_fits(pic, scenes[i]))
        except llm.QuotaError:
            raise
        except Exception:  # noqa: BLE001 - not read: the clip check after it still looks
            return i, True, "", ""

    if not script.has_key():
        return []
    with ThreadPoolExecutor(max_workers=4, thread_name_prefix="motionfit") as pool:
        got = list(pool.map(one, todo))
    fixed = []
    for i, ok, wrong, new in got:
        if not ok:
            log(f"Cảnh {i + 1}: lời tả chuyển động không khớp ảnh ({wrong}) - viết lại: {new}")
            scenes[i]["video_prompt"] = new
            fixed.append(i)
    if fixed:
        save_storyboard(vid, sb)
    return fixed


def scene_files(vid: int, i: int) -> tuple[Path, Path]:
    p = project_dir(vid)
    (p / "audio").mkdir(exist_ok=True)
    (p / "images").mkdir(exist_ok=True)
    return p / "audio" / f"{i:03d}.wav", p / "images" / f"{i:03d}.png"


def _reuse_on(cfg: dict) -> bool:
    """The channel shares pictures between scenes (reuse.py) - not for the 3D ways (each scene its own start frame) nor
    a channel cut from its own footage."""
    return bool(cfg.get("picture_reuse") or _hold_on(cfg)) and not rig.on(cfg) and cfg.get("picture_source") != "footage"


def _hold_on(cfg: dict) -> bool:
    """The channel holds one picture through each passage with a few key moments (reuse.plan_chapters)."""
    return cfg.get("picture_hold") == "chapter"


def _reuse_sync(vid: int, scenes: list[dict], grp: dict[int, list[int]], log=None) -> int:
    """Each follower of `grp` ({master: followers}) cut from its master's picture where that picture is new, or the
    follower has none. A master with no picture yet: its followers wait (or are drawn the plain way by the stage's last
    pass). A follower cut again loses the clip made from its old picture. Returns how many were cut."""
    made = 0
    for m, fs in grp.items():
        src = scene_files(vid, m)[1]
        if not src.exists():
            continue
        for j in fs:
            if not 0 <= j < len(scenes):
                continue
            img = scene_files(vid, j)[1]
            if reuse.fresh(src, img):
                continue
            had = img.exists()
            try:
                reuse.cut(src, img, *reuse.view_of(scenes[j]))
            except Exception as e:  # noqa: BLE001 - left without a picture: drawn the plain way at the stage's end
                if log:
                    log(f"Cảnh {j + 1}: chưa cắt được khung từ ảnh gốc cảnh {m + 1} ({str(e)[:120]}).")
                continue
            if had:
                clip_file(vid, j).unlink(missing_ok=True)
            made += 1
    return made


def alt_file(vid: int, i: int) -> Path:
    """A scene's second picture (another camera position on the same moment), when the edit's rhythm asked for one."""
    return project_dir(vid) / "images" / f"{i:03d}_b.png"


def alt_ready(vid: int, i: int, sc: dict) -> bool:
    """The second picture is there AND was drawn for this scene's current second prompt (a script written again, a
    scene edited: the old picture must not be shown for other words)."""
    f = alt_file(vid, i)
    try:
        return bool(sc.get("alt_prompt")) and f.exists() and f.with_suffix(".key").read_text(encoding="utf-8") == hashlib.sha1(sc["alt_prompt"].encode()).hexdigest()
    except OSError:
        return False


PEAK_MOVES = {"pan_left": "push_tl", "pan_right": "push_tr", "pan_up": "push_tr", "pan_down": "push_bl", "drift_diag": "push_br", "zoom_out": "zoom_in"}


def paced_motion(sc: dict) -> str:
    """The camera move by how tense the scene is: at a peak the camera closes in (a glide becomes a push toward a
    corner), in a calm scene it never punches."""
    m = sc.get("motion", "zoom_in")
    if sc.get("tension") == "peak":
        return PEAK_MOVES.get(m, m)
    if sc.get("tension") == "calm" and m == "punch_in":
        return "zoom_out"
    return m


def asks_refs(cfg: dict) -> bool:
    """Does a video of this channel stop before its pictures to ask the owner for reference images? Never on a channel
    that publishes by itself: nobody is there to answer, and a night's video waited four hours for a click."""
    return bool(cfg.get("ask_refs")) and not cfg.get("auto_publish")


def enqueue(vid: int) -> None:
    _cancel.discard(vid)
    # a video with work done keeps its stage and progress: under way, it goes before the videos not begun (db.next_queued).
    # 2026-12-18: #129 stopped at its pictures stop for a fix and run again came back as new, and a Vietsub video took its turn
    begun = load_storyboard(vid) is not None
    db.update_video(vid, status="queued", error="", **({} if begun else {"stage": "", "progress": 0}))
    if _held.get("vid") == vid:
        _held.update(vid=0, until=0.0)
    _wake.set()


# the turn of a video the owner (or a fix) stopped while it was under way is kept for it a little: stopped to change
# something and run again, it must not find another video in its place (#129 twice on 2026-12-18)
HOLD_TURN_S = 180
_held = {"vid": 0, "until": 0.0}


def _turn_held() -> bool:
    """True while the worker keeps its turn for a video stopped a moment ago (not yet run again)."""
    if not _held["vid"] or _held["until"] <= time.time():
        return False
    v = db.get_video(_held["vid"]) or {}
    if v.get("status") != "cancelled":   # run again (it takes its turn now) or deleted
        _held.update(vid=0, until=0.0)
        return False
    return True


def cancel(vid: int) -> None:
    _cancel.add(vid)
    v = db.get_video(vid)
    # a video stopped for the owner (script, reference pictures, final check) or not started is cancelled at once:
    # nothing runs that could be interrupted, and leaving it waiting kept it on the portal as if nothing happened
    if v and v["status"] in ("queued", "script_review", "refs", "music", "gate", "review", "error"):
        db.update_video(vid, status="cancelled")
        gates.reset(vid)
    elif vid in busy():
        _interrupt(vid)


def _interrupt(vid: int) -> None:
    """Stop the step the worker is in right now: the program it waits for (AI CLI, voice engine, FFmpeg)
    is killed, so the stop takes a few seconds. Only a request to a web API cannot be cut short - then
    the worker stops as soon as that request answers."""
    killed = proc.abort(_ident_of(vid))
    _stopping[vid] = {"since": time.time(), "wait": 8 if killed else 45}


def stopping(vid: int) -> dict | None:
    """{"since", "wait"} while this video is being stopped (for the countdown on screen)."""
    return _stopping.get(vid) if vid in busy() else None


def _lent_now() -> bool:
    from . import peers

    return bool(peers.lent())


def working() -> int:
    """A video being worked on (0 = none): the one in its GPU steps, else one finishing its render."""
    b = busy()
    return b[0] if b else 0


def hold(reason: str = "", keep: bool = True) -> None:
    """Pause the queue by hand (to update the app, to free the machine): the video being made stops at
    once and goes back to the queue with everything finished so far kept; nothing new starts until resume.
    `keep`: the pause outlives a restart (a pause by hand). The update's own pause does not: the queue carries on by
    itself in the new version (kept, it left the 4090's queue paused from the 14:17 update of 2026-12-10 on, under
    "Đang cập nhật chương trình", until someone pressed Chạy tiếp)."""
    _pause.update(until=time.time() + 10 * 365 * 86400, reason=reason or "Bạn đã tạm dừng hàng đợi.", known=False, manual=True, quota=False)
    if not keep:
        HOLD.unlink(missing_ok=True)
    else:
        try:   # kept over a restart: a queue paused by hand does not start by itself when the app comes back
            HOLD.write_text(json.dumps({"reason": _pause["reason"], "at": time.time()}, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    for v in busy():
        _interrupt(v)


def _check(vid: int) -> None:
    if vid in _cancel:
        raise Cancelled()
    proc.check()


def ref_images(vid: int, kind: str = "refs") -> list[Path]:
    """Pictures the owner attached: kind "refs" (look of the images) or "feedback" (for a script rewrite)."""
    d = project_dir(vid) / kind
    return sorted(p for p in d.glob("*.png")) if d.is_dir() else []


BODY_WORDS = "every person drawn whole with natural anatomy: a clear well-shaped face, two arms, two hands, two legs, a relaxed natural pose"
_PEOPLE = re.compile(r"\b(man|men|woman|women|person|people|boy|girl|child|children|kid|mother|father|elder|villager|farmer|"
                     r"lady|gentleman|grandmother|grandfather|wife|husband|son|daughter|soldier|monk|crowd|figure|she|he|they)\b", re.I)


_BODY = re.compile(r"\b(people|person|persons|human|figures?|faces?|facial|hands?(?!-)|fingers?|thumbs?|wrists?|arms?|forearms?|limbs?|legs?|"
                   r"feet|foot|anatomy|proportions|expressions?|expressive|characters?|eyes|nobody|anyone|someone|no one)\b", re.I)
_BODY_SIZE = re.compile(r",?\s*(?:about\s+)?as (thick|long|wide|big|tall|high) as (?:an?|one'?s?|a man'?s?) (wrist|arm|forearm|thumb|finger|hand|leg|man|child|person)\b", re.I)


def _no_bodies(text: str) -> str:
    """A text for a picture with nobody in it (a place, an object): every clause naming people or bodies taken out,
    since the drawing models draw what is named, "no hands" and "softly blurred behind the people" included - a stake
    "as thick as a wrist" was drawn held in a hand twice (2026-12-06). Sizes said by a body part become plain sizes."""
    text = _BODY_SIZE.sub(lambda m: {"thick": ", about 5 cm thick", "wide": ", about 10 cm wide"}.get(m.group(1).lower(), ""), text or "")
    keep = [c for c in re.split(r"(?<=[,.;])\s+", text) if not _BODY.search(c)]
    return " ".join(keep).strip(" ,;")


# a scene the director wrote in full (its place, its hour, its period things in its own words): nothing is added after
# it. The place's general look and the story's period look said after such a scene fight it - a police corridor took
# "a four-storey concrete building, a parking strip with a Dacia, linden trees" and opened onto the street, a tanker at
# its pier took "its berth empty", every courtroom took the period look's "apartment blocks, CRT monitors, Dacia cars"
# (RO and JP, 2026-12-19: 34 of 37 pictures rejected)
OWN_WORDS = 35


def written_in_full(prompt: str) -> bool:
    return len(images.positive(prompt or "").split()) >= OWN_WORDS


def _graphic_key(graphic: dict) -> str:
    """What a map or chart still is drawn from: its spec and the code that draws stills (motion.still_rev)."""
    import hashlib

    from .pipeline import motion, papermap

    look = papermap.rev() if graphic.get("look") == "paper" else ""
    return hashlib.sha256((json.dumps(graphic, sort_keys=True, ensure_ascii=False) + motion.still_rev() + look).encode()).hexdigest()[:16]


def _map_look(vid: int, scenes: list[dict]) -> bool:
    """The video's maps and charts told which look they wear (the channel's `map_look`). True for paper."""
    from .pipeline import papermap

    cfg = (db.get_channel((db.get_video(vid) or {}).get("channel_id")) or {}).get("config") or {}
    paper = cfg.get("map_look") == "paper"
    papermap.mark(scenes, paper, cfg.get("language") or "vi")
    return paper


def stale_graphics(vid: int, scenes: list[dict], log) -> list[int]:
    """The map and chart stills drawn by older code or from an older spec, set aside so they are drawn again (#133,
    2026-12-20: the map framing was fixed, but the stills drawn the day before went into the new video unchanged).
    A still with no key yet (drawn before keys existed) takes the current key: nothing is redrawn for it."""
    _map_look(vid, scenes)
    out = []
    for i, sc in enumerate(scenes):
        if not sc.get("graphic"):
            continue
        png = scene_files(vid, i)[1]
        if not png.exists():
            continue
        kf = png.with_suffix(".gkey")
        key = _graphic_key(sc["graphic"])
        old = kf.read_text(encoding="ascii").strip() if kf.exists() else ""
        if not old:
            kf.write_text(key, encoding="ascii")
        elif old != key:
            aside = png.parent / "_stale_graphics"
            aside.mkdir(exist_ok=True)
            png.replace(aside / png.name)
            kf.unlink(missing_ok=True)
            out.append(i)
    if out:
        log(f"Bản đồ/biểu đồ: {len(out)} ảnh vẽ bằng mã cũ, vẽ lại: cảnh {', '.join(str(i + 1) for i in out[:20])}.")
    return out


def graphics_here(vid: int, scenes: list[dict], idx: list[int], w: int, h: int, lang: str, log) -> None:
    """The maps and charts of these scenes drawn by code on this machine: the maps in a few renders (geomap.py), the
    rest one by one. A failure leaves the scene without its picture (it is said, never raised: the GPU's part goes on)."""
    from .pipeline import motion

    _map_look(vid, scenes)
    try:
        maps = [i for i in idx if scenes[i]["graphic"].get("kind") == "map_route_full"]
        if maps:
            from .pipeline import geomap

            try:
                if geomap.ready():
                    geomap.stills([scenes[i]["graphic"] for i in maps], [scene_files(vid, i)[1] for i in maps], w, h, lang,
                                  project_dir(vid) / "motion" / "geostills", log)
            except Exception as e:  # noqa: BLE001 - one by one below
                log(f"Bản đồ: chưa dựng cả loạt được ({str(e)[:160]}).")
        for i in idx:
            if not scene_files(vid, i)[1].exists():
                motion.render_still_preview(scenes[i]["graphic"], scene_files(vid, i)[1], w, h, lang, log)
        for i in idx:
            if scene_files(vid, i)[1].exists():
                scene_files(vid, i)[1].with_suffix(".gkey").write_text(_graphic_key(scenes[i]["graphic"]), encoding="ascii")
        if idx:
            log(f"Bản đồ/biểu đồ: dựng xong {sum(scene_files(vid, i)[1].exists() for i in idx)}/{len(idx)} trên máy này.")
    except Exception as e:  # noqa: BLE001
        log(f"Bản đồ/biểu đồ: lỗi khi dựng ({str(e)[:160]}).")


def _full_prompt(cfg: dict, prompt: str, sb: dict | None = None, place_look: str = "", era: bool = True, people: bool = True,
                 named: bool = False, body: bool = True, compiled: bool = False, hour: str | None = None,
                 own_words: bool = False) -> str:
    """The channel's art style FIRST, then the picture, the owner's reference look and the period look.

    The style leads because image models weigh the start of a prompt most and cut a long one off at the
    end (FLUX reads about 256 tokens): with the style last, a long scene plus a period look pushed it out
    and a stylized 3D channel came out photographic. The period look goes last: each scene already names
    its own period objects, so losing its tail costs little."""
    sb = sb or {}
    # a scene in a place of its own (the enemy's capital, another country) takes that place's look instead of the
    # story's general one, which would carry one country's land and houses into every picture
    # What the channel's picture checks taught (learn.py): said positively, right after the scene, for a scene whose
    # prompt shows such a place - the only way to keep the fault out, since a negative prompt does nothing at CFG 1.
    # Also in a place's own reference picture (era=False): every scene there copies it, so a wall clock left in it was
    # in every scene of video #81's granary yard on its redraw.
    taught = learn.fixes(sb, prompt, place_look)
    # bodies said right after the scene, in positive words (a negative prompt does nothing at CFG 1): the owner's most
    # common rejection is a face, a hand or a leg drawn wrong
    # (`named`: the words name the people of a staged scene by name only - "Thảo stands", no "woman" in them)
    # (`body` False: a face close-up or a hands view - "two arms, two hands, two legs" put a floating hand into a
    # head-and-shoulders picture of Knut, #129 scene 248)
    shows = people and (named or bool(_PEOPLE.search(images.positive(prompt or ""))))   # "No people." names nobody
    # a channel that draws its people as silhouettes or painted (figure_style.py; owner, 2026-12-19): its own words for
    # them in every picture with people (a close spec frame too), right after the style where the model weighs words
    # most, in place of BODY_WORDS' "clear well-shaped face, two hands"
    figure = figure_style.people(cfg) if shows else ""
    body = "" if figure else (BODY_WORDS if body and shows else "")
    # the style's light and words said after the scene come from data/rules/prompt.json, read live (rules.py): a night
    # room drawn as bright day by the style's "natural light" is mended there, mid-run, without a restart
    from . import rules

    # (`hour`: a spec scene's own hour - the night rules go by it, not by a "candle" somewhere in the words)
    # (`own_words`: the scene is written in full - see OWN_WORDS - so neither look is said after it)
    after = "" if own_words else (place_look or (sb.get("period_look") if era else ""))
    parts = [rules.style_for(cfg.get("style_prompt") or "", prompt, hour), figure_style.look(cfg), figure, prompt, body, rules.after_scene(prompt, hour),
             sb.get("ref_style"), taught, after]
    if not people:   # a place or an object alone: nothing that names a body (see _no_bodies)
        # (`compiled`: a spec's words, checked and positive - its "tower foot" and "clock face" are things and stay)
        parts = [p if compiled and k == 3 else _no_bodies(str(p)) if p else p for k, p in enumerate(parts)]
        # and its stillness said in words that name no one: Tập 4 scene 121 (the back garden, the pen, the ducks, no
        # cast) got two girls standing among the greens
        parts.insert(4, "The place is deserted and still, empty and quiet, only the animals and things named here in it")
    return ". ".join(p.strip().rstrip(". ") for p in parts if p and str(p).strip())


def set_brief(ch: dict, cfg: dict, sb: dict, sc: dict, size: tuple[int, int], boxes: bool, note: str = "") -> tuple[str, list]:
    """_set_brief, then data/rules/hooks.py's brief() (read live: rules.py), which may mend the prompt and the refs."""
    from . import rules

    prompt, refs = _set_brief(ch, cfg, sb, sc, size, boxes, note)
    got = rules.hook("brief", (prompt, refs), prompt, list(refs), sc, sb)
    return (str(got[0]), list(got[1])) if isinstance(got, (tuple, list)) and len(got) == 2 else (prompt, refs)


def _set_brief(ch: dict, cfg: dict, sb: dict, sc: dict, size: tuple[int, int], boxes: bool, note: str = "") -> tuple[str, list]:
    """One scene's whole prompt and its reference pictures [(what, file)] when the episode is drawn from approved sets.
    Module-level so the rehearsal on this PC (dryrun.py) builds exactly what the drawing gets."""
    # a scene the director wrote a spec for (scenespec.py): one truth, compiled by code - no boxes, no blocking words
    if sc.get("spec"):
        from . import scenespec

        return scenespec.brief(ch, cfg, sb, sc, _full_prompt, note)
    # a picture with nobody in it (an object, a place): no words about bodies at all, the style's included
    anyone = bool(sc.get("cast")) or bool(_PEOPLE.search(images.positive(sets.words(sc))))
    # the place as the story has left it (a pulled-down pen not named), none for an insert; an insert's words without
    # the people around it (sets.drawn_words)
    here = sets.place_look(sb, sc)
    # (without the clauses of what is NOT there: at CFG 1 the model draws what "no" names - #129's "no cap" drew a cap.
    # The picture check still reads them: sets.drawn_words)
    own = sets.without_negatives(images.positive(sets.drawn_words(sc, sb)))
    prompt = _full_prompt(cfg, own + (f" {note}" if note else ""), sb, place_look=here, people=anyone)
    if boxes:   # FLUX 3 Klein: the director's blocking as the model's own layout boxes, each person with their face
        got, head, table = sets.scene_boxes(ch, sb, sc, size)
        if table:
            # the words written from that same blocking (sets.reword): one truth for the model
            said = sets.drawn_words(sc, sb)
            named = bool(sc.get("layout")) and said != sc["image_prompt"]
            said = sets.without_negatives(images.positive(said))
            prompt = _full_prompt(cfg, said + (f" {note}" if note else ""), sb, place_look=here, people=anyone, named=named)
            return f"{head} {prompt} {table}", got
    got, lead = sets.scene_refs(ch, sb, sc, size)
    return (f"{lead} {prompt}" if lead else prompt), got


def _negative(cfg: dict, sb: dict | None = None) -> str:
    """The channel's negative prompt plus what would be out of period for this story and what the channel's picture
    checks taught (backends that take one)."""
    parts = [str(cfg.get("negative_prompt") or "").strip(" ,"), *((sb or {}).get("anachronisms") or []), *learn.avoids(sb)]
    return ", ".join(dict.fromkeys(p for p in parts if p))


def part_title(title: str, part: int) -> str:
    """'Name (Phần 2) | Chuyện Làng Quê': the part's number at the end of the name, before a ' | series' tail."""
    title = re.sub(r"\s*\(Phần \d+\)", "", str(title or "")).strip()
    name, bar, tail = title.partition(" | ")
    return f"{name} (Phần {part})" + (f" | {tail}" if bar else "")


def _start_serial(ch: dict, vid: int, v: dict, sb: dict, research_text: str, log) -> dict:
    """The director told this story over several videos: this one is part 1, and parts 2..n go in the queue now, each
    with the whole plan, written in turn after the part before (so it carries that part's facts), and each waiting
    for the owner to approve its script before the GPU is spent on it."""
    plan = list(sb["parts"])
    n, key = len(plan), f"v{vid}"
    v["meta"] = {**db.get_video(vid)["meta"], "serial": key, "part": 1, "parts": n, "serial_plan": plan}
    db.update_video(vid, meta=v["meta"])
    whole = "\n".join(f"Part {k}: {x}" for k, x in enumerate(plan, 1))
    base = re.sub(r"\s*\(Phần \d+\)\s*$", "", v["topic"] or sb.get("title") or "").strip()
    made = []
    for k in range(2, n + 1):
        nid = db.create_video(ch["id"], f"{base} (Phần {k})", v.get("notes") or "")
        db.update_video(nid, meta={"serial": key, "part": k, "parts": n, "serial_plan": plan, "review_script": True})
        brief = (f"SERIAL: this video is part {k} of {n} of one story told over {n} videos. The whole story, part by part:\n"
                 f"{whole}\n\nWrite ONLY part {k}. It picks up where part {k - 1} ended (what the earlier parts set up is in "
                 "THE STORY SO FAR), is a whole episode of its own that a new viewer can follow (a few words recall what "
                 "matters, never a recap), and "
                 + ("resolves everything." if k == n else "ends on a question that makes the viewer want the next part."))
        if research_text.strip():
            brief += "\n\nTHE STORY'S PREMISE (planned for part 1):\n" + research_text.strip()
        (project_dir(nid) / "research.txt").write_text(brief, encoding="utf-8")
        made.append(nid)
    log(f"Đạo diễn kể câu chuyện này trong {n} video: video này là Phần 1; Phần 2–{n} đã vào hàng đợi "
        f"(video {', '.join(map(str, made))}), mỗi phần viết kịch bản xong sẽ chờ bạn duyệt.")
    db.notify(vid, "review", f"Câu chuyện được chia {n} phần: Phần 2–{n} đã vào hàng đợi, chờ duyệt kịch bản")
    return {**ch, "serial": key}


def _with_length(ch: dict, sb: dict) -> tuple[dict, dict]:
    """A channel that gives a range of minutes (duration_min..duration_max): the length the writer chose for this
    video (sb["minutes"]) is its length from then on - the review, the fit and the estimates go by it."""
    minutes = int(sb.get("minutes") or 0)
    if not minutes or minutes == int(ch["config"].get("duration_min") or 0):
        return ch, ch["config"]
    ch = {**ch, "config": {**ch["config"], "duration_min": minutes}}
    return ch, ch["config"]


def episode_number(ch: dict, vid: int, v: dict) -> int:
    """The video's number in its series: the book plan's episode, else the one given before, else the next one
    after the channel's numbered videos (or its place among the channel's videos). Kept in v["meta"]."""
    number = int(v["meta"].get("episode") or 0)
    if not number:
        others = [x for x in db.list_videos(ch["id"]) if x["id"] != vid]
        nums = [int(x["meta"].get("episode") or 0) for x in others]
        number = max(nums) + 1 if any(nums) else 1 + sum(1 for x in others if x["id"] < vid)
        v["meta"] = {**v["meta"], "episode": number}
    return number


def number_titles(ch: dict, vid: int, v: dict, sb: dict) -> None:
    """Put the episode / chapter number in front of the title and of every alternative the owner can pick."""
    cfg = ch["config"]
    number = episode_number(ch, vid, v)
    series = (book.get_plan(ch["id"]) or {}).get("title", "") if cfg.get("content_type") == "book" else ""
    sb["title"] = script.numbered_title(cfg, sb.get("title") or v.get("topic") or "", number, series)
    sb["title_options"] = [t for t in dict.fromkeys(script.numbered_title(cfg, t, number, series) for t in sb.get("title_options") or [] if t) if t != sb["title"]]


def _recheck_pictures(vid: int, sb: dict, log) -> None:
    """A video being restyled: its pictures are kept where they still hold. A scene whose prompt changed is drawn again;
    the others are looked at on contact sheets against the period rules (the wrong culture's arms or dress, the wrong
    era, the wrong people) and only the ones that fail are drawn again. The voice, music and sounds are untouched."""
    scenes, before = sb["scenes"], sb.pop("_prompts_before", None) or {}
    files = [scene_files(vid, i)[1] for i in range(len(scenes))]
    redo = {i for i, sc in enumerate(scenes) if files[i].exists() and before.get(str(i)) not in (None, sc["image_prompt"])}
    keep = [i for i in range(len(scenes)) if files[i].exists() and i not in redo]
    flagged: dict[int, str] = {}
    if keep and script.has_key():
        period = script.period_note(sb)
        sheets_dir = project_dir(vid) / "sheets"
        for start in range(0, len(keep), 40):   # small groups: a weapon's guard has to be visible on the tile
            part = keep[start:start + 40]
            sheets = images.contact_sheets([files[i] for i in part], sheets_dir / f"recheck_{start}", cols=5, rows=4, tile_w=420)
            try:
                bad = script.critique_sheets(sheets, [scenes[i] for i in part], sb.get("cast") or [], limit=len(part), period=period)
            except script.ScriptError as e:
                log(f"Bỏ qua soát ảnh nhóm {start}: {e}")
                continue
            for k, problem in bad:
                if 0 <= k < len(part):
                    flagged[part[k]] = problem
    for i in sorted(redo | set(flagged)):
        files[i].unlink(missing_ok=True)
    sb["continuity_checked"] = False
    log(f"Soát lại ảnh cũ: vẽ lại {len(redo)} cảnh có mô tả mới và {len(flagged)} cảnh không đạt (" +
        "; ".join(f"cảnh {i + 1}: {p}" for i, p in list(flagged.items())[:4]) + f"), giữ {len(keep) - len(flagged)} ảnh đạt.")


# what the video's row shows while each step after the draft runs ("review" says its own rounds, script._step)
FINISH_SAY = {"fit": "cắt gọn độ dài", "facts": "kiểm chứng với tư liệu", "distinct": "kiểm trùng với các tập trước",
              "direct": "đạo diễn chọn hình ảnh", "reframe": "khuôn lại hình", "period": "chỉnh hình theo thời đại",
              "visref": "tra cứu hình ảnh thời đó", "shots": "duyệt kế hoạch góc máy", "market": "viết tiêu đề và ảnh bìa",
              "hook": "kiểm câu mở đầu", "marks": "đánh dấu thời gian, địa điểm", "rhythm": "lên nhịp dựng",
              "explainer": "dựng bản đồ & biểu đồ dữ liệu", "crime": "dựng bảng điều tra & đồ hoạ vụ án", "storygfx": "dựng tài liệu, mốc thời gian", "recheck": "soát lại ảnh cũ", "sets": "đạo diễn chọn bộ ảnh mẫu"}


def graphics_on(cfg: dict) -> bool:
    """The channel draws full-screen graphics by code (motion.py): maps and charts, or the true-crime case graphics."""
    return bool(cfg.get("explainer_graphics") or cfg.get("crime_graphics"))


STORY_KINDS = ("case_doc", "case_timeline", "case_testimony")


def _story_gfx(cfg: dict) -> bool:
    """An explainer channel's documents, dates and two-source cards (casegfx.py), after its maps and charts."""
    return bool(cfg.get("explainer_graphics") and cfg.get("story_graphics") and cfg.get("format") != "short")


def _owed_new_steps(cfg: dict, sb: dict) -> list[str]:
    """Script steps a finished script never had because they came after it was written: owed now. #133 (2026-12-19)
    was written before the map and data step was put in the app, so its explainer channel would have drawn 251 AI
    pictures and no map."""
    owed = []
    if cfg.get("explainer_graphics") and cfg.get("format") != "short" and not sb.get("explainer_planned") \
            and not any(sc.get("graphic") for sc in sb.get("scenes") or []) and len(sb.get("scenes") or []) >= 4:
        owed.append("explainer")
    if cfg.get("crime_graphics") and cfg.get("format") != "short" and not sb.get("crime_planned") and len(sb.get("scenes") or []) >= 6:
        owed.append("crime")
    if _story_gfx(cfg) and not sb.get("storygfx_planned") and len(sb.get("scenes") or []) >= 6:
        owed.append("storygfx")
    # the date and place on screen, turned on after the script was written (owner, 2026-12-19: RO/PL true crime)
    if cfg.get("history_marks") and not sb.get("marks_planned") and not any(sc.get("mark") for sc in sb.get("scenes") or []) \
            and len(sb.get("scenes") or []) >= 4:
        owed.append("marks")
    return owed


def _own_saved(vid: int) -> list[str]:
    """What this video saved into its channel's facts and devices (meta bible_saved): replaced, not added to, when its
    direction runs again, and never shown to its own writer or reviewer as an earlier episode's (cast.not_own)."""
    return list(((db.get_video(vid) or {}).get("meta") or {}).get("bible_saved") or [])


def _own_add(vid: int, ch: dict, new: list[str]) -> None:
    v = db.get_video(vid) or {}
    meta = dict(v.get("meta") or {})
    kept = [x for x in meta.get("bible_saved") or [] if x in cast.facts(ch["id"]) or x in cast.devices(ch["id"])]
    meta["bible_saved"] = list(dict.fromkeys([*kept, *new]))
    db.update_video(vid, meta=meta)
    ch["_own"] = meta["bible_saved"]


def _finish_script(ch: dict, sb: dict, vid: int, v: dict, log, research_text: str) -> None:
    """The steps a fresh draft still owes: fit to length (book adaptations), AI review, art direction,
    packaging. sb["_todo"] lists the ones not done yet and is saved after each, so a run interrupted by
    an empty quota or a restart picks up exactly where it stopped. A step that fails for any other
    reason is skipped for good (the script must never be lost over an optional step); out of quota is
    re-raised, which sends the video back to the queue with the step still owed."""
    cfg = ch["config"]

    def step(name: str, wanted: bool, fn, skipped: str) -> None:
        if name not in (sb.get("_todo") or []):
            return
        if wanted and script.has_key():
            # the video's row says which of these it is on: it kept "AI đang chấm" through all of them (owner, 2026-12-09)
            if name in FINISH_SAY:
                db.update_video(vid, step=f"Kịch bản: {FINISH_SAY[name]}")
            try:
                fn()
            except (Cancelled, llm.QuotaError):
                raise
            except script.LowScore:   # under the channel's minimum: the video stops here, the review still owed
                save_storyboard(vid, sb)   # what the writer fixed so far is kept for the next try
                raise
            except Exception as e:
                if name == "review" and cfg.get("content_type") in script.STORY_KINDS:
                    sb["review"] = {"passed": False, "summary": f"Chưa thể kiểm tra kịch bản: {e}", "issues": []}
                log(f"{skipped}: {e}")
        sb["_todo"] = [x for x in sb["_todo"] if x != name]
        save_storyboard(vid, sb)


    # a script whose direction never came out (the art director's answer was cut off, so the step was skipped: no fixed
    # looks, no acting for the voice, no sounds) owes it again, while its other script steps are still open
    if sb.get("_todo") and "direct" not in sb["_todo"] and "setting" not in sb and len(sb.get("scenes") or []) > script.DIRECT_BATCH:
        sb["_todo"] = ["direct", "visref", *[x for x in sb["_todo"] if x != "visref"]]

    def fit():
        sb.update(script.fit_length(ch, sb, log, research_text))

    def direct():
        script.direct_images(ch, sb, log, known_cast=cast.load(ch.get("id")))
        cast.merge(ch.get("id"), sb.get("cast") or [])
        if ch.get("id") and sb.get("facts"):  # what this episode established, for the episodes after it, marked with its episode
            m = re.search(r"Tập\s*(\d+)", f"{sb.get('title') or ''} {v.get('title') or ''} {v.get('topic') or ''}", re.I)
            ep = (v.get("meta") or {}).get("episode") or (m.group(1) if m else "")
            if not ep:   # a series without "Tập N" in its titles still counts its episodes (the facts say which one)
                ep = episode_number(ch, vid, v)
                db.update_video(vid, meta={**db.get_video(vid)["meta"], "episode": ep})
            # a serial's facts and machinery are marked with it: its later parts carry them on, other episodes avoid them
            tag = cast.serial_tag(ch.get("serial", "")) + (f"Tập {ep}: " if ep else f"Video {vid}: ")
            new = [tag + str(x).strip() for x in sb["facts"]]
            cast.save_facts(ch["id"], [x for x in cast.facts(ch["id"]) if x not in _own_saved(vid)] + new)
            _own_add(vid, ch, new)
        if ch.get("id") and sb.get("devices"):   # the machinery this episode used: the next episodes are told not to use it again
            new = [cast.serial_tag(ch.get("serial", "")) + str(x).strip() for x in sb["devices"]]
            cast.save_devices(ch["id"], [x for x in cast.devices(ch["id"]) if x not in _own_saved(vid)] + new)
            _own_add(vid, ch, new)

    step("review", bool(cfg.get("ai_review", True)), lambda: script.review_loop(ch, sb, v["topic"], log, research_text), "Bỏ qua bước AI duyệt kịch bản")
    step("fit", cfg.get("content_type") == "book", fit, "Bỏ qua bước cắt gọn độ dài")  # after the review: its fixes tend to add words
    # a story about real events, checked claim by claim against its research before any voice is read
    step("facts", cfg.get("content_type") not in script.STORY_KINDS and len(research_text or "") >= 400 and cfg.get("fact_check", True) is not False,
         lambda: script.verify_facts(ch, sb, research_text, log), "Bỏ qua bước kiểm chứng với tư liệu")

    def distinct():
        earlier = []
        for x in sorted(db.list_videos(ch.get("id")), key=lambda x: -x["id"]):
            if x["id"] == vid or x["status"] not in ("published", "scheduled", "review", "done"):
                continue
            old = load_storyboard(x["id"]) or {}
            names = list(dict.fromkeys(script.chapter_name(sc.get("chapter") or "") for sc in old.get("scenes") or [] if sc.get("chapter")))
            first = " ".join((sc.get("narration") or "") for sc in (old.get("scenes") or [])[:3])[:300]
            earlier.append({"title": x.get("title") or old.get("title") or "", "outline": f"opens: {first} | chapters: {' / '.join(names)[:400]}"})
            if len(earlier) >= 8:
                break
        verdict = script.distinct_check(ch, sb, earlier, log)
        if verdict and verdict.get("templated"):
            db.notify(vid, "warn", f"Video này giống khuôn video trước của kênh: {str(verdict.get('why') or '')[:160]}")
    step("distinct", bool(ch.get("id")), distinct, "Bỏ qua bước kiểm trùng khuôn")
    step("direct", True, direct, "Bỏ qua bước đạo diễn hình ảnh")
    # a story in another time: the arms, dress and land of that time looked up, with real pictures to draw from
    # a video already made, its pictures brought up to the period rules (only the image prompts change): see "restyle"
    # a video made again in the channel's new look (the "rebuild" action): every scene framed again, each one a clip
    step("reframe", True, lambda: script.reframe_all(ch, sb, log), "Bỏ qua bước khuôn lại hình")
    step("period", bool(sb.get("period_look")), lambda: script.period_pass(ch, sb, log), "Bỏ qua bước chỉnh mô tả ảnh theo thời đại")
    step("visref", visref.needed(sb), lambda: visref.research(sb, log), "Bỏ qua bước tra cứu hình ảnh thời đó")
    # the shot plan checked before anything is drawn: the scenes that break it are framed again
    step("shots", True, lambda: script.revise_shots(ch, sb, log), "Bỏ qua bước duyệt kế hoạch góc máy")
    step("market", bool(cfg.get("marketing", True)), lambda: script.market(ch, sb, log), "Bỏ qua bước marketing (tiêu đề, thumbnail)")
    step("hook", bool(cfg.get("marketing", True)), lambda: script.keep_promise(ch, sb, log), "Bỏ qua bước kiểm câu mở đầu")   # the first minute keeps the title's promise
    def marks():
        script.history_marks(ch, sb, log)
        sb["marks_planned"] = True   # (marked, even when no scene moved in time or place: not owed again)
    step("marks", bool(cfg.get("history_marks")), marks, "Bỏ qua bước đánh dấu thời gian và địa điểm")
    # the edit's rhythm, planned from the whole story: how tense each scene is, a second camera position at the peaks,
    # the facts worth reading on screen, the journeys worth a map (long videos; a channel setting)
    step("rhythm", cfg.get("edit_rhythm", True) is not False and cfg.get("format") != "short", lambda: script.rhythm_pass(ch, sb, log), "Bỏ qua bước lên nhịp dựng")
    def explainer():
        script.explainer_pass(ch, sb, research_text, log)
        sb["explainer_planned"] = True   # (planned, even when no scene got a graphic: not owed again)
    step("explainer", bool(cfg.get("explainer_graphics")) and cfg.get("format") != "short", explainer, "Bỏ qua bước lên đồ hoạ bản đồ & dữ liệu")
    def crime():
        script.crime_pass(ch, sb, log)
        sb["crime_planned"] = True
    step("crime", bool(cfg.get("crime_graphics")) and cfg.get("format") != "short", crime, "Bỏ qua bước dựng bảng điều tra")
    def storygfx():
        script.crime_pass(ch, sb, log, kinds=STORY_KINDS)
        sb["storygfx_planned"] = True
    step("storygfx", _story_gfx(cfg), storygfx, "Bỏ qua bước dựng tài liệu và mốc thời gian")
    step("recheck", True, lambda: _recheck_pictures(vid, sb, log), "Bỏ qua bước soát lại ảnh cũ")   # a history channel: when and where, on screen
    # the owner's review stops (gates.py): the director's looks, places, objects and shot choices are made here with the
    # script, never on a rented machine waiting for them (the owner, 2026-12-06)
    step("sets", gates.on(cfg), lambda: _sets_ready(ch, sb, vid, log), "Bỏ qua bước đạo diễn chọn bộ ảnh mẫu")
    sb.pop("_todo", None)
    save_storyboard(vid, sb)


# --- time-left estimate ----------------------------------------------------------
STAGES = ["research", "script", "voice", "images", "clips", "thumbnail", "sound", "render"]
# Seconds (fixed, per scene) used until this machine has its own history. Rough on purpose.
_DEFAULT_PACE = {"research": (60, 0), "script": (150, 4), "voice": (10, 5), "images": (10, 14), "clips": (0, 90), "thumbnail": (45, 0), "sound": (240, 1), "render": (20, 5)}
_SPAN = {"voice": (0.10, 0.30), "images": (0.30, 0.65), "render": (0.74, 0.99)}  # progress range of the stages that report it


def stage_pace(videos: list[dict]) -> dict:
    """How long each stage took on this machine, from the most recent finished videos: {stage: (median seconds, median seconds per scene)}."""
    seen: dict[str, list[tuple[float, float]]] = {}
    for v in videos[:40]:  # newest first
        steps, n = (v["meta"].get("cost") or {}).get("steps") or {}, v["meta"].get("scenes")
        if not n or v["status"] not in ("review", "scheduled", "published"):
            continue
        for name, s in steps.items():
            if s.get("sec", 0) > 1 and len(seen.setdefault(name, [])) < 8:
                seen[name].append((s["sec"], s["sec"] / n))
    med = lambda xs: sorted(xs)[len(xs) // 2]  # noqa: E731
    return {name: (med([a for a, _ in xs]), med([b for _, b in xs])) for name, xs in seen.items()}


def _stage_seconds(name: str, scenes: int, cfg: dict, pace: dict) -> float:
    if name == "clips":
        return 90.0 * min(int(cfg.get("ai_clips") or 0), scenes) if (cfg.get("image_provider") or config.get("image_backend")) == "comfyui" else 0.0
    if name == "research" and not cfg.get("research", True) and cfg.get("content_type") != "story":
        return 0.0
    if name in pace:
        total, per = pace[name]
        return per * scenes if name in ("voice", "images", "render") else total
    fixed, per = _DEFAULT_PACE[name]
    return fixed + per * scenes


_DONE = ("review", "scheduled", "published")


def new_video_seconds(ch: dict, pace: dict, vids: list[dict]) -> float:
    """How long this machine takes to make one new video of the channel, with the channel's settings now: each step at
    this machine's own pace (its recent videos; a rough default before it has any), for the number of scenes such a video
    has - seconds of film per scene from the channel's own finished videos, else from all of this machine's."""
    cfg = ch["config"]
    target = int(cfg.get("duration_sec") or 50) if cfg.get("format") == "short" else int(cfg.get("duration_min") or 8) * 60

    def per_scene(rows: list[dict]) -> float | None:
        xs = sorted(float(v["meta"]["duration"]) / int(v["meta"]["scenes"]) for v in rows[:8]
                    if v["status"] in _DONE and v["meta"].get("scenes") and v["meta"].get("duration"))
        return xs[len(xs) // 2] if xs else None

    sps = per_scene([v for v in vids if v["channel_id"] == ch["id"]]) or per_scene(vids) or 9.0
    scenes = max(4, round(target / max(1.5, sps)))
    total = sum(_stage_seconds(s, scenes, cfg, pace) for s in STAGES)
    return total + sum(pace[k][0] for k in ("upload", "short") if k in pace)   # sending it up and cutting its Short


def typical_seconds(videos: list[dict]) -> dict[int, float]:
    """{channel id: median seconds of work of its last finished videos} (meta.cost.work_sec). A queued video waits for
    the videos in front of it at their own channel's pace: the stage pace of all channels added together put 11 hours
    on each subtitle video in the queue (they take 5 to 60 minutes; "khoảng 3439 phút nữa tới lượt", 2026-12-14)."""
    seen: dict[int, list[float]] = {}
    for v in videos:  # newest first
        sec = float((v["meta"].get("cost") or {}).get("work_sec") or 0)
        if sec > 0 and v["status"] in _DONE and len(seen.setdefault(v["channel_id"], [])) < 8:
            seen[v["channel_id"]].append(sec)
    return {cid: sorted(xs)[len(xs) // 2] for cid, xs in seen.items() if len(xs) >= 2}


def eta(v: dict, cfg: dict, pace: dict) -> dict | None:
    """Seconds until this running video stops (finished, or waiting for the owner), and where it stops."""
    stage, elapsed = costs.current(_ident_of(v["id"]) or None) if v["id"] in busy() else ("", 0.0)
    if v["status"] != "running" or stage not in STAGES:
        return None
    sb = load_storyboard(v["id"])
    scenes = len(sb["scenes"]) if sb else max(4, round((int(cfg.get("duration_sec") or 50) if cfg.get("format") == "short" else int(cfg.get("duration_min") or 8) * 60) / 9))
    plan = _stage_seconds(stage, scenes, cfg, pace)
    left = max(plan - elapsed, min(20.0, plan * 0.1))
    if stage in _SPAN:  # this stage reports how far it is: trust that over the plan once it is under way
        lo, hi = _SPAN[stage]
        frac = (float(v.get("progress") or 0) - lo) / (hi - lo)
        if 0.12 < frac < 1 and elapsed > 8:
            left = elapsed * (1 - frac) / frac
    until = "done"
    for later in STAGES[STAGES.index(stage) + 1:]:
        if later == "voice" and cfg.get("script_review") and not v["meta"].get("script_approved"):
            until = "script_review"  # the video will stop for the owner here
            break
        if later == "images" and asks_refs(cfg) and not v["meta"].get("refs_done"):
            until = "refs"
            break
        left += _stage_seconds(later, scenes, cfg, pace)
    return {"sec": round(left), "until": until, "rough": not pace}


# --- book channels ---------------------------------------------------------------------
_channel_locks: dict[int, threading.Lock] = {}


def _channel_lock(cid: int) -> threading.Lock:
    """Two clicks on "next episode" or "scan sources" must not queue the same thing twice."""
    return _channel_locks.setdefault(cid, threading.Lock())


def _not_handed_over(cid: int) -> None:
    ch = db.get_channel(cid)
    if ch and ch["config"].get("handed_over") and not ch["config"].get("hub_key"):  # a server channel's videos are shared out by the server
        raise RuntimeError("Kênh này đã được chuyển sang máy khác nên không tạo video mới ở máy này. Muốn chạy lại ở đây: Cài đặt → Portal trên cloud → \"Chạy lại ở máy này\".")


def next_episodes(cid: int, count: int) -> list[int]:
    """Queue the next `count` episodes of the channel's book that have no video yet. Returns the video ids."""
    from . import hub

    _not_handed_over(cid)
    with _channel_lock(cid):
        return _next_episodes(cid, count, hub.reserver(cid))


def _next_episodes(cid: int, count: int, reserve=None) -> list[int]:
    """reserve(name) -> bool: for a channel kept on the server, claims an episode there so that no other
    machine makes it too (None = this machine alone decides)."""
    if count < 1:
        return []
    plan_ = book.get_plan(cid)
    if not plan_:
        raise RuntimeError("Chưa có kế hoạch chuyển thể. Tải sách lên rồi bấm \"Lập kế hoạch chuyển thể\".")
    made = {int(v["meta"].get("episode") or 0) for v in db.list_videos(cid)}
    todo, want = [], max(1, min(20, count))
    for n in range(1, len(plan_["episodes"]) + 1):
        if len(todo) >= want:
            break
        if n not in made and (reserve is None or reserve(f"ep{n}")):
            todo.append(n)
    if not todo:
        raise RuntimeError("Tất cả các tập trong kế hoạch đã có video.")
    ids = []
    for n in todo:
        vid = db.create_video(cid, f"Tập {n}: {plan_['episodes'][n - 1]['title']}")
        db.update_video(vid, meta={"episode": n})
        enqueue(vid)
        ids.append(vid)
    return ids


# --- Vietsub channels --------------------------------------------------------------
def crawl(cid: int, limit: int | None = None, pick: str = "") -> dict:
    """Look at the channel's source pages and queue the newest videos not taken yet. Returns what it found."""
    lic = license.status()
    if not lic["valid"]:
        raise RuntimeError(lic["reason"] + " Liên hệ người cung cấp để gia hạn.")
    from . import hub

    _not_handed_over(cid)
    with _channel_lock(cid):
        return _crawl(cid, limit, hub.reserver(cid), pick)


def _crawl(cid: int, limit: int | None = None, reserve=None, pick: str = "") -> dict:
    ch = db.get_channel(cid)
    cfg = ch["config"]
    if not cfg.get("rights_ok") and cfg.get("content_type") != "audiostory":   # a story is retold (new voice, picture), as by its link
        raise RuntimeError("Kênh chưa xác nhận quyền đăng lại nội dung từ các nguồn này (Thiết lập kênh, mục Sub video nước ngoài).")
    urls = vietsub.source_urls(cfg)
    if not urls:
        raise RuntimeError("Kênh chưa có nguồn nào để quét. Thêm link kênh hoặc danh sách phát ở Thiết lập kênh.")
    want = max(1, min(20, int(limit or cfg.get("crawl_count") or 3)))
    # a story of an audio-story channel may run 50 minutes (its setting is a subtitle channel's, not shown there)
    max_sec = 0 if cfg.get("content_type") == "audiostory" else float(cfg.get("crawl_max_minutes") or 0) * 60
    made = sorted(db.list_videos(cid), key=lambda v: v["id"])
    taken = {(v["meta"].get("source") or {}).get("key") for v in made}   # every video ever made from a source: never twice
    last = next((k for k in ((v["meta"].get("source") or {}).get("key") for v in reversed(made)) if k), "")
    order = vietsub.crawl_order(cfg, taken, last, pick)   # the creators take turns (# lines in the sources)
    if pick and not order:   # the owner picked one group (or "newest") and nothing in it is left to make
        return {"added": [], "skipped_long": 0, "errors": [], "ids": [], "done_pick": True}
    urls = order or urls
    work = config.DATA / "tmp" / f"crawl_{cid}"
    added, skipped, errors, ids, off = [], 0, [], [], []
    for url in urls:
        if len(added) >= want:
            break
        if vietsub.is_douyin(url):  # a Douyin video link: skip one already made before asking DouyinSaver about it
            did = vietsub.douyin_id(url)
            if did and f"Douyin:{did}" in taken:
                continue
        try:
            entries = vietsub.list_source(url, 15, work)
        except Exception as e:
            errors.append(f"{url}: {str(e)[:200]}")
            continue
        for e in entries:
            key = f"{e.get('platform', '')}:{e.get('id') or e.get('url')}"
            if key in taken or not e.get("url"):
                continue
            if max_sec and e.get("duration") and float(e["duration"]) > max_sec:
                skipped += 1
                continue
            elsewhere, why = vietsub.creator_elsewhere(cfg, cid, e)   # the creator posts on FB/IG/YT too: a claim waits
            if elsewhere:
                off.append(f"{e.get('uploader')} có tài khoản FB/IG/YouTube (dễ bị bản quyền): {why}")
                taken.add(key)
                continue
            fits, why = vietsub.fits_niche(cfg, cid, e)   # off-topic or a sales clip: never made (asked once per video)
            if not fits:
                off.append(f"{(e.get('title') or e['url'])[:60]}: {why}")
                taken.add(key)
                continue
            if reserve is not None and not reserve(key):
                taken.add(key)  # another machine has (or is making) this one
                continue
            vid = db.create_video(cid, e.get("title") or e["url"])
            series = vietsub.series_of(cfg, url)
            db.update_video(vid, meta={"source": {**e, "key": key, **({"series": series} if series else {})}})
            enqueue(vid)
            ids.append(vid)
            taken.add(key)
            added.append(e.get("title") or e["url"])
            if len(added) >= want:
                break
    shutil.rmtree(work, ignore_errors=True)
    return {"added": added, "skipped_long": skipped, "errors": errors, "ids": ids, "skipped_off": off}


_fetching: dict[int, threading.Event] = {}   # queued subtitle videos whose source is being downloaded ahead
_fetch_lock = threading.Lock()


def _fetch_source(vid: int, proj: Path, source: dict, tick=lambda n: None) -> dict:
    """Download a subtitle video's source into its folder (source.mp4) and keep what the download learned in its meta."""
    part = proj / "source.dl.mp4"
    info = vietsub.download(source["url"], part, tick)
    part.replace(proj / "source.mp4")
    source = {**source, **{k: val for k, val in info.items() if val}, "key": source.get("key") or f"{info.get('platform', '')}:{info.get('id')}"}
    v = db.get_video(vid)
    if v:
        db.update_video(vid, meta={**v["meta"], "source": source}, topic=source.get("title") or v["topic"])
    return source


def _prefetch_sources(current: int, ahead: int = 2) -> None:
    """While this subtitle video is made, the next ones' sources download in the background (the owner, 2026-12-14:
    "làm gối nhau vụ download video đi cho nhanh"); their own run then finds source.mp4 there."""
    def go():
        picks = sorted((o for o in db.list_videos() if o["status"] == "queued" and o["id"] != current
                        and (o["meta"].get("source") or {}).get("url")), key=lambda o: o["id"])
        n = 0
        for o in picks:
            if n >= ahead:
                break
            ch = db.get_channel(o["channel_id"]) or {"config": {}}
            if ch["config"].get("content_type") != "vietsub":
                continue
            proj = config.PROJECTS / str(o["id"])
            if (proj / "source.mp4").exists():
                n += 1
                continue
            with _fetch_lock:
                if o["id"] in _fetching:
                    continue
                ev = _fetching[o["id"]] = threading.Event()
            n += 1
            try:
                proj.mkdir(parents=True, exist_ok=True)
                _fetch_source(o["id"], proj, dict(o["meta"]["source"]))
                db.log(o["id"], "Đã tải trước video nguồn trong lúc video khác đang làm.")
            except Exception as e:  # noqa: BLE001 - its own run downloads it again
                db.log(o["id"], f"Tải trước video nguồn chưa được ({str(e)[:160]}); sẽ tải lại khi tới lượt.")
            finally:
                with _fetch_lock:
                    _fetching.pop(o["id"], None)
                ev.set()

    threading.Thread(target=go, daemon=True, name=f"prefetch-{current}").start()


def _run_vietsub(vid: int, v: dict, ch: dict, proj: Path, log, stage) -> None:
    """A foreign video -> the same video with Vietnamese subtitles and its source credit."""
    cfg = ch["config"]
    if not cfg.get("rights_ok"):
        raise RuntimeError("Kênh chưa xác nhận quyền đăng lại nội dung nguồn (Thiết lập kênh, mục Sub video nước ngoài).")
    meta = dict(db.get_video(vid)["meta"])
    source = dict(meta.get("source") or {})
    if not source.get("url"):
        link = vietsub.link_in(v["topic"])  # a Douyin share sentence pasted whole: its link
        if not re.match(r"https?://", link) and not (vietsub.local(link) or Path()).is_file():
            raise RuntimeError("Video phụ đề cần link video nguồn (bắt đầu bằng http) hoặc đường dẫn file video trên máy. Dán ở trang Video của kênh, hoặc dùng nút Quét nguồn.")
        source = {"url": link}
    if vietsub.is_douyin(source["url"]) and not (proj / "source.mp4").exists():  # the same Douyin video twice on one channel
        did = vietsub.douyin_id(source["url"])
        twin = next((o for o in db.list_videos(ch["id"]) if did and o["id"] != vid and o["status"] not in ("error", "cancelled")
                     and (o["meta"].get("source") or {}).get("key") == f"Douyin:{did}"), None)
        if twin:
            raise RuntimeError(f"Video Douyin này kênh đã làm rồi (video #{twin['id']}: {twin['title'] or twin['topic']}).")
    progress = lambda lo, hi: (lambda n: (_check(vid), db.update_video(vid, progress=lo + (hi - lo) * min(100, n) / 100)))  # noqa: E731

    # 1. download
    stage("download", 0.02)
    src = proj / "source.mp4"
    ev = _fetching.get(vid)
    if ev and not src.exists():
        log("Video nguồn đang được tải trước, đợi tải xong...")
        ev.wait(3600)
    if src.exists():   # downloaded ahead (or earlier): what the download learned is in the meta now
        source = dict(db.get_video(vid)["meta"].get("source") or source)
    if not src.exists():
        log(f"Tải video nguồn: {source['url']}")
        source = _fetch_source(vid, proj, source, progress(0.02, 0.25))
    _prefetch_sources(vid)
    limit = 0 if meta.get("any_length") else float(cfg.get("crawl_max_minutes") or 0) * 60   # (a long film the owner picked himself)
    w, h, dur = vietsub.probe(src)
    bili = bool(re.search(r"bilibili\.com|b23\.tv", str(source.get("url") or "")))
    if bili and not (proj / "logos.json").exists():
        # the uploader's name + "bilibili" burned into a corner: YouTube and Facebook take it for a re-upload (the
        # owner, 2026-12-14); blurred out of the source itself, so subtitles, thumbnail and Short are all clean
        from .pipeline import delogo
        log("Tìm logo Bilibili trên hình...")
        if delogo.apply(proj, src, w, h, dur, log):
            w, h, dur = vietsub.probe(src)
    if limit and dur > limit * 1.5:
        raise RuntimeError(f"Video nguồn dài {dur / 60:.0f} phút, vượt giới hạn {cfg['crawl_max_minutes']} phút của kênh.")

    # 2. speech -> text
    stage("transcribe", 0.25)
    seg_file = proj / "source_subs.json"
    cover_file = proj / "hardsub.json"
    if not seg_file.exists() and cfg.get("hardsub_cover"):
        # subtitles already in the picture: read them (exact words and times), and cover them with the translation
        log("Tìm phụ đề có sẵn trên hình (đọc chữ OCR)...")
        found, lines_ = vietsub.read_hardsub(src, proj, progress(0.25, 0.45), _voice_peer(cfg), log), None
        if found and vietsub.doubt_hardsub(found["segments"], dur):
            log(f"Chữ trên hình chỉ hiện {vietsub._span(found['segments']):.0f}/{dur:.0f} giây; nghe thêm lời nói để so...")
            heard = vietsub.transcribe(src, cfg.get("source_lang") or "", proj, progress(0.45, 0.55))
            if vietsub.prefer_speech(found["segments"], heard.get("segments") or []):
                log(f"Lời nói dài hơn hẳn ({vietsub._span(heard['segments']):.0f} giây): chữ trên hình không phải phụ đề, dùng lời nói.")
                seg_file.write_text(json.dumps(heard, ensure_ascii=False), encoding="utf-8")
                found = None
            elif vietsub.agree(found["segments"], heard.get("segments") or []) >= 0.5:   # the film's own subtitles, with lines left out
                read = found["segments"]
                lines_ = vietsub.with_heard(read, heard.get("segments") or [])
                if len(lines_) > len(read):
                    log(f"Thêm {len(lines_) - len(read)} câu chỉ nghe được, trên hình không có chữ.")
        if found:
            cover_file.write_text(json.dumps(found, ensure_ascii=False), encoding="utf-8")
            seg_file.write_text(json.dumps({"language": cfg.get("source_lang") or "", "segments": lines_ or found["segments"], "from": "ocr"}, ensure_ascii=False), encoding="utf-8")
            log(f"Đọc được {len(found['segments'])} câu phụ đề trên hình; phụ đề dịch sẽ che đúng chỗ đó."
                + (f" Bỏ qua chữ đứng yên: {', '.join(m['t'] for m in found['marks'])[:120]}." if found.get("marks") else ""))
        elif not seg_file.exists():
            log("Không thấy phụ đề trên hình, chuyển sang nghe lời nói.")
    if not seg_file.exists():
        log(f"Nhận dạng lời nói ({config.get('asr_model') or 'small'})...")
        heard = vietsub.transcribe(src, cfg.get("source_lang") or "", proj, progress(0.25, 0.55))
        if not heard.get("segments"):
            raise RuntimeError("Không nhận dạng được lời nói nào trong video nguồn (video không có tiếng nói?).")
        seg_file.write_text(json.dumps(heard, ensure_ascii=False), encoding="utf-8")
        log(f"Nghe được {len(heard['segments'])} câu, ngôn ngữ: {heard.get('language')}.")
    heard = json.loads(seg_file.read_text(encoding="utf-8"))
    segments = heard["segments"]
    cover = json.loads(cover_file.read_text(encoding="utf-8")) if heard.get("from") == "ocr" and cover_file.exists() else None
    if not (proj / "privacy.json").exists():
        # phone numbers, e-mails, ID numbers shown on screen blurred out of the source (#77 removed by YouTube,
        # 2026-12-15, for a sample spreadsheet of names and mobile numbers in a screen recording)
        from .pipeline import privacy
        privacy.apply(proj, src, log, progress(0.5, 0.55))

    # 3. translate + packaging text
    stage("translate", 0.55)
    vi_file = proj / "subs_vi.json"
    if not vi_file.exists():
        log(f"Dịch {len(segments)} câu phụ đề sang {vietsub.TARGETS[vietsub.target(cfg)][0]} ({llm.describe('writer')})...")
        budget = [max(6, int(x * vietsub.DUB_CPS * 1.1)) for x in vietsub.slots(segments, dur)] if cfg.get("dub") else None
        lines = vietsub.translate(segments, source, vietsub.target(cfg), log, progress(0.55, 0.68), budget, emoji=bool(cfg.get("sub_emoji")))
        vi_file.write_text(json.dumps(lines, ensure_ascii=False), encoding="utf-8")
    lines = json.loads(vi_file.read_text(encoding="utf-8"))
    if not cfg.get("keep_ads") and not (proj / "ads.json").exists():
        # the maker's sponsored stretch (a herbal pack, an app, a code) cut out of picture, sound and subtitles; the
        # owner, 2026-12-14, after #75 dubbed a mugwort-pack ad
        from .pipeline import adcut

        log("Tìm đoạn quảng cáo trong video gốc...")
        segments, lines, dur = adcut.apply(proj, src, segments, lines, source, dur, log)
        if cover:
            cover = json.loads(cover_file.read_text(encoding="utf-8"))
    sb = load_storyboard(vid)
    if not sb:
        pack = vietsub.write_meta(lines, source, ch)
        sb = {**pack, "title": str(pack.get("title") or source.get("title") or "")[:90], "scenes": [], "vietsub": True}
        save_storyboard(vid, sb)
    credit_line = vietsub.credit(source, cfg.get("credit_text") or "", sb.get("source_label") or "")
    if not v["title"] or not meta.get("description"):
        # short, as the owner asked (2026-12-14): a warm line on top, the source's channel name under it - no link to
        # the source, no original title, no notes
        desc = "\n\n".join(p for p in (sb.get("summary", ""), credit_line) if p)
        meta = {**db.get_video(vid)["meta"], "description": meta.get("description") or desc, "tags": meta.get("tags") or sb.get("tags", []),
                **({"hot_tags": sb["hot_tags"]} if sb.get("hot_tags") else {})}
        db.update_video(vid, title=v["title"] or vietsub.tagged(cfg, sb["title"], vietsub.series_name(cfg, v["meta"].get("source") or source)), meta=meta)

    # 4. thumbnail from a frame of the video
    stage("thumbnail", 0.70)
    # fonts of the channel's language, and of the script the subtitles are written in (Chinese / Korean use the CJK set)
    for fname, _, url in fonts.missing_downloads(cfg["language"]) + vietsub.font_downloads(cfg):
        try:
            from .setup import tasks

            tasks.download(url, config.FONTS / fname, log)
        except Exception as e:  # noqa: BLE001
            log(f"Chưa tải được font {fname}: {e}")
    thumb = proj / "thumbnail.jpg"
    if not thumb.exists():
        bg = proj / "thumb_bg.png"
        if not bg.exists():
            vietsub.frame(src, vietsub.clear_time(cover["segments"], dur * 0.3, dur) if cover else dur * 0.3, bg)  # not over the source's own subtitles
        sb.setdefault("thumb_layout", "bottom")
        tcfg = vietsub.thumb_cfg(cfg)  # None: this script cannot be drawn here - a clean frame beats broken letters
        compose_thumb(sb if tcfg else {**sb, "thumbnail_lines": []}, {**(tcfg or cfg), "format": "short" if h > w else "long"}, bg, thumb)

    # 5. the dub: the translation spoken over the video, the original speech taken out or turned down
    sound = None
    if cfg.get("dub"):
        from .pipeline import dub

        stage("dub", 0.72)
        sound = proj / "dub" / "dub.wav"
        spoken = proj / "dub" / "spoken.json"
        if not (sound.exists() and spoken.exists()):
            sound, lines = dub.build(proj, src, segments, lines, cfg, dur, log, lambda f: (_check(vid), db.update_video(vid, progress=0.72 + 0.1 * f)))
        else:
            lines = json.loads(spoken.read_text(encoding="utf-8"))

    # 6. burn the subtitles in
    stage("render", 0.82)
    evs = vietsub.events(segments, lines)
    if not evs:
        raise RuntimeError("Không có dòng phụ đề nào sau khi dịch.")
    log(f"Ghép {len(evs)} dòng phụ đề và dòng nguồn vào video ({dur / 60:.1f} phút)...")
    gpu_done(vid)
    with _render_lock:
        _check(vid)
        from . import brand

        mark = str(brand.for_video(ch) or "")   # the channel's badge in a corner (empty: none)
        # a Bilibili source is named in the description only, never on the picture (the owner, 2026-12-14)
        vietsub.burn(proj, src, evs, {**cfg, "_watermark": mark}, "" if bili else credit_line, lambda f: (_check(vid), db.update_video(vid, progress=0.82 + 0.17 * f)), sound, cover)
        problems = _final_check(vid, proj / "final.mp4", dur, cfg, log)
        if (cover or {}).get("unread"):   # lines seen in the picture that no subtitle says (#143, published with 2/3 of them missing)
            left = cover["unread"]
            says = f"{len(left)} câu có trên hình mà chưa có phụ đề dịch (câu đầu lúc {int(left[0][0] // 60)}:{int(left[0][0] % 60):02d}: {left[0][1][:30]})"
            log(f"Kiểm tra phụ đề thấy vấn đề: {says}. Video chờ bạn xem, không tự đăng.")
            problems = [*(problems or []), says]
    _check(vid)
    meta = dict(db.get_video(vid)["meta"])
    meta.update(duration=round(dur, 1), scenes=len(evs))
    if problems:
        _held_for_check(vid, meta, problems, log)
        return
    db.update_video(vid, status="review", stage="", progress=1.0, meta=meta)
    log("Xong. Video đã gắn phụ đề, đang chờ bạn duyệt.")
    db.notify(vid, "done", f"Đã gắn phụ đề xong: {db.get_video(vid)['title']}")
    if cfg.get("auto_publish") and (ch["yt_connected"] or facebook.info(ch["id"])["connected"]):
        publish(vid)


def _run_audiostory(vid: int, v: dict, ch: dict, proj: Path, log, stage) -> None:
    """A story read in another language (an mp3 and the link of its post) -> the same story told in the channel's
    language over a calm picture, published with its Short when the channel says so (app/pipeline/audiostory.py)."""
    from .pipeline import audiostory as AS

    cfg = ch["config"]
    meta = dict(db.get_video(vid)["meta"])
    source = dict(meta.get("source") or {})
    audio = proj / "source.mp3"
    if not audio.exists() and source.get("url"):   # queued from the channel's sources (crawl): the post's sound is the story
        stage("download", 0.01)
        log(f"Tải truyện từ link gốc: {source['url']}")
        part = proj / "source.dl.mp4"
        info = vietsub.download(source["url"], part, audio=True)   # only the story's sound is kept: the smallest file
        run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(part), "-vn", "-ac", "2", "-c:a", "libmp3lame", "-q:a", "2", str(audio)])
        part.unlink(missing_ok=True)
        source = {**source, **{k: val for k, val in info.items() if val and k not in source}}
        source.setdefault("caption", str(info.get("title") or info.get("description") or ""))
        meta = {**dict(db.get_video(vid)["meta"]), "source": source}
        db.update_video(vid, meta=meta)
        log(f"Đã tách tiếng truyện: {AS._seconds(audio) / 60:.1f} phút.")
    if not audio.exists():
        raise RuntimeError("Video này chưa có file âm thanh của truyện (source.mp3). Tạo lại ở trang Video của kênh.")
    progress = lambda lo, hi: (lambda n: (_check(vid), db.update_video(vid, progress=lo + (hi - lo) * min(100, n) / 100)))  # noqa: E731
    lang_name = languages.get(cfg.get("language") or "vi")["name"]

    # 1. speech -> text
    stage("transcribe", 0.02)
    seg_file = proj / "source_subs.json"
    if not seg_file.exists():
        model = cfg.get("asr_model") or "medium"
        log(f"Nghe file âm thanh ({AS._seconds(audio) / 60:.1f} phút, Whisper {model})...")
        segs = AS.transcribe(audio, cfg.get("source_lang") or "zh", proj, model, progress(0.02, 0.3))
        seg_file.write_text(json.dumps(segs, ensure_ascii=False), encoding="utf-8")
        log(f"Nghe được {len(segs)} đoạn, {sum(len(s['text']) for s in segs)} chữ.")
    segs = json.loads(seg_file.read_text(encoding="utf-8"))
    if not (proj / "story.json").exists():   # a story the channel already told (another link, or inside a compilation)
        others = {}
        for o in db.list_videos(v["channel_id"]):
            f = project_dir(o["id"]) / "source_subs.json"
            if o["id"] != vid and o["status"] != "cancelled" and f.exists():
                try:
                    others[o["id"]] = json.loads(f.read_text(encoding="utf-8"))
                except ValueError:
                    pass
        dup = AS.same_story(segs, others)
        if dup:
            raise RuntimeError(f"Truyện này trùng với video #{dup[0]} kênh đã làm ({dup[1]:.0%} giống nhau): không làm lại. "
                               "Lấy truyện tiếp theo ở trang Video.")

    # 2. the story in the channel's language, and its packaging
    stage("translate", 0.3)
    story_file = proj / "story.json"
    if not story_file.exists():
        log(f"AI dịch truyện sang {lang_name} ({llm.describe('writer')})...")
        story_file.write_text(json.dumps({"paragraphs": AS.translate(segs, ch, lang_name, log)}, ensure_ascii=False, indent=1), encoding="utf-8")
    paras = json.loads(story_file.read_text(encoding="utf-8"))["paragraphs"]
    sb = load_storyboard(vid)
    if not sb:
        pack = AS.write_meta(paras, source, ch, lang_name)
        sb = {**pack, "audiostory": True, "scenes": [], "story": paras}
        save_storyboard(vid, sb)
        tags_line = " ".join("#" + x.lstrip("#").replace(" ", "") for x in pack.get("hashtags", []) if x.strip())
        desc = "\n\n".join(x for x in (pack.get("description", ""), tags_line) if x)
        meta = {**db.get_video(vid)["meta"], "description": meta.get("description") or desc, "tags": meta.get("tags") or pack.get("tags", []), "publish_now": True}
        db.update_video(vid, title=v["title"] or pack["title"], topic=pack.get("story_title") or v["topic"], meta=meta)
        log(f"Tiêu đề: {pack['title']}")

    # 3. this story's picture
    stage("images", 0.4)
    bg = proj / "background.png"
    if not bg.exists():
        log("Vẽ nền cho truyện này trên Flow (miễn phí)...")
        AS.background(ch["id"], cfg, sb.get("scene") or "", bg, log, seed=vid)

    # 4. the voice
    stage("voice", 0.45)
    AS.voice(paras, cfg, proj / "voice", log, lambda f: (_check(vid), db.update_video(vid, progress=0.45 + 0.25 * f)))

    # 5. the video, its words, the Short's clean copy and the thumbnail
    stage("render", 0.7)
    gpu_done(vid)
    with _render_lock:
        _check(vid)
        total = AS.render(proj, log, AS.music_file(ch["id"]))
        problems = _final_check(vid, proj / "final.mp4", total, cfg, log)
    if not (proj / "thumbnail.jpg").exists():
        AS.thumbnail(bg, sb.get("thumbnail_lines") or [sb.get("story_title") or ""], proj / "thumbnail.jpg")
    _check(vid)
    meta = dict(db.get_video(vid)["meta"])
    meta.update(duration=round(total, 1), scenes=len(json.loads((proj / "subs.json").read_text(encoding="utf-8"))))
    if problems:
        _held_for_check(vid, meta, problems, log)
        return
    db.update_video(vid, status="review", stage="", progress=1.0, meta=meta)
    db.notify(vid, "done", f"Đã dựng xong truyện: {db.get_video(vid)['title']}")
    if cfg.get("auto_publish") and ch["yt_connected"]:
        log("Kênh tự đăng: tải lên YouTube công khai, rồi cắt và đăng Short.")
        publish(vid)
    else:
        log("Xong. Video đang chờ bạn duyệt.")


def _final_check(vid: int, path: Path, expected: float, cfg: dict, log, film=None) -> list[str]:
    """The finished file looked at once more (black picture, long silence, level, cut short). Empty = fine or switched off."""
    if film is not None and not path.is_file():
        return ["Thiếu phim đã dựng"]
    if cfg.get("video_check") is False or not path.exists():
        return []
    db.update_video(vid, stage="check")
    log("Kiểm tra file video cuối: hình đen, mất tiếng, âm lượng...")
    try:
        if film is None:
            problems, found = videocheck.check(path, expected)
        else:
            from .pipeline import filmqa
            problems, found = videocheck.check(path, expected, film=True)
            clips = [(f"Cảnh {i+1}", x["start"], x["start"]+x["dur"]) for i, x in enumerate(film) if x.get("clip")]
            problems += filmqa.freeze_warnings(found, clips)
    except (Cancelled, KeyboardInterrupt):
        raise
    except Exception as e:  # noqa: BLE001 - a check that could not run never holds a good video back
        if film is not None:
            return [f"Chưa kiểm tra được phim ({e})"]
        log(f"Chưa kiểm tra được file video ({e}); bỏ qua bước này.")
        return []
    if not problems:
        log("File video ổn" + (f" (âm lượng {found['lufs']:.0f} LUFS)." if "lufs" in found else "."))
    return problems


def _screening(vid: int, path: Path, sb: dict, timeline: list[dict], cfg: dict, log) -> list[str]:
    """Screen the cut and adjacent shots at risky transitions, within a bounded visual budget."""
    if cfg.get("final_review", True) is False:
        return []
    if not path.exists() or not timeline or not script.has_key():
        return ["Chưa thể duyệt hình phim cuối"]
    n = len(timeline)
    total = timeline[-1]["start"] + timeline[-1]["dur"]
    scenes = sb.get("scenes") or []
    peak = next((i for i in range(n * 6 // 10, n) if i < len(scenes) and scenes[i].get("tension") == "peak"), n * 3 // 4)
    first_min = next((i for i, tl in enumerate(timeline) if tl["start"] >= min(45.0, total * 0.2)), min(n - 1, 3))
    picks = [("mở đầu", 0), ("phút đầu", first_min), ("giữa video", n // 2), ("cao trào", min(n - 1, peak)), ("kết", n - 1)]
    risks = [i for i, sc in enumerate(scenes[:n]) if sc.get("silent") or sc.get("shot") == "hands"
             or len(sc.get("layout") or []) >= 3]
    for i in [peak-1, peak+1, *range(n//8, n, max(1, n//4)), *risks[::max(1, len(risks)//5)][:5]]:
        if 0 <= i < n:
            picks.append((f"cảnh {i+1}", i))
    picks.sort(key=lambda pair: pair[1])
    seen, shots = set(), []
    folder = path.parent / "screening"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True, exist_ok=True)
    try:
        for where, i in picks:
            if i in seen:
                continue
            seen.add(i)
            tl = timeline[i]
            at = min(max(0.5, tl["start"] + min(tl["dur"] * 0.6, max(0.4, tl["dur"] - 0.6))), max(0.5, total - 0.5))
            f = folder / f"{len(shots) + 1}.jpg"
            subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-ss", f"{at:.2f}", "-i", str(path), "-frames:v", "1", "-vf", "scale=1280:-2", "-q:v", "4", str(f)],
                           check=True, capture_output=True, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if not f.is_file():
                return [f"Thiếu khung kiểm tra {where}"]
            sc = scenes[i] if i < len(scenes) else {}
            shots.append({"file": f, "at": at, "where": where, "narration": tl.get("narration") or "",
                          "visual": sc.get("video_prompt") or "", "cast": _visible_cast(sc)})
        if len(shots) < 2:
            return []
        db.update_video(vid, stage="check")
        log(f"Xem lại video đã dựng ({len(shots)} khung hình)...")
        with llm.channel(cfg):
            got = script.review_final(sb, shots)
    except (Cancelled, llm.QuotaError):
        raise
    except Exception as e:  # noqa: BLE001
        return [f"Chưa xem lại được phim đã dựng ({str(e)[:160]})"]
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    sb["final_review"] = {"hard": got["hard"], "soft": got["soft"], "notes": got["notes"]}
    if got["soft"]:
        log("Xem lại video: " + "; ".join(got["soft"]) + ".")
    if got["notes"]:
        log(f"Nhận xét sau khi xem lại: {got['notes']}")
    if not got["hard"]:
        log("Xem lại video đã dựng: không thấy lỗi phải giữ lại.")
    return got["hard"]


def _held_for_check(vid: int, meta: dict, problems: list[str], log) -> None:
    why = "; ".join(problems)
    db.update_video(vid, status="review", stage="", progress=1.0, meta=meta,
                    error=f"Kiểm tra file video thấy: {why}. Video không tự đăng: bạn xem lại, ổn thì bấm Đăng, không thì bấm làm lại.")
    log(f"Kiểm tra file video thấy vấn đề: {why}. Video chờ bạn xem, không tự đăng.")
    db.notify(vid, "error", f"Video cần xem lại trước khi đăng: {db.get_video(vid)['title']}")


def refresh_stats(cid: int) -> int:
    """Pull views / likes / comments of the channel's uploaded videos from YouTube. Returns how many were updated."""
    vids = [v for v in db.list_videos(cid) if v["youtube_id"]]
    data = youtube.stats(cid, [v["youtube_id"] for v in vids])
    count = 0
    for v in vids:
        if v["youtube_id"] in data:
            meta = dict(v["meta"])
            meta["stats"] = {**data[v["youtube_id"]], "at": time.time()}
            public = data[v["youtube_id"]].get("privacy") == "public"
            status = "published" if v["status"] == "scheduled" and public else v["status"]
            db.update_video(v["id"], meta=meta, status=status)
            count += 1
            # the Short's comment leading to the full episode: YouTube refuses one while the Short is still private
            # (it goes up scheduled with the episode), so it is posted once the episode is out (owner, 2026-12-09)
            if public and meta.get("teaser_id") and not meta.get("teaser_comment_id") and time.time() - float(meta.get("teaser_comment_try") or 0) > 6 * 3600:
                db.update_video(v["id"], meta={**db.get_video(v["id"])["meta"], "teaser_comment_try": time.time()})
                try:
                    teaser_comment(v["id"], log=lambda m, i=v["id"]: db.log(i, m))
                except Exception:  # noqa: BLE001 - a nicety, tried again later
                    pass
    return count


def _fresh_stats(ch: dict, log) -> None:
    """Before a new script: make sure the analyst reads numbers that are at most half a day old."""
    if not ch.get("yt_connected"):
        return
    seen = [v["meta"].get("stats", {}).get("at", 0) for v in db.list_videos(ch["id"]) if v["youtube_id"]]
    if seen and time.time() - max(seen) > 12 * 3600:
        try:
            log(f"Cập nhật số liệu YouTube của {refresh_stats(ch['id'])} video để AI rút kinh nghiệm.")
        except Exception as e:  # numbers are a bonus; the video goes ahead without them
            log(f"Chưa lấy được số liệu YouTube: {e}")


def _sets_wanted(ch: dict, cfg: dict, sb: dict, vid: int, n: int) -> bool:
    """The owner's review stops are on and pictures are still to be drawn: the sets (sets.py) are made first."""
    backend = cfg.get("image_provider") or config.get("image_backend")
    return (gates.on(cfg) and bool(ch.get("id")) and backend in ("comfyui", "flow")   # the sets are drawn on ComfyUI or Flow only
            and any(not scene_files(vid, i)[1].exists() for i in range(n)))


def review_and_restage(ch: dict, sb: dict, log) -> None:
    """The script supervisor's second look at every scene (sets.review), which fixes what it finds then and there; its
    notes for a staging the words cannot fix are kept on the log, not sent back to the director (owner, 2026-12-13)."""
    aspect = (lambda w_, h_: w_ / h_)(*images.size_for(ch["config"].get("format") or "16:9"))
    for round_ in range(2):
        try:
            sets.review(ch, sb, log)
        except llm.QuotaError:
            raise
        except Exception as e:  # noqa: BLE001 - the plan stands as the director made it
            log(f"Chưa review được kế hoạch của đạo diễn ({str(e)[:160]}); vẽ theo kế hoạch như đạo diễn lập.")
            return
        notes = {i: sc.pop("restage_note") for i, sc in enumerate(sb["scenes"]) if sc.get("restage_note")}
        # the review fixes what it finds and that is the end of it: its notes are not sent back for the director to
        # stage everything again (owner, 2026-12-13: "review ở đâu là sửa luôn cái nào thấy lỗi là done, đừng đẩy qua
        # đẩy lại" - Tập 6 spent an hour restaging 184 scenes for one note)
        if notes:
            log(f"Review đã sửa trực tiếp; {len(notes)} góp ý dàn lại cảnh được ghi lại, không dàn lại.")
        return
        try:
            sets.stage(ch, sb, log, aspect=aspect, notes=notes)
        except llm.QuotaError:
            raise
        except Exception as e:  # noqa: BLE001 - the first staging stands
            log(f"Chưa dàn lại được theo góp ý của review ({str(e)[:160]}).")
            return


def _sets_prep(ch: dict, sb: dict, log, vid: int | None = None) -> dict:
    """The director's part of the sets (each character's marks, the places with their camera positions, the objects),
    worked out in the background on a copy of the storyboard; _sets_take puts it in. Each finished step (and each
    staged part) is kept in the project's sets_work.json: a run stopped midway (cancel, restart) goes on from there
    instead of asking the director everything again (2026-12-13: Tập 6 lost two hours of calls to one restart)."""
    import copy

    box: dict = {}
    work = copy.deepcopy(sb)
    box["before"] = [{k_: copy.deepcopy(sc.get(k_)) for k_ in SET_FIELDS} for sc in work["scenes"]]
    ck = project_dir(vid) / "sets_work.json" if vid else None
    key_ = sets.key(sb)
    done: list[str] = []
    if ck and ck.exists():
        try:
            saved = json.loads(ck.read_text(encoding="utf-8"))
            if saved.get("key") == key_:
                work, done = saved["work"], list(saved.get("done") or [])
                box.update({k_: saved[k_] for k_ in ("looks", "library") if k_ in saved})
                log(f"Tiếp tục phần đạo diễn từ chỗ đã dừng (đã xong: {', '.join(done) or 'chưa bước nào'}).")
        except Exception as e:  # noqa: BLE001 - a broken file: the work starts over
            log(f"Không đọc được phần đạo diễn đã lưu ({str(e)[:80]}); làm lại từ đầu.")

    def keep(step: str | None = None) -> None:
        if step:
            done.append(step)
        if vid is not None and vid in _cancel and not step:   # cancelled: stop at this staged part (it is kept below)
            if ck:
                tmp = ck.with_suffix(".tmp")
                tmp.write_text(json.dumps({"key": key_, "work": work, "done": done, **{k_: box[k_] for k_ in ("looks", "library") if k_ in box}},
                                          ensure_ascii=False), encoding="utf-8")
                tmp.replace(ck)
            raise Cancelled()
        if ck:
            tmp = ck.with_suffix(".tmp")
            tmp.write_text(json.dumps({"key": key_, "work": work, "done": done, **{k_: box[k_] for k_ in ("looks", "library") if k_ in box}},
                                      ensure_ascii=False), encoding="utf-8")
            tmp.replace(ck)

    def once(step: str, fn) -> None:
        if step not in done:
            fn()
            keep(step)

    def marks() -> None:
        names = [x for x in sets.cast_in(work) if cast.find(ch["id"], x)]
        old = {c["name"]: c.get("look", "") for c in cast.load(ch["id"])}
        changed = sets.give_marks(ch, work, names, log)
        box["looks"] = {x: (old.get(x, ""), (cast.find(ch["id"], x) or {}).get("look", "")) for x in changed}
        box["library"] = {x: (cast.find(ch["id"], x) or {}).get("look", "") for x in names}

    def stage() -> None:
        try:   # the floor plan of each main place and every scene staged on it (the blocking is computed)
            sets.stage(ch, work, log, aspect=(lambda w_, h_: w_ / h_)(*images.size_for(ch["config"].get("format") or "16:9")),
                       progress=lambda _p: keep())
        except llm.QuotaError:
            raise
        except Exception as e:  # noqa: BLE001 - the director's own blocking stands
            log(f"Chưa dàn được cảnh trên sơ đồ mặt bằng ({str(e)[:160]}); vẽ theo dàn cảnh của đạo diễn.")

    def reword() -> None:
        try:   # last: the words of every staged scene written from its computed blocking (words and boxes say one thing)
            sets.reword(ch, work, log)
        except llm.QuotaError:
            raise
        except Exception as e:  # noqa: BLE001 - the director's words stand
            log(f"Chưa viết lại được lời tả theo bố cục ({str(e)[:160]}); vẽ theo lời tả của đạo diễn.")

    def run() -> None:
        try:
            once("marks", marks)
            once("plan", lambda: sets.plan(ch, work, log))
            once("variants", lambda: _variants(ch, work, log))
            once("stage", stage)
            once("review", lambda: review_and_restage(ch, work, log))
            once("reword", reword)
            box["sets"] = work["sets"]
            box["fields"] = [{k_: sc.get(k_) for k_ in SET_FIELDS} for sc in work["scenes"]]
            if ck:
                ck.unlink(missing_ok=True)
        except llm.QuotaError as e:
            box["quota"] = e
        except Cancelled as e:
            box["cancelled"] = e
        except Exception as e:  # noqa: BLE001
            box["error"] = e

    box["thread"] = threading.Thread(target=run, daemon=True, name="sets-prep")
    box["thread"].start()
    return box


# what the director's sets step writes into each scene (sets.plan). The blocking (layout, things, horizon) too: without
# it no scene had a layout in the real run, FLUX 3's boxes were never sent and every picture placed its people anew
# (Tập 4, 2026-12-07: the trial sketches read plan.json directly and looked right)
SET_FIELDS = ("setup", "props", "image_prompt", "clip", "motion", "video_prompt", "acting", "cast_as", "layout", "things", "horizon",
              "restage", "review_notes", "staged", "staged_prompt", "staged_for", "shot", "place")


def _variants(ch: dict, sb: dict, log) -> None:
    """A character at another time of life (sets.plan's variants) becomes a cast member of its own - "Khoát (lúc trẻ)" -
    drawn and approved once like any other, then kept for the channel."""
    people = cast.load(ch["id"])
    have = {c["name"] for c in people}
    new = []
    for v in (sb.get("sets") or {}).get("variants") or []:
        if v["name"] not in have:
            base = next((c for c in people if c["name"] == v["base"]), {})
            people.append({"name": v["name"], "look": v["look"], "voice": base.get("voice", ""), "timbre": base.get("timbre", ""), "variant_of": v["base"]})
            have.add(v["name"])
            new.append(v)
    if not new:
        return
    cast.save(ch["id"], people)
    log("Nhân vật ở thời điểm khác cần bộ ảnh riêng: " + ", ".join(v["name"] for v in new) + ".")
    sets.give_marks(ch, sb, [v["name"] for v in new], log, notes={
        v["name"]: (f"This is {v['base']} at another time of life ({v['label_vi']}): the same person, their own face features kept "
                    f"recognisable, only the age, hair and clothes of that time changed: {v['look']}") for v in new})


def _new_looks(sb: dict, looks: dict[str, tuple[str, str]], log) -> None:
    """A character's new look replaces the old one written into the scenes' picture descriptions."""
    for name, (old, new) in looks.items():
        if old and new and old != new:
            k = 0
            for sc in sb["scenes"]:
                if old in (sc.get("image_prompt") or ""):
                    sc["image_prompt"] = sc["image_prompt"].replace(old, new)
                    k += 1
            log(f"Mô tả mới của {name} thay vào {k} cảnh.")


def _cast_from_library(sb: dict, library: dict[str, str], log) -> list[str]:
    """The storyboard's cast says each person as the channel's library has them, the look their sheets are drawn
    from. Tập 5 (2026-12-10): the director's marks gave Bà Tư a checked headscarf and a purple blouse in the library,
    the storyboard kept the writer's dark brown ones, and every step that read the storyboard drew her in brown."""
    changed = []
    for c in sb.get("cast") or []:
        new = library.get(c.get("name")) if isinstance(c, dict) else None
        if new and c.get("look") != new:
            c["look"] = new
            changed.append(c["name"])
    if changed:
        log("Mô tả nhân vật trong kịch bản theo bộ nhân vật của kênh: " + ", ".join(changed) + ".")
    return changed


def _sets_ready(ch: dict, sb: dict, vid: int, log) -> bool:
    """The director's part of the sets done now, on this machine (no GPU): after the script, or before a rental for a
    script written earlier. False when there was nothing to do or it did not work (the run tries again with the voices)."""
    cfg = ch["config"]
    n = len(sb.get("scenes") or [])
    if not _sets_wanted(ch, cfg, sb, vid, n) or sb.get("sets_key") == sets.key(sb):
        return False
    return _sets_take(_sets_prep(ch, sb, log, vid), sb, vid, log)


def _sets_take(box: dict, sb: dict, vid: int, log) -> bool:
    while box["thread"].is_alive():   # a cancel is heard while the director works (2026-12-18: #129 ran on 10 minutes)
        box["thread"].join(2)
        if vid in _cancel:
            box["thread"].join(30)   # it stops at its next staged part, its work kept for the next run
            raise Cancelled()
    if "cancelled" in box:
        raise box["cancelled"]
    if "quota" in box:
        raise box["quota"]
    if "error" in box:
        log(f"Chưa lập được bộ ảnh mẫu theo đạo diễn ({box['error']}); vẽ theo cách cũ.")
        return False
    # the director's choices and corrections, scene by scene: only what the director changed (an owner's fix written
    # since the copy was made stays), and only in scenes not drawn yet (a picture keeps the words it was drawn from)
    for i, (sc, got, was) in enumerate(zip(sb["scenes"], box["fields"], box["before"])):
        if scene_files(vid, i)[1].exists():
            continue
        for k_, v_ in got.items():
            if v_ == was.get(k_):
                continue
            if v_:
                sc[k_] = v_
            elif k_ not in ("image_prompt", "motion", "video_prompt"):
                sc.pop(k_, None)
    _new_looks(sb, box.get("looks") or {}, log)
    _cast_from_library(sb, box.get("library") or {}, log)
    sb["sets"] = box["sets"]
    sb["sets_key"] = sets.key(sb)
    save_storyboard(vid, sb)
    try:   # the storyboard sketches and the map, for the owner to look at before anything is drawn (review page)
        folder = project_dir(vid) / "sketch"
        w_, h_ = 960, 540
        renders = blockout.scenes(sb, folder / "3d", w_, h_)   # with the people as mannequins, for the owner's eye
        n = sets.sketches(sb, folder, renders)
        log(f"Phác thảo {n} cảnh và sơ đồ khu nhà: xem ở trang review trước khi vẽ.")
    except Exception as e:  # noqa: BLE001 - the sketches are for looking at, the drawing does not need them
        log(f"Chưa vẽ được phác thảo cảnh ({str(e)[:120]}).")
    _before_board(vid, sb, log)
    return True


def _before_board(vid: int, sb: dict, log, only: list[int] | None = None) -> None:
    """What the drawing needs, made right after the staging (the owner, 2026-12-09: "nên để bước blender ngay bước dàn
    cảnh, trước bước vẽ ảnh"): every scene's 3D layout reference (blockout.prepare, one Blender run) and every picture's
    words read against what the channel's rejected pictures taught (preflight) - the board then shows each scene's
    confidence with them done, and the drawing finds them made."""
    v = db.get_video(vid) or {}
    ch = db.get_channel(v.get("channel_id")) if v.get("channel_id") else None
    if not ch:
        return
    cfg = ch.get("config") or {}
    if config.get("blockout_refs"):
        try:
            k = blockout.prepare(sb, *images.size_for(cfg.get("format") or "16:9"))
            if k:
                log(f"Dựng bối cảnh 3D (Blender) cho {k} cảnh theo đúng góc máy của từng cảnh, sẵn cho bước vẽ.")
        except Exception as e:  # noqa: BLE001 - made again before the drawing
            log(f"Chưa dựng được bối cảnh 3D ({str(e)[:120]}); sẽ dựng lại trước khi vẽ.")
    if cfg.get("brief_review", True) is not False:
        from . import preflight

        try:
            todo = [i for i in (only if only is not None else range(len(sb["scenes"]))) if not scene_files(vid, i)[1].exists()]
            if todo and preflight.review(ch, sb, todo, log)["read"]:
                save_storyboard(vid, sb)
        except llm.QuotaError:
            raise
        except Exception as e:  # noqa: BLE001 - read again before the drawing
            log(f"Chưa soát được lời tả ({str(e)[:120]}); sẽ soát lại trước khi vẽ.")
    # the director's tests of each scene, on the words as they will be drawn (after the review above): the picture and
    # clip checks answer them one by one (app/scenetests.py; the owner, 2026-12-09)
    if cfg.get("scene_tests", True) is not False:
        from . import scenetests

        try:
            todo = [i for i in (only if only is not None else range(len(sb["scenes"]))) if not scene_files(vid, i)[1].exists()]
            if todo and scenetests.write(ch, sb, todo, log):
                save_storyboard(vid, sb)
        except llm.QuotaError:
            raise
        except Exception as e:  # noqa: BLE001 - the checks run as before without them
            log(f"Chưa viết được bài kiểm tra cảnh ({str(e)[:120]}).")


def _board_gate(vid: int, ch: dict, sb: dict, log, step: str = "board") -> None:
    """The storyboard review (the owner, 2026-12-08: "báo tôi review kịch bản, làm một màn review kịch bản như truyện
    tranh ... tôi duyệt thì mới tiếp đến bước gen ảnh"): once the director has staged every scene, the video stops and
    waits - as long as it takes, no GPU held - while the owner reads the board (review.js: each scene's line, who is
    in it and where, its 3D blockout, what is known to come out wrong) and notes or marks scenes. Notes go back to
    the director, who stages those scenes again; the board is shown again with them; "Duyệt" lets the drawing start.
    Channel setting board_review (on unless set false). A video that has pictures already began before this stop."""
    from . import review

    if (ch.get("config") or {}).get("board_review" if step == "board" else "previz_review") is False:
        return
    n = len(sb["scenes"])
    staged = [i for i, sc in enumerate(sb["scenes"]) if sc.get("staged")]
    if not staged:
        return
    if gates.done(vid, step) is None and any(scene_files(vid, i)[1].exists() for i in range(n)):
        return
    for _round in range(20):   # each round: the owner's notes acted on, the board shown again
        g = gates.done(vid, step)
        if g and g.get("applied"):
            return
        if not g:
            changed = {int(x) for x in ((_meta_of(vid).get("board_changed")) or [])}
            items = [{"id": str(i), "changed": i in changed} for i in staged]
            g = gates.ask(vid, step, items, log, check=lambda: _check(vid), hold=True)
        notes = {int(k): v for k, v in (g.get("notes") or {}).items() if str(k).isdigit() and int(k) < n}
        if not notes:
            gates.applied(vid, step)
            log("Bạn đã duyệt kịch bản hình ảnh: tới bước vẽ nhân vật, địa điểm, đồ vật." if step == "board"
                else "Bạn đã duyệt bản dựng thử với nhân vật: bắt đầu vẽ các cảnh.")
            return
        log(f"Đạo diễn dàn lại {len(notes)} cảnh theo góp ý của bạn trên kịch bản.")
        before = {i: sets.blocking_key(sc) for i, sc in enumerate(sb["scenes"])}
        aspect = (lambda w_, h_: w_ / h_)(*images.size_for(ch["config"].get("format") or "16:9"))
        sets.stage(ch, sb, log, aspect=aspect, notes={i: f"THE OWNER, reading the storyboard: {t}" for i, t in notes.items()})
        changed = {i for i, sc in enumerate(sb["scenes"]) if sets.blocking_key(sc) != before.get(i)} | set(notes)
        try:
            sets.reword(ch, sb, log, only=changed)
        except llm.QuotaError:
            raise
        except Exception as e:  # noqa: BLE001 - the director's words stand
            log(f"Chưa viết lại được lời tả theo bố cục mới ({str(e)[:160]}).")
        save_storyboard(vid, sb)
        try:
            folder = project_dir(vid) / "sketch"
            renders = blockout.scenes(sb, folder / "3d", 960, 540, only=sorted(changed))
            for i in sorted(changed):
                sets.sketch(sb, i, folder / f"{i:03d}.png", renders.get(i))
            if step == "previz":
                blockout.previz(sb, ch["id"], folder / "previz", 960, 540, only=sorted(changed))
        except Exception as e:  # noqa: BLE001 - the board shows the words without a new sketch
            log(f"Chưa vẽ lại được phác thảo ({str(e)[:120]}).")
        _before_board(vid, sb, log, only=sorted(changed))
        review.board_done(vid, list(notes))
        db.update_video(vid, meta={**_meta_of(vid), "board_changed": sorted(changed)})
        gates.again(vid, step)
        log(f"Đã dàn lại {len(changed)} cảnh: mời bạn xem lại kịch bản.")


def _meta_of(vid: int) -> dict:
    return dict(((db.get_video(vid) or {}).get("meta") or {}))


PICTURE_S = 50   # about how long one picture takes on the rented card (with its check): the page's countdown


def _set_url(cid: int, f: Path) -> str:
    rel = f.relative_to(cast._dir(cid)).as_posix()
    return f"/api/channels/{cid}/setfile/{rel}?t={int(f.stat().st_mtime) if f.exists() else 0}"


def _set_told(sb: dict, it: dict) -> str:
    """The director's tests of a place or object picture (app/scenetests.py), as the owner reads them on its card."""
    from . import scenetests

    plan = sb.get("sets") or {}
    if it["kind"] == "place":
        p = next((x for x in plan.get("places") or [] if x["name"] == it["place"]), {})
        a = next((x for x in p.get("angles") or [] if x["id"] == it["angle"]), {})
        ts = scenetests.for_set(sb, f"place:{it['place']}|{it['angle']}", f"{it['place']}: {p.get('look', '')} Seen from {a.get('view', '')}.")
    else:
        o = next((x for x in plan.get("objects") or [] if x["name"] == it["name"]), {})
        ts = scenetests.for_set(sb, f"object:{it['name']}", f"{it['name']}: {o.get('look', '')}")
    return (" · Bài kiểm tra của đạo diễn: " + "; ".join(t.get("vi") or t["what"] for t in ts)) if ts else ""


def _sets_gates(vid: int, ch: dict, sb: dict, log, qa: bool) -> None:
    """The characters' sets, then the owner's first stop; the places and objects, then the second."""
    cid = ch["id"]
    # a channel whose people are silhouettes or painted (figure_style.py) keeps no faces: no character sheets, no hands and
    # feet pictures - only its places and objects (owner, 2026-12-19)
    figure = bool(figure_style.style(ch.get("config") or {}))
    names = [] if figure else [x for x in sets.cast_in(sb) if cast.find(cid, x)]
    db.update_video(vid, stage="sheets")
    say = lambda t: db.update_video(vid, step=t)   # noqa: E731
    # the director's tests of every reference picture still to draw - characters, places, objects (app/scenetests.py):
    # the checks answer them on top of their own list
    flow = flowdraw.on(ch.get("config") or {})
    if (ch.get("config") or {}).get("scene_tests", True) is not False and not flow:   # (written by Claude: not on Flow)
        from . import scenetests

        try:
            if scenetests.write_sets(ch, sb, sets.ref_texts(ch, sb, names), log):
                save_storyboard(vid, sb)
        except llm.QuotaError:
            raise
        except Exception as e:  # noqa: BLE001 - checked as before without them
            log(f"Chưa viết được bài kiểm tra ảnh mẫu ({str(e)[:120]}).")
    new = sets.draw_sets(ch, sb, names, log, check=lambda: _check(vid), qa=qa)
    parts = [] if flow or figure else sets.draw_parts(ch, sb, log, check=lambda: _check(vid))   # the hands and feet of the close views (not for Flow's clips)
    items = []

    def told(key: str, text: str) -> str:   # the director's tests of a reference picture, as the owner reads them
        from . import scenetests

        ts = scenetests.for_set(sb, key, text)
        return (" · Bài kiểm tra của đạo diễn: " + "; ".join(t.get("vi") or t["what"] for t in ts)) if ts else ""

    for x in new:
        who = cast.find(cid, x) or {}
        items.append({"id": x, "title": x, "text": " · ".join(who.get("marks_vi") or []) + told(f"cast:{x}", f"{x}: {who.get('look', '')}"),
                      "pics": [{"url": _set_url(cid, sets.pic(cid, x, v)), "label": sets.VIEW_VI[v]} for v in (*sets.VIEWS, *sets.PARTS) if sets.pic(cid, x, v).exists()]})
    for x, part in parts:
        if x in new:
            continue   # shown with the rest of the set
        items.append({"id": f"{x}|{part}", "title": f"{x} · {sets.VIEW_VI[part]}",
                      "text": f"Cho các cảnh chỉ thấy {sets.VIEW_VI[part]} của {x}",
                      "pics": [{"url": _set_url(cid, sets.pic(cid, x, part)), "label": sets.VIEW_VI[part]}]})

    def fix_cast(notes: dict[str, str]) -> str:
        for k_, t in list(notes.items()):   # a note on a hands or feet picture: drawn again with it
            x, _, part = k_.partition("|")
            if part in sets.PARTS and cast.find(cid, x):
                sets._draw_part(ch, sb, cast.find(cid, x), part, t)
                notes.pop(k_)
        if not notes:
            return "vẽ lại ảnh bàn tay / bàn chân"
        if flow:   # the owner's words go to Flow as they are, each view drawn again with them (no Claude rewriting the look)
            for x, t in notes.items():
                who = cast.find(cid, x)
                if who:
                    for v in sets.VIEWS:
                        sets._draw_view(ch, sb, who, v, t)
            return "vẽ lại bộ ảnh " + ", ".join(notes)
        old = {c["name"]: c.get("look", "") for c in cast.load(cid)}
        changed = sets.give_marks(ch, sb, [x for x in notes if x in names], log, notes=notes)
        _new_looks(sb, {x: (old.get(x, ""), (cast.find(cid, x) or {}).get("look", "")) for x in changed}, log)
        learn.add_owner_faults(ch, [f"{x}: {t}" for x, t in notes.items()])
        save_storyboard(vid, sb)
        return "vẽ lại bộ ảnh " + ", ".join(notes)

    gates.stop(vid, "cast", items, log, fix_cast, check=lambda: _check(vid), step_text=say, idle=_idle_work(vid, ch, sb, log, sounds=False))
    sets.approve(ch, sb, names=[x for x in new if x in gates.shown(vid, "cast")])
    plan = sb.get("sets") or {}
    lib = sets.library(cid)
    todo = sum(1 for p in plan.get("places") or [] for a in p["angles"] if a.get("scenes") and not ((lib["places"].get(p["name"]) or {}).get("angles", {}).get(a["id"]) or {}).get("ok"))
    todo += sum(1 for o in plan.get("objects") or [] if not (lib["objects"].get(o["name"]) or {}).get("ok"))
    if not gates.done(vid, "places"):
        gates.expect(vid, "places", PICTURE_S * todo)
    newp = sets.draw_places(ch, sb, log, check=lambda: _check(vid))
    sets.draw_state_plates(ch, sb, log, check=lambda: _check(vid))   # the place as the story leaves it (the pen pulled up)
    items =[{"id": (f"place:{it['place']}|{it['angle']}" if it["kind"] == "place" else f"object:{it['name']}"),
              "title": ("Địa điểm: " if it["kind"] == "place" else "Đồ vật: ") + it["title"],
              "text": "Dùng ở cảnh " + ", ".join(str(i + 1) for i in it["scenes"][:12]) + _set_told(sb, it),
              "pics": [{"url": _set_url(cid, it["file"]), "label": ""}]} for it in newp]

    def fix_places(notes: dict[str, str]) -> str:
        for k_, t in notes.items():
            kind, _, key_ = k_.partition(":")
            sets.note_place(ch, kind, key_, t)
        # kept for the channel's picture checks with what they were about: "no hand, no background" said of the
        # stake's own picture is no rule for a scene where someone holds it (Tập 4, 2026-12-06)
        if flow:   # (the owner's notes kept by the Claude-written learning: not on Flow)
            return f"vẽ lại {len(notes)} ảnh địa điểm/đồ vật"
        learn.add_owner_faults(ch, [f"Chỉ về ẢNH MẪU {'địa điểm' if k_.startswith('place:') else 'đồ vật'} "
                                    f"'{k_.partition(':')[2].split('|')[0]}' vẽ riêng (ảnh cảnh vẫn theo kịch bản): {t}" for k_, t in notes.items()])
        return f"vẽ lại {len(notes)} ảnh địa điểm/đồ vật"

    gates.stop(vid, "places", items, log, fix_places, check=lambda: _check(vid), step_text=say, idle=_idle_work(vid, ch, sb, log, sounds=False))
    sets.approve(ch, sb, keys=gates.shown(vid, "places"))
    _previz_gate(vid, ch, sb, log)
    if not gates.done(vid, "pictures"):
        cuts = {j for fs in reuse.groups(sb["scenes"]).values() for j in fs} if _reuse_on(ch.get("config") or {}) else set()   # (cut, not drawn)
        gates.expect(vid, "pictures", PICTURE_S * sum(1 for i in range(len(sb["scenes"])) if not scene_files(vid, i)[1].exists() and i not in cuts))
    db.update_video(vid, stage="images")


def _previz_gate(vid: int, ch: dict, sb: dict, log) -> None:
    """The try-out (the owner, 2026-12-09): with the characters, places and objects drawn, every staged scene is shown
    in its 3D place with each person as the very picture the drawing will be given (blockout.previz: the view the
    camera sees, the portrait for a close face), beside the place picture it is drawn from in the scene's own state
    (the night picture, the yard after the pen was pulled down) - and the video waits for the owner on the board."""
    if gates.done(vid, "previz") is None and any(scene_files(vid, i)[1].exists() for i in range(len(sb["scenes"]))):
        return
    if not gates.done(vid, "previz"):
        db.update_video(vid, step="Dựng thử nhân vật vào bối cảnh 3D")
        try:
            k = len(blockout.previz(sb, ch["id"], project_dir(vid) / "sketch" / "previz", 960, 540))
            log(f"Dựng thử {k} cảnh với ảnh thật của nhân vật trong bối cảnh 3D: mời bạn xem trước khi vẽ.")
        except Exception as e:  # noqa: BLE001 - the board shows the mannequins
            log(f"Chưa dựng thử được với ảnh nhân vật ({str(e)[:120]}).")
    _board_gate(vid, ch, sb, log, step="previz")


def _pictures_gate(vid: int, ch: dict, sb: dict, log, idle=None) -> None:
    """The owner's third stop: every scene's picture (the voices are not reviewed: the owner, 2026-12-06 - they are read
    while the owner looks, `idle`). A note on a picture draws it again from a description rewritten with it."""
    _join_voices(vid)   # the stop shows each scene's voice with its picture
    scenes = sb["scenes"]
    items = []
    for i, sc in enumerate(scenes):
        audio, img = scene_files(vid, i)
        if img.exists():
            # the id carries the picture's version: a picture drawn again after a note is asked about again
            items.append({"id": gates.item_id(i, img), "title": f"Cảnh {i + 1}" + (f" · {', '.join(sc.get('cast') or [])}" if sc.get("cast") else ""),
                          "text": sc.get("narration", ""), "kinds": ["image"],
                          "pics": [{"url": f"/files/{vid}/images/{img.name}?t={int(img.stat().st_mtime)}", "label": ""}]})

    def fix(notes: dict[str, str]) -> str:
        pics, voices, teach = {}, {}, set()
        taught = gates.learnable(vid, "pictures")
        for k_, t in notes.items():
            i_, _, kind = gates.base_of(k_).partition("/")
            if i_.isdigit() and int(i_) < len(scenes):
                (voices if kind == "voice" else pics)[int(i_)] = t
                if kind != "voice" and k_ in taught:
                    teach.add(int(i_))
        for i, t in pics.items():
            keep_version(scene_files(vid, i)[1], "chu-kenh-bao-sua")   # the "before" of the review pages' before/after
            # a note that only takes something out: erased from this picture, the rest of it kept (app/erase_note.py)
            if i not in teach and erase_note.apply(scene_files(vid, i)[1], t, log) is None:
                clip_file(vid, i).unlink(missing_ok=True)
                continue
            scenes[i]["owner_fix"] = {"image": t, **({"learn": True} if i in teach else {})}
            scene_files(vid, i)[1].unlink(missing_ok=True)
            alt_file(vid, i).unlink(missing_ok=True)
            clip_file(vid, i).unlink(missing_ok=True)
            scenes[i].pop("alt_prompt", None)
        if voices:
            try:
                script.apply_voice_notes(ch, sb, voices, log)
            except (Cancelled, llm.QuotaError):
                raise
            except Exception as e:  # noqa: BLE001 - read again as it was: still a new take
                log(f"Chưa sửa được cách đọc theo góp ý ({e}); đọc lại như cũ.")
            for i in voices:
                scene_files(vid, i)[0].unlink(missing_ok=True)
                scenes[i].pop("paced", None)
                scenes[i].pop("emoted", None)
        learn.add_owner_faults(ch, [t for i, t in pics.items() if i in teach])   # only what the owner asked to learn
        save_storyboard(vid, sb)
        return ", ".join([*(f"ảnh cảnh {i + 1}" for i in sorted(pics)), *(f"giọng cảnh {i + 1}" for i in sorted(voices))])

    gates.stop(vid, "pictures", items, log, fix, check=lambda: _check(vid), step_text=lambda t: db.update_video(vid, step=t), idle=idle)


def _portraits(ch: dict, sb: dict, scenes: list[dict], img_backend: str, log) -> dict[str, Path]:
    """Portrait of every cast member this video shows, made once per channel and reused. Empty when the
    channel has no face-keeping model selected (then scenes are drawn from the written look alone)."""
    from . import providers

    face = ch["config"].get("face_provider")
    if face == "comfyui":  # this machine's ComfyUI: the image workflow itself must read reference pictures
        if not images.comfy_takes_refs():
            log(f"Workflow ảnh {config.get('image_workflow')} không đọc được ảnh chân dung (cần FLUX 3 Klein): vẽ theo mô tả chữ.")
            return {}
    elif not face or not ch.get("id") or not providers.takes_refs(face):
        return {}
    elif not providers.ready(face)[0]:
        log(f"Chưa có API key cho model giữ mặt nhân vật ({face}): vẽ theo mô tả chữ.")
        return {}
    out: dict[str, Path] = {}
    for name in dict.fromkeys(x for sc in scenes for x in sc.get("cast") or []):
        who = cast.find(ch["id"], name)
        if not who:
            continue
        path = cast.portrait(ch["id"], name)
        if not path.exists():
            try:
                make_portrait(ch, who, img_backend, sb)
                log(f"Tạo ảnh chân dung chuẩn cho nhân vật: {name}.")
            except Exception as e:  # a missing portrait only means this character is drawn from text
                log(f"Chưa tạo được chân dung {name}: {e}")
                continue
        out[name] = path
    return out


def _sheet(cfg: dict, sb: dict | None) -> tuple[dict, dict]:
    """A character picture's settings: the channel's style without its backdrop words and nothing learned about the
    story's places, as sets._gen(plain=True) draws the named cast. The pool villagers came through here with the full
    style and Người làng 4 stood in a village street (the owner, 2026-12-11: "1 người bị dính background này")."""
    from .sets import plain_style

    return ({**cfg, "style_prompt": plain_style(str(cfg.get("style_prompt") or ""))},
            {**(sb or {}), "learned": [], "ref_style": ""})


def _on_grey(path: Path) -> None:
    """The person alone on plain grey, whatever the model painted behind them (cutout.plain; untouched without a cutter)."""
    from . import cutout

    cutout.plain(path)


def make_portrait(ch: dict, who: dict, backend: str | None = None, sb: dict | None = None) -> Path:
    """The reference picture of one character: head and shoulders, facing the camera, plain background.
    In a story set in the past the clothes, hair and skin follow that time and place (the portrait is reused
    in every scene that shows the face, so a modern-looking portrait would pull every one of them to today)."""
    from PIL import Image

    cfg, sb = _sheet(ch["config"], sb)
    path = cast.portrait(ch["id"], who["name"])
    tmp = path.with_suffix(".tmp.png")
    era = (sb or {}).get("period_look") or ""
    dressed = f", dressed, groomed and weathered as people really were in this time and place ({era}), clothes worn and faded by use" if era else ""
    prompt = f"Portrait of {who['look']}{dressed}, head and shoulders, facing the camera, neutral relaxed expression, plain light grey studio background, soft even lighting, sharp focus on the face"
    images.generate(_full_prompt(cfg, prompt), _negative(cfg, sb), 1024, 1024, tmp, backend=backend or cfg.get("image_provider") or config.get("image_backend"))
    Image.open(tmp).convert("RGB").save(path, "JPEG", quality=92)
    tmp.unlink(missing_ok=True)
    _on_grey(path)
    return path


def make_body(ch: dict, who: dict, portrait: Path, sb: dict | None = None) -> Path:
    """The character standing, whole body from head to shoes, drawn from their portrait (same face) on this machine."""
    from PIL import Image

    cfg, sb = _sheet(ch["config"], sb)
    path = cast.body(ch["id"], who["name"])
    tmp = path.with_suffix(".tmp.png")
    era = (sb or {}).get("period_look") or ""
    dressed = f", dressed as people really were in this time and place ({era})" if era else ""
    prompt = (f"The reference image shows {who['look'].split(',')[0]}. Full-length character reference of this same person - identical face, "
              f"hair and age - {who['look']}{dressed}: standing straight, the WHOLE body from the top of the head to the shoes in frame, "
              "front view, arms relaxed at the sides, everyday clothes fully visible, plain light grey studio background, soft even light")
    images.generate(_full_prompt(cfg, prompt), _negative(cfg, sb), 832, 1216, tmp, backend="comfyui", refs=[portrait])
    Image.open(tmp).convert("RGB").save(path, "JPEG", quality=92)
    tmp.unlink(missing_ok=True)
    _on_grey(path)
    return path


TURN = {"left": "seen from the side, in profile, facing LEFT of the frame", "right": "seen from the side, in profile, facing RIGHT of the frame",
        "back": "seen from BEHIND, back to the camera, the back of the head and clothes visible"}


def make_angle(ch: dict, who: dict, view: str) -> Path:
    """A turnaround view of a character (left, right, back), drawn from the full-length front picture: same person,
    same clothes, the whole body on a plain background."""
    from PIL import Image

    cfg, _sb = _sheet(ch["config"], None)
    front = cast.body(ch["id"], who["name"])
    if not front.exists():
        portrait = cast.portrait(ch["id"], who["name"])
        if not portrait.exists():
            make_portrait(ch, who)
        make_body(ch, who, portrait)
    if view == "front":
        return front
    path = cast.angle(ch["id"], who["name"], view)
    tmp = path.with_suffix(".tmp.png")
    # "turnaround sheet" made the model draw a sheet: two figures side by side (Người làng 2's back and left view),
    # and a cut-out of that view put the same man in a shot twice. One figure is asked for, and counted.
    prompt = (f"The reference image shows {who['look'].split(',')[0]} from the front. The SAME person - identical face, hair, age, body and the "
              f"very same clothes - {TURN[view]}: ONE single figure alone in the picture, standing straight in the middle, the WHOLE body from "
              "the top of the head to the shoes in frame, plain light grey studio background, soft even light")
    for _ in range(3):
        images.generate(_full_prompt(cfg, prompt), _negative(cfg, _sb), 832, 1216, tmp, backend="comfyui", refs=[front])
        if figures(tmp) in (1, -1):
            break
    Image.open(tmp).convert("RGB").save(path, "JPEG", quality=92)
    tmp.unlink(missing_ok=True)
    _on_grey(path)
    return path


def figures(picture: Path) -> int:
    """How many figures stand side by side in a character picture: the person cut out (the cut-out step's own matting,
    so a drawn village behind them doesn't count), then runs of columns the cut-out fills over a fifth of the height,
    at least 6% of the width each, gaps under 3% of the width bridged. -1 when it cannot be told (no matting)."""
    import numpy as np
    from PIL import Image

    try:
        from .cutout import _cut
        alpha = _cut(Image.open(picture).convert("RGB")).getchannel("A").resize((208, 304))
    except Exception:  # noqa: BLE001 - without the matting model the picture is kept as drawn
        return -1
    fg = np.asarray(alpha) > 128
    h, w = fg.shape
    cols = fg.sum(axis=0) > h * .2
    runs, start, gap = [], None, 0
    for x, on in enumerate(list(cols) + [False] * (int(w * .03) + 1)):
        if on:
            start, gap = (x if start is None else start), 0
        elif start is not None:
            gap += 1
            if gap > w * .03:
                runs.append(x - gap + 1 - start)
                start, gap = None, 0
    return sum(1 for r in runs if r >= w * .06)


def _bodies(ch: dict, sb: dict, faces: dict[str, Path], log) -> dict[str, Path]:
    """Full-length pictures of the cast this video shows (made once per channel, from the portraits)."""
    out: dict[str, Path] = {}
    for name, portrait in faces.items():
        who = cast.find(ch["id"], name)
        path = cast.body(ch["id"], name)
        if who and not path.exists():
            try:
                make_body(ch, who, portrait, sb)
                log(f"Tạo ảnh toàn thân chuẩn cho nhân vật: {name} (giữ dáng người và quần áo ở các cảnh rộng).")
            except Exception as e:  # noqa: BLE001 - without it the portrait is used, as before
                log(f"Chưa tạo được ảnh toàn thân {name}: {e}")
                continue
        if path.exists():
            out[name] = path
    return out


PLACE_SHOTS = ("wide", "medium", "group_back", "low_angle", "over_shoulder")


SHEET_RULES = 2    # how a side's costume sheet is drawn (2: one man, empty hands, one sheathed blade)
MASTER_RULES = 2   # the rules a reference picture was approved under: one approved under older rules is checked again


USABLE = 6   # a sheet that never passed is still drawn from when its best try scored this much (of 10)


def _usable(path: Path) -> bool:
    """A sheet that passed, or whose best try was near enough; one kept at a low score is not a reference."""
    kept = path.with_suffix(f".kept{MASTER_RULES}")
    try:
        return not kept.exists() or path.with_suffix(f".ok{MASTER_RULES}").exists() or int(float(kept.read_text(encoding="utf-8") or 0)) >= USABLE
    except (OSError, ValueError):
        return True


def _asks(sb: dict, sc: dict) -> str:
    """What a scene's picture is asked to show: its prompt and its place's look (both go into what is drawn)."""
    return f"{sets.drawn_words(sc, sb)} {sets.place_look(sb, sc)}"


def people_words(sc: dict, looks: dict[str, str]) -> str:
    """Each person the picture must show, with their whole look, for the picture check: it judged faces and clothes
    blind (Tập 4 scene 14 passed with Huệ in pink and the tiniest old woman of the village bigger than her son)."""
    as_ = sc.get("cast_as") or {}
    names = [f["who"] for f in sc.get("layout") or [] if f.get("who") and f["who"] != "extra"] or list(sc.get("cast") or [])
    if sc.get("spec"):   # the spec's people, not the old blocking's (#129 scene 236: four boxed for a talk of two)
        from . import scenespec

        names = scenespec.seen(sc["spec"])
    rows = []
    for who in dict.fromkeys(names):
        look = looks.get(as_.get(who, who)) or looks.get(who) or ""
        if look:
            rows.append(f"{as_.get(who, who)}: {look[:420]}")
    return " | ".join(rows[:5])


def face_files(cid: int) -> dict[str, str]:
    """Each character's own face picture, by name (those drawn)."""
    return {c["name"]: str(f) for c in cast.load(cid) if (f := cast.portrait(cid, c["name"])).exists()}


def faces_seen(sb: dict, sc: dict) -> list[tuple[str, str]]:
    """[(name, face picture)] of the named people the scene's blocking turns toward the viewer (at most two): what
    their faces in the picture are checked against. Tập 4 scene 6 (2026-12-07): Thảo drawn young, round and smiling
    for the gaunt weathered face of her picture, and the check, never shown that picture, let it through."""
    faces, as_ = sb.get("_faces") or {}, sc.get("cast_as") or {}
    out = []
    if sc.get("spec"):
        from . import scenespec

        return [(n, faces[n]) for n in scenespec.seen(sc["spec"], faces_only=True) if n in faces][:2]
    for f in layout.people(sc.get("layout")):
        name = as_.get(f["who"], f["who"])
        if f["who"] != "extra" and f.get("facing") != "back" and name in faces and name not in dict(out):
            out.append((name, faces[name]))
    return out[:2]


def keep_version(img: Path, label: str) -> Path | None:
    """A scene picture about to be replaced or put aside, kept as one of the scene's versions: images/versions/NNN/
    <when drawn>_<label>.png (the owner, 2026-12-08: "trang review có hiện được các version của một cảnh, tôi có thể
    chọn lại version cũ nếu thích"). The same picture is kept once. Returns the kept file, None when nothing was kept."""
    try:
        if not img.is_file():
            return None
        d = img.parent / "versions" / img.stem.split(".")[0]
        d.mkdir(parents=True, exist_ok=True)
        raw = img.read_bytes()
        for f in d.glob("*.png"):
            if f.stat().st_size == len(raw) and f.read_bytes() == raw:
                return f
        at = img.stat().st_mtime
        out = d / f"{dt.datetime.fromtimestamp(at).strftime('%m%d-%H%M%S')}_{re.sub(r'[^a-z0-9-]+', '-', label.lower())[:30]}.png"
        out.write_bytes(raw)
        os.utime(out, (at, at))
        return out
    except OSError:
        return None   # a version not kept never stops the drawing


STATE_PLATE = re.compile(r"__(gone_[0-9a-f]{8}|night|dusk)(__|$)")   # sets.plate's state and hour pictures


def stale_pictures(vid: int, ch: dict, cfg: dict, sb: dict, boxes: bool, log=None, recheck=None) -> list[int]:
    """Scene pictures drawn before what they are drawn from now - their place's picture, a character's picture (face,
    body), an object's - are put aside in images/old/ and drawn again. Tập 4 (the owner, 2026-12-07): 163 pictures
    drawn on a rented GPU with the characters and places of that time were kept as "passed", against the new Thảo,
    the new courtyard and its haystack. Returns the scenes put aside."""
    size = images.size_for(cfg.get("format") or "16:9")
    out = []
    follows = {j for fs in reuse.groups(sb["scenes"]).values() for j in fs} if _reuse_on(cfg) else set()
    for i, sc in enumerate(sb["scenes"]):
        img = scene_files(vid, i)[1]
        if not img.exists() or i in follows:   # (a follower is cut again from its master: reuse.py)
            continue
        try:
            _, got = set_brief(ch, cfg, sb, sc, size, boxes)
        except Exception:  # noqa: BLE001 - a brief that cannot be built here is the drawing's business, not this check's
            continue
        refs = [Path(f) for _, f in got]
        if sc.get("setup"):
            refs.append(sets.plate(ch["id"], *sc["setup"].split("|", 1)))
        for name in sc.get("cast") or []:
            n = (sc.get("cast_as") or {}).get(name, name)
            refs += [f for f in (cast.portrait(ch["id"], n), cast.body(ch["id"], n)) if f.exists()]
        at = img.stat().st_mtime
        newer = [f for f in refs if not f.exists() or f.stat().st_mtime > at]
        # a place's state or hour picture (the pen pulled down, the room at night) drawn after the scene's picture: the
        # picture is looked at again for that (recheck: the picture check, no GPU), not drawn again blind. Tập 4,
        # 2026-12-08: 40 pictures were put aside when those were first drawn - the night rooms of Bà Nhung were already
        # lamp-lit ("mất công thật", "tạm chấp nhận"), while Thảo's room with a daylit doorway still had to be drawn again
        if newer and all(STATE_PLATE.search(f.stem) for f in newer):
            try:
                keep = recheck is not None and bool(recheck(i, img))
            except Exception:  # noqa: BLE001 - not looked at: kept, as before the state pictures existed
                keep = True
            if recheck is None or keep:
                img.touch()   # (looked at against them: not asked again)
                continue
        if newer:
            keep_version(img, "cat-di-ve-lai")
            old = img.parent / "old"
            old.mkdir(exist_ok=True)
            img.replace(old / img.name)
            out.append(i)
    if out and log:
        log(f"{len(out)} ảnh cảnh vẽ trước ảnh nhân vật/địa điểm hiện tại: cất vào images/old và vẽ lại "
            f"(cảnh {', '.join(str(i + 1) for i in out[:20])}{'…' if len(out) > 20 else ''}).")
    return out


def _visible_cast(sc: dict) -> list[str]:
    from .flow_pack import _in_frame
    if sc.get("spec") and not sc.get("zoomed"):   # the spec's people are the picture's (scenespec.py), never the old staging's
        from . import scenespec

        return scenespec.seen(sc["spec"])
    if sc.get("zoomed"):
        return [sc["zoomed"]]
    if sc.get("shot") in ("hands", "object") or (sc.get("staged") or {}).get("frame") == "insert":
        return []
    return _in_frame(sc, {})


def _cast_note(sc: dict) -> str:
    if sc.get("spec"):   # its compiled words and references already say who, each once
        return ""
    names = _visible_cast(sc)
    if not names:
        return ""
    note = f"Visible cast: exactly {len(names)} ({', '.join(names)}), each once. "
    if len(names) >= 3:
        note += "Separate the silhouettes. Stagger depth, show secondary figures in profile or from behind. "
    return note


def _seen_as(sb: dict, sc: dict) -> dict:
    """The scene as its picture check reads it: with its place's look, which is drawn into the picture too (the check
    saw the prompt alone, and a thing the place's look asked for came out as a fault no one wanted)."""
    here = sets.place_look(sb, sc)   # as it is drawn: what is pulled down by now left out, none for an insert
    if (sc.get("spec") or {}).get("frame") in ("close", "hands", "object"):
        here = ""   # (a spec's face, hands or thing alone is drawn without the place's look: scenespec.brief)
    # the moment around it: the check judged each picture alone and missed a scene's place in the story (the owner,
    # Tập 4: "review the story's context")
    all_ = sb.get("scenes") or []
    at = next((k for k, x in enumerate(all_) if x is sc), None)
    around = {} if at is None else {"before": all_[at - 1].get("narration", "") if at > 0 else "",
                                    "after": all_[at + 1].get("narration", "") if at + 1 < len(all_) else ""}
    # a picture held through a passage (reuse.plan_chapters) is written for the passage (scenespec._row): judged by its
    # first line alone, everyone else of the passage would be "extra people"
    if at is not None and any((x.get("reuse") or {}).get("hold") and (x.get("reuse") or {}).get("from") == at for x in all_):
        around["narration"] = (f"{sc.get('narration', '')} (This picture stays on screen through the passage that follows: "
                               "it shows the place and the people of the whole passage in lasting poses, not only this line.)")
    sc = {**sc, **around, "visible_cast": _visible_cast(sc), "strict_qa": True, "owner_faults": sb.get("_owner_faults") or [], "channel": sb.get("_channel"),
          "real_events": bool(sb.get("_real_events")),
          "lessons": learn.lessons(sb["_channel"]) if sb.get("_channel") else [],
          "blocking": sets.blocking_words(sc, sb.get("_looks") or {}),
          "people": people_words(sc, sb.get("_looks") or {}), "faces": faces_seen(sb, sc)}
    from . import rules

    sc["live_note"] = str(rules.hook("check_note", "", sc) or "")   # data/rules/hooks.py, read live
    said = sets.drawn_words(sc, sb)   # the same words the drawing got (those written from the computed blocking, when it has them)
    from . import scenetests

    sc["tests_image"] = scenetests.of(sc, "image")   # the director's tests, read before the words are changed below
    return {**sc, "image_prompt": f"{said} The place: {here}" if here else said}


def _sheet_brief(what: str, intended: str, sb: dict) -> dict:
    """What a reference picture is checked against. The faults the channel's model keeps adding are named as part of
    what it must show: a wall clock is small in a wide view of a yard and was let through as a small flaw (video #81's
    granary yard), and every scene drawn from that picture then had it and was rejected for it."""
    bad = learn.hard_avoids(sb, intended)   # (less what the place itself is described with; period faults only)
    must = f" Every scene will copy this picture, so NOTHING of these may be anywhere in it, however small: {', '.join(bad)}." if bad else ""
    return {"image_prompt": intended.rstrip(". ") + "." + must, "narration": f"Reference sheet: {what}",
            "real_events": bool(sb.get("_real_events")) and "thumbnail" in what}   # (a cast sheet shows its face)


def _master_ok(path: Path, what: str, intended: str, sb: dict, log) -> bool:
    """A reference picture made before, approved again under the current rules (once: a mark file keeps the answer).
    False when it fails now, so it is drawn again."""
    mark = path.with_suffix(f".ok{MASTER_RULES}")
    if mark.exists() or path.with_suffix(f".kept{MASTER_RULES}").exists() or not (config.get("image_qa") and script.has_key()):
        return True   # approved, or already the best of its tries under these rules (not drawn again at every restart)
    try:
        ok, problem, _ = script.check_image_scored(path, _sheet_brief(what, intended, sb), script.period_note(sb, intended))
    except llm.QuotaError:
        raise
    except script.ScriptError:
        return True
    if ok:
        mark.write_text("ok", encoding="utf-8")
        return True
    log(f"Duyệt lại bản mẫu {what} theo luật mới: chưa đạt ({problem}), vẽ lại.")
    return False


def _master(make, path: Path, what: str, intended: str, sb: dict, log, tries: int = 3, bare=None) -> bool:
    """A reference every scene will be drawn from (a side's soldier, a place) is checked before it is used, the way a
    studio approves its model sheets before production: a wrong one would be copied into every scene. Drawn up to
    `tries` times with what was wrong; the best try is kept. bare(note): the same drawing without the photographs -
    the last try when the ones drawn from them kept failing (what the photo shows is then what goes wrong)."""
    qa = bool(config.get("image_qa")) and script.has_key()
    best, best_score, note = path.with_suffix(".best.png"), -1, ""
    for attempt in range(tries):
        if bare is not None and attempt == tries - 1 and attempt > 0:
            log(f"Bản mẫu {what}: lần cuối vẽ không theo ảnh thật (ảnh thật làm sai).")
            bare(note)
        else:
            make(note)
        if not qa:
            return True
        try:
            ok, problem, score = script.check_image_scored(path, _sheet_brief(what, intended, sb), script.period_note(sb, intended))
        except llm.QuotaError:
            raise
        except script.ScriptError:
            return True
        if ok:
            best.unlink(missing_ok=True)
            path.with_suffix(f".ok{MASTER_RULES}").write_text("ok", encoding="utf-8")
            log(f"Duyệt bản mẫu {what}: đạt" + (f" (lần {attempt + 1})." if attempt else "."))
            return True
        if score > best_score:
            best_score = score
            shutil.copyfile(path, best)
        note = f" Important: {problem}"
        log(f"Duyệt bản mẫu {what}: chưa đạt ({problem})" + (", vẽ lại." if attempt + 1 < tries else f", giữ bản tốt nhất ({best_score}/10)."))
    if best.exists():
        best.replace(path)
    path.with_suffix(f".kept{MASTER_RULES}").write_text(str(best_score), encoding="utf-8")
    return best_score >= USABLE   # shots drawn over the place's picture (not the views from afar, which would copy it)


ARMED = re.compile(r"\b(soldiers?|warriors?|troops?|army|armies|infantry|cavalry|horsemen|riders?|archers?|guards?|sentr(?:y|ies)|generals?|commanders?|officers?|"
                   r"fleet|marines?|sailors?|spearmen|crossbowmen|militia|fighters?|battle|charge|attack|ambush|siege)\b", re.I)


SHEET_SHOTS = ("medium", "group_back", "over_shoulder", "low_angle")   # where a side's costume sheet is a reference
MOUNTED = re.compile(r"\b(horses?|horseback|horsemen|riders?|rides?|rode|riding|mounted|cavalry|gallop\w*|boats?|ships?|junks?|fleet|oars?|rowing|rowers?|sail\w*|elephants?)\b", re.I)


def no_lettering(look: str) -> str:
    """A look without the words written on things ('the words "Sát Thát" (殺韃) tattooed on the arm' -> 'dark marks
    tattooed on the arm'): an image model writes them as garbled text, which the picture check then rejects every time."""
    import re

    cjk = r"⺀-鿿가-힯"
    t = re.sub(rf"\s*\([^)]*[{cjk}][^)]*\)", "", look)          # (殺韃)
    t = re.sub(rf"[{cjk}]+", "", t)
    t = re.sub(r"\b(the )?(words?|characters?|letters?|inscriptions?|slogans?)\s+[\"“'‘][^\"”'’]{1,40}[\"”'’]", "dark marks", t, flags=re.I)
    t = re.sub(r"\s*[\"“][^\"”]{1,40}[\"”]", "", t)
    return re.sub(r"\s{2,}", " ", t).strip()


def _faction_refs(sb: dict, proj: Path, cfg: dict, photos: dict[str, list[Path]], log) -> dict[str, Path]:
    """One full-length soldier of each side, dressed and armed as in the real pictures found for it: every scene that
    shows that side is drawn from it, so its arms are of that people and time and the two sides look different."""
    out: dict[str, Path] = {}
    (proj / "factions").mkdir(exist_ok=True)
    for f in sb.get("factions") or []:
        path = proj / "factions" / f"{cast.slug(f['name'])}.png"
        pics = photos.get(f["name"].lower()) or []
        look = no_lettering(f["look"])
        key = hashlib.sha1(json.dumps([SHEET_RULES, look, cfg.get("style_prompt")]).encode()).hexdigest()
        keyf = path.with_suffix(".key")
        if path.exists() and (not keyf.exists() or keyf.read_text(encoding="utf-8") != key
                              or not _master_ok(path, f"trang phục {f['name']}", f"A soldier of the {f['name']}: {look}", sb, log)):
            path.unlink(missing_ok=True)
            for mark in (f".ok{MASTER_RULES}", f".kept{MASTER_RULES}"):
                path.with_suffix(mark).unlink(missing_ok=True)
        if not path.exists():
            if not pics:
                continue
            prompt = (f"The reference pictures show real arms, armour and dress of the {f['name']} in that period. Full-length costume "
                      f"reference of ONE {f['name']} foot soldier standing upright, front view, the whole body from head to feet in frame, "
                      f"arms relaxed at his sides, hands EMPTY: {look}. He wears the clothes, armour and headgear described and carries "
                      "exactly ONE weapon, a sheathed blade at the belt; no shield, bow, spear, banner, horse or boat in the picture (the "
                      "description's other arms are for the scenes, not for this sheet). "
                      "Follow the reference pictures for the exact shape of the helmet, armour and clothes; a plain, empty, light grey studio "
                      "background with nothing behind him, soft even light, nobody else; no writing, letters or characters anywhere (a tattoo as plain marks)")
            try:
                plain = prompt.replace("Follow the reference pictures for the exact shape of the helmet, armour, weapons and clothes; ", "")
                _master(lambda note, prompt=prompt, pics=pics, path=path: images.generate(_full_prompt(cfg, prompt + note, sb), _negative(cfg, sb), 832, 1216, path, backend="comfyui", refs=pics[:3]),
                        path, f"trang phục {f['name']}", prompt, sb, log,
                        bare=lambda note, plain=plain, path=path: images.generate(_full_prompt(cfg, plain + note, sb), _negative(cfg, sb), 832, 1216, path, backend="comfyui"))
                keyf.write_text(key, encoding="utf-8")
                log(f"Vẽ ảnh mẫu trang phục: {f['name']} (theo {min(3, len(pics))} ảnh tham khảo thật).")
            except Exception as e:  # noqa: BLE001 - that side is drawn from the words alone
                log(f"Chưa vẽ được ảnh mẫu {f['name']}: {e}")
                continue
        if not _usable(path):
            log(f"Ảnh mẫu trang phục {f['name']} không đạt sau các lần vẽ: phe này vẽ theo lời tả.")
            continue
        out[f["name"]] = path
    return out


def _place_refs(sb: dict, scenes: list[dict], proj: Path, cfg: dict, log, photos: dict[str, list[Path]] | None = None) -> dict[str, Path]:
    """One picture of each place the story comes back to (two scenes or more), empty of people: every scene there is
    drawn from it, so the kitchen stays the same kitchen. Made per video, on this machine."""
    looks = {p["name"]: p["look"] for p in sb.get("places") or [] if p.get("look")}
    count: dict[str, int] = {}
    for sc in scenes:
        if sc.get("place") in looks and sc.get("shot") in PLACE_SHOTS:
            count[sc["place"]] = count.get(sc["place"], 0) + 1
    out: dict[str, Path] = {}
    (proj / "places").mkdir(exist_ok=True)
    for name in [n for n, c in sorted(count.items(), key=lambda x: -x[1]) if c >= 2][:4]:
        path = proj / "places" / f"{cast.slug(name)}.png"
        prompt = f"Wide view of {name}: {looks[name]}. A deserted, quiet, empty place, eye-level, clear daylight unless the description says otherwise"
        pics = (photos or {}).get(name.lower()) or []
        if pics:   # photographs of the real place: its land and light, drawn in the video's style
            prompt = f"The reference photographs show the real {name}. Draw this place as it was in the story's time, with the same land, water and light: {prompt}"
        # drawn again when what it is drawn from changed (a new description, real photographs found, or a picture
        # made before these rules): every scene there copies it
        # (the learned words are not part of it: a rule learned halfway through a video would draw its place again, and
        # the scenes still to come would show another yard than the ones already drawn)
        key = hashlib.sha1(json.dumps([prompt, [p.name for p in pics[:2]], cfg.get("style_prompt")]).encode()).hexdigest()
        keyf = path.with_suffix(".key")
        if path.exists() and (not keyf.exists() or keyf.read_text(encoding="utf-8") != key or not _master_ok(path, f"bối cảnh {name}", prompt, sb, log)):
            path.unlink(missing_ok=True)
        if not path.exists():
            try:
                # the place's own look only: the story's general look would carry another country's land into it
                plain = f"Wide view of {name}: {looks[name]}. A deserted, quiet, empty place, eye-level, clear daylight unless the description says otherwise"
                _master(lambda note, prompt=prompt, pics=pics, path=path: images.generate(_full_prompt(cfg, prompt + note, sb, era=False), _negative(cfg, sb) + ", people, person, figure", 1216, 832, path, backend="comfyui", refs=pics[:2] or None),
                        path, f"bối cảnh {name}", prompt, sb, log,
                        bare=(lambda note, plain=plain, path=path: images.generate(_full_prompt(cfg, plain + note, sb, era=False), _negative(cfg, sb) + ", people, person, figure", 1216, 832, path, backend="comfyui")) if pics else None)
                keyf.write_text(key, encoding="utf-8")
                log(f"Vẽ ảnh bối cảnh chuẩn: {name} (các cảnh ở đây giữ cùng một nơi).")
            except Exception as e:  # noqa: BLE001
                log(f"Chưa vẽ được ảnh bối cảnh {name}: {e}")
                continue
        if not _usable(path):
            log(f"Ảnh bối cảnh {name} không đạt sau các lần vẽ: các cảnh ở đó vẽ theo lời tả, không theo ảnh này.")
            continue
        out[name] = path
    return out


def _sync_sb_cast_for_ext(cid: int, sb: dict) -> None:
    """Ensure any characters introduced in storyboard.json exist in the channel cast list for the Chrome Extension."""
    existing = cast.load(cid)
    have = {cast.slug(c.get("name") or "") for c in existing}
    added = False
    for raw in (sb.get("characters") or sb.get("cast") or []):
        if isinstance(raw, dict):
            name = str(raw.get("name") or "").strip()
            look = str(raw.get("look") or raw.get("description") or raw.get("appearance") or "").strip()
        else:
            name, look = str(raw or "").strip(), ""
        slug = cast.slug(name)
        if name and slug and slug not in have:
            existing.append({"name": name, "look": look})
            have.add(slug)
            added = True
    if added:
        cast.save(cid, existing)


def _flow_ext_pause(vid: int, ch: dict, sb: dict, stage_name: str, missing: list[int], total: int, log) -> None:
    """Stop cleanly at status='gate' so the owner draws/approves each prompt manually in Chrome Extension on Google Flow."""
    v = db.get_video(vid) or {}
    meta = dict(v.get("meta") or {})
    meta["flow_wait"] = {
        "stage": stage_name,
        "missing": [int(i) for i in missing],
        "total": int(total),
        "done": max(0, int(total) - len(missing)),
        "since": int(time.time()),
    }
    label = "clip" if stage_name == "clips" else "ảnh cảnh"
    step_txt = f"Chờ vẽ thủ công trên Google Flow ({len(missing)}/{total} {label} qua Chrome Extension)"
    db.update_video(vid, stage=stage_name, step=step_txt, meta=meta)
    try:
        from . import studio_api

        studio_api.set_active_push(
            cid=ch["id"],
            vid=vid,
            tab="clips" if stage_name == "clips" else "scenes",
            scene_index=int(missing[0]) if missing else 0,
            auto_inject=False,
        )
    except Exception:  # noqa: BLE001
        pass
    log(f"Google Flow (Extension thủ công): còn {len(missing)}/{total} {label} cần bạn duyệt & tạo trên Flow. "
        f"Bấm 'Vẽ trên Flow (Extension)' trong app để nạp từng cảnh, xong bấm 'Đủ ảnh/clip — Dựng tiếp'.")
    raise gates.GateStop(step_txt)


def make_thumb_bg(ch: dict, sb: dict, bg: Path, img_backend: str | None = None, log=print) -> None:
    """The thumbnail picture, drawn from the cast's portraits when the channel keeps faces."""
    cfg = ch["config"]
    img_backend = img_backend or cfg.get("image_provider") or config.get("image_backend")
    tw, th = (768, 1344) if cfg["format"] == "short" else (1280, 720)
    prompt = _full_prompt(cfg, sb.get("thumbnail_prompt") or sb["scenes"][0]["image_prompt"], sb)
    want = list(sb.get("thumbnail_cast") or [])
    if cfg.get("thumb_face") and cfg["thumb_face"] not in want:   # the channel's face on every thumbnail
        want.insert(0, cfg["thumb_face"])
    if flowdraw.manual_ext(cfg):
        # Manual Chrome Extension mode: NEVER invoke Playwright. Reuse the best Flow-drawn scene image (or dark fallback).
        from PIL import Image, ImageDraw, ImageOps

        imgs_dir = bg.parent / "images"
        pick = None
        if imgs_dir.is_dir():
            for cand in sorted(imgs_dir.glob("scene_*.png")):
                pick = cand
                break
        if pick and pick.exists():
            with Image.open(pick) as im:
                ImageOps.fit(im.convert("RGB"), (tw, th), method=Image.Resampling.LANCZOS).save(bg, "PNG")
        else:
            canvas = Image.new("RGB", (tw, th), (15, 21, 34))
            dr = ImageDraw.Draw(canvas)
            for y in range(th):
                t = y / max(1, th - 1)
                dr.line([(0, y), (tw, y)], fill=(int(15 + 20 * t), int(21 + 26 * t), int(34 + 44 * t)))
            canvas.save(bg, "PNG")
        log("Thumbnail dùng ảnh nền từ bộ ảnh Google Flow đã duyệt (bạn có thể đổi ảnh nền trực tiếp ở tab Duyệt & Đăng).")
        return
    if flowdraw.on(cfg) and ch.get("id"):
        # a Flow channel's film is drawn from its character sheets on Flow: the thumbnail too, so its faces are the
        # film's own (the ComfyUI portraits below drew strangers for Rơm Vàng; Antigravity review 2026-12-17)
        refs = []
        for n in want[:2]:
            for v in ("front", "portrait"):
                p = sets.pic(ch["id"], n, v)
                if p.exists():
                    refs.append(p)
                    break
        named = [n for n in want[:2]]
        words = prompt + (" The people are " + " and ".join(named) + ", exactly as in the reference pictures: the same faces, "
                          "hair and clothes." if refs else "") + " A YouTube thumbnail picture: no text, letters or signs."
        flowdraw.draw(ch["id"], cfg, words, tw, th, bg, refs=refs, log=log)
        return
    faces = _portraits(ch, sb, [{"cast": want}], img_backend, log) if want else {}
    who = [n for n in want if n in faces]
    with images.drawing_on(prefer_helper=True):   # a helper on the network draws it when one is free (this machine animates)
        if who:
            images.generate(_with_faces(prompt, who, ch), _negative(cfg, sb), tw, th, bg, backend=cfg["face_provider"], refs=[faces[n] for n in who])
        else:
            images.generate(prompt, _negative(cfg, sb), tw, th, bg, backend=img_backend)


THUMB_BADGE = (0.75, 0.75)   # from here right and down is YouTube's duration badge: nothing important there
THUMB_SAFE = (0.025, 0.04, 0.88, 0.94)   # x0, y0, x1, y1: the right edge is also cropped in some phone feeds (the left is not)


def thumb_layout_problems(text: list[float] | None, faces: list[list[float]]) -> str:
    """The layout rules, measured on the finished thumbnail: the text (its real ink) and the faces stay out of the
    duration badge's corner and inside the safe area, and the text never covers a face. "" when all hold."""
    out = []
    bx, by = THUMB_BADGE
    x0, y0, x1, y1 = THUMB_SAFE
    boxes = [("chữ", text)] if text else []
    boxes += [("khuôn mặt", [f[0], f[1], f[0] + f[2], f[1] + f[3]]) for f in faces or []]
    for what, (a, b, c, d) in boxes:
        if c > bx + 0.02 and d > by + 0.02:
            out.append(f"{what} lấn vào góc dưới bên phải (chỗ YouTube hiện thời lượng)")
        if what == "chữ" and (a < x0 - 0.01 or b < y0 - 0.01 or c > x1 + 0.01 or d > y1 + 0.01):
            out.append("chữ ra sát mép (có thể bị cắt trên điện thoại)")
        if what == "khuôn mặt" and c > x1 + 0.04:
            out.append("khuôn mặt sát mép phải (bị cắt trên điện thoại)")
    if text:
        for f in faces or []:
            fx0, fy0, fx1, fy1 = f[0], f[1], f[0] + f[2], f[1] + f[3]
            ix, iy = max(0.0, min(text[2], fx1) - max(text[0], fx0)), max(0.0, min(text[3], fy1) - max(text[1], fy0))
            if ix * iy > 0.15 * max(1e-6, f[2] * f[3]):
                out.append("chữ đè lên khuôn mặt")
                break
    return "; ".join(dict.fromkeys(out))


def make_thumbnail_set(ch: dict, sb: dict, proj: Path, img_backend: str, log, recent: list[str] | None = None) -> bool:
    """Three thumbnails of different kinds, each picture checked for its period, the text laid out and measured
    against the layout rules, then all three judged at phone and feed size: the best becomes thumbnail.jpg, the
    others thumb_ab_2.jpg and thumb_ab_3.jpg for a Test & Compare in YouTube Studio. sb["thumb_set"] records them.
    False when it could not be done (the single-thumbnail way is used then)."""
    from PIL import Image

    cfg = ch["config"]
    sb["_real_events"] = cfg.get("content_type") not in script.STORY_KINDS   # (its drafts' check: _sheet_brief)
    concepts = script.thumbnail_concepts(ch, sb, recent, log)
    if len(concepts) < 2:
        return False
    made = []
    for k, c in enumerate(concepts):
        bg = proj / f"thumb_bg_{k + 1}.png"
        out = proj / f"thumb_ab_{k + 1}.jpg"
        sub = {**sb, "thumbnail_prompt": c["prompt"], "thumbnail_cast": c["cast"]}
        try:
            _master(lambda note, sub=sub, bg=bg: make_thumb_bg(ch, {**sub, "thumbnail_prompt": sub["thumbnail_prompt"] + note}, bg, img_backend, log),
                    bg, f"thumbnail {c['kind']}", c["prompt"], sb, log)
        except llm.QuotaError:
            raise
        except Exception as e:  # noqa: BLE001 - this concept is left out
            log(f"Chưa vẽ được thumbnail kiểu {c['kind']}: {e}")
            continue
        accent = thumbnail.standout_accent(bg, thumbnail.accent_from(bg) or sb.get("thumb_accent") or cfg.get("thumb_color") or "#FFE600")
        design = None
        try:
            if cfg.get("thumb_style") == "jp_news":
                raise _NoDesign   # the card has its fixed places: no designer's layout to ask for
            design = script.design_thumbnail(bg, c["lines"], c["highlight"], cfg["format"], accent)
        except llm.QuotaError:
            raise
        except _NoDesign:
            pass
        except Exception as e:  # noqa: BLE001
            log(f"Bỏ qua bước đặt chữ thumbnail {c['kind']}: {e}")
        if design:
            design["accent"] = accent   # the picture's own colour, not one picked to stand out from it
        text = thumbnail.compose(bg, out, c["lines"], c["highlight"], cfg["language"], cfg["format"], accent, sb.get("thumb_layout") or "",
                                 cfg.get("thumb_font") or "", design=design, look=thumb_look(cfg))
        made.append({**c, "bg": bg, "file": out, "text": text, "design": design, "accent": accent})
    if len(made) < 2:
        return False

    def sized(paths: list[Path], width: int) -> list[Path]:
        res = []
        for p in paths:
            im = Image.open(p).convert("RGB")
            im = im.resize((width, max(1, round(im.height * width / im.width))), Image.LANCZOS)
            q = p.with_name(f"{p.stem}_{width}.png")
            im.save(q)
            res.append(q)
        return res

    for round_ in range(2):   # judged, the layout rules measured; a layout that breaks them is redone once
        scores = script.score_thumbnails(sized([m["file"] for m in made], 120), sized([m["file"] for m in made], 320), sb)
        redo = False
        for m, s in zip(made, scores):
            m["score"], m["faces"] = s, s["faces"]
            m["rules"] = thumb_layout_problems(m["text"], s["faces"])
            if m["rules"] and round_ == 0 and m["design"] is not None:
                try:
                    d = script.design_thumbnail(m["bg"], m["lines"], m["highlight"], cfg["format"], m["accent"], feedback=m["rules"])
                except llm.QuotaError:
                    raise
                except Exception:  # noqa: BLE001
                    d = None
                if d:
                    d["accent"] = m["accent"]
                    m["design"] = d
                    m["text"] = thumbnail.compose(m["bg"], m["file"], m["lines"], m["highlight"], cfg["language"], cfg["format"], m["accent"],
                                                  sb.get("thumb_layout") or "", cfg.get("thumb_font") or "", design=d, look=thumb_look(cfg))
                    redo = True
        if not redo:
            break

    def total(m: dict) -> float:
        s = m["score"]
        return s["focus"] + s["legible"] * 1.2 + s["curiosity"] * 1.3 - (6 if not s["period_ok"] else 0) - (3 if m["rules"] else 0)

    made.sort(key=total, reverse=True)
    for k, m in enumerate(made):
        target = proj / ("thumbnail.jpg" if k == 0 else f"thumb_ab_{k + 1}.tmp.jpg")
        shutil.copyfile(m["file"], target)
    for k in range(1, len(made)):
        (proj / f"thumb_ab_{k + 1}.tmp.jpg").replace(proj / f"thumb_ab_{k + 1}.jpg")
    shutil.copyfile(proj / "thumbnail.jpg", proj / "thumb_ab_1.jpg")
    for p in proj.glob("thumb_ab_*_120.png"):
        p.unlink(missing_ok=True)
    for p in proj.glob("thumb_ab_*_320.png"):
        p.unlink(missing_ok=True)
    sb["thumb_set"] = [{"n": k + 1, "kind": m["kind"], "lines": m["lines"], "score": m["score"], "rules": m["rules"], "total": round(total(m), 1)}
                       for k, m in enumerate(made)]
    best = made[0]
    sb["thumbnail_lines"], sb["thumbnail_highlight"], sb["thumb_design"] = best["lines"], best["highlight"], best["design"]
    log("Thumbnail: chọn kiểu " + best["kind"] + f" (điểm {total(best):.0f}); " + "; ".join(
        f"{m['kind']} {total(m):.0f}" + (f" - {m['score']['problem']}" if m['score']['problem'] else "") for m in made[1:])
        + ". 3 bản để thử A/B nằm trên portal.")
    return True


class _NoDesign(Exception):
    """A thumbnail look with fixed places (jp_news) asks no designer for a layout."""


def thumb_look(cfg: dict) -> dict:
    """The channel's text look for thumbnails (thumbnail.compose `look`): "" = the usual bold one, "cute" = cutetext.py."""
    host = ""
    if cfg.get("puppet"):   # the channel's host stands on its thumbnail (jp_news), surprised
        f = config.DATA / "puppets" / str(cfg["puppet"]) / f"{cfg.get('thumb_pose') or 'surprise'}.png"
        host = str(f) if f.exists() else ""
    return {"style": cfg.get("thumb_style") or "", "outline": cfg.get("thumb_outline") or "", "icon": cfg.get("thumb_icon") or "",
            "host": host, "frame": cfg.get("thumb_color") or "",
            # a poster's corner tag: "VIETSUB" for a channel that subtitles others' films, none for one making its own
            "tag": str(cfg["thumb_tag"]) if "thumb_tag" in cfg else ("" if flowdraw.on(cfg) else "VIETSUB")}


def poster_text(title: str) -> tuple[str, str]:
    """A drama title -> (the film's name, its episode number as two digits or ""): "[Vietsub] Du Học Sinh Đông Bắc
    Thu Phục Idol Hàn - Tập 1" -> ("Du Học Sinh Đông Bắc Thu Phục Idol Hàn", "01")."""
    t = re.sub(r"^\s*[\[【(][^\]】)]*[\]】)]\s*", "", title or "").strip()
    m = re.search(r"\s*[-–|:·]?\s*(?:Tập|Tap|Ep\.?|EP)\s*(\d+)\s*$", t, re.I)
    if not m:
        return t, ""
    return t[: m.start()].strip(" -–|:·"), f"{int(m.group(1)):02d}"


def compose_thumb(sb: dict, cfg: dict, bg: Path, thumb: Path) -> None:
    if cfg.get("thumb_style") == "poster":   # a drama poster: the film's name and episode, not a hook line
        name, ep = poster_text(sb.get("title") or "")
        thumbnail.compose(bg, thumb, [name], ep, cfg["language"], cfg["format"], cfg.get("thumb_color") or "#FF4D6D", "", "", look=thumb_look(cfg))
        return
    thumbnail.compose(bg, thumb, sb.get("thumbnail_lines") or [], sb.get("thumbnail_highlight", ""), cfg["language"], cfg["format"],
                      sb.get("thumb_accent") or cfg.get("thumb_color") or "#FFE600", sb.get("thumb_layout") or "", cfg.get("thumb_font") or "",
                      design=sb.get("thumb_design"), look=thumb_look(cfg))


def design_thumb(sb: dict, cfg: dict, bg: Path, log, feedback: str = "") -> None:
    """The designer places the text on this exact picture (kept in the storyboard; None = fixed layouts)."""
    try:
        d = script.design_thumbnail(bg, sb.get("thumbnail_lines") or [], sb.get("thumbnail_highlight", ""), cfg["format"],
                                    sb.get("thumb_accent") or cfg.get("thumb_color") or "#FFE600", feedback)
    except llm.QuotaError:
        raise
    except Exception as e:  # noqa: BLE001  the fixed layouts still work
        log(f"Bỏ qua bước đặt chữ thumbnail: {e}")
        d = None
    sb["thumb_design"] = d
    if d:
        log(f"Thiết kế thumbnail: chữ {' / '.join(d['lines'])} đặt {d['align']} tại {d['box']} ({d['reason']}).")


def _with_faces(prompt: str, who: list[str], ch: dict, place: str = "", whole: bool = False, sides: list[str] | None = None) -> str:
    looks = [(cast.find(ch["id"], name) or {}).get("look", name).split(",")[0] for name in who]
    same = "identical face, hair, build, clothes and age" if whole else "identical face, hair and age"
    view = "seen from a NEW camera position and angle as the scene describes, not from the reference picture's viewpoint"
    if sides:
        named = ([f"({k + 1}) {x}" for k, x in enumerate(looks)] + ([f"({len(looks) + 1}) {place}, the place where this scene happens"] if place else [])
                 + [f"({len(looks) + (1 if place else 0) + k + 1}) how every {s} soldier in the picture is dressed and armed" for k, s in enumerate(sides)])
        lead = ("The reference images show, in order, " + "; ".join(named) + ". Draw "
                + (f"these same people - {same} -" if len(who) > 1 else f"this same person - {same} -" if who else "the scene")
                + (f" in that same place, {view}," if place else "") + " taking ONLY the clothes, armour and headgear of each side's soldiers from their reference:")
        return (f"{lead} {prompt} From a costume reference take nothing but the dress: how many people there are, where they stand, their "
                "poses, what each one holds (one weapon in a hand, never more than a person can hold) and whether they ride or walk are "
                "as THIS scene says. Do not copy the reference's pose, its figure's size in the frame or its background.")
    if not who and place:
        return (f"The reference image shows {place}, the place where this scene happens. Draw this same place - same layout, "
                f"materials, colours and objects - {view}: {prompt}")
    if len(who) == 1 and not place:
        lead = f"The reference image shows {looks[0]}. Draw this same person - {same} - in a new scene:"
    else:
        named = [f"({k + 1}) {x}" for k, x in enumerate(looks)] + ([f"({len(looks) + 1}) {place}, the place where this scene happens"] if place else [])
        lead = ("The reference images show, in order, " + "; ".join(named) + ". Draw "
                + (f"these same people - {same} -" if len(who) > 1 else f"this same person - {same} -")
                + (f" in that same place, {view}:" if place else " together in a new scene:"))
    return f"{lead} {prompt} Do not copy the pose or the plain background of the character references."


_QUOTE = re.compile(r'("[^"]+"|“[^”]+”|「[^」]+」|『[^』]+』)')


def split_speech(text: str, speakers: list[str]) -> list[tuple[str, str]]:
    """[(speaker or "", text)] - narration and each quoted line, in reading order. The n-th quote belongs to
    the n-th name the director gave; a quote without a name stays with the narrator."""
    parts, k = [], 0
    if len(_QUOTE.findall(text)) != len(speakers):
        speakers = []  # the director counted differently (a "quoted" word, say): no guessing - the narrator reads it all
    for piece in _QUOTE.split(text):
        if not piece.strip():
            continue
        if _QUOTE.fullmatch(piece):
            who = speakers[k] if k < len(speakers) else ""
            k += 1
            parts.append(("" if who.lower() in ("narrator", "người kể", "nguoi ke") else who, piece.strip('"“”「」『』')))
        else:
            parts.append(("", piece.strip()))
    return [(who, t) for who, t in parts if re.search(r"\w", t)]


def split_lines(text: str, speech: list[dict]) -> list[tuple[str, str, str, bool]]:
    """[(speaker or "", text, delivery, is_quote)] - narration and each quoted line in reading order, with how
    the director wants that line said. Nothing is guessed when the quotes and the director's list disagree."""
    names = [str(x.get("who") or "") for x in speech]
    segs = split_speech(text, names)
    if len(_QUOTE.findall(text)) != len(names):
        return [(who, t, "", False) for who, t in segs]
    out, k = [], 0
    for piece in _QUOTE.split(text):
        if not piece.strip() or not re.search(r"\w", re.sub(r"⟨[a-z]*⟩", "", piece)):  # (a feeling mark alone is no line to read)
            if piece.strip() and _QUOTE.fullmatch(piece):
                k += 1
            continue
        if _QUOTE.fullmatch(piece):
            who = names[k]
            out.append(("" if who.lower() in ("narrator", "người kể", "nguoi ke") else who, piece.strip('"“”「」『』'), str(speech[k].get("delivery") or ""), True))
            k += 1
        else:
            out.append(("", piece.strip(), "", False))
    return out


def _people(ch: dict, sb: dict | None = None) -> dict:
    """The channel's cast by name, each with the voice they speak in for THIS video: one the owner chose by
    hand for the character, else the one the casting gave them for this video (kept in the video's storyboard)."""
    out = {}
    el = (ch.get("config") or {}).get("voice_api")
    for c in cast.load(ch.get("id")):
        c = dict(c)
        if c.get("voice_auto"):  # a voice an older version stored for all episodes: casting is per video now
            c.update(tts_voice="", voice_shift=[], voice_name="")
        if el and c.get("tts_voice") and not voicedesign.is_el_voice(c["tts_voice"]):
            c.update(tts_voice="", voice_shift=[], voice_name="")   # a VoxCPM voice: not one ElevenLabs has
        mine = ((sb or {}).get("voices") or {}).get(cast.slug(c["name"]))
        if mine and not c.get("tts_voice"):
            c.update(tts_voice=mine["voice"], voice_shift=mine.get("shift") or [], voice_name=mine.get("name", ""))
        out[cast.slug(c["name"])] = c
    # a variant (another outfit, another time of life) speaks with its person's voice: the same entry under both names
    roster = list(out.values())
    for c in roster:
        base = cast.voice_of(c["name"], roster)
        if base != c["name"] and cast.slug(base) in out:
            out[cast.slug(c["name"])] = out[cast.slug(base)]
    return out


def cast_voices(ch: dict, sb: dict, scenes: list[dict], log) -> None:
    """Give every character who speaks in this video a real voice of the channel's engine - a woman's voice for
    the mother, an older one for the grandmother, a young one pitched up for the child. The choice holds for
    the whole video (it is kept in the video's storyboard, so a retry or a re-read scene uses the same voices);
    another video is cast afresh. A voice the owner chose by hand for a character is always used."""
    cfg, cid = ch["config"], ch.get("id")
    if not cid or not cfg.get("character_voices", True):
        return
    engine = tts.engine_for(cfg)
    if (sb.get("voices_engine") or engine) != engine:
        sb["voices"] = {}  # the channel changed engine: those voices do not exist in the new one
    sb["voices_engine"] = engine
    people = _people(ch, sb)
    roster = cast.load(cid)
    speaking = {cast.slug(cast.voice_of(w, roster)) for sc in scenes for w in sc.get("speakers") or []}
    need = list({c["name"]: c for k, c in people.items() if k in speaking and not c.get("tts_voice")
                 and cast.voice_of(c["name"], roster) == c["name"]}.values())
    if not need or not script.has_key():
        return
    if cfg.get("voice_api"):
        # read with ElevenLabs: each speaking character gets a voice made for them, not one of the old ones (owner,
        # 2026-12-09: Tập 5 was cast with Tập 4's vx4 voices and older ones)
        vid_ = int(sb.get("_video") or 0)
        folder = project_dir(vid_) / "voice_design" if vid_ else config.DATA / "voice_design"
        made = voicedesign.make(ch, vid_, tts.engine_for(cfg), need, scenes, folder, log,
                                keep={str(x.get("voice")) for x in (sb.get("voices") or {}).values()})
        told = []
        for c in need:
            m = made.get(c["name"])
            if m:
                sb.setdefault("voices", {})[cast.slug(c["name"])] = {"voice": m["voice"], "name": m["name"], "shift": [],
                                                                    "designed": {k: m[k] for k in ("description", "previews")}}
                told.append(f"{c['name']} → giọng mới")
        if told:
            log("Phân vai giọng cho video này: " + "; ".join(told) + f" (nghe thử trong thư mục voice_design).")
        need = [c for c in need if c["name"] not in made]
        if not need:
            return
    voices = tts.voice_catalog(cfg)
    narrator = str(cfg.get("tts_voice") or "")
    if len([v for v in voices if str(v["id"]) != narrator]) < 2:
        return  # an engine with one voice: characters stay the narrator, coloured by pitch
    taken = {c["name"]: c["tts_voice"] for c in people.values() if c.get("tts_voice")}
    try:
        picked = script.cast_voices(ch, need, voices, narrator, taken)
    except llm.QuotaError:
        raise
    except Exception as e:  # noqa: BLE001
        log(f"Chưa phân vai giọng được ({e}); thoại đọc bằng giọng người kể đổi tông.")
        return
    by_id = {str(v["id"]): v for v in voices}
    told, foreign = [], []
    lang = languages.get(cfg.get("language") or "vi")
    marks = {lang["name"].lower(), str(cfg.get("language") or "").lower(), f"({str(cfg.get('language') or '').upper()})".lower()}
    native = lambda v: any(m and m in f"{v.get('name', '')} {v.get('note', '')}".lower() for m in marks)  # noqa: E731
    for c in need:
        vid = picked.get(c["name"])
        if not vid:
            continue
        v = by_id[vid]
        if cfg.get("language") not in ("en", "vi") and not native(v):
            foreign.append(f"{c['name']} ({v['name']})")
        want = script.AGE_OF.get(c.get("timbre") or "", "adult")
        shift = script.AGE_SHIFT.get(want) if want != "adult" and v.get("age") != want else None
        sb.setdefault("voices", {})[cast.slug(c["name"])] = {"voice": vid, "name": v["name"], "shift": list(shift) if shift else []}
        told.append(f"{c['name']} → {v['name']}" + (" (chỉnh cho hợp tuổi)" if shift else ""))
    if told:
        log("Phân vai giọng cho video này: " + "; ".join(told) + ".")
    if foreign:   # said loudly: the account has no voice of this language for them (add one from ElevenLabs' library)
        msg = (f"Không có giọng {lang['name']} bản xứ phù hợp cho: " + ", ".join(foreign)
               + f". Họ đang đọc bằng giọng nước ngoài: thêm giọng {lang['name']} (đúng giới, tuổi) vào tài khoản ElevenLabs rồi đọc lại.")
        log(msg)
        if sb.get("_video"):
            db.notify(int(sb["_video"]), "step", msg[:300], link=f"#/v/{int(sb['_video'])}")


_RUBBER: dict[str, bool] = {}


def _has_rubberband(ff: str) -> bool:
    """FFmpeg built with Rubber Band shifts pitch and keeps the voice's formants: no chipmunk, no giant."""
    if ff not in _RUBBER:
        try:
            _RUBBER[ff] = " rubberband " in proc.call([ff, "-hide_banner", "-filters"]).stdout
        except Exception:  # noqa: BLE001
            _RUBBER[ff] = False
    return _RUBBER[ff]


def _shape(semis: float, tempo: float, gain: float, rubber: bool = False) -> str:
    """FFmpeg filters for a line: pitch (formant-preserving with Rubber Band, else by resampling), tempo, and level."""
    semis = max(-3.5, min(3.5, semis))  # beyond this a voice stops sounding like a person
    ratio = 2 ** (semis / 12)
    f = ["aresample=48000"]
    if rubber and (abs(semis) > 0.01 or abs(tempo - 1) >= 0.012):
        f.append(f"rubberband=pitch={ratio:.4f}:tempo={max(0.75, min(1.4, tempo)):.4f}:formant=preserved:pitchq=quality")
    else:
        if abs(semis) > 0.01:
            f += [f"asetrate={round(48000 * ratio)}", "aresample=48000"]
        if abs(tempo / ratio - 1) >= 0.012:
            f.append(f"atempo={max(0.75, min(1.4, tempo / ratio)):.4f}")
    if abs(gain) > 0.1:
        f += [f"volume={gain:.2f}dB", "alimiter=limit=0.97:level=false"]
    return ",".join(f)


def _mean_db(ff: str, wav) -> float | None:
    """The average loudness of a clip in dB (FFmpeg volumedetect), or None when it cannot be read."""
    try:
        err = proc.call([ff, "-hide_banner", "-nostats", "-i", str(wav), "-af", "volumedetect", "-f", "null", "-"]).stderr
        m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", err or "")
        return float(m.group(1)) if m else None
    except Exception:  # noqa: BLE001
        return None


# Every part of a scene goes through the same "room" after it is joined, so a character recorded by another voice
# sounds as if they stood next to the narrator: the same low and high cut, gentle levelling, a touch of shared air.
SCENE_ROOM = ("highpass=f=75,lowpass=f=11500,"
              "acompressor=threshold=-21dB:ratio=2.2:attack=10:release=160:makeup=1.6,"
              "aecho=0.9:0.35:28:0.06")


def _join_segments(ff: str, segs: list[dict], wav, acts: bool, rubber: bool) -> None:
    """Join a scene's parts (narration and each character's line, already read) into one wav: every voice as loud
    as the narrator and near their pace, each character shaped by age and feeling, all of it through one room."""
    # match every voice to the narrator of this scene: the same loudness and about the same pace
    for g in segs:
        g["db"] = _mean_db(ff, g["wav"])
        secs = media_duration(g["wav"]) if Path(g["wav"]).exists() else 0
        g["rate"] = len(tts._plain(g["text"]).split()) / secs if secs > 0.3 else 0
    narr = [g for g in segs if not g["who"]]
    ref_db = sum(g["db"] for g in narr if g["db"] is not None) / max(1, sum(1 for g in narr if g["db"] is not None)) if any(g["db"] is not None for g in narr) else -20.0
    cmd, chain = [ff, "-y", "-v", "error"], []
    for k, g in enumerate(segs):
        cmd += ["-i", str(g["wav"])]
        who = g["who"]
        semis, tempo = 0.0, 1.0
        if who and who.get("tts_voice"):  # a real voice of their own, helped towards their age when it is not of that age
            if who.get("voice_shift"):
                semis, tempo = float(who["voice_shift"][0]), tempo * float(who["voice_shift"][1])
        elif who:  # no voice of their own: the narrator's, shifted
            semis, tempo = script.TIMBRES.get(who.get("timbre") or "", (0.0, 1.0))
        gain, quick, bend = 0.0, 1.0, 0.0   # no feeling shaped after the read (owner, 2026-12-19): the engine's own reading
        level = (ref_db - g["db"]) if who and g["db"] is not None else 0.0   # as loud as the narrator, before the feeling
        f = _shape(semis + bend, tempo * quick, max(-12.0, min(12.0, level)) + gain, rubber) + ",afade=t=in:d=0.015"
        # a beat of air before a character speaks (after the attribution), a shorter one after their line
        gap = 0 if k == len(segs) - 1 else 0.24 if segs[k + 1]["who"] else 0.14
        chain.append(f"[{k}:a]{f}" + (f",apad=pad_dur={gap}" if gap else "") + f"[s{k}]")  # no apad with 0: older FFmpeg pads forever
    graph = ";".join(chain) + ";" + "".join(f"[s{k}]" for k in range(len(segs))) + f"concat=n={len(segs)}:v=0:a=1,{SCENE_ROOM}[o]"
    tmp = Path(wav).with_suffix(".join.wav")
    run(cmd + ["-filter_complex", graph, "-map", "[o]", "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(tmp)])
    tmp.replace(wav)
    for g in segs:
        g["wav"].unlink(missing_ok=True)


def voiced_with(cfg: dict) -> str:
    """The voice a channel's lines are read with now: its engine and narrator voice (and whether its characters have
    their own). A scene keeps the one it was read with (scene["voiced_with"])."""
    return f"{tts.engine_for(cfg)}:{cfg.get('tts_voice') or ''}" + (":cast" if cfg.get("character_voices") else "")


def _voice_scenes(ch: dict, scenes: list[dict], todo: list[tuple[str, Path]], tick, sb: dict | None = None) -> None:
    """Read the scenes. With character voices on, every quoted line is read by its speaker's own voice (cast
    once per channel, see cast_voices) and with the feeling the director gave that line; a character without
    a voice of their own is the narrator's voice shifted in pitch. Narration stays the narrator."""
    cfg = ch["config"]
    directing = cfg.get("voice_direction", True)
    people = _people(ch, sb)
    by_out = {str(out): text for text, out in todo}
    plan: dict[str, list[dict]] = {}  # scene wav -> segments {text, who, wav, delivery, quote}
    if cfg.get("character_voices", True) and people:
        wavs = {int(Path(o).stem): o for _, o in todo if Path(o).stem.isdigit()}
        for i, sc in enumerate(scenes):
            wav = wavs.get(i)
            if wav is None or not sc.get("speakers"):
                continue
            speech = sc.get("speech") or [{"who": w, "delivery": ""} for w in sc["speakers"]]
            segs = split_lines(by_out[str(wav)], speech)
            # a scene that is one character's line and nothing else ('"Vườn của tôi."') is theirs too: with "< 2" here
            # it went to the narrator - 12 of Tập 4's first 20 scenes were read by the narrator's voice (2026-12-06)
            if not segs or not any(people.get(cast.slug(who)) for who, *_ in segs if who):
                continue
            plan[str(wav)] = [{"text": t, "who": people.get(cast.slug(who)) if who else None, "wav": wav.with_name(f"{wav.stem}_s{k}.wav"),
                               "delivery": (d if q else sc.get("delivery") or "") if directing else "", "quote": q} for k, (who, t, d, q) in enumerate(segs)]
            sc["emoted"] = True  # each part of this scene gets its own feeling here, not one for the whole scene later
    plain = [(t, o) for t, o in todo if str(o) not in plan]
    groups: dict[str, list[tuple[str, Path]]] = {"": list(plain)}  # engine voice ("" = the channel's narrator) -> items
    for segs in plan.values():
        for g in segs:
            voice = (g["who"] or {}).get("tts_voice") or ""
            vcfg = {**cfg, "tts_voice": voice} if voice else cfg
            # an engine that acts is told how the line is said; the narrator's part already carries the scene's tag
            text = tts.directed(g["text"], g["delivery"], vcfg) if g["quote"] and g["delivery"] else g["text"]
            groups.setdefault(voice, []).append((text, g["wav"]))
    # a line wholly in Japanese (a listening lesson's dialogue) is read by a Japanese voice, not the channel's own
    jp = [(re.sub(r"\[[^\]]*\]\s*", "", t), o) for items in groups.values() for t, o in items if tts.japanese_only(t)]
    if jp:
        groups = {v: [(t, o) for t, o in items if not tts.japanese_only(t)] for v, items in groups.items()}
    done = 0
    total = sum(len(v) for v in groups.values()) + len(jp)
    if jp:
        tts.synthesize(jp, tts.japanese_voice(cfg) or cfg, lambda k: tick(min(len(todo), round(k * len(todo) / max(1, total)))))
        done = len(jp)
    if tts.engine_for(cfg) == "voxcpm" and len(groups) > 1:  # every voice in one go: the model is loaded once per video
        groups = {"": [(tts.voiced(t, v), o) for v, items in groups.items() for t, o in items]}
    for voice, items in groups.items():
        if items:
            tts.synthesize(items, {**cfg, "tts_voice": voice} if voice else cfg, lambda k, base=done: tick(min(len(todo), round((base + k) * len(todo) / max(1, total)))))
            done += len(items)
    ff = config.find_tool("ffmpeg")
    acts = tts.acts(cfg)
    rubber = _has_rubberband(ff)
    for wav, segs in plan.items():
        _join_segments(ff, segs, wav, acts, rubber)
    # scenes the narrator reads alone go through the same room, so they and the scenes with dialogue sound alike
    for _, o in plain:
        if Path(o).exists():
            tmp = Path(o).with_suffix(".room.wav")
            run([ff, "-y", "-v", "error", "-i", str(o), "-af", SCENE_ROOM, "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(tmp)])
            tmp.replace(o)



def preview_character(ch: dict, who: dict, line: str, out: Path) -> Path:
    """How a character sounds in a video, for the channel page: the narrator says who speaks, then the character
    says one line, read and joined exactly as a scene with dialogue is (same voices, levels, pace and room)."""
    cfg = ch["config"]
    intro = languages.text(str(cfg.get("language") or "vi"), "said", name=who["name"])
    out.parent.mkdir(parents=True, exist_ok=True)
    n_wav, c_wav = out.with_name(out.stem + "_n.wav"), out.with_name(out.stem + "_c.wav")
    tts.synthesize([(intro, n_wav)], cfg)
    voice = str(who.get("tts_voice") or "")
    tts.synthesize([(line, c_wav)], {**cfg, "tts_voice": voice} if voice else cfg)
    ff = config.find_tool("ffmpeg")
    segs = [{"text": intro, "who": None, "wav": n_wav, "delivery": "", "quote": False},
            {"text": line, "who": who, "wav": c_wav, "delivery": "", "quote": True}]
    _join_segments(ff, segs, out, tts.acts(cfg), _has_rubberband(ff))
    return out


def recent_voices_raw(cid: int) -> dict:
    """The voices the casting gave the characters in the channel's latest video with dialogue: {slug: {voice, name, shift}}."""
    for v in sorted(db.list_videos(cid), key=lambda x: x.get("id") or 0, reverse=True)[:12]:
        sb = load_storyboard(v["id"]) or {}
        if sb.get("voices"):
            return sb["voices"]
    return {}


def recent_voices(cid: int) -> dict:
    """The same, as {slug: the voice's name}."""
    return {k: str(x.get("name") or x.get("voice") or "") for k, x in recent_voices_raw(cid).items()}


# The fastest a narrator should run, in units of the language per second of sound (Vietnamese: syllables,
# which are its written words). Audiobooks sit near 150-160 English words a minute; this is the ceiling, not the goal.
PACE_CEILING = {"vi": 4.3, "en": 2.9}


def _pace_guard(cfg: dict, items: list[tuple[str, Path]], base: float, log) -> float:
    """A tempo factor (<= 1) that brings a voice reading faster than the ceiling for its language back under it."""
    try:
        top = languages.get(str(cfg.get("language") or "vi")).get("pace_ceiling") or PACE_CEILING.get(str(cfg.get("language") or "")[:2])
    except Exception:  # noqa: BLE001
        top = None
    if not top:
        return 1.0
    words = seconds = 0.0
    for text, wav in items:
        if wav.exists():
            words += len(tts._plain(text).split())
            seconds += media_duration(wav)
    if seconds < 5 or words < 20:
        return 1.0
    rate = words / seconds * base
    if tts.pace_name(cfg) == "brisk" or rate <= top:
        return 1.0
    factor = round(max(0.85, top / rate), 3)
    log(f"Giọng đọc nhanh hơn nhịp kể chuyện ({rate:.1f} tiếng/giây): chậm lại {round((1 - factor) * 100)}%.")
    return factor


def _breath(text: str, new_chapter: bool, pace: str) -> float:
    """The silence after a line, the way a person reads: a breath after a full stop, longer after a question
    or a trailing thought, almost none in the middle of a sentence, and a real pause before a new chapter."""
    end = text.rstrip(' "”’\'»」』)')[-3:]
    gap = 0.62 if end.endswith(("…", "...")) else 0.52 if end[-1:] in "?!？！" else 0.45 if end[-1:] in ".。" else 0.2 if end[-1:] in ",;:，、；：-–—" else 0.32
    gap *= {"calm": 1.2, "brisk": 0.85}.get(pace, 1.0)
    return round(gap + (0.55 if new_chapter else 0), 2)


AMBIENCE_MARKS = 6   # places with an air of their own in one video (each is a bed made or found once; a place past these keeps the main bed)


def ambience_spans(scenes: list[dict]) -> list[tuple[int, int, int]]:
    """Which background bed plays under which scenes: [(bed, first scene, the scene after the last)], bed 0 the story's
    main one, bed k the k-th scene with a `place_sound`. A place's air lasts while the story stays at that place
    (the scene's `place`) and the main bed comes back when it leaves: DE #141's writer gave 13 places their air, the
    first three were taken and the third ("gulls crying, water lapping" for a flood outdoors at 1:39) ran on to the end
    of the 19-minute video, through classrooms and kitchens (the owner, 2026-12-21: birds screeching at minute 4)."""
    marks = [i for i, sc in enumerate(scenes) if i and sc.get("place_sound")][:AMBIENCE_MARKS]
    spans: list[list[int]] = []
    cur, here = 0, None
    for i, sc in enumerate(scenes):
        place = str(sc.get("place") or "").strip().lower()
        if i in marks:
            cur, here = marks.index(i) + 1, place
        elif cur and place != here:
            cur = 0
        if spans and spans[-1][0] == cur and i not in marks:
            spans[-1][2] = i + 1
        else:
            spans.append([cur, i, i + 1])
    return [tuple(x) for x in spans]


def _ambience(proj: Path, text: str, name: str, log, api_ok: bool = False) -> Path | None:
    """A quiet background bed for one place (room tone, night crickets), from data/sfx or generated once."""
    from . import providers

    if not text:
        return None
    # (the owner's files in data/sfx are offered to the sound editor and listened to like the others: a file was taken
    # here on a single shared word before, so "night crickets" could get a "night city traffic" bed)
    target = proj / "sfx" / f"{name}.mp3"
    # a generator, not a library; it spends the account's credits, so only for a channel that asks for it (sfx_api)
    api = next((p["id"] for p in providers.catalog("sfx") if p.get("driver") == "elevenlabs_sfx" and providers.key_for(p)), None) if api_ok else None
    if not target.exists() and api:
        try:
            target.parent.mkdir(exist_ok=True)
            old = sfx.kept(text, True, 12.0)   # made before for the same place: used again, not paid for again
            if old:
                shutil.copyfile(old["path"], target)
            else:
                providers.generate_sfx(api, text + ", seamless loop, no voices, no music", 12.0, target)
                sfx.keep(target, text, True, api)
        except Exception as e:
            log(f"Bỏ qua âm nền không gian ({text}): {e}")
    # nothing fitted these words before: not searched and listened to again on every run of the video (#129,
    # 2026-12-20: "wind moaning in a church tower" cost ~70 s on each of three re-runs and was dropped each time)
    none = target.with_suffix(".none")
    if not target.exists() and not api and not (none.exists() and none.read_text(encoding="utf-8", errors="replace") == text):
        sfx.find([{"want": text, "line": "", "seconds": 30.0, "ambience": True, "out": str(target)}], log)
        if not target.exists():
            target.parent.mkdir(exist_ok=True)
            none.write_text(text, encoding="utf-8")
    return target if target.exists() else None


def _idle_work(vid: int, ch: dict, sb: dict, log, sounds: bool = True, voices: bool = True):
    """Work for the rented card while the owner reviews (gates.ask's `idle`): the voices still to read, one scene at a
    time, then (`sounds`) the sounds of the scenes that stay a still picture (a clip's sound is made from the clip, later).
    Stops between pieces once the owner has answered; whatever is left is done at its usual place."""
    cfg = ch["config"]
    scenes = sb["scenes"]

    def run(ev) -> None:
        later = not voices or (voice_after_pictures(cfg) and any(not scene_files(vid, i)[1].exists() for i in range(len(scenes))))
        left = [] if later else [i for i in range(len(scenes)) if not scene_files(vid, i)[0].exists()]
        if left:
            directing = cfg.get("voice_direction", True)
            log(f"Tranh thủ lúc chờ duyệt: đọc giọng {len(left)} cảnh.")
            tts.ensure_engine(cfg, log)
            cast_voices(ch, sb, scenes, log)
            save_storyboard(vid, sb)
            done = 0
            try:
                for i in left:
                    if ev.is_set():
                        break
                    sc = scenes[i]
                    _voice_scenes(ch, scenes, [(tts.directed(sc.get("spoken") or sc["narration"], sc.get("delivery", "") if directing else "", cfg), scene_files(vid, i)[0])], lambda k: None, sb)
                    done += 1
            finally:
                if tts.engine_for(cfg) == "fish":
                    tts.fish_release()
                save_storyboard(vid, sb)
            log(f"Tranh thủ lúc chờ duyệt: đã đọc {done}/{len(left)} cảnh.")
        if not sounds or ev.is_set() or not cfg.get("sfx", True) or steps.stepwise(_meta_of(vid)):
            return   # (a video that stops before its steps makes its sounds in their own step, where the owner says)
        from . import rent

        proj = project_dir(vid)
        cache = _sfx_cache(proj)
        still = [i for i, sc in enumerate(scenes) if sc.get("sfx") and sc.get("clip") == "still" and scene_files(vid, i)[1].exists()
                 and (cache.get(str(i)) or {}).get("want") != sc["sfx"]]
        if not still or not (rent.has_now("sfx") or bool(cfg.get("sfx_api"))):
            return
        log(f"Tranh thủ lúc chờ duyệt: làm tiếng động cho {len(still)} cảnh ảnh tĩnh.")
        for k in range(0, len(still), 4):
            if ev.is_set():
                return
            _sound_effects(proj, scenes, log, bool(cfg.get("sfx_api")), sb, only=set(still[k:k + 4]))
    return run


def _sfx_cache(proj: Path) -> dict:
    try:
        return json.loads((proj / "sfx" / "found.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _sound_effects(proj: Path, scenes: list[dict], log, api_ok: bool = False, sb: dict | None = None, only: set[int] | None = None) -> tuple[dict[int, Path], set[int]]:
    """A sound for each scene the director marked, and the scenes whose sound is sure enough to be heard alone (the
    narrator waits for it): generated by an API provider that has a key, else found by the sound editor among the
    sounds on this machine (the pack, the owner's data/sfx, earlier downloads) and the free library on the web, and
    LISTENED to before use. Scenes without a sound that is clearly right stay silent."""
    from . import providers

    wanted = {i: sc["sfx"] for i, sc in enumerate(scenes) if sc.get("sfx") and (only is None or i in only)}
    if not wanted:
        return {}, set()
    # what the sound editor found before for the same words from the same picture (made while the owner reviewed:
    # _idle_work) is used as it is, found or not
    cache = _sfx_cache(proj)

    def source(i: int) -> str:
        clip, img = proj / "motion" / f"{i:03d}.mp4", proj / "images" / f"{i:03d}.png"
        if scenes[i].get("video_prompt") and clip.exists():
            return f"clip:{int(clip.stat().st_mtime)}"
        return f"img:{int(img.stat().st_mtime)}" if img.exists() else ""
    # a generator, not a library; it spends the account's credits, so only for a channel that asks for it (sfx_api)
    api = next((p["id"] for p in providers.catalog("sfx") if p.get("driver") == "elevenlabs_sfx" and providers.key_for(p)), None) if api_ok else None
    out: dict[int, Path] = {}
    sure: set[int] = set()
    folder = proj / "sfx"
    folder.mkdir(exist_ok=True)
    reused = 0
    web: list[int] = []  # cues for the sound editor (this machine's sounds first, then the web)
    for i, text in wanted.items():
        target = folder / f"{i:03d}.mp3"
        if not target.exists() and api:
            try:
                folder.mkdir(exist_ok=True)
                secs = max(3.0, float(scenes[i].get("sfx_beat") or 0) + 0.8)
                old = sfx.kept(text, False, secs)   # made before for the same description: used again, not paid for again
                if old:
                    shutil.copyfile(old["path"], target)
                    reused += 1
                else:
                    providers.generate_sfx(api, text, secs, target)
                    sfx.keep(target, text, False, api)
            except Exception as e:  # sound effects are a garnish: never fail the video over one
                log(f"Bỏ qua tiếng động cảnh {i + 1} ({text}): {e}")
                continue
        if target.exists() and api:
            out[i] = target
            sure.add(i)   # made for exactly this description
        elif not api:
            got = cache.get(str(i)) or {}
            if got.get("want") == text and got.get("src") == source(i) and (not got.get("path") or Path(got["path"]).exists()):
                if got.get("path"):
                    out[i] = Path(got["path"])
                    if float(got.get("p") or 0) >= sfx.P_ALONE:
                        sure.add(i)
                reused += 1
                continue
            web.append(i)
    if web:  # the sounds on this machine first, then (when allowed) the free library on the web
        cues = []
        looks = {str(p.get("name") or ""): str(p.get("look") or "") for p in (sb or {}).get("places") or [] if isinstance(p, dict)}
        for i in web:
            # a sound asked for a number of times (four strikes of the bell bar, tapping twice) is found as ONE hit and laid
            # down that many times (sfx.counted): no recording keeps the count, and cutting one to a few seconds breaks it
            hits = sfx.counted(wanted[i])
            cues.append({"want": hits["single"] if hits else wanted[i], "line": scenes[i]["narration"], "hits": hits,
                         # near or far, in a room or the open air: from the director's words and the scene's picture
                         "space": sfx.space_of(wanted[i], scenes[i].get("image_prompt") or "", scenes[i].get("place") or "", looks.get(scenes[i].get("place") or "", "")),
                         "seconds": max(1.0, hits["tail"]) if hits else max(3.0, float(scenes[i].get("sfx_beat") or 0) + 0.8),
                         "beat": bool(scenes[i].get("sfx_beat")), "ambience": False, "out": str(folder / f"{i:03d}.mp3"),
                         # what the scene shows, for a sound made from it (sfx.mm_run): its AI clip when it has one, else its picture
                         "picture": {"video": str(proj / "motion" / f"{i:03d}.mp4") if scenes[i].get("video_prompt") and (proj / "motion" / f"{i:03d}.mp4").exists() else "",
                                     "image": str(proj / "images" / f"{i:03d}.png")}})
        heard: dict = {}
        found = sfx.find(cues, log, heard)
        for k, path in found.items():
            out[web[k]] = path
            if (heard.get(k) or {}).get("p", 0) >= sfx.P_ALONE:
                sure.add(web[k])
        cache = {**_sfx_cache(proj), **{str(i): {"want": wanted[i], "src": source(i), "path": str(found[k]) if k in found else "",
                                                  "p": float((heard.get(k) or {}).get("p") or 0)} for k, i in enumerate(web)}}
        (folder / "found.json").write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    if out:
        log(f"Thêm tiếng động cho {len(out)} cảnh" + (f" ({len(sure)} tiếng đủ chắc để vang một mình)" if sure else "")
            + (f"; {reused} tiếng lấy lại từ thư viện, không tạo lại." if reused else "."))
    elif not api and not sfx.enabled():
        log("Đạo diễn có đặt tiếng động nhưng chưa có nguồn: nhập API key ElevenLabs ở trang Kết nối, hoặc chép file vào data/sfx (đặt tên theo tiếng, vd door_slam.mp3).")
    return out, sure


def set_clip_aside(f: Path, tries: int = 10) -> bool:
    """A clip the owner flagged, moved into motion/_flagged/ (kept, not deleted). False while a player still has it
    open (Windows refuses to move an open file); retried for a few seconds first."""
    if not f.exists():
        return True
    dest = f.parent / "_flagged" / f"{f.stem}.{time.strftime('%m%d_%H%M%S')}{f.suffix}"
    dest.parent.mkdir(exist_ok=True)
    for k in range(tries):
        try:
            f.replace(dest)
            return True
        except PermissionError:
            if k < tries - 1:
                time.sleep(0.5)
    return False


JUMP_SHARE = 0.25   # Tập 4: the clips that jumped to a close-up changed 30-48% of their pixels in 0.2 s, moving hands 14% at most


def frame_jump(frames) -> tuple[float, int]:
    """(biggest share of pixels that changed a lot between two frames in a row, the index of that change) for grey
    frames as an array (n, h, w)."""
    import numpy as np

    if len(frames) < 2:
        return 0.0, 0
    share = (np.abs(np.diff(frames.astype(float), axis=0)) > 25).mean(axis=(1, 2))
    k = int(share.argmax())
    return float(share[k]), k


def clip_jump(clip: Path) -> str:
    """'' or the fault of a clip whose framing jumps halfway (a sudden close-up, a cut): the six-frame look misses it
    when the jump falls between two of its frames (Tập 4 scenes 32, 37 and 86 passed that way)."""
    import numpy as np

    try:
        raw = subprocess.run([config.find_tool("ffmpeg"), "-v", "error", "-i", str(clip), "-vf", "fps=5,scale=64:36,format=gray",
                              "-f", "rawvideo", "-"], capture_output=True, timeout=120).stdout
        share, k = frame_jump(np.frombuffer(raw, np.uint8).reshape(-1, 36, 64))
    except Exception:  # noqa: BLE001 - not measured: the look at the frames still runs
        return ""
    if share < JUMP_SHARE:
        return ""
    return f"the framing jumps at {(k + 1) / 5:.1f} s (a sudden close-up or cut: {share:.0%} of the picture changes in 0.2 s)"


def _check_clip(clip: Path, scene: dict, log, rules: list[str] | None = None) -> tuple[bool, str]:
    """Check six frames. An unavailable reviewer needs human review, not a paid retry."""
    strip = clip.with_suffix(".strip.jpg")
    try:
        n = 81
        try:
            n = max(4, int(round(media_duration(clip) * 16)))
        except Exception:  # noqa: BLE001 - Wan's usual 81 frames
            pass
        # six frames about a second apart: a stranger who walks through the picture in the middle of the clip is
        # caught (four frames missed the ones who crossed between them)
        picks = "+".join(f"eq(n\\,{round(k * (n - 1) / 5)})" for k in range(6))
        jump = clip_jump(clip)
        if jump:
            return False, jump
        run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(clip), "-vf", f"select='{picks}',scale=400:-2,tile=6x1:padding=6",
             "-frames:v", "1", "-q:v", "3", str(strip)])
        return script.check_clip(strip, dict(scene, strict_qa=True), rules)
    except llm.QuotaError:
        raise
    except Exception as e:  # noqa: BLE001
        return False, script.UNCHECKED + str(e)[:120]
    finally:
        strip.unlink(missing_ok=True)


_WIN_PATH = re.compile(r"(?:[A-Za-z]:)?[\\/](?:[^\\/\s:*?\"<>|]+[\\/])+([^\\/\s:*?\"<>|]+)")


def err_brief(e) -> str:
    """What went wrong in one readable line, for the bell: the owner (2026-12-08) saw only "Video lỗi: <title>". The
    last line of a failed command is its cause ("…\\audio\\042.wav: No such file or directory"); long paths are cut
    to their file name."""
    lines = [x.strip() for x in str(e).splitlines() if x.strip()]
    if not lines:
        return type(e).__name__ if not isinstance(e, str) else ""
    cause = lines[-1] if len(lines) > 1 else lines[0]
    head = lines[0] if len(lines) > 1 and not lines[0].startswith("Lệnh lỗi") else ""
    out = (f"{head} {cause}" if head and head != cause else cause)
    return _WIN_PATH.sub(lambda m: m.group(1), out)[:240]


def _alt_key(sc: dict) -> str:
    return hashlib.sha1((sc.get("alt_prompt") or "").encode()).hexdigest()


def alt_scenes(vid: int, scenes: list[dict]) -> list[int]:
    """The scenes that get a second camera position: a tense one long enough to hold two pictures. A scene with no
    voice yet (drawn before the voices, "chỉ vẽ ảnh") waits for its length: Tập 4 stopped on ffprobe of a missing
    audio/042.wav once its 181 pictures were drawn."""
    return [i for i, sc in enumerate(scenes) if sc.get("alt_prompt") and not alt_ready(vid, i, sc)
            and sc.get("alt_rejected") != _alt_key(sc)
            and scene_files(vid, i)[0].exists() and media_duration(scene_files(vid, i)[0]) >= render.SECOND_SHOT - 0.6]


ALT_DROPS = ("layout", "staged", "staged_prompt", "staged_for", "things", "horizon", "image_fault", "review_notes",
             "words_before_review", "brief_review", "brief_ok", "cast_as", "alt_prompt", "alt_cast")


def alt_view(sb: dict, sc: dict) -> dict:
    """A scene's second camera position as a scene of its own, to draw and to check: its words, another shot size, and
    its OWN people. Scene 107 of Tập 4 was a close view of Thảo while the scene carried Bà Mận and Bà Sửu: their faces
    went to the drawing and the check judged it against them, so a stranger came out and was rejected twice. Who is in
    it comes from the editor (alt_cast); a plan made before that is read from the ages its words give ("a 32-year-old
    woman": the one of CAST whose look says so), else the scene's people. The first picture's blocking (layout, staging)
    belongs to the other camera and is left out."""
    cast_ = [c for c in sb.get("cast") or [] if isinstance(c, dict) and c.get("name")]
    if isinstance(sc.get("alt_cast"), list):
        who = [x for x in sc["alt_cast"] if any(c["name"] == x for c in cast_)]
    else:
        ages = re.findall(r"\b(\d{1,3})-year-old\b", sc.get("alt_prompt") or "")
        by_age = {}
        for c in cast_:
            m = re.search(r"\b(\d{1,3})-year-old\b", str(c.get("look") or ""))
            if m:
                by_age.setdefault(m.group(1), []).append(c["name"])
        who = [by_age[a][0] for a in dict.fromkeys(ages) if len(by_age.get(a, [])) == 1]
        if not who:
            who = list(sc.get("cast") or [])
    # what belongs to the first picture only: its blocking and camera, the things placed in it, and what the owner and
    # the reviews said about it ("Bà Mận and Bà Sửu exchanging a glance" judged the close view of Thảo a fault)
    view = {k: v for k, v in sc.items() if k not in ALT_DROPS}
    view["acting"] = {k: v for k, v in (sc.get("acting") or {}).items() if k in who}
    # the shot size its own words open with ("Close view of the face..."), else the other size than the first picture's
    opening = " ".join((sc.get("alt_prompt") or "").lower().split()[:6])
    shot = "close" if "close" in opening else "wide" if "wide" in opening else "close" if sc.get("shot") in ("wide", "aerial", "group_back") else "wide"
    view.update(image_prompt=sc["alt_prompt"], cast=who, speakers=[s for s in sc.get("speakers") or [] if s in who], shot=shot)
    return view


ZOOM_MIN = 0.42   # the smallest cut, as a share of the picture's height: enlarged at most ~2.4 times, still sharp enough


def zoom_views(sc: dict, size: tuple[int, int]) -> list[tuple[str, tuple[int, int, int, int]]]:
    """Closer views to cut from a scene's picture, nearest first: the one the scene is about (who speaks, whom the
    camera is on, its cast) from the waist up, then whole. (who, (left, top, right, bottom)) in the picture's pixels,
    at its shape; none for a view of hands or a thing, or a person too large to come closer on."""
    w, h = size
    figs = {f["who"]: f for f in layout.people(sc.get("layout")) if f["who"] != "extra"}
    st = sc.get("staged") or {}
    order = [x for x in dict.fromkeys([*(sc.get("speakers") or []), st.get("on") or "", *(sc.get("cast") or [])]) if x in figs]
    # (a spec scene has no boxes that say where its people are: the old blocking's would cut the wrong part)
    if (sc.get("shot") or "") in ("hands", "object") or not order or sc.get("spec"):
        return []
    out = []
    for who in order[:2]:
        f = figs[who]
        l_, t_, r_, b_ = layout.box(f, w, h, 0.1)
        tall = max(1.0, b_ - t_)
        for share, lift in ((0.62, 0.08), (1.15, 0.0)):   # waist up (head at the top), the whole figure
            ch = max(ZOOM_MIN * h, share * tall)
            if ch >= 0.9 * h:
                continue
            cw = ch * w / h
            cx = (l_ + r_) / 2
            top = (t_ - lift * ch) if lift else (t_ + b_) / 2 - ch / 2
            left = min(max(0.0, cx - cw / 2), w - cw)
            top = min(max(0.0, top), h - ch)
            out.append((who, (int(left), int(top), int(left + cw), int(top + ch))))
    return out


def zoom_in(sc: dict, best: Path, check, size: tuple[int, int]) -> Path | None:
    """The first closer view cut from `best` that passes the check (check(file, scene) -> (ok, problem, score)), the
    scene judged as that view: only that person needs to be in it. None when none does."""
    from PIL import Image, ImageFilter

    pic = Image.open(best).convert("RGB")
    w, h = pic.size
    sx, sy = w / size[0], h / size[1]
    for k, (who, (l_, t_, r_, b_)) in enumerate(zoom_views(sc, size)):
        out = best.with_name(best.stem.replace(".best", "") + f".zoom{k}.png")
        pic.crop((int(l_ * sx), int(t_ * sy), int(r_ * sx), int(b_ * sy))).resize((w, h), Image.LANCZOS) \
            .filter(ImageFilter.UnsharpMask(radius=1.6, percent=60, threshold=2)).save(out)
        fig = next(f for f in layout.people(sc.get("layout")) if f["who"] == who)
        view = {**sc, "cast": [who], "speakers": [x for x in sc.get("speakers") or [] if x == who],
                "layout": [fig], "zoomed": who,
                "image_prompt": (f"A closer view of {who}, cut from this scene - only {who} needs to be in it; the others "
                                 f"and the things around are out of view: " + (sets.words(sc) or ""))}
        view.pop("staged_prompt", None)
        ok, _, _ = check(out, view)
        if ok:
            return out
        out.unlink(missing_ok=True)
    return None


def scale_check(scenes: list[dict], todo: list[int], look, log):
    """The picture check with the people's faces counted and measured first (facesize.py, code only): check(i, file) ->
    (ok, problem, score) for draw_pipelined, or None when no scene of `todo` shows people or this machine cannot measure.
    A person too many, or people of one depth at different sizes, rejects a scene's picture once (score 2: drawn anew,
    not mended in place); found again on the redraw it is kept in `.left` {scene: fault} for the owner and the picture
    goes on to `look` (the AI check, None: accepted)."""
    from . import facesize

    mine = {i for i in todo if scenes[i].get("spec") and facesize.judged(scenes[i]["spec"])}
    try:
        ready = bool(mine) and facesize.available()
    except Exception:  # noqa: BLE001 - not measured: the pictures are checked as before
        ready = False
    if not ready:
        if mine:
            log(f"Chưa đếm/đo được người trong ảnh bằng code ({len(mine)} cảnh): máy này thiếu onnxruntime hoặc chưa tải được bộ dò mặt.")
        return None
    seen: set[int] = set()

    def check(i: int, f: Path):
        bad = ""
        if i in mine:
            try:
                bad = facesize.fault(scenes[i]["spec"], f)
            except Exception:  # noqa: BLE001 - a picture that cannot be measured is not rejected for it
                bad = ""
        if bad and i not in seen:
            seen.add(i)
            return False, bad, 2
        if bad:
            check.left[i] = bad
        else:
            check.left.pop(i, None)
        return look(i, f) if look is not None else (True, "", 7)

    check.left = {}
    return check


def flow_batch(scenes: list[dict], todo: list[int], most: int = 30) -> list[int]:
    """The scenes of the next batch drawn on Flow: the rest of the first chapter not drawn yet (at most `most`; a
    storyboard with no chapters: `most` in a row)."""
    if not todo:
        return []
    ch0 = scenes[todo[0]].get("chapter")
    out = [i for i in todo if ch0 is not None and scenes[i].get("chapter") == ch0] or todo
    return out[:most]


def draw_pipelined(todo: list[int], img_of, brief, paint, check, tries: int, log, progress, check_cancel, ahead: int = 2, repair=None,
                   budget: float = 0.0, over=None, rejected=None, can_repair=lambda: True, zoom=None, kept=None,
                   ledger=None, done=None, who=None) -> bool:
    """Draw the pictures of `todo` with the card never waiting for the check: while the AI looks at one picture, the
    GPU is already drawing the next. The same rules as one picture at a time: every picture is checked, a rejected one
    is drawn again (up to `tries` tries, before the scenes still waiting) and the best-scored try is kept when none
    passes. The GPU draws one picture at a time, at most `ahead` ahead of the checks.

    img_of(i) -> the scene's picture path; brief(i) -> (prompt, refs); paint(prompt, refs, out); check(i, file) ->
    (ok, problem, score), raising script.ScriptError when no check can be made (then every picture is accepted) or
    llm.QuotaError (raised on); progress(n_done); check_cancel() raises when the video is cancelled; done(i): scene i's
    picture is final (the shared pictures' followers are cut from it then: reuse.py).
    Returns whether the check is still on."""
    from collections import deque
    from .threads import Pool as ThreadPoolExecutor

    qa = tries > 1 or check is not None
    for i in todo:   # tries left by a run that was stopped (a cancel, a restart): not taken for pictures
        for old in img_of(i).parent.glob(f"{img_of(i).stem}.try*.png"):
            old.unlink(missing_ok=True)
    work = deque((i, 0) for i in todo)
    waiting: deque = deque()   # (i, attempt, file, future), in the order they were drawn
    best: dict[int, int] = {}
    hinted: set[int] = set()   # scenes drawn again once for the director's tests alone
    briefs: dict[int, tuple] = {}
    state = {"qa": qa, "done": 0}
    # repair(i, picture, problem, out): the same picture with only the named fault changed. The first try a check
    # rejects is repaired where it is wrong (cheaper and more often right than a new picture from nothing, which
    # fails in new ways); what a repair does not cure is drawn again.
    fixes: dict[int, str] = {}
    # budget (seconds for the whole list): a stage that has run past it stops trying pictures again - each rejected
    # picture keeps its best try - and says so once (over(n_left)). Perfecting the pictures must not cost the video.
    started, late = time.time(), {"said": False}

    def out_of_time() -> bool:
        if not budget or time.time() - started < budget:
            return False
        if not late["said"]:
            late["said"] = True
            left = len({i for i, _ in work}) + len(waiting)
            log(f"Bước vẽ ảnh đã quá thời gian dự tính ({round(budget / 60)} phút): {left} cảnh còn lại chỉ vẽ một lần, ảnh bị loại giữ bản tốt nhất.")
            if over and left:   # ("0 cảnh còn lại không vẽ lại nữa" told the owner nothing)
                over(left)
        return True

    def finish(i: int, keep: Path) -> None:
        img = img_of(i)
        keep_version(img, "thay-bang-ban-moi")
        keep.replace(img)
        img.with_suffix(".best.png").unlink(missing_ok=True)
        if done is not None:
            done(i)
        state["done"] += 1
        progress(state["done"])

    def settle(i: int, attempt: int, f: Path, fut) -> None:
        img = img_of(i)
        try:
            ok, problem, score = fut.result()
        except llm.QuotaError:
            raise
        except script.ScriptError as e:
            log(f"Chưa kiểm được ảnh cảnh {i+1}: {e}. Giữ để duyệt.")
            finish(i, f)
            if kept:
                kept(i)
            return
        else:
            if ledger is not None:   # (redraws.Ledger: the scene's checked tries, kept across restarts)
                ledger.spend(i)
        # failed only the director's tests (script.TEST_HINT): a hint, drawn again once - a second such try ends it, and
        # the better-scored of the two is kept (owner, 2026-12-09: "luật xuống gợi ý")
        hint = not ok and str(problem).startswith(script.TEST_HINT)
        if hint and i in hinted:
            ok = True
            if best.get(i, -1) > score and img.with_suffix(".best.png").exists():
                f.unlink(missing_ok=True)
                f = img.with_suffix(".best.png")
        if ok:
            state["first" if attempt == 0 else "later"] = state.get("first" if attempt == 0 else "later", 0) + 1
            return finish(i, f)
        if hint:
            hinted.add(i)
        if rejected and problem and not hint:   # read for what the image model keeps getting wrong (learn.Learner)
            rejected(i, problem)
        best_file = img.with_suffix(".best.png")
        if score > best.get(i, -1):  # keep the least bad try, not simply the last one
            best[i] = score
            f.replace(best_file)
        else:
            f.unlink(missing_ok=True)
        # drawn again and still wrong: a closer view cut from the best try, when the fault lies outside the one the scene is
        # about (the owner, 2026-12-08: "ý tưởng cắt cảnh và zoom gần cho những cảnh phải vẽ đi vẽ lại ... giúp xử lý từ
        # vấn đề khó thành dễ" - Tập 4 148, Bà Sửu eating with no tray under her, cut to her waist up)
        if zoom is not None and attempt >= 1 and state["qa"] and best_file.exists():
            try:
                near = zoom(i, best_file, problem)
            except (Cancelled, llm.QuotaError):
                raise
            except Exception as e:  # noqa: BLE001 - drawn again as before
                log(f"Cảnh {i + 1}: không cắt gần được ({str(e)[:100]}).")
                near = None
            if near:
                state["zoomed"] = state.get("zoomed", 0) + 1
                log(f"Cảnh {i + 1}: ảnh bị loại ({problem}), dùng khung cắt gần từ bản tốt nhất (đạt kiểm tra).")
                return finish(i, near)
        capped = ledger is not None and not ledger.may_redraw(i)
        if attempt + 1 < tries and state["qa"] and not out_of_time() and not capped:
            mend = repair is not None and attempt == 0 and score >= 3 and best_file.exists() and bool(problem) and can_repair()
            if mend:
                fixes[i] = problem
            log(f"Cảnh {i + 1}: ảnh bị loại ({problem}), " + ("sửa chỗ sai." if mend else "sinh lại."))
            work.appendleft((i, attempt + 1))
        else:
            log(f"Cảnh {i + 1}: ảnh bị loại ({problem}), giữ lần thử tốt nhất ({best.get(i, 0)}/10)."
                + (f" Cảnh này đã vẽ {ledger.used.get(i, 0)} lần: không vẽ lại nữa, chờ bạn quyết." if capped else ""))
            state["kept"] = state.get("kept", 0) + 1
            finish(i, best_file)
            if kept:
                kept(i)   # the caller may set a faulty picture aside (a second camera position is better left out)

    def draw_one(i: int, attempt: int, f: Path, fault: str) -> None:
        """One try of scene i into f, on whichever ComfyUI is free (this machine's or a helper's: images.drawing_on).
        A helper that fails (2026-12-08: the 4090 dropped off the network mid-picture and failed the whole stage) is set
        aside for a while and the picture is drawn again on another machine; only this machine's own failure stops."""
        for _ in range(4):
            check_cancel()
            with images.drawing_on(cancel=check_cancel, who=who, space_ok=True) as on:
                try:
                    return draw_on(i, f, fault)
                except (Cancelled, llm.QuotaError):
                    raise
                except Exception as e:  # noqa: BLE001
                    if not on or on == config.get("comfy_url").rstrip("/"):
                        raise
                    # a machine that answers at once had a blip (the network dropped one request): it draws again
                    # after a short pause; set aside for minutes only when it is really gone (2026-12-19: one dropped
                    # request benched the only lent 4090 for 5 minutes, three videos and a paid card waiting)
                    from . import http as _http

                    if on == images.SPACE:   # (it set its own rest: the day's quota, or ten minutes)
                        log(f"Cảnh {i + 1}: Hugging Face Space không vẽ được ({str(e)[:120]}), vẽ trên máy khác.")
                        continue
                    back = HELPER_BLIP if _http.alive(on + "/system_stats") else HELPER_REST
                    images._helper_bad[on] = time.time() + back
                    log(f"Cảnh {i + 1}: máy {images.helper_name(on)} không vẽ được ({str(e)[:120]}), vẽ lại"
                        + (f" sau {back} giây." if back < 60 else f" trên máy khác; máy đó nghỉ {back // 60} phút."))
        raise images.ImageError(f"Cảnh {i + 1}: không máy nào vẽ được.")

    def draw_on(i: int, f: Path, fault: str) -> None:
        mended = False
        if fault and not images.on_space():   # (the Space draws whole pictures only: a repair needs a ComfyUI)
            try:
                mended = bool(repair(i, img_of(i).with_suffix(".best.png"), fault, f)) and f.exists()
            except (Cancelled, llm.QuotaError):
                raise
            except Exception:  # noqa: BLE001 - not repaired: drawn again
                mended = False
        if not mended:
            paint(*briefs[i], f)

    # Pictures are drawn on as many machines as are free (this one, and helpers on the network: images.helpers), each
    # try handed to the checks as soon as it is drawn. With no helper this is the same one-at-a-time drawing as before.
    # (a helper busy with its own video is not leased: images.drawing_on waits for one that is free; the list is looked at
    # again every minute, so a machine that becomes free joins in)
    gpus, gpus_at = 1 + len(images.helpers()), time.time()
    vals = dict(getattr(config._run, "vals", {}) or {})   # the channel's image model, for the drawing threads too

    def on_thread(fn, *a):
        config._run.vals = vals
        return fn(*a)

    from concurrent.futures import FIRST_COMPLETED, wait

    painter = ThreadPoolExecutor(max_workers=8, thread_name_prefix="paint")
    painting: list = []   # (i, attempt, f, future)
    with ThreadPoolExecutor(max_workers=ahead, thread_name_prefix="qa") as pool:
        try:
            while work or waiting or painting:
                if time.time() - gpus_at > 60:
                    gpus, gpus_at = min(8, 1 + len(images.helpers())), time.time()
                for item in [p for p in painting if p[3].done()]:
                    painting.remove(item)
                    i, attempt, f, fut = item
                    fut.result()   # a picture that could not be drawn fails the stage, as before
                    if not state["qa"] or check is None:
                        finish(i, f)
                    else:
                        waiting.append((i, attempt, f, pool.submit(check, i, f)))
                while waiting and waiting[0][3].done():
                    settle(*waiting.popleft())
                if work and len(painting) < gpus and len(waiting) < ahead + gpus - 1:
                    check_cancel()
                    i, attempt = work.popleft()
                    if i not in briefs:
                        briefs[i] = brief(i)
                    f = img_of(i).with_suffix(f".try{attempt}.png")
                    painting.append((i, attempt, f, painter.submit(on_thread, draw_one, i, attempt, f, fixes.pop(i, ""))))
                    continue
                if painting or waiting:
                    check_cancel()
                    wait([p[3] for p in painting] + ([waiting[0][3]] if waiting else []), timeout=2, return_when=FIRST_COMPLETED)
        except BaseException:
            for *_, fut in list(waiting) + painting:   # cancelled or failed: the checks and drawings still queued are not run
                fut.cancel()
            raise
        finally:
            painter.shutdown(wait=False, cancel_futures=True)
    checked = state.get("first", 0) + state.get("later", 0) + state.get("kept", 0)
    if checked:   # how well this video's words and lessons served: the share passed at the first try (the owner, Tập 4)
        log(f"Ảnh đạt ngay lần đầu: {state.get('first', 0)}/{checked} cảnh ({round(100 * state.get('first', 0) / checked)}%), "
            f"đạt sau khi vẽ lại: {state.get('later', 0)}, giữ bản lỗi: {state.get('kept', 0)}.")
    return state["qa"]


def run_pipeline(vid: int) -> None:
    try:
        return _run_pipeline(vid)
    finally:
        _join_voices(vid, quiet=True)   # a run that stops or fails does not leave its voices thread writing


def _run_pipeline(vid: int) -> None:
    v = db.get_video(vid)
    ch = db.get_channel(v["channel_id"])
    if not ch:
        raise RuntimeError("Kênh của video này đã bị xoá.")
    cfg = ch["config"]
    llm.use_channel(cfg)  # this channel's provider choices apply to every AI call in the pipeline
    config.use_channel(cfg)  # the channel's quality and image model, in this thread, for this video only
    try:   # a helper machine drawing this video's pictures says on the portal whose video it draws (images.serving)
        from . import cloud

        images.help_as(cloud.worker_id(), str(v["meta"].get("hub") or ""), vid)
    except Exception:  # noqa: BLE001
        pass
    proj = project_dir(vid)
    # tasks.download reports progress with replace=True: skip those so the video log is not flooded
    def log(m, replace=False):
        if not replace:
            db.log(vid, m)
    log.step = lambda t: db.update_video(vid, step=t)   # the running step's count, shown on the video's row (script.py: _step)
    log.check = lambda: _check(vid)   # a long AI pass stops at its next call when the owner cancels (script._cancel_point)

    def stage(name: str, base: float):
        _check(vid)
        costs.stage(name)
        config.use_step(cfg, name)   # this step's place: this machine or the rented GPU (Xưởng, step by step)
        db.update_video(vid, stage=name, progress=base)

    if cfg.get("content_type") == "vietsub":
        return _run_vietsub(vid, v, ch, proj, log, stage)
    if cfg.get("content_type") == "audiostory":
        return _run_audiostory(vid, v, ch, proj, log, stage)

    # the stops before each step (app/steps.py): a video that has begun nothing yet stops before its steps from now on;
    # one begun before the stops existed runs as it always did. A step the owner let run (or auto mode) runs on the
    # machine chosen for it: steps.before puts it into cfg, stage() applies it.
    stepwise = steps.stepwise(steps.adopt(vid, not load_storyboard(vid) and not (proj / "research.txt").exists()))
    if stepwise:
        cfg = ch["config"] = dict(cfg)   # this run's copy: the steps' machines are written into it

    # 1. script -----------------------------------------------------------------
    sb = load_storyboard(vid)
    if not sb:
        _fresh_stats(ch, log)
    research_file = proj / "research.txt"
    if not sb and not research_file.exists() and cfg.get("content_type") == "book":
        # 0. a book channel: this episode's part of the plan and the source text it adapts
        if not cfg.get("rights_ok"):
            raise RuntimeError("Kênh chưa xác nhận quyền chuyển thể cuốn sách này (Thiết lập kênh).")
        steps.before(vid, "topic", cfg, log)
        stage("research", 0.01)
        number = int(v["meta"].get("episode") or 0)
        if not number:
            raise RuntimeError("Video này không gắn với tập nào của sách. Dùng nút \"Làm tập tiếp theo\" ở trang Video của kênh.")
        try:
            topic, brief = book.brief(ch, number)
        except book.BookError as e:
            raise RuntimeError(str(e)) from e
        research_file.write_text(brief, encoding="utf-8")
        v["topic"] = topic
        db.update_video(vid, topic=topic)
        log(f"Chuyển thể {topic} từ sách.")
    if not sb and not research_file.exists():
        # 0. research: the AI picks the topic when none was given, and looks the subject up before writing
        auto = not v["topic"].strip()
        if script.has_key() and (auto or cfg.get("research", True) or cfg.get("content_type") in ("story", "news")):
            steps.before(vid, "topic", cfg, log)
            stage("research", 0.01)
            try:
                existing = [x["topic"] for x in db.list_videos(ch["id"]) if x["id"] != vid]
                if auto:   # the director's reading of the earlier videos chooses, as on the "Tạo video" page
                    _director_pick(ch, vid, v, existing, log)
                topic, brief = script.research(ch, v["topic"].strip(), v["notes"], existing, log)
                research_file.write_text(brief, encoding="utf-8")
                if auto:
                    v["topic"] = topic
                    db.update_video(vid, topic=topic)
                    log(f"AI chọn chủ đề: {topic}")
            except llm.QuotaError:
                raise
            except script.ScriptError as e:
                if llm._quota(str(e)):   # the AI's allowance ran out (wrapped by the research step): wait for it, not a failure
                    raise llm.QuotaError(str(e), llm._reset_time(str(e)[-700:])) from e
                if auto:
                    raise RuntimeError(f"AI chưa chọn được chủ đề ({e}). Bấm Thử lại, hoặc xoá video này và nhập chủ đề.") from e
                if steps.stepwise(v["meta"]) or steps.stepwise(db.get_video(vid)["meta"]):   # the owner reviews the topic step's work: never an empty one
                    raise RuntimeError(f"Bước Chủ đề chưa làm được phần tìm hiểu và dàn ý ({e}). Bấm Thử lại.") from e
                log(f"Bỏ qua bước tìm hiểu trên web: {e}")
        elif auto:
            if script.has_key():
                v["topic"] = script.suggest_topics(ch, 1, [x["topic"] for x in db.list_videos(ch["id"])])[0]["topic"]
            elif v["meta"].get("hub") or ch.get("yt_connected") or cfg.get("auto_publish"):
                raise RuntimeError("Chưa có AI dùng được trên máy để chọn chủ đề (Claude Code / Codex / Claude API): video chờ, không làm bản mẫu. "
                                   "Kiểm tra AI ở trang Máy → Cài đặt nâng cao rồi bấm Thử lại.")
            else:
                v["topic"] = f"Video mẫu {vid}"   # a channel of this machine alone, not on YouTube: the trial run
            db.update_video(vid, topic=v["topic"])
    research_text = research_file.read_text(encoding="utf-8") if research_file.exists() else ""
    stage("script", 0.04)
    if not sb and not script.has_key() and (v["meta"].get("hub") or ch.get("yt_connected") or cfg.get("auto_publish")):
        # No AI that writes on this machine right now (not set up, or Claude Code broken or being installed again): a video of
        # a real channel waits for it instead of becoming a sample with a sample script, which would then be published.
        raise RuntimeError("Chưa có AI viết kịch bản dùng được trên máy (Claude Code / Codex / Claude API): video chờ, không làm bản mẫu. "
                           "Kiểm tra AI ở trang Máy → Cài đặt nâng cao rồi bấm Thử lại.")
    if v["meta"].get("serial"):   # a part of a story told over several videos: the earlier parts are its story so far
        ch = {**ch, "serial": str(v["meta"]["serial"])}
    # what this video itself saved into the channel's facts and devices is never read back to it as an earlier
    # episode's (cast.not_own; #134 was scored 3/10 for "retelling Tập 1", itself)
    ch = {**ch, "_own": _own_saved(vid)}
    if sb:
        ch, cfg = _with_length(ch, sb)
        owed = _owed_new_steps(cfg, sb)
        if owed and v["meta"].get("feedback") is None:
            sb["_todo"] = [*(sb.get("_todo") or []), *[x for x in owed if x not in (sb.get("_todo") or [])]]
            save_storyboard(vid, sb)
    if not sb:
        steps.before(vid, "script", cfg, log)   # the owner has seen the topic and lets the script be written
        db.update_video(vid, step="Kịch bản: AI đang viết bản đầu")
        sb = script.generate(ch, v["topic"], v["notes"], log, research_text, split=not v["meta"].get("serial"))
        ch, cfg = _with_length(ch, sb)
        if len(sb.get("parts") or []) > 1:
            ch = _start_serial(ch, vid, v, sb, research_text, log)
        sb["_todo"] = ["fit", "review", "facts", "distinct", "direct", "visref", "shots", "market", "hook", "marks", "rhythm", "explainer", "crime", "storygfx", "sets"]  # steps still owed to this draft; each is ticked off when done
        save_storyboard(vid, sb)  # keep the draft whatever happens next
        _finish_script(ch, sb, vid, v, log, research_text)
        log(f"Kịch bản xong: {len(sb['scenes'])} cảnh.")
    elif sb.get("_todo") and v["meta"].get("feedback") is None:
        # The run was interrupted (quota, restart) after the draft: finish the steps that were still owed.
        _finish_script(ch, sb, vid, v, log, research_text)
        log(f"Kịch bản xong: {len(sb['scenes'])} cảnh.")
    elif v["meta"].get("feedback") is not None:
        # The owner sent the script back with comments (and maybe pictures): the writer redoes it.
        fb = v["meta"]["feedback"]
        try:
            if not script.has_key():
                raise script.ScriptError("chưa cấu hình AI viết kịch bản (trang Cài đặt)")
            sb = script.rewrite(ch, sb, fb, ref_images(vid, "feedback"), log, research_text)
        except (Cancelled, llm.QuotaError):  # out of quota is not a failed rewrite: the queue waits and tries again
            raise
        except Exception as e:
            # Keep the old script approvable: drop the request, show why, and wait for the owner again.
            meta = {k: val for k, val in db.get_video(vid)["meta"].items() if k != "feedback"}
            db.update_video(vid, status="script_review", stage="", progress=0.1, meta=meta, error=f"AI chưa viết lại được theo góp ý: {e}. Kịch bản cũ vẫn còn nguyên; bạn có thể gửi lại góp ý hoặc duyệt bản này.")
            log(f"Viết lại theo góp ý thất bại: {e}")
            db.notify(vid, "error", f"AI chưa viết lại được: {sb['title']}")
            return
        sb["_todo"] = ["review", "fit", "facts", "distinct", "direct", "visref", "shots", "market", "hook", "marks", "rhythm", "explainer", "crime", "storygfx"]
        save_storyboard(vid, sb)
        meta = {k: val for k, val in db.get_video(vid)["meta"].items() if k not in ("feedback", "description", "tags")}
        meta["feedback_log"] = [*meta.get("feedback_log", []), fb][-10:]
        db.update_video(vid, title="", meta=meta)  # the rewrite is in: from here an interruption resumes the owed steps, not the rewrite
        v.update(title="", meta=meta)
        shutil.rmtree(project_dir(vid) / "feedback", ignore_errors=True)
        _finish_script(ch, sb, vid, v, log, research_text)
        log(f"Đã viết lại: {len(sb['scenes'])} cảnh.")
    if not v["title"] or not v["meta"].get("description"):
        tags_line = " ".join("#" + h.lstrip("#").replace(" ", "") for h in sb.get("hashtags", []) if h.strip())
        desc = sb.get("description", "")
        if cfg.get("content_type") == "news" or cfg.get("cite_sources"):  # the video names where its facts come from
            urls = [u + (")" if u.count("(") > u.count(")") else "") for u in dict.fromkeys(u.rstrip(").,;*") for u in re.findall(r"https?://[^\s)\]>\"']+", research_text))][:8]
            if urls:
                head = {"vi": "Nguồn tham khảo:", "en": "Sources and further reading:", "ja": "参考資料:"}.get(cfg.get("language") or "vi", "Sources:")
                desc += f"\n\n{head}\n" + "\n".join(f"- {u}" for u in urls)
        if cfg.get("content_type") == "book":  # say what is being adapted, and which part this is
            plan_ = book.get_plan(ch["id"]) or {}
            number, total = int(v["meta"].get("episode") or 0), len(plan_.get("episodes") or [])
            if plan_.get("title"):
                desc += f"\n\nChuyển thể từ \"{plan_['title']}\"" + (f" của {plan_['author']}" if plan_.get("author") else "") + (f" · Tập {number}/{total}" if number else "") + "."
        if not v["title"] and script.title_style(cfg) in script.NUMBERED:  # "Tập 12: ..." / "Chương 3: ..."
            number_titles(ch, vid, v, sb)
            save_storyboard(vid, sb)
        # voices taken from open speech collections (voicelib) are credited, as their licence (CC BY) asks
        from . import voicelib
        mine = {str(cfg.get("tts_voice") or "")} | {str(c.get("tts_voice") or "") for c in cast.load(ch.get("id"))}
        sources = sorted({(c["dataset"], c["licence"], c["source"]) for c in voicelib.credits() if c["voice"] in mine})
        if sources:
            desc += "\n\nGiọng đọc dựa trên dữ liệu mở: " + "; ".join(f"{d} ({lic.upper()}) {u}" for d, lic, u in sources)
        vv = tts.voicevox_credit(cfg)   # VOICEVOX's terms: every video names its voice ("VOICEVOX:青山龍星")
        if vv and vv not in desc:
            desc += f"\n\n{vv}"
        desc += f"\n\n{tags_line}" if tags_line else ""
        # the meta as it is NOW, not as this run read it: the owner's auto mode, switched on while the script was being
        # written (video 129, 2026-12-17), was wiped by the copy read at the start
        v["meta"] = {**v["meta"], **((db.get_video(vid) or {}).get("meta") or {})}
        v["meta"] = {**v["meta"], "description": v["meta"].get("description") or desc, "tags": v["meta"].get("tags") or sb.get("tags", []),
                     **({"pillar": str(sb["pillar"])[:200]} if sb.get("pillar") else {})}   # the director's choice: the video's playlist
        title = v["title"] or sb["title"]
        if v["meta"].get("part"):   # a serial: "(Phần k)" at the end of the name
            title = part_title(title, int(v["meta"]["part"]))
        db.update_video(vid, title=title, meta=v["meta"])
    scenes = sb["scenes"]
    n = len(scenes)
    if not scenes:
        raise RuntimeError("Kịch bản không còn cảnh nào.")
    needs_review = cfg.get("content_type") in script.STORY_KINDS and (sb.get("review") or {}).get("passed") is False
    if (needs_review or cfg.get("script_review") or v["meta"].get("review_script")) and not v["meta"].get("script_approved") \
            and gates.video_auto(db.get_video(vid)):   # the owner's auto mode: this stop passes too, like every other
        log("Kịch bản: video đang tự chạy, không dừng chờ duyệt.")
    elif (needs_review or cfg.get("script_review") or v["meta"].get("review_script")) and not v["meta"].get("script_approved"):
        db.update_video(vid, status="script_review", stage="", progress=0.1)
        log("Kịch bản đang chờ bạn duyệt.")
        db.notify(vid, "review", f"Kịch bản chờ duyệt: {sb['title']}")
        return
    if not v["meta"].get("script_approved"):
        # Past the script stage once means past it for good: turning script review on later
        # must not pull a half-produced video back into it.
        v["meta"] = {**db.get_video(vid)["meta"], "script_approved": True}
        db.update_video(vid, meta=v["meta"])

    # made ahead while another video holds the GPU: the voice too when its engine reads on the CPU, else stop here
    if _ahead_only() and tts.engine_for(cfg) not in tts.CPU_ENGINES:
        return _ahead_stop(vid, log, "kịch bản")
    # what each step still to do needs is on this machine: stopped now, not after the GPU is paid. A video that stops
    # before its steps has each one checked at its stop, on the machine chosen for it (steps.before)
    if not _ahead_only() and not stepwise:
        preflight_steps.require(cfg, preflight_steps.steps_left(vid, scenes, db.get_video(vid)), log)
    # 2. voice ------------------------------------------------------------------
    # the owner's review stops (gates.py): the director's choice of looks, places and objects is made while the voices
    # are read, so the rented machine never waits for it
    # `picture_reuse` (reuse.py; owner, 2026-12-19): a run of scenes at one place and moment shares one master picture,
    # planned once before the director stages anything (the master's widened words are the ones staged) or anything
    # is drawn
    if _reuse_on(cfg) and not sb.get("reuse_planned") and any(not scene_files(vid, i)[1].exists() for i in range(n)):
        _check(vid)
        db.update_video(vid, step="Ảnh: chia nhóm cảnh dùng chung ảnh")
        (reuse.plan_chapters if _hold_on(cfg) else reuse.plan)(ch, sb, {i for i in range(n) if scene_files(vid, i)[1].exists()}, log)
        save_storyboard(vid, sb)
    prep = None
    if not stepwise and _sets_wanted(ch, cfg, sb, vid, n) and sb.get("sets_key") != sets.key(sb):
        prep = _sets_prep(ch, sb, log, vid)
    new_sets = sum(1 for x in sets.cast_in(sb) if cast.find(ch.get("id"), x) and not (cast.find(ch.get("id"), x) or {}).get("sheet_ok"))
    if _sets_wanted(ch, cfg, sb, vid, n) and new_sets and not gates.done(vid, "cast"):
        gates.expect(vid, "cast", 120 + PICTURE_S * len(sets.VIEWS) * new_sets)
    # the voices: read here, or - with the owner's review stops - while the owner looks at the sets and the pictures (the
    # rented card would stand idle then; a voice is rarely wrong and is not reviewed: the owner, 2026-12-06), the rest
    # after the pictures' stop
    def read_voices(late: bool = False) -> None:
        if not late:
            stage("voice", 0.10)
        directing = cfg.get("voice_direction", True)
        for i, sc in enumerate(scenes):   # a scene with no words: its beat of silence, nothing read (flow_pack.SILENT_S)
            if sc.get("silent") and not scene_files(vid, i)[0].exists():
                from .flow_pack import SILENT_S
                run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t",
                     f"{float(sc.get('silent_s') or SILENT_S):.2f}", "-c:a", "pcm_s16le", str(scene_files(vid, i)[0])])
        # a line read with another voice than the channel's now is read again: #137 (PL) kept its first 12 lines in
        # ElevenLabs' default woman's voice, read before the channel moved to Piotr on VoxCPM (owner, 2026-12-21)
        now_voice = voiced_with(cfg)
        other = [i for i, sc in enumerate(scenes) if sc.get("voiced_with") not in (None, now_voice) and not sc.get("silent")
                 and scene_files(vid, i)[0].exists()]
        if other:
            log(f"Đọc lại {len(other)} cảnh đã đọc bằng giọng khác ({scenes[other[0]].get('voiced_with')}) cho đúng giọng {now_voice}.")
            for i in other:   # (kept in audio/old/, not thrown away)
                f = scene_files(vid, i)[0]
                (f.parent / "old").mkdir(exist_ok=True)
                f.replace(f.parent / "old" / f"{f.stem}_giong-cu{f.suffix}")
        todo = [(tts.directed(sc.get("spoken") or sc["narration"], sc.get("delivery", "") if directing else "", cfg), scene_files(vid, i)[0]) for i, sc in enumerate(scenes) if not scene_files(vid, i)[0].exists()]
        if todo:
            log(f"Đọc {len(todo)} cảnh bằng engine '{tts.engine_for(cfg)}'...")

            def tick(k: int):
                _check(vid)
                db.update_video(vid, **({} if late else {"progress": 0.10 + 0.20 * k / len(todo)}), step=f"Đọc giọng: xong {k}/{len(todo)} cảnh")

            tts.ensure_engine(cfg, log)   # an engine the app installs by itself (Kokoro), the first time a channel needs it
            if cfg.get("voice_api") and not cfg.get("tts_voice"):   # the step runs on ElevenLabs: its narrator
                sb["_video"] = vid
                cfg["tts_voice"] = voicedesign.narrator(ch, vid, tts.engine_for(cfg), scenes, project_dir(vid) / "voice_design", log)
                if not cfg["tts_voice"]:
                    raise RuntimeError("Chưa tạo được giọng người kể ElevenLabs (xem nhật ký); chọn máy khác cho bước Giọng.")
            sb["_video"] = vid
            cast_voices(ch, sb, scenes, log)
            save_storyboard(vid, sb)  # the voices of this video, before the first line is read
            asked = {str(f) for _, f in todo}
            try:
                _voice_scenes(ch, scenes, todo, tick, sb)
            finally:
                if tts.engine_for(cfg) == "fish":
                    tts.fish_release()  # the model leaves the card before the pictures are made
                for i, sc in enumerate(scenes):   # which voice read each line (read again when the channel's changes)
                    if str(scene_files(vid, i)[0]) in asked and scene_files(vid, i)[0].exists():
                        sc["voiced_with"] = now_voice
            save_storyboard(vid, sb)  # which scenes already carry their feelings line by line
        # No shaping after the read (owner, 2026-12-19: "không cần chỉnh giọng gì hết"): the voice stays as the engine
        # read it. The tempo/volume/pitch pass of 2026-11-29 was never shown to help, warped the sound, and ran again
        # on every rerun (RO #136 was slowed two and three times over).

    if stepwise:   # the scenes the owner marked on a step's scene page while the video waited: made again first
        _take_marks(vid, sb, log)
    defer_voice = gates.on(cfg) and not _ahead_only() and _sets_wanted(ch, cfg, sb, vid, n)         and (cfg.get("image_provider") or config.get("image_backend")) == "comfyui"
    # pictures still to draw: the voices are read beside them (_voices_beside), not before them
    beside = (not _ahead_only() and not rig.on(cfg) and not flowdraw.on(cfg)   # (3D cut-outs speak their lines: voices first)
              and any(not scene_files(vid, i)[1].exists() for i in range(n))
              and any(not scene_files(vid, i)[0].exists() for i in range(n)))
    # Lô (picbatch.py; owner, 2026-12-19): the videos whose pictures a batch draws wait where their pictures begin
    # (here, before their voices, when the batch does not read them: pictures first; else just after them) until all
    # of them are there; then every one is prepared without the GPU and their pictures are drawn in turns on one machine
    if picbatch.pictures_before_voice(vid) and not pictures_first(db.get_video(vid)):
        picbatch.arrive(vid, log, prep=_pic_prep)
        _batch_thread(vid)
        sb = load_storyboard(vid)
        scenes = sb["scenes"]
    first = pictures_first(db.get_video(vid))
    if first and not picbatch.drawing_now(vid):   # a mark left from a batch that is over: its voices are read as usual
        with steps._lock:
            db.update_video(vid, meta={k: x for k, x in (db.get_video(vid) or {}).get("meta", {}).items() if k != "pictures_first"})
        first = False
    only = pictures_only(db.get_video(vid))   # (RO #139, 2026-12-20: a stepwise video read its voices anyway)
    late = (voice_after_pictures(cfg) and not first and not only and not _ahead_only()
            and any(not scene_files(vid, i)[0].exists() for i in range(n))
            and (any(not scene_files(vid, i)[1].exists() for i in range(n)) or not (proj / "thumbnail.jpg").exists()))
    if late:
        defer_voice = False
        log("Giọng đọc làm sau khi vẽ xong ảnh và thumbnail (đỡ tốn credit giọng nếu ảnh phải làm lại).")
    elif stepwise and not first and not only:   # the voices are a step of their own: read now, on the machine the owner chose for them
        defer_voice = False
        steps.before(vid, "voice", cfg, log)
        _voices_beside(vid, cfg, lambda: read_voices(late=True), log) if beside else read_voices()
    elif first:
        defer_voice = False
        log("Lô: vẽ ảnh trước, xen kẽ với các video khác của lô; giọng đọc là bước riêng, làm sau.")
        _pic_prep_here(vid, log)
        sb = load_storyboard(vid)
        scenes = sb["scenes"]
    elif only:
        defer_voice = False
        log("Chỉ vẽ ảnh: giọng đọc để sau, không thuê GPU.")
    elif defer_voice and any(not scene_files(vid, i)[0].exists() for i in range(n)):
        log("Giọng đọc làm trong lúc chờ bạn duyệt (máy GPU rảnh lúc đó); phần còn lại đọc sau bước duyệt ảnh.")
    else:
        defer_voice = False
        _voices_beside(vid, cfg, lambda: read_voices(late=True), log) if beside else read_voices()

    if picbatch.member(vid) and not pictures_first(db.get_video(vid)):   # its voices read: it waits for its batch
        _join_voices(vid)   # (read beside: finished first, a failure is the video's)
        picbatch.arrive(vid, log, prep=_pic_prep)
        _batch_thread(vid)
        if pictures_first(db.get_video(vid)):
            _pic_prep_here(vid, log)
        sb = load_storyboard(vid)
        scenes = sb["scenes"]
    if _ahead_only():   # the pictures need the GPU: this video waits for it, first in line
        return _ahead_stop(vid, log, "kịch bản và giọng đọc")
    # 2b. ask the owner for reference images before any image is generated (can be switched off per channel)
    meta_now = db.get_video(vid)["meta"]
    have_all_images = all(scene_files(vid, i)[1].exists() for i in range(n))
    if not meta_now.get("refs_done") and (have_all_images or not asks_refs(cfg)):
        meta_now = {**meta_now, "refs_done": True}
        db.update_video(vid, meta=meta_now)
    if asks_refs(cfg) and not meta_now.get("refs_done"):
        db.update_video(vid, status="refs", stage="", progress=0.3)
        log("Chờ bạn thêm ảnh tham khảo (hoặc bấm tiếp tục) trước khi sinh ảnh.")   # (the voices may come after the pictures)
        db.notify(vid, "review", f"Cần ảnh tham khảo? {sb['title']}")
        return
    refs = ref_images(vid)
    if refs and "ref_style" not in sb and script.has_key():
        try:
            log(f"AI xem {len(refs)} ảnh tham khảo để sinh ảnh cùng phong cách...")
            sb["ref_style"] = script.describe_refs(refs)
            save_storyboard(vid, sb)
            log("Phong cách theo ảnh tham khảo: " + sb["ref_style"][:160])
        except llm.QuotaError:
            raise
        except script.ScriptError as e:
            log(f"Không đọc được ảnh tham khảo ({e}); sinh ảnh theo phong cách của kênh.")

    # the shared pictures' groups (planned before the voices, below): the followers are cut from their master's
    # picture, never drawn or checked themselves
    grp = reuse.groups(scenes) if _reuse_on(cfg) else {}
    follows = {j: m for m, fs in grp.items() for j in fs}

    # the scenes the owner flagged after watching (the video page's "Báo lỗi"): their picture / motion described anew
    # from the owner's words before they are made again
    owner = {i: sc.pop("owner_fix") for i, sc in enumerate(scenes) if isinstance(sc.get("owner_fix"), dict)}
    if follows and owner:
        # a note on a follower is about its master's picture (the follower is a cut of it): the master is drawn again
        # with the note and its whole group cut again
        owner, moved = reuse.route_owner(scenes, owner, grp)
        for m in moved:
            if scene_files(vid, m)[1].exists():
                keep_version(scene_files(vid, m)[1], "chu-kenh-bao-sua")
            for j in (m, *grp[m]):
                scene_files(vid, j)[1].unlink(missing_ok=True)
                alt_file(vid, j).unlink(missing_ok=True)
                clip_file(vid, j).unlink(missing_ok=True)
            scenes[m].pop("alt_prompt", None)
        if moved:
            log("Góp ý trên cảnh cắt từ ảnh gốc: vẽ lại ảnh gốc " + ", ".join(f"cảnh {m + 1}" for m in sorted(moved)) + " rồi cắt lại cả nhóm.")
    ledger = redraws.of(scene_files(vid, 0)[1].parent)   # each scene's checked tries, across restarts
    for i, n_ in owner.items():   # the picture check is told what the owner rejected: here, and on every later picture
        if n_.get("image") is not None:
            ledger.reset(i)   # the owner asked for it again: its tries start over
            scenes[i]["image_fault"] = str(n_.get("image") or "").strip() or "the owner found it wrong and asked for it again"
    # a note becomes a rule for the channel's later pictures only when the owner asked for it ("Học thành luật chung")
    learn.add_owner_faults(ch, [str(n_.get("image") or "") for n_ in owner.values() if n_.get("image") and n_.get("learn")])
    sb["_owner_faults"] = learn.owner_faults(ch)
    sb["_channel"] = ch["id"]   # (where the picture check's lost arguments are kept: learn.lessons)
    sb["_real_events"] = cfg.get("content_type") not in script.STORY_KINDS   # (a real person's face is a fault: script.py)
    sb["_looks"] = {c["name"]: c.get("look", "") for c in cast.load(ch["id"])}   # for the check of each picture's sides
    sb["_faces"] = {} if figure_style.style(cfg) else face_files(ch["id"])   # ... and of each face against the character's own picture (none kept for silhouettes)
    if owner:
        if script.has_key():
            try:
                script.apply_owner_fixes(ch, sb, owner, log)
            except (Cancelled, llm.QuotaError):
                for i, n_ in owner.items():
                    scenes[i]["owner_fix"] = n_
                raise
            except Exception as e:  # noqa: BLE001 - made again from the same description: still a new try
                log(f"Chưa viết lại được mô tả theo góp ý ({e}); các cảnh được làm lại theo mô tả cũ.")
        save_storyboard(vid, sb)

    # 2c. the director's staging and the storyboard (Dựng khung), then the pictures' own stop: before anything is drawn
    # or a GPU rented for it
    frame_off = False
    if stepwise:
        if _sets_wanted(ch, cfg, sb, vid, n):
            steps.before(vid, "frame", cfg, log)
            stage("frame", 0.30)
            if sb.get("sets_key") != sets.key(sb):
                frame_off = not _sets_take(_sets_prep(ch, sb, log, vid), sb, vid, log)
            if not frame_off and not flowdraw.on(cfg):   # (the Flow way goes straight on to its pictures: owner 2026-12-13)
                _board_gate(vid, ch, sb, log)   # the owner reads the storyboard: the result of this step
        steps.before(vid, "images", cfg, log)

    if cfg.get("picture_source") == "footage":   # the channel's own filmed videos are its pictures: cut, not drawn
        from . import footage

        stage("images", 0.30)
        secs = [media_duration(scene_files(vid, i)[0]) + 2.5 for i in range(n)]
        footage.assign(ch["id"], scenes, secs, lambda i: clip_file(vid, i), lambda i: scene_files(vid, i)[1], log)
        sb["continuity_checked"] = True
        for sc in scenes:
            sc.pop("alt_prompt", None)
        save_storyboard(vid, sb)
        if not (proj / "thumb_bg.png").exists():
            footage.thumb_frame(ch["id"], [x for sc in scenes for x in sc.get("footage") or []], proj / "thumb_bg.png")

    # 3. images -----------------------------------------------------------------
    stage("images", 0.30 + 0.35 * sum(1 for i in range(n) if scene_files(vid, i)[1].exists()) / max(1, n))
    w, h = images.size_for(cfg["format"])
    img_backend = cfg.get("image_provider") or config.get("image_backend")  # per-channel override, else global
    if img_backend == "comfyui":
        from .setup import comfy

        comfy.ensure_running(log)
    qa = bool(config.get("image_qa")) and script.has_key() and img_backend != "placeholder"
    # what the channel's picture checks taught (learn.py): every picture of this video is drawn and checked with it, and
    # this video's own rejections add to it as they come (the pictures still to be drawn use a new rule at once)
    learner = None
    if cfg.get("image_learn", True) is not False:
        learner = learn.Learner(ch, sb, log, on=qa)
        learn.apply(sb, learner.rules, learner.mine)
        if sb.get("learned") and any(not scene_files(vid, i)[1].exists() for i in range(n)):
            log(f"Dặn máy vẽ theo kinh nghiệm của kênh: tránh {', '.join(learn.avoids(sb))}.")
    use_sets = _sets_wanted(ch, cfg, sb, vid, n) and img_backend in ("comfyui", "flow") and not frame_off
    rig3d = rig.on(cfg) and use_sets   # every scene a clip made on its 3D: one picture each, no second camera position
    if use_sets:
        if prep is None and sb.get("sets_key") != sets.key(sb):
            prep = _sets_prep(ch, sb, log, vid)
        if prep is not None and not _sets_take(prep, sb, vid, log):
            use_sets = False
    flow_stills = flowdraw.on(cfg) and int(cfg.get("ai_clips") or 0) <= 0
    if flowdraw.manual_ext(cfg):
        # Manual Chrome Extension Flow workflow (owner, 2026-12-18):
        # 1. Render 0-credit explainer graphic stills automatically first so they don't wait on Google Flow.
        if graphics_on(cfg):
            from .pipeline import motion

            for i, sc in enumerate(scenes):
                if sc.get("graphic") and not scene_files(vid, i)[1].exists():
                    motion.render_still_preview(sc["graphic"], scene_files(vid, i)[1], w, h, cfg.get("language") or "en", log)
        # 2. Register any new storyboard characters into channel cast for the Extension's "Nhân vật" tab.
        _sync_sb_cast_for_ext(ch["id"], sb)
        # 3. Stop cleanly at status='gate' until all scene images are uploaded via Extension (or confirmed done).
        missing_imgs = [i for i in range(n) if not scene_files(vid, i)[1].exists()]
        v_meta = dict((db.get_video(vid) or {}).get("meta") or {})
        if missing_imgs and not v_meta.get("flow_images_done"):
            _flow_ext_pause(vid, ch, sb, "images", missing_imgs, n, log)
        if (v_meta.get("flow_wait") or {}).get("stage") == "images":
            v_meta.pop("flow_wait", None)
            db.update_video(vid, meta=v_meta)
        steps.done(vid, "images")
        db.update_video(vid, progress=0.65)
    elif use_sets and flowdraw.on(cfg) and not flow_stills:
        # Legacy Playwright Flow path (only when flow_auto_playwright=True)
        # the Flow way (owner, 2026-12-13): the characters' and places' pictures drawn on Flow by the Playwright tool,
        # the owner approves them, and the clips are made on Flow from them - no scene pictures here, no Claude
        _sets_gates(vid, ch, sb, log, False)
        steps.done(vid, "images")
        log("Ảnh mẫu nhân vật và địa điểm đã duyệt. Bước tiếp theo: clip trên Flow (báo số credit và chờ bạn đồng ý trước).")
        raise gates.GateStop("Ảnh mẫu đã duyệt: chờ làm clip trên Flow.")
    if not flowdraw.manual_ext(cfg) and use_sets:
        _board_gate(vid, ch, sb, log)   # the owner reads the storyboard before anything is drawn
        _sets_gates(vid, ch, sb, log, qa)
    # FLUX 3 Klein draws the blocked scenes from its own layout boxes (sets.scene_boxes): on the rented 4090 it gave the
    # right number of people, where and how big the director put them, where words alone added people (Tập 4 trial,
    # 2026-12-07). Other models keep the references and words (scene_refs)
    # `layout_boxes: false` (a channel's setting): no blocking boxes - the people's sizes from the floor plan's distances
    # fought the words (#129 scene 227: Antje 8 m and Jonas 3.6 m away, "side by side" in the words, both drawn tiny;
    # owner 2026-12-18: "bỏ ngay"); drawn from the words, the faces and the place
    boxes = use_sets and not flowdraw.on(cfg) and str(config.get("image_workflow") or "").startswith("flux3_klein") \
        and cfg.get("layout_boxes", True) is not False
    # a channel that draws its people as silhouettes or painted (figure_style.py) needs no faces to keep: no portraits, no
    # full-length sheets (the owner, 2026-12-19)
    figure = bool(figure_style.style(cfg))
    faces = {}
    if not flowdraw.manual_ext(cfg):   # (the Chrome-extension Flow way draws nothing here)
        if use_sets:
            # `scene_specs` (a channel's setting): the director writes each scene still to draw as one spec (scenespec.py),
            # checked and compiled by code - the staging's boxes and the reworded words are no longer what is drawn (#129)
            if cfg.get("scene_specs"):
                from . import scenespec

                _check(vid)
                todo_ = [i for i, s in enumerate(sb["scenes"]) if not s.get("spec") and not scene_files(vid, i)[1].exists() and i not in follows]
                if todo_:
                    db.update_video(vid, step="Ảnh: đạo diễn viết bản mô tả từng cảnh")
                    try:
                        scenespec.write(ch, sb, todo_, log=log)
                    except llm.QuotaError:
                        save_storyboard(vid, sb)   # (the batches already written are kept: not asked again after the wait)
                        raise
                    except Exception as e:  # noqa: BLE001 - those scenes keep the old path, said
                        log(f"Chưa viết được bản mô tả ({str(e)[:120]}).")
                    save_storyboard(vid, sb)
            # every scene's 3D layout in one Blender run (blockout.py); the 3D way (rig) builds its own, people posed in it
            if boxes and config.get("blockout_refs") and not rig3d:
                try:
                    k = blockout.prepare(sb, *images.size_for(cfg.get("format") or "16:9"))
                    if k:
                        log(f"Dựng bối cảnh 3D (Blender) cho {k} cảnh: mỗi cảnh vẽ theo đúng góc máy của nó.")
                except Exception as e:  # noqa: BLE001 - drawn from the plate and the boxes as before
                    log(f"Chưa dựng được bối cảnh 3D ({str(e)[:120]}); vẽ theo ảnh nền và khung như cũ.")
            stale_pictures(vid, ch, cfg, sb, boxes, log, recheck=(lambda i, f: script.check_image_scored(
                f, _seen_as(sb, scenes[i]), script.period_note(sb, _asks(sb, scenes[i])))[0]) if qa else None)
        faces = _portraits(ch, sb, scenes, img_backend, log) if not use_sets and not figure and any(not scene_files(vid, i)[1].exists() for i in range(n)) else {}
    # Reference portraits (the costly model) only for close shots of recurring characters, a few per video;
    # storyboards from before shot planning keep the old rule (every scene with a known face).
    planned = any(sc.get("shot") for sc in scenes)
    local_faces = cfg.get("face_provider") == "comfyui"  # free on this machine: every shot that shows faces
    ref_budget = 10 ** 6 if local_faces else int(config.get("face_max_shots") or 0)
    face_shots = ("close", "medium") if local_faces else ("close",)
    # on this machine (free): a full-length picture of each character for the wider shots, and a picture of each place
    # the story comes back to; every scene there is drawn from them (switch: "scene_refs" in the channel's settings)
    sheets = not flowdraw.manual_ext(cfg) and not use_sets and not figure and local_faces and cfg.get("scene_refs") is not False and any(not scene_files(vid, i)[1].exists() for i in range(n))
    if sheets and img_backend != "comfyui":
        from .setup import comfy

        comfy.ensure_running(log)
    bodies = _bodies(ch, sb, faces, log) if sheets and faces else {}
    photos = {}
    if sheets and sb.get("visual_refs"):
        try:
            photos = visref.fetch(sb, proj / "visref", log)
            photos = visref.vet(sb, photos, proj / "visref", log) if qa else photos
        except llm.QuotaError:
            raise
        except Exception as e:  # noqa: BLE001
            log(f"Bỏ qua ảnh tham khảo thật: {e}")
    if sheets:   # the reference sheets come first; the card says so rather than standing still at the drawing's start
        db.update_video(vid, stage="sheets")
    places = _place_refs(sb, scenes, proj, cfg, log, photos) if sheets else {}
    sides = _faction_refs(sb, proj, cfg, photos, log) if sheets and sb.get("factions") else {}
    if sheets:
        db.update_video(vid, stage="images")
    side_looks = {f["name"]: no_lettering(f["look"]) for f in sb.get("factions") or []}
    if bodies:
        face_shots = ("close", "medium", "wide", "low_angle", "over_shoulder")
    ref_scenes: set[int] = set()
    for i, sc in enumerate(scenes):
        if any(name in faces for name in sc.get("cast") or []) and (not planned or sc.get("shot") in face_shots):
            if planned and len(ref_scenes) >= ref_budget:
                continue
            ref_scenes.add(i)

    briefed: dict[str, dict] = {}

    def brief(i: int, sc: dict, note: str = "") -> tuple[str, list]:
        """One scene's prompt and reference pictures (who is in it, its place, the sides' dress and arms)."""
        # a picture with nobody in it (an object, a place): no words about bodies at all, the style's included - with
        # "No people." read as people, Tập 4's egg basket got "every person drawn whole... two arms, two legs" and a boy
        # sat down at the table (2026-12-07)
        anyone = bool(sc.get("cast")) or bool(_PEOPLE.search(images.positive(sc.get("image_prompt") or "")))
        if use_sets:   # the approved sets: two faces at most, the place from this camera position, one main object
            prompt, got = set_brief(ch, cfg, sb, sc, (w, h), boxes, note)
            prompt = _cast_note(sc) + prompt
            briefed[prompt] = sc   # paint finds the scene by its prompt: its people drawn again one by one (detail)
            return prompt, [f for _, f in got]
        who = [name for name in sc.get("cast") or [] if name in faces][:3] if i in ref_scenes else []
        # each side shown in the scene: its look in words, right after the scene (before the period look, which a long
        # prompt may lose), and its costume reference when there is room among the references
        # ... only where that side's fighting men are what the picture shows: farmers, envoys or a court of that
        # side drawn from a soldier's sheet come out as soldiers, and a camp seen from a hill as a row of big ones
        martial = bool(ARMED.search(sc.get("image_prompt") or ""))
        shown = [x for x in sc.get("factions") or [] if x in side_looks] if martial else []
        dress = " ".join(f"{x} soldiers: {side_looks[x]}." for x in shown)
        here = next((p.get("look", "") for p in sb.get("places") or [] if p.get("name") == sc.get("place")), "")
        prompt = _full_prompt(cfg, sc["image_prompt"] + (f" {dress}" if dress else "") + (f" {note}" if note else ""), sb, place_look=here, people=anyone,
                              own_words=written_in_full(sc["image_prompt"]))
        whole = bool(bodies) and sc.get("shot") != "close"   # anything wider than a face: the full-length picture
        refs = [(bodies.get(x) if whole else None) or faces[x] for x in who]
        place = sc.get("place") if sc.get("place") in places and sc.get("shot") in PLACE_SHOTS else ""
        if place:
            refs.append(places[place])
        near = sc.get("shot") in SHEET_SHOTS and not MOUNTED.search(sc.get("image_prompt") or "")
        armed = [x for x in shown if x in sides and near][: max(0, 3 - len(refs))]
        refs += [sides[x] for x in armed]
        if who or place or armed:  # draw the scene from the characters' pictures (and the place's, the sides') so they stay the same
            prompt = _with_faces(prompt, who, ch, place=place, whole=whole, sides=armed)
        return _cast_note(sc) + prompt, refs

    def paint(prompt: str, refs: list, out: Path) -> None:
        if flow_stills:   # drawn on Flow (Nano Banana's free Edit) over the scene's own place picture, its people as references
            flowdraw.draw_scene(ch["id"], cfg, images.positive(prompt), w, h, out, refs, log=log)
            return
        images.generate(prompt, _negative(cfg, sb), w, h, out, backend=cfg["face_provider"] if refs else img_backend, refs=refs or None)
        sc_ = briefed.get(prompt)
        # a wide or crowded scene's people drawn again one by one from their own sheets (sets.detail_people): a crowd
        # was drawn from words past the third face, and every face was tiny (Tập 4 on the rented 4090, 2026-12-07)
        if sc_ and boxes and not sc_.get("spec") and config.get("detail_people") and cfg.get("face_provider") == "comfyui" and images.comfy_takes_refs():
            sets.detail_people(ch, sb, sc_, out, (w, h), log)

    def repair(i: int, picture: Path, fault: str, out: Path) -> bool:
        """The rejected picture again with only its fault changed (the local model that draws from references reads the
        picture itself as its reference). False when this machine's model cannot do that."""
        if flow_stills or cfg.get("face_provider") != "comfyui" or not images.comfy_takes_refs():
            return False
        ask = ("The reference image is a nearly finished illustration with ONE fault. Paint the same picture again - the same "
               "composition, camera, people, place, light and painting style, everything where it is - and change ONLY this: "
               f"{sets.without_negatives(fault) or fault} The finished picture must show: "
               f"{sets.words(scenes[i]) if scenes[i].get('spec') else scenes[i]['image_prompt']}")
        images.generate(_full_prompt(cfg, ask, sb), _negative(cfg, sb), w, h, out, backend="comfyui", refs=[picture])
        return True

    def draw(i: int, sc: dict, img: Path, note: str = "") -> None:
        """One scene's picture, drawn and checked in turn: up to 1 + retries tries; the first one the check accepts,
        else the best-scored. (The continuity pass's few redraws; the main pass uses draw_pipelined.)"""
        nonlocal qa
        tmp = img.with_suffix(".tmp.png")
        prompt, refs = brief(i, sc, note)
        best_file, best_score, accepted, hinted_once = img.with_suffix(".best.png"), -1, False, False
        tries = ledger.tries(i, 1 + (int(config.get("image_qa_retries") or 0) if qa else 0))
        for attempt in range(tries):
            # on whichever ComfyUI is free, like the main pass: with the pictures on the owner's other machines this one
            # has no ComfyUI running, and the continuity pass's redraw of Tập 4's scene 90 failed on 127.0.0.1:8188
            with images.drawing_on():
                paint(prompt, refs, tmp)
            if not qa:
                accepted = True
                break
            try:
                ok, problem, score = script.check_image_scored(tmp, _seen_as(sb, sc), script.period_note(sb, _asks(sb, sc)))
            except llm.QuotaError:
                raise
            except script.ScriptError as e:
                log(f"Bỏ qua kiểm ảnh cảnh {i + 1}: {e}")   # this picture only; the next one is checked again
                accepted = True
                problem = "unverified"
                break
            ledger.spend(i)
            if not ok and str(problem).startswith(script.TEST_HINT):   # the director's tests alone: one more try only
                if hinted_once:
                    if score > best_score:
                        accepted = True
                    break
                hinted_once = True
            if ok:
                accepted = True
                break
            if score > best_score:  # keep the least bad try, not simply the last one
                best_score = score
                tmp.replace(best_file)
            log(f"Cảnh {i + 1}: ảnh bị loại ({problem}), " + ("sinh lại." if attempt + 1 < tries else f"giữ lần thử tốt nhất ({best_score}/10)."))
        keep_version(img, "thay-bang-ban-moi")
        if accepted:
            tmp.replace(img)
            best_file.unlink(missing_ok=True)
        else:
            best_file.replace(img)
            tmp.unlink(missing_ok=True)
        if qa and (not accepted or problem == "unverified"):
            img.with_suffix(".review").write_text(str(img.stat().st_mtime_ns), encoding="ascii")

    # the cut-out way (rig3d "cutout", the owner 2026-12-10): each staged scene's clip made of the people's own sheets
    # cut out on its 3D, the place's plate behind; what it cannot make is drawn below the usual way
    # (a scene whose picture was put aside - its sheet or plate drawn again since - is made again, its clip too)
    cut_todo = [i for i in range(n) if not clip_file(vid, i).exists() or not scene_files(vid, i)[1].exists()] if rig3d and rig.cutout(cfg) else []
    if cut_todo:
        from . import cutout_scene

        _check(vid)
        try:   # the villagers who play the staging's nameless people, drawn once for the channel
            cutout_scene.pool(ch, sb, log)
        except Exception as e:  # noqa: BLE001 - a scene with someone nobody plays is made the usual way
            log(f"Chưa vẽ đủ dân làng phụ ({str(e)[:120]}).")
        _join_voices(vid)
        cutout_scene.make(ch, sb, cut_todo, proj / "cutout",
                          lambda i: scene_files(vid, i)[1], lambda i: scene_files(vid, i)[0], lambda i: clip_file(vid, i),
                          cfg.get("format") or "16:9", log, check_cancel=lambda: _check(vid))
    # the 3D way (rig.py, the channel's "rig3d"): every staged scene's start frame drawn on its 3D and checked against
    # it; what it cannot do (a scene with no staging) is drawn below the usual way
    if rig3d and any(not scene_files(vid, i)[1].exists() for i in range(n)):
        _join_voices(vid)
        rig.starts(ch, cfg, sb, [i for i in range(n) if not scene_files(vid, i)[1].exists()], proj / "rig",
                   lambda i: scene_files(vid, i)[1], lambda i: scene_files(vid, i)[0],
                   lambda sc_, said, anyone: _full_prompt(cfg, said, sb, place_look=sets.place_look(sb, sc_), people=anyone),
                   log, check_cancel=lambda: _check(vid), save=lambda: save_storyboard(vid, sb))
    # the maps and charts are drawn by code on this machine WHILE the GPU draws the pictures, never before them: a rented
    # card waited 5-10 minutes for 94 maps drawn one by one (2026-12-19)
    if graphics_on(cfg):
        stale_graphics(vid, scenes, log)
    gfx = [i for i, sc in enumerate(scenes) if sc.get("graphic") and not scene_files(vid, i)[1].exists()] if graphics_on(cfg) else []
    gfx_run = threading.Thread(target=graphics_here, args=(vid, scenes, gfx, w, h, cfg.get("language") or "en", log), daemon=True,
                               name=f"graphics-{vid}") if gfx else None
    if gfx_run:
        gfx_run.start()
    # followers are cut from their master's picture (_reuse_sync), never drawn here
    _reuse_sync(vid, scenes, grp, log)
    todo = [] if flowdraw.manual_ext(cfg) else [i for i in range(n) if not scene_files(vid, i)[1].exists() and i not in follows and i not in gfx]
    if qa and todo and cfg.get("brief_review", True) is not False:
        # every picture's words read against the story before any is drawn (preflight.py): a fault found here is a
        # picture not drawn twice (the owner, Tập 4: 7 $ of a rented GPU spent on pictures drawn again and again)
        from . import preflight

        _check(vid)
        preflight.review(ch, sb, todo, log)
        save_storyboard(vid, sb)
    def hold_image(i):
        path = scene_files(vid, i)[1]
        path.with_suffix(".review").write_text(str(path.stat().st_mtime_ns), encoding="ascii")

    batched = flow_stills and not flowdraw.manual_ext(cfg) and gates.on(cfg) and not gates.auto(vid)
    if batched:
        # two minutes a picture on Flow: drawn one chapter at a time, the owner looks at each batch as it is done (owner,
        # 2026-12-18: "dừng ở bước duyệt sau khi vẽ xong từng đợt ảnh"); the next run draws the next batch
        batch = flow_batch(scenes, todo)
        if len(batch) < len(todo):
            log(f"Vẽ trên Flow đợt này {len(batch)} cảnh (cảnh {batch[0] + 1}-{batch[-1] + 1}), xong thì chờ bạn duyệt.")
        todo = batch
    # people the spec has at one depth are measured in the finished picture, by code (facesize.py: the faces' heights):
    # one much bigger than the other is a fault like any the check finds, and the picture is drawn again - once a scene
    # (#129: two people side by side, one of them tiny). Works with the AI check off too (a channel's image_qa "off").
    look = (lambda i, f: script.check_image_scored(f, _seen_as(sb, scenes[i]), script.period_note(sb, _asks(sb, scenes[i])))) if qa else None   # (with what was learned so far)
    # (not for pictures drawn on Flow: its free drawing is capped by the day, a redraw there is the owner's to ask)
    measure = scale_check(scenes, todo, look, log) if use_sets and not flow_stills and cfg.get("scale_check", True) is not False \
        and img_backend != "placeholder" else None
    # (with shared pictures the scenes done are counted on disk: a follower is done when its master is, and cut then)
    had = (lambda k: sum(1 for i in range(n) if scene_files(vid, i)[1].exists())) if follows else (lambda k: n - len(todo) + k)
    qa = draw_pipelined(
        todo, lambda i: scene_files(vid, i)[1], lambda i: brief(i, scenes[i]), paint,
        measure or look,
        max(2 if measure else 1, 1 + (int(config.get("image_qa_retries") or 0) if qa else 0)), log,
        lambda k: db.update_video(vid, progress=0.30 + 0.35 * min(1.0, had(k) / n), step=f"Vẽ ảnh: xong {min(n, had(k))}/{n} cảnh"), lambda: _check(vid), repair=repair,
        done=(lambda i: _reuse_sync(vid, scenes, {i: grp[i]} if i in grp else {}, log)) if follows else None,
        who=vid,   # a picture batch: the videos take the machine in turns (picbatch.py)
        # on a rented card (paid by the hour) four pictures are checked at a time, so it waits less for the AI
        ahead=int(config.get("image_qa_parallel") or (4 if config.rented() else 2)),
        budget=max(1800.0, len(todo) * float(config.get("image_sec_per_scene") or 110)),
        over=lambda left: db.notify(vid, "warn", f"Vẽ ảnh chậm hơn dự tính: {left} cảnh còn lại không vẽ lại nữa để video kịp xong."),
        rejected=learner.add if learner else None, kept=hold_image,
        # a fault is mended in the picture itself only by a local model that reads pictures (see repair): otherwise the log
        # said "sửa chỗ sai" while the picture was in fact drawn again from nothing
        can_repair=lambda: cfg.get("face_provider") == "comfyui" and images.comfy_takes_refs(), ledger=ledger if qa else None,
        zoom=(lambda i, best_, _p: zoom_in(scenes[i], best_, lambda f, v: script.check_image_scored(
            f, _seen_as(sb, v), script.period_note(sb, _asks(sb, scenes[i]))), (w, h))) if qa and config.get("zoom_redraws") is not False else None)
    qa = bool(qa) and look is not None   # (the measuring alone is no AI check: the later AI looks stay off with it)
    for i, bad in sorted((measure.left if measure else {}).items()):   # drawn again once and still so: the owner decides
        if scene_files(vid, i)[1].exists():
            hold_image(i)
            log(f"Cảnh {i + 1}: vẽ lại một lần vẫn sai số người/tỉ lệ người ({bad[:140]}) - giữ ảnh, đánh dấu chờ bạn xem.")
    if gfx_run:   # the GPU's part is done: the maps' too, before anything counts the pictures
        gfx_run.join()
    if batched and any(not scene_files(vid, i)[1].exists() for i in range(n)):
        _pictures_gate(vid, ch, sb, log)   # this batch; approved as it is: on to the next one (notes: Again redraws them)
        return run_pipeline(vid)
    _reuse_sync(vid, scenes, grp, log)
    for i in ([] if flowdraw.manual_ext(cfg) else range(n)):  # anything a failure left without a picture (should not happen): drawn the plain way
        if not scene_files(vid, i)[1].exists():   # (a follower whose master could not be drawn too)
            _check(vid)
            draw(i, scenes[i], scene_files(vid, i)[1])
    _reuse_sync(vid, scenes, grp, log)
    # the second camera position of the tensest scenes (the edit's rhythm): drawn the same way, checked the same way,
    # for the scenes long enough to hold two pictures; one that cannot be drawn leaves its scene with one picture
    alt = [] if rig3d or flow_stills or flowdraw.manual_ext(cfg) else [i for i in alt_scenes(vid, scenes) if i not in follows]
    for i in alt:
        alt_file(vid, i).unlink(missing_ok=True)   # one drawn for other words
    if alt and img_backend != "placeholder":
        log(f"Vẽ góc máy thứ hai cho {len(alt)} cảnh cao trào...")
        second = {i: alt_view(sb, scenes[i]) for i in alt}
        failed: set[int] = set()
        try:
            draw_pipelined(alt, lambda i: alt_file(vid, i), lambda i: brief(i, second[i]), paint,
                           (lambda i, f: script.check_image_scored(f, _seen_as(sb, second[i]), script.period_note(sb, _asks(sb, second[i])))) if qa else None,
                           1 + (min(1, int(config.get("image_qa_retries") or 0)) if qa else 0), log, lambda k: None, lambda: _check(vid),
                           rejected=learner.add if learner else None, kept=failed.add, who=vid)
        except (Cancelled, llm.QuotaError):
            raise
        except Exception as e:  # noqa: BLE001
            log(f"Bỏ qua góc máy thứ hai: {str(e)[:200]}")
        for i in alt:
            if i in failed and alt_file(vid, i).exists():
                # a second camera position that failed its check is left out (the scene keeps its one picture) and is
                # not drawn again by the next run: Tập 4's scene 107 was redrawn wrong, and used, after every restart
                aside = alt_file(vid, i).parent / "alt_rejected"
                aside.mkdir(exist_ok=True)
                alt_file(vid, i).replace(aside / f"{alt_file(vid, i).stem}.{time.strftime('%m%d_%H%M%S')}.png")
                scenes[i]["alt_rejected"] = _alt_key(scenes[i])
                log(f"Cảnh {i + 1}: góc máy thứ hai không đạt - bỏ, cảnh giữ một ảnh.")
                save_storyboard(vid, sb)
            elif alt_file(vid, i).exists():
                alt_file(vid, i).with_suffix(".key").write_text(_alt_key(scenes[i]), encoding="utf-8")
    if learner:
        learner.finish()   # what is still unread is learned now, for the channel's next video
        save_storyboard(vid, sb)
    db.update_video(vid, progress=0.65)

    # 3a. Continuity pass: every picture at once, which a one-image check cannot judge (the same boy thin in
    # one scene and plump in the next, the wrong headcount). Redraw the worst few once.
    if qa and img_backend != "placeholder" and not flowdraw.manual_ext(cfg) and not sb.get("continuity_checked") and n > 3 and not rig3d:
        try:
            sheets = images.contact_sheets([scene_files(vid, i)[1] for i in range(n)], proj / "sheets")
            redo = script.critique_sheets(sheets, scenes, sb.get("cast") or [], limit=int(config.get("continuity_redraws") or 0), period=script.period_note(sb))
        except llm.QuotaError:
            raise
        except script.ScriptError as e:
            log(f"Bỏ qua kiểm tra liền mạch: {e}")
            redo = []
        seen_: set[int] = set()
        for i, problem in redo:
            if scenes[i].get("graphic"):
                continue
            i = follows.get(i, i)   # a follower is a cut of its master: the master is drawn again, the group cut again
            if i in seen_:
                continue
            seen_.add(i)
            _check(vid)
            log(f"Liền mạch: vẽ lại cảnh {i + 1} ({problem})")
            draw(i, scenes[i], scene_files(vid, i)[1], note=f"Important: {problem}")
        _reuse_sync(vid, scenes, grp, log)
        sb["continuity_checked"] = True
        save_storyboard(vid, sb)

    if pictures_only(db.get_video(vid)):   # drawn on the lent machines and stopped here: the rest waits for the owner
        _pictures_stop(vid)
    if pictures_first(db.get_video(vid)):   # a batch's pictures (picbatch.py): the voices and the rest come later
        _batch_pictures_stop(vid, stepwise)
    if gates.on(cfg) and not flowdraw.manual_ext(cfg):   # the owner's third stop: the pictures (the voices are not reviewed)
        _pictures_gate(vid, ch, sb, log, idle=_idle_work(vid, ch, sb, log, voices=not late))
    if late:   # the pictures are there: the thumbnail, then the voices (voice_after_pictures)
        _check(vid)
        try:
            _thumbnail(vid, ch, cfg, sb, proj, img_backend, log)
        except llm.QuotaError:
            raise
        except Exception as e:  # noqa: BLE001 - made again at its own step after the render
            log(f"Chưa làm được thumbnail trước giọng ({str(e)[:160]}): làm ở bước Thumbnail sau khi dựng.")
        if stepwise:
            steps.before(vid, "voice", cfg, log)
        read_voices()
    _join_voices(vid)   # the clips, the hand-off and the render need every voice
    if defer_voice:   # what the waits left of the voices
        read_voices(late=True)
        if not gates.done(vid, "clips") and int(cfg.get("ai_clips") or 0) > 0 and any(sc.get("clip") != "still" and sc.get("video_prompt") for sc in scenes):
            gates.expect(vid, "clips", 400)

    # made here only up to the pictures, for another machine (handoff: "Làm trước cho máy khác"): packed and handed over
    from . import handoff

    if handoff.wanted(db.get_video(vid)):
        stage("handoff", 0.65)
        return handoff.pack(vid, log)

    # 3b. AI clips for highlighted scenes (falls back to camera motion on a still when unavailable) --------
    from .pipeline import lipsync

    # the director's choice (sets.plan, "clip"): a still with a camera move is often better than a clip, even with
    # people in it - "still" makes none, "motion" a moving clip without lip sync, "lipsync" a talking one
    def talks(sc: dict) -> bool:
        if sc.get("silent"):
            return False
        if rig3d:   # LivePortrait on the start frame: the director's "lipsync" scenes
            return sc.get("clip") == "lipsync" and lipsync.speech(sc.get("narration", "")) is not None
        return bool(cfg.get("lip_sync")) and lipsync.wanted(sc) and sc.get("clip") != "motion"

    if rig3d:   # every scene a clip (the owner, 2026-12-10: no stills)
        wanted = [i for i in range(n) if scene_files(vid, i)[1].exists()]
    else:
        wanted = [i for i, sc in enumerate(scenes) if sc.get("clip") != "still"
                  and (sc.get("video_prompt") and (talks(sc) or wan_fits(sc) or sc.get("clip") == "motion")
                       or sc.get("clip") == "lipsync" and talks(sc))]
        cap = int(cfg.get("ai_clips") or 0)
        if cfg.get("content_type") in script.STORY_KINDS:
            wanted = motion_picks(scenes, wanted, cap, {i for i in wanted if clip_file(vid, i).exists()})
        else:
            wanted = wanted[:cap]
    todo_clips = [i for i in wanted if not clip_file(vid, i).exists()]
    if todo_clips and flowdraw.manual_ext(cfg):
        v_meta = dict((db.get_video(vid) or {}).get("meta") or {})
        if not v_meta.get("flow_clips_done"):
            _flow_ext_pause(vid, ch, sb, "clips", todo_clips, len(wanted), log)
        if (v_meta.get("flow_wait") or {}).get("stage") == "clips":
            v_meta.pop("flow_wait", None)
            db.update_video(vid, meta=v_meta)
    if rig3d and todo_clips:   # the step panel's parts: moving and speaking clips, counted
        rig.clip_plan(proj / "rig", sb, wanted, lambda i: clip_file(vid, i).exists())
    if todo_clips and img_backend == "comfyui":  # AI clips (Wan) only run on local ComfyUI
        steps.before(vid, "clips", cfg, log)
        stage("clips", 0.65)

        # a character's line: a speaking clip with the mouth on the words (InfiniteTalk), made first, all together, so
        # the card loads that model once before Wan's
        talk = {i for i in todo_clips if talks(scenes[i])}
        todo_clips.sort(key=lambda i: (i not in talk, i))
        fit_motion(vid, sb, scenes, todo_clips, log)
        if config.rented():   # "GPU thuê": Wan was pulled in the background while the pictures were drawn; waited for here
            from . import rent

            try:
                rent.ensure(log, {"clips"} | ({"lipsync"} if talk else set()))
            except rent.RentError as e:
                raise images.ImageError(str(e)) from e
        log(f"Tạo {len(todo_clips)} clip video AI" + (f", trong đó {len(talk)} cảnh nhân vật nói nhép miệng theo lời..." if talk else " cho cảnh nhấn..."))
        clip_qa = bool(qa)   # with the picture checks (off when the drawing ran over its time: no clip made twice then)
        passed, redone, dropped = 0, 0, 0
        from . import helper

        # no clip model on this machine and "Dùng máy phụ → Clip AI" on: each clip is made by a free helper machine
        # (waited for, up to 8 hours), and checked here like one made here. A helper on this network (comfy_helpers) is
        # asked first, directly by its address (the picture goes to its ComfyUI, the clip comes back: no hub, no
        # Storage); the owner's other machines through the hub after it
        lan = bool(config.get("helpers_on")) and bool(config.get("help_clips")) and any(not u.startswith(("hub:", "hfspace:")) for u in images.helpers())
        remote = (helper.wanted("clips") or lan) and not images.clips_here() and not rig3d

        def make_clip(i: int, out: Path) -> None:
            if rig3d and rig.clip(ch, cfg, sb, i, scene_files(vid, i)[1], scene_files(vid, i)[0], proj / "rig", out, log):
                return None
            if i in talk and not remote:
                try:
                    return lipsync.make(scene_files(vid, i)[1], scene_files(vid, i)[0], scenes[i]["narration"], cfg["format"], out,
                                        scenes[i].get("video_prompt") or "",
                                        # (a spec scene's picture is not the old blocking's: its boxes would mask the
                                        # wrong part of the picture - the speaker's own mouth held still)
                                        people=None if scenes[i].get("spec") else scenes[i].get("layout"),
                                        speaker=next(iter(scenes[i].get("speakers") or []), ""))
                except images.ImageError as e:
                    talk.discard(i)
                    log(f"Cảnh {i + 1}: chưa nhép miệng được ({e}); làm clip thường.")
            if not remote:
                return images.animate(scene_files(vid, i)[1], scenes[i].get("video_prompt") or "The people breathe and blink; the camera steady.", cfg["format"], out)
            for tries in range(3):
                t0, said = time.time(), False
                while True:
                    near = images.lan_clip_helpers() if lan else []
                    far = helper.machines("clips") if helper.wanted("clips") else []
                    if near or far:
                        break
                    _check(vid)
                    if time.time() - t0 > 8 * 3600:
                        raise images.ImageError("không có máy phụ nào rảnh để làm clip trong 8 giờ")
                    if not said:
                        log("Máy này không có model clip AI: chờ máy phụ rảnh để làm clip...")
                        said = True
                    time.sleep(30)
                try:
                    if near:
                        out.unlink(missing_ok=True)
                        return images.animate(scene_files(vid, i)[1], (scenes[i].get("video_prompt") or "The people breathe and blink; the camera steady."), cfg["format"], out, base=near[0])
                    return images.animate_on_helper(far[0], scene_files(vid, i)[1], (scenes[i].get("video_prompt") or "The people breathe and blink; the camera steady."), cfg["format"], out, check=lambda: _check(vid))
                except images.ImageError as e:
                    if tries == 2 or "thiếu" in str(e):
                        raise
                    log(f"Cảnh {i + 1}: {e}; thử lại.")
                    time.sleep(60)
            return None
        if remote:
            log("Clip AI do máy phụ làm (máy này không có model clip).")
        # the card never waits for the check: while the AI looks at one clip, the next is already being made; a
        # rejected clip is made once more at the end of the list (the card goes on with the others meanwhile), and a
        # clip wrong twice leaves its scene on its approved still with a camera move
        from collections import deque
        from concurrent.futures import Future
        from .threads import Pool as ThreadPoolExecutor

        for i in todo_clips:   # tries left by a run that was stopped
            for old in clip_file(vid, i).parent.glob(f"{clip_file(vid, i).stem}.try*.mp4"):
                old.unlink(missing_ok=True)
        # a clip rejected once before a restart keeps that try: a restart gave every rejected clip a fresh pair of tries
        work, pend, made = deque((i, min(1, int(scenes[i].get("clip_tries") or 0))) for i in todo_clips), None, {"n": 0}

        clock = {"t0": time.time(), "tries": 0}

        def settle(p) -> None:
            nonlocal passed, redone, dropped
            i, attempt, f, fut = p
            ok, problem = fut.result()
            if not ok and str(problem).startswith(script.UNCHECKED):
                log(f"Cảnh {i+1}: {problem}. Giữ clip để duyệt.")
                dest = clip_file(vid, i)
                f.replace(dest)
                dest.with_suffix(".review").write_text(str(dest.stat().st_mtime_ns), encoding="ascii")
                made["n"] += 1
                last_done["at"] = time.time()
                return
            if not ok and attempt and str(problem).startswith(script.TEST_HINT):
                ok = True   # made again once for the director's tests alone (a hint, not a rule): kept, not a still
            clock["tries"] += 1
            try:
                pace(len(work) + (0 if ok or attempt else 1))
            except Exception:  # noqa: BLE001 - only a log line
                pass
            if ok:
                f.replace(clip_file(vid, i))
                if scenes[i].pop("clip_tries", None) is not None:
                    save_storyboard(vid, sb)
                passed += 1
            elif attempt == 0:
                redone += 1
                f.unlink(missing_ok=True)
                scenes[i]["clip_tries"] = 1
                save_storyboard(vid, sb)
                work.append((i, 1))
                log(f"Cảnh {i + 1}: clip AI bị loại ({problem}), tạo lại sau.")
                return
            else:
                f.unlink(missing_ok=True)
                scenes[i]["video_prompt"] = ""
                scenes[i]["clip"] = "still"   # not tried again by a later run
                scenes[i].pop("clip_tries", None)
                save_storyboard(vid, sb)
                dropped += 1
                log(f"Cảnh {i + 1}: clip AI vẫn sai ({problem}), dùng ảnh tĩnh có chuyển động máy.")
            made["n"] += 1
            last_done["at"] = time.time()
            db.update_video(vid, progress=0.65 + 0.05 * made["n"] / len(todo_clips), step=f"Làm clip: xong {made['n']}/{len(todo_clips)} clip")

        owner_redo, last_done = {"n": 0}, {"at": time.time()}

        def pace(left: int) -> None:
            """Time and money left, measured on the machine doing the clips (after the first clip, then every 5th):
            the paper estimate before Tập 4's clips was far off (lip sync ran at 720p, 292 s a window)."""
            n_ = clock["tries"]
            if n_ != 1 and n_ % 5:
                return
            per = (time.time() - clock["t0"]) / n_
            hours = left * per / 3600
            price = 0.0
            if config.rented():
                from . import rent

                price = float(rent._s.get("price") or 0.0)
            log(f"Đo trên máy: {per / 60:.1f} phút mỗi clip; còn {left} clip ≈ {hours:.1f} giờ"
                + (f", ~${hours * price:.2f} tiền GPU thuê (${price:.2f}/giờ)." if price else "."))

        def take_flags() -> bool:
            """The clips the owner flagged on the video page while this step runs: made again here, after their
            motion is described anew from the owner's words. True = some were taken."""
            with _flag_lock:
                flags = _clip_flags.get(vid, {})
                queued = {j for j, _ in work} | ({pend[0]} if pend else set())
                mine = {j: flags.pop(j) for j in list(flags) if j in wanted and j not in queued and clip_file(vid, j).exists()}
                _clip_taken.setdefault(vid, {}).update(mine)
                _save_flags(vid)
            if not mine:
                return False
            if script.has_key():
                try:
                    script.apply_owner_fixes(ch, sb, {j: {"clip": n_} for j, n_ in mine.items()}, log)
                except (Cancelled, llm.QuotaError):
                    raise
                except Exception as e:  # noqa: BLE001 - made again from the same motion: still a new try
                    log(f"Chưa viết lại được chuyển động theo góp ý ({e}).")
            # the next checks, and the channel's later ones, look for it: only when the owner asked to learn it
            from . import scenereview
            taught = {j for st_ in ("clips", "final") for j, mk in scenereview.redo(vid, st_).items() if mk.get("learn")}
            clip_rules[:] = learn.add_owner_faults(ch, [n_ for j, n_ in mine.items() if n_ and j in taught], "clip")
            for j, n_ in list(mine.items()):
                if n_:
                    scenes[j]["clip_fault"] = n_
                scenes[j].pop("clip_tries", None)   # made again because the owner asked: a fresh pair of tries
                if not set_clip_aside(clip_file(vid, j)):
                    # the page is playing it (Windows will not move an open file): asked again on the next pass.
                    # Tập 4: the unlink raised here and stopped the whole video, losing every flag held in memory
                    with _flag_lock:
                        _clip_flags.setdefault(vid, {}).setdefault(j, n_)
                        _save_flags(vid)
                    mine.pop(j)
                    continue
                work.append((j, 0))
            if not mine:
                save_storyboard(vid, sb)
                return False
            save_storyboard(vid, sb)
            owner_redo["n"] += len(mine)
            todo_clips.extend(j for j in mine if j not in todo_clips)
            log("Bạn đánh dấu clip lỗi: làm lại " + ", ".join(f"cảnh {j + 1}" for j in sorted(mine)) + " ngay trên máy này.")
            return True

        clip_rules = learn.owner_faults(ch, "clip")
        clip_gate = gates.on(cfg) and not gates.done(vid, "clips")   # the owner's fourth stop: the first two clips

        def clips_gate(shown: list[int]) -> None:
            items = [{"id": gates.item_id(j, clip_file(vid, j)), "title": f"Cảnh {j + 1}", "text": scenes[j].get("narration", ""),
                      "video": f"/files/{vid}/motion/{clip_file(vid, j).name}?t={int(clip_file(vid, j).stat().st_mtime)}"} for j in shown]

            def fix(notes: dict[str, str]) -> str:
                taught = gates.learnable(vid, "clips")
                got = {int(gates.base_of(k_)): t for k_, t in notes.items() if gates.base_of(k_).isdigit() and int(gates.base_of(k_)) < len(scenes)}
                teach = [t for k_, t in notes.items() if k_ in taught]
                if script.has_key():
                    try:
                        script.apply_owner_fixes(ch, sb, {j: {"clip": t} for j, t in got.items()}, log)
                    except (Cancelled, llm.QuotaError):
                        raise
                    except Exception as e:  # noqa: BLE001
                        log(f"Chưa viết lại được chuyển động theo góp ý ({e}).")
                for j, t in got.items():
                    scenes[j]["clip_fault"] = t
                    clip_file(vid, j).unlink(missing_ok=True)
                learn.add_owner_faults(ch, teach, "clip")   # only what the owner asked to learn
                save_storyboard(vid, sb)
                return "làm lại clip " + ", ".join(f"cảnh {j + 1}" for j in sorted(got))

            gates.stop(vid, "clips", items, log, fix, check=lambda: _check(vid), step_text=lambda t: db.update_video(vid, step=t), idle=_idle_work(vid, ch, sb, log))

        with _flag_lock:
            _clips_open.add(vid)
            _clip_flags[vid] = _load_flags(vid)   # flags a stopped run had not taken yet
            _clip_taken.pop(vid, None)
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="clipqa") as pool:
            try:
                while True:
                    _check(vid)
                    take_flags()
                    if clip_gate:
                        shown = [j for j in wanted if clip_file(vid, j).exists()][:2]
                        if len(shown) >= 2 or (shown and not work and not pend):
                            if pend:   # the clip in hand is settled first: nothing made is thrown away by a note
                                settle(pend)
                                pend = None
                                continue
                            clip_gate = False
                            clips_gate(shown)
                            continue
                    if not work and not pend:
                        # the owner has the clips open on the video page: a little time to look at the last ones (up
                        # to 90 s from the last clip done; the rented machine is up anyway and costs little meanwhile)
                        if time.time() - _clip_watch.get(vid, 0) < 45 and time.time() - last_done["at"] < 90:
                            time.sleep(3)
                            continue
                        with _flag_lock:   # the last look: a flag sent from now on goes to the finished video's review
                            if not any(j in wanted and clip_file(vid, j).exists() for j in _clip_flags.get(vid, {})):
                                _clips_open.discard(vid)
                                _clip_flags.pop(vid, None)
                                _save_flags(vid)   # the step is over: what is left goes to the finished video's review
                                break
                        continue
                    if not work:
                        settle(pend)
                        pend = None
                        continue
                    i, attempt = work.popleft()
                    f = clip_file(vid, i).with_suffix(f".try{attempt}.mp4")
                    make_clip(i, f)   # the card works while the clip before is being checked
                    if pend:
                        settle(pend)
                        pend = None
                    if clip_qa:
                        fut = pool.submit(_check_clip, f, scenes[i], log, clip_rules)
                    else:
                        fut = Future()
                        fut.set_result((True, ""))
                    pend = (i, attempt, f, fut)
            except images.ImageError as e:
                log(f"Không tạo được clip AI ({e}). Các cảnh này dùng zoom/pan trên ảnh tĩnh.")
                if pend:
                    try:
                        settle(pend)   # the last clip made is kept if its check passes
                    except Exception:  # noqa: BLE001
                        pass
            finally:
                with _flag_lock:
                    _clips_open.discard(vid)
                    _clip_flags.pop(vid, None)
                    _clip_taken.pop(vid, None)
                for i in todo_clips:
                    for old in clip_file(vid, i).parent.glob(f"{clip_file(vid, i).stem}.try*.mp4"):
                        old.unlink(missing_ok=True)
        if clip_qa:
            log(f"Kiểm clip AI: {passed} clip đạt" + (f", {redone} clip phải tạo lại" if redone else "")
                + (f", {dropped} cảnh bỏ clip dùng ảnh tĩnh" if dropped else "")
                + (f", {owner_redo['n']} clip làm lại theo đánh dấu của bạn" if owner_redo["n"] else "") + ".")

    # 4. thumbnail (a video that stops before its steps has it after the render: the owner's Thumbnail+Short step) ------
    if not stepwise:
        stage("thumbnail", 0.70)
        _thumbnail(vid, ch, cfg, sb, proj, img_backend, log)

    def sound_render():
        # 5. sound, then render -------------------------------------------------------
        # The sound effects, the place's air and the music come first and take a while (the music is made on the GPU): a
        # step of its own, so the portal does not say "rendering" for half an hour before the render starts.
        # the sound effects, then the music: steps of their own (owner, 2026-12-19), each on its own machine, each
        # with a stop before it (a picture batch's audio half holds the videos here, picbatch.audio_arrive)
        on_sfx = cfg.get("sfx", True) is not False
        picbatch.audio_arrive(vid, "sfx" if on_sfx else "sound", log)
        if on_sfx:
            steps.before(vid, "sfx", cfg, log)
            stage("sfx", 0.71)
        fps = int(config.get("fps") or 30)
        # the sounds first: a scene whose sound was not found (or not heard well enough to play alone) keeps no silence for it
        chosen, sure = _sound_effects(proj, scenes, log, bool(cfg.get("sfx_api")), sb) if on_sfx else ({}, set())
        full_f = proj / "storyboard.full.json"
        if db.get_video(vid)["meta"].get("trial") and full_f.exists() and cfg.get("sfx", True):
            # a trial of the first scenes (storyboard.json holds those, storyboard.full.json the whole script): the sounds of
            # every scene are made now, while the machine that makes them is up; files are by scene number, so the full run
            # finds them made
            try:
                whole = json.loads(full_f.read_text(encoding="utf-8"))
                got, _ = _sound_effects(proj, whole["scenes"], log, bool(cfg.get("sfx_api")), whole)
                log(f"Chạy thử: tiếng động cho cả kịch bản ({len(whole['scenes'])} cảnh) đã làm sẵn, {len(got)} cảnh có tiếng.")
            except (Cancelled, llm.QuotaError):
                raise
            except Exception as e:  # noqa: BLE001 - made again in the full run
                log(f"Chạy thử: chưa làm sẵn được tiếng động cho cả kịch bản ({e}).")
        counted_len: dict[int, float] = {}   # a counted sound (sfx.counted) is heard to its last hit, however long that is
        sfx_dur: dict[int, float] = {}       # (and any placed sound a little past its usual length: the room's echo dies out)
        for i, path in chosen.items():
            try:
                sfx_dur[i] = media_duration(path)
            except Exception:  # noqa: BLE001
                continue
            if sfx.counted(scenes[i].get("sfx") or ""):
                counted_len[i] = sfx_dur[i]
        timeline, t = [], 0.0
        rhythm = cfg.get("edit_rhythm", True) is not False and cfg.get("format") != "short"
        # a picture held through a passage (reuse.plan_chapters): its scenes carry the picture's scene, so the render
        # makes each run of them one clip with one slow move
        held: dict[int, int] = {}
        if _reuse_on(cfg) and _hold_on(cfg):
            for m, fs in reuse.groups(scenes).items():
                hs = [j for j in fs if (scenes[j].get("reuse") or {}).get("hold")]
                if hs:
                    held[m] = m
                    held.update({j: m for j in hs})
        for i, sc in enumerate(scenes):
            audio, img = scene_files(vid, i)
            a = media_duration(audio)
            pause = float(sc.get("pause") or 0) if cfg.get("voice_direction", True) else 0.0
            if i in chosen and float(sc.get("sfx_at") or 0) >= 0.9:
                pause = max(pause, 0.7)  # the sound lands in the silence after the line
            beat = float(sc.get("sfx_beat") or 0) if cfg.get("voice_direction", True) and i in sure else 0.0
            if beat and i in counted_len:   # four slow strikes take longer than the director's beat: the narrator waits for all of them
                beat = max(beat, min(7.0, counted_len[i] - 0.5))
            opens = beat and float(sc.get("sfx_at") or 0) <= 0.1  # the sound first, then the line
            lead = VOICE_LEAD + (beat if opens else 0)
            if beat and not opens:
                pause = max(pause, beat)  # the line ends and the sound is left alone
            gap = _breath(sc["narration"], scenes[i + 1].get("chapter") != sc.get("chapter") if i + 1 < n else False, tts.pace_name(cfg)) if cfg.get("voice_direction", True) else SCENE_GAP
            dur = math.ceil((lead + a + gap + pause + (0.8 if i == n - 1 else 0)) * fps) / fps
            timeline.append({"mark": sc.get("mark") if cfg.get("history_marks") else None, "image": img, "audio": audio, "narration": "" if sc.get("silent") else sc["narration"], "motion": paced_motion(sc) if rhythm else sc.get("motion", "zoom_in"),
                             **({"tension": sc.get("tension"), "route": sc.get("route"), "image_b": alt_file(vid, i) if alt_ready(vid, i, sc) else None} if rhythm and sc.get("tension") else {}),
                             **({"graphic": sc["graphic"]} if graphics_on(cfg) and sc.get("graphic") else {}),
                             **({"hold": held[i]} if i in held else {}),
                             "clip": clip_file(vid, i) if (i in wanted or sc.get("footage")) and clip_file(vid, i).exists() else None, "audio_dur": a, "voice_start": lead, "beat": beat, "dur": dur, "start": t})
            t += dur
        try:   # this voice's real pace, for the length of the channel's next scripts (script.units_per_sec)
            script.note_rate(cfg, vid, script.length_of(cfg, sb)[0], t)
        except Exception:  # noqa: BLE001
            pass
        hook = sb.get("hook_text")
        if _motion_cards(cfg, sb, scenes, timeline):
            hook = None   # the opening line is drawn as motion graphics instead of the plain subtitle line
        if script.calm_pace(cfg):   # news / map-and-data: one picture held while the lines of one idea are read
            if sb.get("shots_planned") != len(scenes):
                try:
                    script.plan_shots(ch, sb, timeline, log)
                except (Cancelled, llm.QuotaError):
                    raise
                except Exception as e:  # noqa: BLE001 - scenes stay as they are
                    log(f"Gộp cảnh: không chia được ({str(e)[:160]}); giữ nguyên từng cảnh.")
                sb["shots_planned"] = len(scenes)
                save_storyboard(vid, sb)
            for i, sc in enumerate(scenes):
                for k in ("span", "in_span"):
                    if sc.get(k) is not None:
                        timeline[i][k] = sc[k]
        events = subtitles.build_events(timeline, cfg["language"], cfg["format"], cfg.get("subtitle_style") or "page")
        subtitles.write_ass(events, proj / "subs.ass", cfg, w, h, hook=hook)
        subtitles.write_srt(events, proj / "subs.srt")
        if on_sfx:   # the music: a step of its own after the sound effects (its own stop, its own machine)
            picbatch.audio_arrive(vid, "sound", log)
        steps.before(vid, "sound", cfg, log)
        stage("sound", 0.73)
        track = _music(vid, proj, cfg, sb, t, log, timeline)
        if cfg.get("sfx", True):
            for i, path in chosen.items():
                timeline[i]["sfx"] = path
                # on the word that names the action, not at the cut (the director gives the position inside the narration)
                at = float(scenes[i].get("sfx_at") or 0)
                tl = timeline[i]
                beat = tl.get("beat") or 0
                base = beat + 0.6 if beat else 3.5   # a beat is heard for as long as the narrator waits
                tl["sfx_len"] = max(base, counted_len.get(i, 0.0), min(sfx_dur.get(i, 0.0), base + 1.5))
                if at >= 0.9:  # in the silence after the line: full level
                    tl["sfx_at"], tl["sfx_vol"] = tl["start"] + tl["voice_start"] + tl["audio_dur"] + (0.25 if beat else 0.05), 0.7 if beat else 0.6
                elif at <= 0.1:  # opens the scene, ahead of the first word (alone, when the director asked for a beat)
                    tl["sfx_at"], tl["sfx_vol"] = (tl["start"] + 0.1, 0.7) if beat else (max(0.0, tl["start"] - 0.15), 0.5)
                else:  # runs under the narration: kept low so it never fights the voice
                    tl["sfx_at"], tl["sfx_vol"] = tl["start"] + tl["voice_start"] + at * tl["audio_dur"], 0.28
            # the air of each place: the story's main bed, replaced where the director gave a place its own air, for as
            # long as the story stays at that place (ambience_spans)
            texts = [sb.get("ambience") or ""] + [sc["place_sound"] for i, sc in enumerate(scenes) if i and sc.get("place_sound")][:AMBIENCE_MARKS]
            paths = {k: _ambience(proj, text, f"ambience{k or ''}", log, bool(cfg.get("sfx_api"))) for k, text in enumerate(texts)}
            beds = [(paths[k], timeline[a]["start"], timeline[b]["start"] if b < len(timeline) else t)
                    for k, a, b in ambience_spans(scenes) if paths.get(k)]
            if beds:
                timeline[0]["ambience"] = beds
        # the music's level: the channel's, or what the owner chose for this video when hearing it (music_db, in dB)
        vmeta = db.get_video(vid)["meta"]
        rcfg = {**cfg, "music_db": float(vmeta["music_db"] if vmeta.get("music_db") is not None else (cfg.get("music_db") or 0))}
        from . import brand
        rcfg["watermark"] = str(brand.for_video(ch) or "")   # the channel's badge in a corner (empty: none)
        if _map_look(vid, timeline):   # the paper look: its chapter cards and its drawn pictures belong to the sheet too
            from .pipeline import papermap

            for tl in timeline:
                for card in tl.get("cards") or []:
                    card.setdefault("vars", {})["look"] = "paper"
            papermap.print_pictures(timeline, proj / "print")
        if graphics_on(cfg):   # one map that grows: the camera flies from each map to the next (geomap.py)
            from .pipeline import geomap

            try:
                geomap.continue_maps(timeline, w, h)
            except Exception as e:  # noqa: BLE001 - each map from its own globe, as before
                log(f"Nối camera giữa các bản đồ chưa được ({str(e)[:160]}): mỗi bản đồ mở riêng.")
        if cfg.get("puppet") and cfg.get("explainer_graphics"):   # the channel's puppet host on its maps and charts (puppet.py)
            from .pipeline import puppet

            rcfg["puppet_files"] = puppet.files(cfg["puppet"])
            if rcfg["puppet_files"]:
                pkey = f"{cfg['puppet']}@{puppet.rev(cfg['puppet'])}"
                for tl in timeline:
                    if tl.get("graphic"):
                        tl["puppet"] = pkey   # (in each scene's key: a new drawing, those scenes made again)
                shown = {k: show for a, (b, show) in render.shots_of(timeline).items() for k in range(a, b + 1)}
                for i, pose in puppet.host_scenes(timeline).items():
                    tl = timeline[shown.get(i, i)]   # (a line read over a planned shot: the picture that shot shows)
                    if not tl.get("graphic"):
                        tl["puppet"], tl["puppet_pose"] = pkey, pose
        if (cfg.get("music_review") or vmeta.get("trial")) and track and not vmeta.get("music_ok"):   # a trial never renders: its parts are looked at
            # the channel wants its music heard before the render: a short mix of the real sound, then the video waits
            log("Trộn thử tiếng (giọng, nhạc, tiếng động) để bạn nghe và duyệt nhạc...")
            render.preview_mix(proj, timeline, track, rcfg, proj / "music_check.mp3")
            gpu_done(vid)
            db.update_video(vid, status="music", stage="", progress=0.74)
            log(f"Chờ bạn duyệt nhạc (mức nhạc {rcfg['music_db']:+g} dB): nghe đoạn thử rồi bấm Duyệt, To hơn, Nhỏ hơn hoặc Nhạc khác.")
            db.notify(vid, "review", f"Chờ duyệt nhạc: {sb['title']}")
            return None
        mach = steps.before(vid, "render", cfg, log) or ""
        gpu_done(vid)   # pictures, voice and music are made: the next video may start while this one renders
        stage("render", 0.74)
        subs_on = bool(cfg.get("subtitle_enabled", True))
        render_tick = lambda f: (_check(vid), db.update_video(vid, progress=0.74 + 0.25 * f, step=f"Dựng video: {round(100 * f)}%"))
        on_peer = _render_peer(mach, vmeta, cfg)
        if on_peer:   # another of the owner's machines renders it (app/peerrender.py); this one's render lock is not held
            from . import peerrender

            _on_peer.add(vid)
            _wake.set()
            try:
                peerrender.render_remote(on_peer, proj, timeline, w, h, subs_on, track, rcfg, log, render_tick)
            except (Cancelled, KeyboardInterrupt):
                raise
            except Exception as e:  # noqa: BLE001 - the video is still made, here
                log(f"Dựng hộ trên máy {on_peer} không được ({str(e)[:300]}): dựng trên máy này.")
                (proj / "final.mp4").unlink(missing_ok=True)
                on_peer = ""
            finally:   # back here (its check, or its render here): it holds a place in the queue again
                _on_peer.discard(vid)
        with _render_lock:
            _check(vid)
            if not on_peer:
                render.assemble(proj, timeline, w, h, subs_on, track, log, render_tick, fx=rcfg)
            problems = _final_check(vid, proj / "final.mp4", t, cfg, log, film=timeline)
            if not problems:   # the file is sound: now what is in it, screened before it goes out
                seen = _screening(vid, proj / "final.mp4", sb, timeline, cfg, log)
                save_storyboard(vid, sb)
                problems.extend(seen)
        for i, item in enumerate(timeline):
            if item.get("clip"):
                clip = item["clip"]
                mark = clip.with_suffix(".review")
                if mark.exists() and mark.read_text(encoding="ascii") == str(clip.stat().st_mtime_ns):
                    problems.append(f"Cảnh {i+1}: chưa duyệt được chuyển động")
            # (a picture kept as the best of its tries is no longer listed here: the owner, 2026-12-20, "bỏ bước kiểm
            # ảnh cuối" - #133 listed 24 of them, mostly nitpicks, and held the video; the picture step logs each one)
        if cfg.get("dialogue_drama"):
            motion = sum(x["dur"] for x in timeline if x.get("clip"))
            log(f"Thời lượng có clip chuyển động: {motion:.1f}/{t:.1f} giây.")
            lost = [i+1 for i in wanted if i < n and not timeline[i].get("clip")]
            if lost:
                problems.append("Thiếu clip dự kiến, đang dùng ảnh tĩnh ở cảnh " + ", ".join(map(str, sorted(lost))))
        if cfg.get("dialogue_drama") and cfg.get("video_check") is not False:
            from .pipeline import filmqa
            rows = [(f"Cảnh {i+1}", x["start"]+x["voice_start"], x["start"]+x["dur"],
                     scenes[i].get("spoken") or x["narration"]) for i, x in enumerate(timeline) if x["narration"]]
            problems.extend(filmqa.speech(proj / "final.mp4", rows, cfg.get("language") or ""))
        _check(vid)  # cancelled while the last step ran: do not mark it finished, and never publish it
        shutil.rmtree(proj / "clips", ignore_errors=True)
        # the motion graphics' frames (hundreds of MB, in folders of their own): drawn again if ever needed. The AI clips
        # beside them (motion/NNN.mp4) stay: the owner watches the video and has only the faulty clips made again
        for sub in (proj / "motion").glob("*/"):
            shutil.rmtree(sub, ignore_errors=True)
        # where each line is said, kept for the Shorts cut from this video (its captions are timed from these)
        try:
            (proj / "subs.json").write_text(json.dumps([[round(a, 2), round(b, 2), x] for a, b, x in events], ensure_ascii=False), encoding="utf-8")
            # [start, length, 1 when the viewer sees an AI clip there]: the review page says clip or still from this
            # (the clip files themselves may be cleaned away later)
            (proj / "scenes_at.json").write_text(json.dumps([[round(tl["start"], 2), round(tl["dur"], 2), 1 if tl.get("clip") else 0] for tl in timeline]), encoding="utf-8")
        except OSError:
            pass

        meta = dict(db.get_video(vid)["meta"])
        meta.update(duration=round(t, 1), scenes=n, chapters=_chapters(scenes, timeline))
        return meta, problems

    rendered = _rendered(vid, proj) if stepwise else None
    if rendered:   # ghép xong rồi, the video waited at the thumbnail's stop: not mixed and rendered again
        meta, problems = dict(db.get_video(vid)["meta"]), list(rendered.get("problems") or [])
        meta.update(rendered.get("meta") or {})
    else:
        got = sound_render()
        if got is None:
            return
        meta, problems = got
        if stepwise:
            _keep_rendered(vid, proj, meta, problems)
    if stepwise:   # Thumbnail+Short: its own step, after the render
        steps.before(vid, "thumb", cfg, log)
        stage("thumbnail", 0.99)
        _thumbnail(vid, ch, cfg, sb, proj, img_backend, log)
        meta = {**dict(db.get_video(vid)["meta"]), **{k: meta[k] for k in ("duration", "scenes", "chapters") if k in meta}}
        meta.pop("rendered", None)
    if problems:   # not published by itself: the owner sees why and decides
        _held_for_check(vid, meta, problems, log)
        return
    db.update_video(vid, status="review", stage="", progress=1.0, meta=meta)
    log("Xong. Video đang chờ bạn duyệt.")
    db.notify(vid, "done", f"Video đã dựng xong: {db.get_video(vid)['title']}")
    if cfg.get("auto_publish") and ch["yt_connected"] and steps.passes(vid, "publish"):
        publish(vid)
    else:
        if stepwise:   # the last stop: the owner publishes from the review (or auto mode did above)
            steps.wait_at(vid, "publish")
        if _wants_short(cfg):   # held for the owner: the Short is cut now too, so both are watched before anything goes up
            threading.Thread(target=_cut_short_safe, args=(vid,), daemon=True).start()


def _take_marks(vid: int, sb: dict, log) -> int:
    """The owner's "làm lại" marks left on the scene pages (scenereview.redo: a step approved with no review stop open,
    the video waiting at the stop after it): those scenes' voice, picture, clip or sound are set aside so the steps
    below make them again (a picture takes its clip with it; the owner's words go to the picture / motion description
    and the sound editor), and the render kept for the thumbnail's stop no longer counts. Returns how many scenes."""
    from . import scenereview

    proj = project_dir(vid)
    scenes = sb.get("scenes") or []
    done: dict[str, list[int]] = {}
    voice = sound = False
    found_f = proj / "sfx" / "found.json"
    try:
        found = json.loads(found_f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        found = {}
    for step in ("voice", "images", "clips", "sound"):
        for i, mk in scenereview.redo(vid, step).items():
            if not 0 <= i < len(scenes):
                continue
            what = set(mk.get("what") or []) or set(scenereview.STEP_WHAT[step][:1])
            note = " ".join(str(mk.get("note") or "").split())[:300]
            sc = scenes[i]
            audio, img = scene_files(vid, i)
            if "voice" in what:
                audio.unlink(missing_ok=True)
                sc.pop("paced", None)
                sc.pop("emoted", None)
                voice = True
            if "image" in what:
                keep_version(img, "chu-kenh-bao-sua")
                img.unlink(missing_ok=True)
                alt_file(vid, i).unlink(missing_ok=True)
                sc.pop("alt_prompt", None)
                clip_file(vid, i).unlink(missing_ok=True)   # the clip is made from the picture
            if "clip" in what:
                clip_file(vid, i).unlink(missing_ok=True)
                if note:
                    sc["clip_fault"] = note
            if "sound" in what:
                f = proj / "sfx" / f"{i:03d}.mp3"
                if f.exists():
                    (f.parent / "_flagged").mkdir(exist_ok=True)
                    f.replace(f.parent / "_flagged" / f"{i:03d}.{time.strftime('%m%d_%H%M%S')}.mp3")
                found.pop(str(i), None)
                if note:
                    sc["sfx_fault"] = note
                sound = True
            if {"image", "clip"} & what:
                sc["owner_fix"] = {**(sc.get("owner_fix") if isinstance(sc.get("owner_fix"), dict) else {}),
                                   **{k: note for k in ("image", "clip") if k in what},
                                   **({"learn": True} if mk.get("learn") else {})}
            done.setdefault(step, []).append(i)
    if not done:
        return 0
    save_storyboard(vid, sb)
    if sound:
        try:
            found_f.write_text(json.dumps(found, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    for name in ("final.mp4", "final.key", "mix.wav", *(("voice.wav", "subs.ass", "subs.srt") if voice else ())):
        (proj / name).unlink(missing_ok=True)
    meta = dict(db.get_video(vid)["meta"])
    if meta.pop("rendered", None) is not None:
        db.update_video(vid, meta=meta)
    for step, idx in done.items():
        scenereview.taken(vid, step, idx)
    n = sum(len(x) for x in done.values())
    log(f"Làm lại {n} cảnh bạn đánh dấu: " + "; ".join(f"{scenereview.STEPS[s].lower()} cảnh {', '.join(str(i + 1) for i in sorted(x))}"
                                                     for s, x in done.items()) + ".")
    return n


def _render_key(meta: dict) -> list:
    """What makes a finished render stale: the owner asked for pictures, music or its level again."""
    return ["film-qa-1", int(meta.get("redrawn") or 0), int(meta.get("music_n") or 0), meta.get("music_db")]


def _keep_rendered(vid: int, proj: Path, meta: dict, problems: list) -> None:
    """The render is done and the video goes on to its thumbnail's stop: kept, so going on from there does not mix and
    render the video again (it waits there as long as the owner likes)."""
    f = proj / "final.mp4"
    if not f.exists():
        return
    cur = dict(db.get_video(vid)["meta"])
    cur["rendered"] = {"at": f.stat().st_mtime, "key": _render_key(cur), "problems": list(problems or []),
                       "meta": {k: meta[k] for k in ("duration", "scenes", "chapters") if k in meta}}
    db.update_video(vid, meta=cur)


def _rendered(vid: int, proj: Path) -> dict | None:
    """The render kept by _keep_rendered, when the file is still that one and nothing asked for it to be made again."""
    meta = dict(db.get_video(vid)["meta"])
    r = meta.get("rendered") or {}
    f = proj / "final.mp4"
    if not r or not f.exists() or abs(f.stat().st_mtime - float(r.get("at") or 0)) > 1 or r.get("key") != _render_key(meta):
        return None
    # a scene picture newer than the render (put in by hand, or by a path that did not count it in meta.redrawn): stale.
    # 2026-12-20: #137's cap pictures were replaced and the kept render, with the old cap, went on to review.
    shown = proj / "images"
    try:
        if shown.is_dir() and any(x.stat().st_mtime > f.stat().st_mtime + 1 for x in shown.glob("*.png")):
            return None
    except OSError:
        return None
    return r


def _thumbnail(vid: int, ch: dict, cfg: dict, sb: dict, proj: Path, img_backend: str, log) -> None:
    """The video's thumbnail (a long video: three to choose from), with its fonts."""
    for fname, _, url in fonts.missing_downloads(cfg["language"]):  # fetch the display/subtitle fonts once
        try:
            from .setup import tasks

            tasks.download(url, config.FONTS / fname, log)
        except Exception as e:  # noqa: BLE001 — a missing font just falls back to a system one
            log(f"Chưa tải được font {fname}: {e}")
    thumb = proj / "thumbnail.jpg"
    # a long video: three thumbnails of different kinds, judged at phone size; the best one is used and the other two
    # wait on the portal for a Test & Compare (the single-thumbnail way below when that cannot be done)
    # a background already there (the owner's, drawn on Flow and pushed from the panel: #129, 2026-12-19) is used as it
    # is: no three new pictures drawn over it
    if not thumb.exists() and not (proj / "thumb_bg.png").exists() and not flowdraw.manual_ext(cfg) and cfg["format"] != "short" and cfg.get("marketing", True) and script.has_key() and img_backend != "placeholder":
        try:
            recent = [x["meta"].get("thumb_kind") for x in db.list_videos(ch["id"]) if x["id"] != vid and x["meta"].get("thumb_kind")][-3:]
            if make_thumbnail_set(ch, sb, proj, img_backend, log, recent):
                save_storyboard(vid, sb)
                db.update_video(vid, meta={**db.get_video(vid)["meta"], "thumb_kind": sb["thumb_set"][0]["kind"]})
        except llm.QuotaError:
            raise
        except Exception as e:  # noqa: BLE001 - the single thumbnail is made instead
            log(f"Chưa làm được 3 phương án thumbnail ({str(e)[:160]}): làm một thumbnail như trước.")
    if not thumb.exists():
        bg = proj / "thumb_bg.png"
        made_bg = not bg.exists()
        if made_bg:
            make_thumb_bg(ch, sb, bg, img_backend, log)
        designer = cfg.get("marketing", True) and script.has_key() and img_backend != "placeholder"
        if designer and (made_bg or not sb.get("thumb_design")):
            design_thumb(sb, cfg, bg, log)
            save_storyboard(vid, sb)
        compose_thumb(sb, cfg, bg, thumb)
        if made_bg and cfg.get("marketing", True) and script.has_key() and img_backend != "placeholder":
            for _ in range(2):  # a designer's last look: move the text or redraw the picture when it hurts the thumbnail
                try:
                    ok, fix, problem = script.judge_thumbnail(thumb, sb.get("title", ""), sb.get("thumb_layout") or "left")
                except llm.QuotaError:
                    raise
                except Exception as e:
                    log(f"Bỏ qua bước soát thumbnail: {e}")
                    break
                if ok or fix == "keep":
                    break
                log(f"Thumbnail chưa đạt ({problem}): {'vẽ lại ảnh nền' if fix == 'new_picture' else 'chuyển chữ sang ' + fix.replace('text_', '')}.")
                if fix == "new_picture":
                    try:
                        make_thumb_bg(ch, sb, bg, img_backend, log)
                    except Exception as e:  # the first thumbnail is already there: keep it
                        log(f"Chưa vẽ lại được ảnh thumbnail: {e}")
                        break
                    if designer:
                        design_thumb(sb, cfg, bg, log)
                        save_storyboard(vid, sb)
                elif designer and sb.get("thumb_design"):  # the designer moves its own text, told what was wrong
                    design_thumb(sb, cfg, bg, log, feedback=problem)
                    save_storyboard(vid, sb)
                elif cfg["format"] != "short" or fix == "text_bottom":
                    sb["thumb_layout"] = fix.replace("text_", "")
                    save_storyboard(vid, sb)
                else:
                    break
                compose_thumb(sb, cfg, bg, thumb)


def _motion_cards(cfg: dict, sb: dict, scenes: list[dict], timeline: list[dict]) -> bool:
    """Which scenes carry which motion graphics (a channel setting; drawn by pipeline/motion.py at render time):
    the opening line on the first scene, a card where each chapter after the first begins, a person's name the first
    time they are on screen (never over a chapter card: then at their next scene). True when the opening line is
    among them (the subtitles then leave it out)."""
    from .pipeline import motion

    if not cfg.get("motion_graphics") or cfg.get("format") == "short" or not motion.ready():
        return False
    lang = cfg.get("language") or "en"
    hook = str(sb.get("hook_text") or "").strip()
    if hook and timeline:
        timeline[0].setdefault("cards", []).append({"kind": "hook", "vars": {"text": hook}})
    n_ch, last, seen, names = 0, None, set(), 0
    all_ch = list(dict.fromkeys(script.chapter_name(sc.get("chapter") or "") for sc in scenes if script.chapter_name(sc.get("chapter") or "")))
    total_ch = len(all_ch)
    for i, (sc, tl) in enumerate(zip(scenes, timeline)):
        name = script.chapter_name(sc.get("chapter") or "")
        if name and name != last:
            n_ch += 1
            last = name
            if i > 0:
                tl.setdefault("cards", []).append(_chapter_card(cfg, lang, n_ch, name, all_ch))
        if i == 0 or any(str(c["kind"]).startswith("chapter") for c in tl.get("cards") or []):
            continue
        for who in sc.get("cast") or []:
            who = str(who).strip()
            if who and who not in seen and names < 12 and len(who) <= 40:
                seen.add(who)
                names += 1
                tl.setdefault("cards", []).append({"kind": "name", "vars": {"name": who}})
                break   # one name per scene; the others at their next scene
        # the fact worth reading (the edit's rhythm): right after the cut, where viewers look hardest; never with
        # another card, a date label or a map on the same scene
        if sc.get("callout") and not tl.get("cards") and not tl.get("mark") and not tl.get("route") and cfg.get("edit_rhythm", True) is not False:
            tl.setdefault("cards", []).append({"kind": "fact", "vars": {"text": sc["callout"]}})
    return bool(hook and timeline)


def _chapter_card(cfg: dict, lang: str, n_ch: int, name: str, all_ch: list[str]) -> dict:
    """The card where chapter n_ch begins. A channel's `chapter_styles` (motion.CHAPTER_KINDS keys) are taken in turn
    from the second chapter on - the map of the video (agenda) only where there are 3-12 chapters; without the
    setting, the one card over the picture as before."""
    from .pipeline import motion

    total = len(all_ch)
    label = motion.chapter_label(lang, n_ch)
    styles = [x for x in cfg.get("chapter_styles") or [] if x in motion.CHAPTER_KINDS]
    style = styles[(n_ch - 2) % len(styles)] if styles else "rule"
    if style == "agenda" and not 3 <= total <= 12:
        style = next((x for x in styles if x != "agenda"), "rule")
    if style == "wipe":
        return {"kind": "chapter_wipe", "vars": {"num": f"{n_ch:02d}", "label": label, "title": name}}
    if style == "shutter":
        return {"kind": "chapter_shutter", "vars": {"label": label, "title": name}}
    if style == "file":   # the case's folder opened on the chapter (true crime)
        return {"kind": "chapter_file", "vars": {"num": f"{n_ch:02d}", "label": label, "title": name,
                                                 "stamp": motion.CASE_STAMP.get(lang, motion.CASE_STAMP["en"])}}
    if style == "agenda":
        return {"kind": "chapter_agenda", "vars": {"head": motion.AGENDA_HEAD.get(lang, motion.AGENDA_HEAD["en"]), "items": all_ch, "pos": n_ch}}
    return {"kind": "chapter", "vars": {"label": label, "title": name, **({"pos": n_ch, "of": total} if 3 <= total <= 12 else {})}}


def _chapters(scenes: list[dict], timeline: list[dict]) -> str:
    """YouTube chapter lines ("0:00 Title"). YouTube needs at least 3, starting at 0:00, each 10 s or longer."""
    marks: list[tuple[float, str]] = []
    for sc, tl in zip(scenes, timeline):
        name = script.chapter_name(sc.get("chapter") or "")
        if name and (not marks or marks[-1][1] != name):
            marks.append((tl["start"], name))
    end = timeline[-1]["start"] + timeline[-1]["dur"]
    gaps = [b[0] - a[0] for a, b in zip(marks, marks[1:] + [(end, "")])]
    if len(marks) < 3 or min(gaps) < 10:
        return ""
    marks[0] = (0.0, marks[0][1])
    return "\n".join(f"{int(t) // 60}:{int(t) % 60:02d} {name}" for t, name in marks)


def full_description(meta: dict) -> str:
    """What is sent to YouTube: the editable description plus the automatic chapter list."""
    # Chapter lines saved by an older version may carry a planned time range after the real time stamp.
    chapters = "\n".join(f"{t} {script.chapter_name(name)}" for t, _, name in (ln.partition(" ") for ln in meta.get("chapters", "").splitlines()) if name.strip())
    return "\n\n".join(p for p in (meta.get("description", "").strip(), chapters) if p)


def post_words(vid: int, text: str, kind: str) -> str:
    """The words of one post with the video's hashtags (app/hashtags.py). `kind`: youtube, shorts, facebook, reels."""
    from . import hashtags

    return hashtags.with_tags(text, hashtags.of(vid, lambda m: db.log(vid, m)), kind)


def _music(vid: int, proj: Path, cfg: dict, sb: dict, seconds: float, log, timeline: list[dict] | None = None) -> Path | None:
    """Background track for this video: AI-generated, from the library, or none."""
    backend = cfg.get("music_provider") or config.get("music_backend")  # per-channel override, else global
    mood = cfg.get("music_mood") or sb.get("music_mood", "")
    if backend == "none":
        return None
    if backend not in ("comfyui", "library"):  # an API music provider (providers.json)
        out = proj / "music.mp3"
        if out.exists():
            return out
        try:
            from . import providers

            old = music.kept(sb.get("music_prompt") or "", mood)   # a track made before for the same music: used again, not paid for again
            if old:
                shutil.copyfile(old, out)
                log(f"Nhạc nền: dùng lại bản đã tạo trước đây trong thư viện ({old.name}), không tạo lại.")
                return out
            log(f"Sinh nhạc nền qua API ({backend})...")
            providers.generate_music(backend, sb.get("music_prompt") or "", mood, seconds, out)
            music.keep(out, sb.get("music_prompt") or "", mood, backend)
            return out
        except Exception as e:
            out.unlink(missing_ok=True)
            log(f"Không sinh được nhạc qua API ({e}). Dùng nhạc trong data/music nếu có.")
    if backend == "comfyui":  # ACE-Step music via ComfyUI, regardless of which image backend is used
        out = proj / "music.mp3"
        plan_f = proj / "music_plan.json"

        def hold(plan: list | None) -> None:   # the decisive lines the music director thins the music under
            for i in ((plan or [{}])[0].get("holds") or []) if timeline else []:
                if 0 <= i < len(timeline):
                    timeline[i]["music_hold"] = True
        if out.exists():
            try:
                hold(json.loads(plan_f.read_text(encoding="utf-8")) if plan_f.exists() else None)
            except (OSError, ValueError):
                pass
            return out
        try:
            from .setup import comfy

            comfy.ensure_running(log, {"music"})
            # each chapter its own music in its own mood (unless the channel fixes one mood for all its videos)
            # the music director decides the score from the whole story: where it changes and where it must not, what
            # each stretch sounds like (one identity throughout), how present it is. Without one (no AI now, a short,
            # a channel that fixes its mood): one mood, still never looped
            stretches = None
            if timeline and not cfg.get("music_mood") and cfg.get("format") != "short" and script.has_key():
                try:
                    with llm.channel(cfg):
                        stretches = script.direct_music({"config": cfg}, sb, timeline, music.MAX_TRACKS, log)
                except llm.QuotaError:
                    raise
                except Exception as e:  # noqa: BLE001
                    log(f"Đạo diễn âm nhạc chưa lên được kế hoạch ({str(e)[:160]}): một tâm trạng cho cả video.")
            log(f"Sinh nhạc nền ({len(stretches)} đoạn theo kế hoạch của đạo diễn âm nhạc)..." if stretches and len(stretches) > 1 else "Sinh nhạc nền bằng ACE-Step...")
            try:
                music.generate(sb.get("music_prompt") or f"{mood or 'calm'} cinematic background music", mood, seconds, out, stretches=stretches)
            except (Cancelled, llm.QuotaError):
                raise
            except Exception as e:  # noqa: BLE001 - once more after the card is cleared (Tập 3 lost its music to one CUDA error)
                out.unlink(missing_ok=True)
                log(f"Sinh nhạc lỗi ({str(e)[:700]}): dọn bộ nhớ card rồi thử lại một lần.")
                try:
                    comfy.free_memory()
                except Exception:  # noqa: BLE001
                    pass
                time.sleep(10)
                music.generate(sb.get("music_prompt") or f"{mood or 'calm'} cinematic background music", mood, seconds, out, stretches=stretches)
            if stretches:
                plan_f.write_text(json.dumps(stretches, ensure_ascii=False, indent=1), encoding="utf-8")
                hold(stretches)
            return out
        except (Cancelled, llm.QuotaError):
            raise
        except Exception as e:  # noqa: BLE001 - the video is never lost over its music
            out.unlink(missing_ok=True)
            kept = sorted(proj.glob("music_old*.mp3"))
            if kept:   # the music this video had before it was made again
                shutil.copyfile(kept[-1], out)
                log(f"Không sinh được nhạc mới ({str(e)[:160]}): dùng lại bản nhạc trước của video này.")
                return out
            log(f"Không sinh được nhạc ({str(e)[:700]}). Dùng nhạc trong data/music nếu có.")
    track = music.from_library(mood, vid * 1000 + int(db.get_video(vid)["meta"].get("music_n", 0)))
    if not track:
        log("Không có nhạc nền: video chỉ có giọng đọc.")
    return track


def posting_days(spec: str) -> set[int]:
    """The weekdays (Monday = 0) in a channel's "publish_days": Vietnamese numbering, 2..7 = thứ Hai..thứ Bảy, CN / 8 / 1 =
    Sunday; also T2..T7. Empty = every day."""
    import re

    out: set[int] = set()
    for part in re.split(r"[,\s;/]+", str(spec or "").strip().upper()):
        p = part.replace("THỨ", "").replace("T", "", 1) if part.startswith(("T", "THỨ")) else part
        if part in ("CN", "CHỦNHẬT", "8", "1") or p in ("CN", "8", "1"):
            out.add(6)
        elif p.isdigit() and 2 <= int(p) <= 7:
            out.add(int(p) - 2)
    return out


def next_slot(channel_id: int, hhmm: str, days: str = "") -> str | None:
    """Next free slot at HH:MM local time on one of the posting days (every day when none), as an RFC3339 UTC string."""
    try:
        hour, minute = (int(x) for x in hhmm.split(":"))
    except ValueError:
        return None
    wanted = posting_days(days)
    taken = {v["publish_at"] for v in db.list_videos(channel_id) if v["publish_at"]}
    slot = dt.datetime.now().astimezone().replace(hour=hour, minute=minute, second=0, microsecond=0)
    for _ in range(800):
        iso = slot.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if slot > dt.datetime.now().astimezone() + dt.timedelta(minutes=20) and iso not in taken and (not wanted or slot.weekday() in wanted):
            return iso
        slot += dt.timedelta(days=1)
    return None


def _publish_cfg(cfg: dict, v: dict) -> dict:
    """The channel's settings for this upload: the owner may choose who can see this one video when publishing it."""
    pv = (v.get("meta") or {}).get("privacy")
    return {**cfg, "privacy": pv} if pv in ("private", "unlisted", "public") else cfg


def publish(vid: int) -> None:
    """Upload in its own thread: it needs no GPU, so it does not block the render queue."""

    def work():
        v = db.get_video(vid)
        ch = db.get_channel(v["channel_id"])
        cfg = _publish_cfg(ch["config"], v)
        proj = project_dir(vid)
        uploaded = False
        to = v["meta"].get("post_to") or {}   # where the owner chose to post it when approving (default: everywhere the channel posts)
        fb_on = facebook.info(ch["id"])["connected"]
        if fb_on and (not ch.get("yt_connected") or to.get("youtube") is False):   # a Page-only channel (a reup Page), or Facebook only
            db.update_video(vid, status="uploading", progress=0, error="")
            publish_facebook(vid)
            got = (db.get_video(vid)["meta"].get("fb") or {}).get("video_id")
            db.update_video(vid, status="published" if got else (v["status"] if v["status"] != "uploading" else "review"), stage="", progress=1.0 if got else 0,
                            error="" if got else f"Đăng Facebook lỗi: {db.get_video(vid)['meta'].get('fb_error', '')}",
                            meta={**db.get_video(vid)["meta"], "published_at": time.time()} if got else db.get_video(vid)["meta"])
            return
        try:
            now = bool(v["meta"].get("publish_now"))   # the owner wants this one out at once, not at the channel's time
            publish_at = None if now else v["publish_at"]
            if publish_at:
                # YouTube publishes at once when the time is already past, so a stale or past slot is never reused.
                when = dt.datetime.fromisoformat(publish_at.replace("Z", "+00:00"))
                if when < dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=15):
                    db.log(vid, "Giờ hẹn cũ đã qua hoặc quá sát, xếp lại lịch.")
                    publish_at = None
            if not publish_at and cfg.get("publish_time") and not now:
                publish_at = next_slot(ch["id"], cfg["publish_time"], cfg.get("publish_days") or "")
                if not publish_at:
                    raise RuntimeError("Giờ công khai của kênh không đúng dạng HH:MM.")
            if now:
                db.log(vid, "Video này đăng công khai ngay khi tải lên xong (không theo giờ hẹn của kênh).")
            db.update_video(vid, status="uploading", progress=0, error="", publish_at=publish_at)
            # Subtitles burned into the picture: a caption track too shows every line twice for viewers with CC on.
            srt = None if cfg.get("subtitle_enabled", True) else proj / "subs.srt"
            yid = youtube.upload(
                ch["id"], _going_up(vid, proj / "final.mp4", 180 if _is_short_itself(proj / "final.mp4") else 0), v["title"], post_words(vid, full_description(v["meta"]), "youtube"), v["meta"].get("tags", []), cfg, publish_at,
                proj / "thumbnail.jpg", srt, lambda m: db.log(vid, m), lambda f: db.update_video(vid, progress=f, step=f"Tải lên YouTube: {round(100 * f)}%"),
                on_warn=lambda m: db.notify(vid, "error", f"Ảnh bìa: {v['title']}"),
            )
            uploaded = True
            final = "scheduled" if publish_at else "published"
            want_short = bool(cfg.get("shorts_teaser") and cfg.get("format", "long") != "short" and not v["meta"].get("teaser_id")
                              and not _is_short_itself(proj / "final.mp4"))
            done_meta = {**db.get_video(vid)["meta"], "published_at": time.time()}
            for k in ("upload_retry_at", "upload_retries"):
                done_meta.pop(k, None)
            if want_short:   # the episode is up; the video now stands at the Short step until its Short is up too
                db.update_video(vid, status="uploading", stage="short", youtube_id=yid, progress=0.0, error="", meta={**done_meta, "short_for": final})
            else:
                db.update_video(vid, status=final, stage="", youtube_id=yid, progress=1.0, error="", meta=done_meta)
            if v["meta"].get("teaser_id"):
                # the episode was put up again (a new copy, another time): its Short follows it - the link in its
                # description goes to the new copy, and it comes out when the episode does, not before
                try:
                    before = [x for x in (v["meta"].get("youtube_before") or []) if x and x != yid] + ([v["youtube_id"]] if v.get("youtube_id") and v["youtube_id"] != yid else [])
                    old = f"https://youtu.be/{before[-1]}" if before else ""
                    youtube.follow(ch["id"], v["meta"]["teaser_id"], old, f"https://youtu.be/{yid}", publish_at, cfg.get("privacy", "private"))
                    db.log(vid, "Shorts của tập này đã được chỉnh theo bản mới: link dẫn về bản mới, " + ("công khai cùng giờ hẹn với tập." if publish_at else "công khai cùng tập."))
                except Exception as e:  # noqa: BLE001 - the episode is up; the Short is said, not fatal
                    db.log(vid, f"Chưa chỉnh được Shorts theo bản mới ({str(e)[:160]}): xem lại link và giờ công khai của Shorts trong YouTube Studio.")
            db.notify(vid, "published", f"{'Đã hẹn giờ' if publish_at else 'Đã đăng'} lên YouTube: {v['title']}")
            src = v["meta"].get("source") or {}
            # the group as the sources name it now (a renamed line names the playlist), else as it was when crawled
            series = vietsub.series_of(cfg, src.get("url") or "") or src.get("series") or ""
            if vietsub.is_series(cfg, series) and vietsub.playlist_name(series):   # each series in its own playlist
                try:
                    youtube.add_to_named_playlist(ch["id"], yid, vietsub.playlist_name(series))
                    db.log(vid, f"Đã thêm vào danh sách phát: {vietsub.playlist_name(series)}")
                except Exception as e:  # noqa: BLE001 - the episode is up; the playlist is said, not fatal
                    db.log(vid, f"Chưa thêm được vào danh sách phát ({str(e)[:160]}).")
            elif v["meta"].get("pillar") and cfg.get("topics") and cfg.get("pillar_playlists", True):
                pillar_playlist_add(ch, vid, yid, v["meta"]["pillar"])
            if to.get("facebook", cfg.get("fb_publish", True)) and fb_on:
                publish_facebook(vid, publish_at)
            elif fb_on and to.get("facebook") is False:
                db.log(vid, "Không đăng Facebook lần này (bạn bỏ chọn lúc duyệt).")
            _drop_old_uploads(vid, yid)
            if want_short:
                short_step(vid)
        except Exception as e:
            if uploaded:   # the episode is up already: what failed after it (Facebook, old copies) is said, never a new upload
                db.log(vid, f"Sau khi đăng lên YouTube có việc chưa xong: {e}")
                if db.get_video(vid)["status"] == "uploading" and db.get_video(vid).get("stage") == "short":
                    short_step(vid)
                return
            db.log(vid, f"Upload lỗi: {e}")
            meta = dict(db.get_video(vid)["meta"])
            back = meta.pop("was", "") or "review"  # a re-upload that failed: the earlier copy is still the live one
            _keep_old_facebook(meta)  # (the owner's choice about the old copies stays for the next try)
            if _quota_error(e):
                # YouTube's daily allowance (or the channel's daily upload limit) is used up: not this video's fault. It is
                # posted again by itself just after the allowance comes back (midnight Pacific time), into its next free slot.
                meta["upload_retry_at"] = _quota_reset()
                meta["upload_retries"] = int(meta.get("upload_retries") or 0) + 1
                when = dt.datetime.fromtimestamp(meta["upload_retry_at"]).strftime("%H:%M %d/%m")
                db.update_video(vid, status=back, error=f"Hết hạn mức YouTube hôm nay: máy tự đăng lại lúc {when}.", meta=meta)
                db.log(vid, f"Hết hạn mức YouTube: xếp đăng lại lúc {when}.")
                db.notify(vid, "error", f"Hết hạn mức YouTube, sẽ tự đăng lại lúc {when}: {v['title']}")
                return
            tries = int(meta.get("upload_retries") or 0)
            if tries < 3:
                meta["upload_retry_at"] = time.time() + 30 * 60
                meta["upload_retries"] = tries + 1
                when = dt.datetime.fromtimestamp(meta["upload_retry_at"]).strftime("%H:%M")
                db.update_video(vid, status=back, error=f"Upload lỗi: {e} - máy tự thử lại lúc {when}.", meta=meta)
            else:
                db.update_video(vid, status=back, error=f"Upload lỗi: {e}", meta=meta)
            db.notify(vid, "error", f"Upload lỗi: {v['title']}")

    threading.Thread(target=work, daemon=True).start()


def _quota_error(e: Exception) -> bool:
    import re as _re

    return bool(_re.search(r"quotaExceeded|quota|uploadLimitExceeded|exceeded the number of videos|exhausted|rateLimitExceeded|dailyLimit", str(e), _re.I))


def _quota_reset() -> float:
    """When YouTube's daily allowance comes back: midnight Pacific time (UTC-8 in winter, UTC-7 in summer), plus a margin."""
    now = dt.datetime.now(dt.timezone.utc)
    off = 7 if 3 <= now.month <= 10 else 8   # near enough to daylight saving (second Sunday of March to first of November)
    reset = now.replace(hour=off, minute=10, second=0, microsecond=0)
    if reset <= now:
        reset += dt.timedelta(days=1)
    return reset.timestamp()


def retry_quota_uploads() -> int:
    """Videos whose upload stopped on YouTube's daily allowance: posted again once it is back (at most 5 tries each)."""
    n = 0
    for v in db.list_videos():
        at = float(v["meta"].get("upload_retry_at") or 0)
        if not at or at > time.time() or v["status"] not in ("review", "done") or v.get("youtube_id") and v["status"] != "review":
            continue
        meta = {**v["meta"]}
        meta.pop("upload_retry_at", None)
        if int(meta.get("upload_retries") or 0) > 5:
            db.update_video(v["id"], meta=meta, error="Đăng lại nhiều lần vẫn không được: bấm Đăng lại khi muốn.")
            continue
        db.update_video(v["id"], meta=meta, error="")
        db.log(v["id"], "Đăng lại lên YouTube (tự động).")
        publish(v["id"])
        n += 1
        time.sleep(5)
    return n


def short_step(vid: int) -> bool:
    """The Short, a step of its own after the episode is up: the video is finished (published / scheduled) only once its
    Short is up. A Short that fails leaves the video at this step ("error", stage "short") and is tried again by itself:
    the next day when YouTube's daily allowance ran out, else in 30 minutes (3 times); then by the owner (Thử lại)."""
    v = db.get_video(vid)
    if not v or not v.get("youtube_id"):
        return False
    meta = dict(v["meta"])
    final = meta.get("short_for") or ("scheduled" if v.get("publish_at") else "published")

    def finish():
        m = dict(db.get_video(vid)["meta"])
        for k in ("short_for", "short_retry_at", "short_retries"):
            m.pop(k, None)
        db.update_video(vid, status=final, stage="", progress=1.0, error="", meta=m)

    want_more = max(1, min(5, int(db.get_channel(v["channel_id"])["config"].get("shorts_count") or 1))) - 1
    if meta.get("teaser_id") and len(meta.get("shorts_more") or []) >= want_more:
        finish()
        return True
    publish_at = v.get("publish_at") if final == "scheduled" else None
    if publish_at:   # the episode's time has passed while the Short waited: the Short comes out at once, like it
        try:
            if dt.datetime.fromisoformat(publish_at.replace("Z", "+00:00")) < dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=15):
                publish_at = None
        except ValueError:
            publish_at = None
    db.update_video(vid, status="uploading", stage="short", progress=0.0, error="", meta={**meta, "short_for": final})
    try:
        if not db.get_video(vid)["meta"].get("teaser_id"):
            post_teaser(vid, v["youtube_id"], publish_at)
        more_shorts(vid, v["youtube_id"], publish_at)
    except Exception as e:  # noqa: BLE001
        m = dict(db.get_video(vid)["meta"])
        tries = int(m.get("short_retries") or 0) + 1
        m["short_retries"] = tries
        if _quota_error(e) and tries <= 5:
            m["short_retry_at"] = _quota_reset()
            when = dt.datetime.fromtimestamp(m["short_retry_at"]).strftime("%H:%M %d/%m")
            err = f"Short: Hết hạn mức YouTube hôm nay: máy tự đăng lại lúc {when}."
        elif tries <= 3:
            m["short_retry_at"] = time.time() + 30 * 60
            when = dt.datetime.fromtimestamp(m["short_retry_at"]).strftime("%H:%M")
            err = f"Short lỗi: {str(e)[:300]} - máy tự thử lại lúc {when}."
        else:
            m.pop("short_retry_at", None)
            err = f"Short lỗi: {str(e)[:300]} - bấm Thử lại."
        db.update_video(vid, status="error", stage="short", progress=0.0, error=err, meta=m)
        db.notify(vid, "error", f"{err.split(':')[0]}: {v['title']}")
        return False
    finish()
    return True


def retry_shorts() -> int:
    """Shorts that failed and are due to be tried again (see short_step)."""
    n = 0
    for v in db.list_videos():
        at = float(v["meta"].get("short_retry_at") or 0)
        if not at or at > time.time() or v["status"] != "error" or v.get("stage") != "short":
            continue
        meta = {**v["meta"]}
        meta.pop("short_retry_at", None)
        db.update_video(v["id"], meta=meta)
        db.log(v["id"], "Làm lại Short (tự động).")
        threading.Thread(target=short_step, args=(v["id"],), daemon=True).start()
        n += 1
        time.sleep(5)
    return n


def _sentences(events: list) -> list[dict]:
    """The episode's spoken lines as whole sentences [{start, dur, text}], from its timed captions (subs.json): a
    caption ends a sentence at . ! ? ... (or where the voice pauses for more than a second)."""
    out, cur = [], None
    for a, b, x in events:
        x = str(x or "").strip()
        if not x:
            continue
        if cur and a - cur["end"] > 1.0:
            out.append(cur)
            cur = None
        cur = {"start": a, "end": b, "text": x} if cur is None else {**cur, "end": b, "text": cur["text"] + " " + x}
        if re.search(r"[.!?\u2026\u3002\uff01\uff1f][\"'\u201d\u2019)]*$", x):
            out.append(cur)
            cur = None
    if cur:
        out.append(cur)
    return [{"start": c["start"], "dur": max(0.1, c["end"] - c["start"]), "text": c["text"]} for c in out]


def _teaser_window(vid: int, proj: Path, cfg: dict, secs: int, title: str) -> tuple[float, float, str, str]:
    """(start, length, why, hook) of the Short: the run of sentences (scenes, for a video made before sentences were
    kept) the AI finds strongest, never more than `secs`, with a headline of its own; or the opening when it cannot say
    or the channel asked for the opening."""
    if cfg.get("teaser_pick") == "opening" or not script.has_key():
        return 0.0, float(secs), "", ""
    items = []
    if (proj / "subs.json").exists():
        items = _sentences(json.loads((proj / "subs.json").read_text(encoding="utf-8")))
    if len(items) < 8 and (proj / "scenes_at.json").exists():
        spans = json.loads((proj / "scenes_at.json").read_text(encoding="utf-8"))
        scenes = (load_storyboard(vid) or {}).get("scenes") or []
        if len(scenes) == len(spans):
            items = [{"start": a, "dur": d, "text": sc.get("narration", "")} for (a, d), sc in zip(spans, scenes)]
    if len(items) < 4:
        return 0.0, float(secs), "", ""
    lo = max(20.0, secs * 0.6)
    with llm.channel(cfg):
        got = script.pick_teaser(items, lo, float(secs), title, languages.get(cfg.get("language") or "vi")["name"])
    first, last = int(got.get("first", -1)), int(got.get("last", -1))
    if not (0 <= first <= last < len(items)):
        return 0.0, float(secs), "", ""
    t0, length = _fit_run(items, first, last, secs, lo)
    hook = re.sub(r"\s+", " ", str(got.get("hook") or "")).strip().strip('"\u201c\u201d')[:70]
    return t0, length, str(got.get("why") or "")[:200], hook


def _fit_run(items: list[dict], first: int, last: int, secs: float, lo: float) -> tuple[float, float]:
    """(start, length) of a picked run of lines, made to fit a Short: never longer than `secs`, never under `lo`."""
    end = lambda k: items[k]["start"] + items[k]["dur"]  # noqa: E731
    while last > first and end(last) - items[first]["start"] > secs - 0.5:
        last -= 1   # longer than a Short may be: end a line earlier
    while last + 1 < len(items) and end(last + 1) - items[first]["start"] <= lo:
        last += 1   # too short to carry anything: take the next line too
    t0 = max(0.0, items[first]["start"] - 0.12)   # the hook from its first syllable: no silence before it
    length = min(float(secs), end(last) + 0.35 - t0)   # and the last word whole, with a breath
    return t0, length


# The Short's layout, in its 1080 x 1920 frame. YouTube lays its own controls over a Short - the channel, the description
# and the buttons cover about the bottom 30 % and a strip down the right - so everything of ours stays above that: the
# headline (the channel's display font, each line centred, its number in the channel's accent colour, there for the
# whole clip), the picture large (its sides cut a little), the spoken line over the picture's lower edge (lit word by
# word), and for the last seconds the call to watch the episode, right under the picture.
TEASER = {"pic_y": 470, "pic_h": 780, "title_size": 96, "cap_size": 66, "cta_size": 50, "cta_secs": 4.5}
DISPLAY_CAPS = ("anton", "barlow", "bangers")   # display fonts drawn in capitals, as headlines are set in them


def teaser_text(proj: Path, cfg: dict, title: str, cta: str, events: list, t0: float, length: float) -> str:
    """Write everything that is written on the Short (teaser.ass) and return the filter that draws it ("" when no
    font can draw this language)."""
    import os
    import re
    import textwrap

    from .pipeline import fonts

    lang = cfg.get("language") or "vi"
    body_font, body = fonts.pick(lang, heavy=True)
    if not body_font:
        return ""
    head_font, head = fonts.thumbnail_pick(lang, cfg.get("thumb_font") or "")
    key = (cfg.get("thumb_font") or fonts.THUMB_DEFAULT) if fonts.latin(lang) else ""
    caps = key in DISPLAY_CAPS and bool(head_font) and head_font != body_font
    text = title.upper() if caps else title
    size = TEASER["title_size"] if caps else TEASER["title_size"] - 22   # a condensed display face carries a larger size
    per = 24 if caps else 22
    rows = max(1, -(-len(text) // per))
    lines = textwrap.wrap(text, max(8, min(per, -(-len(text) // rows) + 3)))[:3]   # lines of about the same length, not a full one and a stub
    if len(lines) == 3:
        size -= 10
    hot = next((w for w in re.findall(r"[\w.,'’-]+", text) if any(c.isdigit() for c in w)), "")   # the number is the hook
    accent = cfg.get("thumb_color") or cfg.get("subtitle_highlight") or "#FFE600"
    subtitles.write_teaser_ass(
        events, t0, length, proj / "teaser.ass", lang, body, cfg.get("subtitle_highlight") or accent,
        bottom=1920 - (TEASER["pic_y"] + TEASER["pic_h"] - 26), size=TEASER["cap_size"], left=70, right=150,
        title={"lines": lines, "family": head if head_font else body, "size": size, "x": 540, "y": TEASER["pic_y"] - 28, "hot": hot},
        # the way to the full episode in the last fifth (practice: past 80 %, never at the start), at least its 4.5 s
        cta={"text": cta, "y": TEASER["pic_y"] + TEASER["pic_h"] + 30, "size": TEASER["cta_size"], "from": length - max(TEASER["cta_secs"], min(9.0, length * 0.2))})
    return f",ass=teaser.ass:fontsdir={os.path.relpath(config.FONTS, proj).replace(os.sep, '/')}"


def _whole_sentences(text: str, limit: int) -> str:
    """The start of a text, at most `limit` characters, ending where a sentence (or failing that a paragraph) ends:
    never cut in the middle of one."""
    text = str(text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    ends = [m.end() for m in re.finditer(r"[.!?\u2026\u3002\uff01\uff1f](?=\s|$)", cut)]
    if ends and ends[-1] >= limit * 0.4:
        return cut[:ends[-1]].rstrip()
    para = cut.rfind("\n\n")
    return cut[:para].rstrip() if para >= limit * 0.4 else cut.rsplit(" ", 1)[0].rstrip(" ,;:-") + "\u2026"


def teaser_comment(vid: int, log=print) -> bool:
    """The channel's own comment under its Short: the way to the full episode (a link in a Short's description cannot
    be tapped; one in a comment can). Once per Short. True when posted."""
    v = db.get_video(vid)
    meta = (v or {}).get("meta") or {}
    tid, yid = meta.get("teaser_id"), (v or {}).get("youtube_id")
    if not tid or not yid or meta.get("teaser_comment_id"):
        return False
    ch = db.get_channel(v["channel_id"])
    if ch["config"].get("teaser_comment") is False:
        return False
    lang = ch["config"].get("language") or "vi"
    link = f"https://youtu.be/{yid}"
    # in the channel's language, the way the channel speaks under its Shorts
    text = {"vi": f"Cảm ơn bạn đã xem! Tập đầy đủ ở đây nhé 👉 {link}",
            "en": f"Thanks for watching! The full episode is here 👉 {link}",
            "ja": f"ご視聴ありがとうございます！フルエピソードはこちら 👉 {link}"}.get(lang)         or f"{languages.text(lang, 'teaser_cta').rstrip(' »')}: {link}"
    own = str(ch["config"].get("teaser_comment_text") or "").strip()
    if own:
        text = own.replace("{link}", link) if "{link}" in own else f"{own} {link}"
    try:
        cid = youtube.post_comment(ch["id"], tid, text)
    except Exception as e:  # noqa: BLE001 - the Short stands without it
        log(f"Chưa đăng được bình luận dẫn về tập dưới Shorts: {str(e)[:160]}")
        return False
    db.update_video(vid, meta={**db.get_video(vid)["meta"], "teaser_comment_id": cid or "posted"})
    log("Đã đăng bình luận dưới Shorts dẫn về tập đầy đủ. Muốn ghim thì ghim trong YouTube Studio.")
    return True


def _wants_short(cfg: dict) -> bool:
    return bool(cfg.get("shorts_teaser") and cfg.get("format", "long") != "short")


def _going_up(vid: int, video: Path, most: float = 0) -> Path:
    """The file that is uploaded: the video with the channel's approved ending after it (outro.with_ending), unless
    that would take it past `most` seconds (a Short past 3 minutes, a Reel past 90 s: then it goes as it is)."""
    v = db.get_video(vid)
    out = outro.with_ending(v["channel_id"], video, lambda m: db.log(vid, m))
    if out != video and most:
        from .proc import media_duration

        if float(media_duration(out)) > most:
            db.log(vid, f"Không nối đoạn kết: video sẽ dài quá {most:.0f} giây.")
            return video
    return out


def _teaser_ready(vid: int) -> dict | None:
    """The Short cut earlier (to be watched before publishing), while the video it was cut from is unchanged."""
    proj = project_dir(vid)
    info = db.get_video(vid)["meta"].get("teaser_cut")
    src, out = proj / "final.mp4", proj / "teaser.mp4"
    if info and out.exists() and src.exists() and abs(src.stat().st_mtime - float(info.get("of") or 0)) < 1 \
            and (info.get("outro") or outro.ready(db.get_video(vid)["channel_id"]) is None):   # an ending approved since: cut again
        return info
    return None


def _cut_short_safe(vid: int) -> None:
    try:
        cut_teaser(vid)
        db.log(vid, "Shorts đã cắt sẵn trên máy: xem cùng video ở trang video trước khi đăng.")
    except Exception as e:  # noqa: BLE001 - it is cut again when the episode is published
        db.log(vid, f"Chưa cắt được Shorts để xem trước: {e}")


def fit_title(title: str, most: int = 80) -> str:
    """A film's title short enough for its Short, never cut in the middle: a part between dashes goes first, the one that
    says which episode stays (#145, 2026-12-22, went out as "... - Phim Trung Quốc Vietsub - Tập")."""
    from . import seo

    t = " ".join(str(title or "").split())
    parts = re.split(r"\s+[-|–]\s+", t)
    while len(t) > most and len(parts) > 1:
        spare = [k for k in range(1, len(parts)) if not seo.MARK.search(parts[k])] or [len(parts) - 1]
        parts.pop(max(spare, key=lambda k: len(parts[k])))
        t = " - ".join(parts)
    return t if len(t) <= most else t[:most].rsplit(" ", 1)[0].rstrip(" -|–:,")


def cut_teaser(vid: int) -> dict:
    """Cut the Short (teaser.mp4) from the long video: the stretch the AI finds strongest (or its opening), vertical
    1080 x 1920, the picture in the middle over a blurred copy of itself, the title above, the lines below in large
    captions lit word by word as they are said, "full episode on the channel" at the bottom. Remembered (meta
    teaser_cut) so that publishing uses this very cut while the long video is unchanged."""
    from .pipeline import fonts  # noqa: F401
    from .proc import run

    v = db.get_video(vid)
    ch = db.get_channel(v["channel_id"])
    cfg = ch["config"]
    proj = project_dir(vid)
    clean = proj / "teaser_src.mp4"   # the long video without its words (an audio story): the Short writes its own
    src = clean if clean.exists() else proj / "final.mp4"
    secs = max(20, min(59, int(cfg.get("shorts_seconds") or 50)))
    title = fit_title(v["title"] or "")
    cta = languages.text(cfg.get("language") or "vi", "teaser_cta")
    whole = _whole_short(proj, cfg)
    if whole:   # the video is a Short already: the whole of it (the owner for Trà Sen 2026-12-14: "làm short full video")
        db.log(vid, f"Shorts: cả video ({whole:.0f} giây) trong khung dọc...")
        headline = re.sub(r"^\s*(\[[^\]]*\]\s*)+", "", title) or title   # without the "[Vietsub]" tag(s) in front
        _whole_vertical(proj, {**cfg, "channel_name": ch["name"]}, src, headline, "teaser.mp4")
        info = {"headline": headline, "t0": 0.0, "length": round(whole, 2), "whole": True, "at": time.time(), "of": (proj / "final.mp4").stat().st_mtime,
                "outro": outro.append(v["channel_id"], proj / "teaser.mp4", lambda m: db.log(vid, m))}
        db.update_video(vid, meta={**db.get_video(vid)["meta"], "teaser_cut": info})
        return info
    # which stretch: the strongest one the AI finds (or the opening)
    try:
        t0, length, why, hook = _teaser_window(vid, proj, cfg, secs, title)
    except Exception as e:  # noqa: BLE001 - the opening is always there
        db.log(vid, f"Shorts: AI chưa chọn được đoạn ({e}); dùng đoạn mở đầu.")
        t0, length, why, hook = 0.0, float(secs), "", ""
    headline = hook or title   # the Short's own hook over the clip and as its title (the episode's title otherwise)
    # the whole width of the picture is kept (fitted into the band, never cut at the sides: the name tags and
    # words at its edges stay whole)
    # the lines said in it, large and lit word by word, in the band under the picture; the long video's own small
    # subtitles at the bottom of its picture are cut off so the words are not shown twice
    db.log(vid, f"Cắt Shorts {length:.0f} giây " + (f"từ phút {int(t0 // 60)}:{int(t0 % 60):02d} (AI chọn: {why})" if t0 > 0.5 else "từ đầu tập") + (f", hook: \"{hook}\"" if hook else "") + "...")
    # drawn over the clip without the "[Vietsub]" tag (the Short's title on YouTube keeps it, once)
    _cut_vertical(proj, cfg, src, t0, length, re.sub(r"^\s*(\[[^\]]*\]\s*)+", "", headline) or headline, cta, "teaser.mp4")
    info = {"headline": headline, "t0": round(t0, 2), "length": round(length, 2), "at": time.time(), "of": (proj / "final.mp4").stat().st_mtime,
            "outro": outro.append(v["channel_id"], proj / "teaser.mp4", lambda m: db.log(vid, m))}   # the channel's subscribe ending
    db.update_video(vid, meta={**db.get_video(vid)["meta"], "teaser_cut": info})
    return info


SHORT_MAX = 180.0   # YouTube takes a vertical video up to 3 minutes as a Short


def _whole_short(proj: Path, cfg: dict) -> float:
    """The video's length when its Short is the whole video, else 0: a Vietsub video is a short clip already, its
    lines in the picture in the clip's own style (the owner for Trà Sen 2026-12-14). Past YouTube's 3 minutes it
    is cut as usual."""
    if cfg.get("content_type") != "vietsub":
        return 0.0
    from .proc import media_duration

    try:
        dur = media_duration(proj / "final.mp4")
    except Exception:  # noqa: BLE001 - no length: cut as usual
        return 0.0
    return dur if 0 < dur <= SHORT_MAX else 0.0


def _whole_vertical(proj: Path, cfg: dict, src: Path, headline: str, out: str) -> None:
    """The whole video as a vertical Short (1080 x 1920): the picture across the width over a blurred copy of itself,
    the title above it and the channel's name below, in the channel's thumbnail look. Its own subtitles stay as they are."""
    from PIL import Image

    from .pipeline import cutetext, fonts
    from .pipeline.vietsub import probe
    from .proc import run

    w, h, _ = probe(src)
    ph = min(1920 - 520, round(1080 * h / w / 2) * 2)
    py = (1920 - ph) // 2
    key = cfg.get("thumb_font") or ""
    path, _ = fonts.thumbnail_pick(cfg.get("language") or "vi", key)
    outline = cfg.get("thumb_outline") or cutetext.darker(cfg.get("thumb_color") or "#FF8DB8")
    icon = cfg.get("thumb_icon") or ""
    layer = cutetext.subtitle(f"{headline} {icon}".strip(), 1080, 1920, path, key, 86, outline, (540, py // 2 + 10))
    name = ((cfg.get("sub_icon") or "") + " " + (cfg.get("channel_name") or "")).strip()
    if cfg.get("channel_name"):
        layer.alpha_composite(cutetext.subtitle(name, 1080, 1920, path, key, 64, outline, (540, py + ph + (1920 - py - ph) // 2)))
    layer.save(proj / "short_overlay.png")
    vf = ("[0:v]split=2[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=28:3,eq=brightness=-0.18[bg];"
          f"[b]scale=1080:{ph}:force_original_aspect_ratio=decrease,setsar=1[fg];[bg][fg]overlay=(W-w)/2:{py}+({ph}-h)/2[m];[m][1:v]overlay=0:0[v]")
    run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(src), "-i", "short_overlay.png", "-filter_complex", vf, "-map", "[v]", "-map", "0:a?",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out], cwd=proj, timeout=900)


def _cut_vertical(proj: Path, cfg: dict, src: Path, t0: float, length: float, headline: str, cta: str, out: str) -> None:
    """t0..t0+length of `src` as a vertical Short (1080 x 1920): the picture in the middle over a blurred copy of itself,
    the headline above, the lines below lit word by word, the call to the full episode at the end."""
    from .proc import run

    burned = cfg.get("subtitle_enabled", True) and src.name == "final.mp4"
    events = []
    if (proj / "subs.json").exists():
        events = [tuple(e) for e in json.loads((proj / "subs.json").read_text(encoding="utf-8"))]
    caps = teaser_text(proj, cfg, headline, cta, events, t0, length)
    keep = "crop=iw:ih*0.78:0:0," if burned and events and caps else ""
    vf = ("[0:v]split=2[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=28:3,eq=brightness=-0.22[bg];"
          f"[b]{keep}scale=1080:{TEASER['pic_h']}:force_original_aspect_ratio=decrease,setsar=1[fg];[bg][fg]overlay=(W-w)/2:{TEASER['pic_y']}+({TEASER['pic_h']}-h)/2{caps}[v]")
    run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-ss", f"{t0:.2f}", "-t", f"{length:.2f}", "-i", str(src), "-filter_complex", vf, "-map", "[v]", "-map", "0:a?",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out], cwd=proj, timeout=900)


def more_shorts(vid: int, full_id: str, publish_at: str | None = None) -> int:
    """The channel's further Shorts (shorts_count, the owner for Đèn Dầu 2026-12-13: "cái nào cũng cắt 3 short"): each
    from another strong stretch the AI picks, never overlapping one already cut, posted like the first with the way to
    the full episode in its description and in a comment. Kept in meta shorts_more, so a retry makes only what is
    missing. Returns how many were posted now."""
    v = db.get_video(vid)
    ch = db.get_channel(v["channel_id"])
    cfg = _publish_cfg(ch["config"], v)
    want = max(1, min(5, int(cfg.get("shorts_count") or 1))) - 1
    have = list(v["meta"].get("shorts_more") or [])
    proj = project_dir(vid)
    if (v["meta"].get("teaser_cut") or {}).get("whole"):   # the Short is the whole video: nothing more to cut
        return 0
    if len(have) >= want or not (proj / "subs.json").exists() or not script.has_key():
        return 0
    items = _sentences(json.loads((proj / "subs.json").read_text(encoding="utf-8")))
    secs = max(20, min(59, int(cfg.get("shorts_seconds") or 50)))
    lo = max(20.0, secs * 0.6)
    cut = v["meta"].get("teaser_cut") or {}
    used = [(float(cut.get("t0") or 0), float(cut.get("t0") or 0) + float(cut.get("length") or 0))] if cut else []
    used += [(x["t0"], x["t0"] + x["length"]) for x in have]
    clean = proj / "teaser_src.mp4"
    src = clean if clean.exists() else proj / "final.mp4"
    title = fit_title(v["title"] or "")
    lang = cfg.get("language") or "vi"
    cta = languages.text(lang, "teaser_cta")
    made = 0
    while len(have) < want:
        free = lambda it: all(it["start"] + it["dur"] <= a - 1 or it["start"] >= b + 1 for a, b in used)  # noqa: E731
        blocks, cur = [], []
        for it in items:
            if free(it):
                cur.append(it)
            elif cur:
                blocks.append(cur)
                cur = []
        blocks += [cur] if cur else []
        blocks = [b for b in blocks if b[-1]["start"] + b[-1]["dur"] - b[0]["start"] >= lo]
        if not blocks:
            db.log(vid, "Shorts: không còn đoạn nào đủ dài mà chưa cắt.")
            break
        block = max(blocks, key=lambda b: b[-1]["start"] + b[-1]["dur"] - b[0]["start"])
        with llm.channel(cfg):
            got = script.pick_teaser(block, lo, float(secs), title, languages.get(lang)["name"])
        first, last = int(got.get("first", -1)), int(got.get("last", -1))
        if not (0 <= first <= last < len(block)):
            first, last = 0, len(block) - 1
        t0, length = _fit_run(block, first, last, secs, lo)
        hook = re.sub(r"\s+", " ", str(got.get("hook") or "")).strip().strip('"\u201c\u201d')[:70] or title
        k = len(have) + 2
        out = f"short{k}.mp4"
        db.log(vid, f"Cắt Short thứ {k} ({length:.0f} giây từ phút {int(t0 // 60)}:{int(t0 % 60):02d}), hook: \"{hook}\"...")
        _cut_vertical(proj, cfg, src, t0, length, hook, cta, out)
        outro.append(v["channel_id"], proj / out, lambda m: db.log(vid, m))
        desc = f"{cta.rstrip(' »')}: https://youtu.be/{full_id}\n{title}\n\n{_whole_sentences(v['meta'].get('description') or '', 600)}"
        desc = post_words(vid, desc, "shorts")
        sid = youtube.upload(ch["id"], proj / out, f"{hook} #shorts"[:100], desc, v["meta"].get("tags", [])[:10], cfg, publish_at, None, None,
                             lambda m, k=k: db.log(vid, f"Short {k}: {m}"), lambda f: None)
        entry = {"id": sid, "t0": round(t0, 2), "length": round(length, 2), "headline": hook}
        if cfg.get("teaser_comment") is not False:
            try:
                link = f"https://youtu.be/{full_id}"
                own = str(cfg.get("teaser_comment_text") or "").strip()
                text = (own.replace("{link}", link) if "{link}" in own else f"{own} {link}") if own else {"vi": f"Cảm ơn bạn đã xem! Tập đầy đủ ở đây nhé 👉 {link}"}.get(lang, f"{cta.rstrip(' »')}: {link}")
                entry["comment_id"] = youtube.post_comment(ch["id"], sid, text)
            except Exception as e:  # noqa: BLE001 - the Short stands without it
                db.log(vid, f"Short {k}: chưa đăng được bình luận dẫn về tập ({str(e)[:160]}).")
        have.append(entry)
        used.append((t0, t0 + length))
        db.update_video(vid, meta={**db.get_video(vid)["meta"], "shorts_more": have})
        db.log(vid, f"Đã đăng Short thứ {k}: https://youtube.com/shorts/{sid}")
        set_short_cover(vid, ch["id"], sid, t0, length, hook)
        made += 1
    return made


def post_teaser(vid: int, full_id: str, publish_at: str | None) -> None:
    """The Short (cut before, to be watched, or cut now) posted with the full episode's link, at the same time as the
    episode. Raises when the Short could not be made or put up (short_step decides what then)."""
    try:
        v = db.get_video(vid)
        ch = db.get_channel(v["channel_id"])
        cfg = _publish_cfg(ch["config"], v)
        proj = project_dir(vid)
        out = proj / "teaser.mp4"
        title = fit_title(v["title"] or "")
        cta = languages.text(cfg.get("language") or "vi", "teaser_cta")
        info = _teaser_ready(vid) or cut_teaser(vid)
        headline = info["headline"]
        db.log(vid, "Shorts: đã cắt xong, đang tải lên YouTube...")
        desc = f"{cta.rstrip(' »')}: https://youtu.be/{full_id}\n{title}\n\n{_whole_sentences(v['meta'].get('description') or '', 600)}"
        desc = post_words(vid, desc, "shorts")
        tid = youtube.upload(ch["id"], out, f"{headline} #shorts"[:100], desc, v["meta"].get("tags", [])[:10], cfg, publish_at, None, None,
                             lambda m: db.log(vid, f"Shorts: {m}"), lambda f: None)
        db.update_video(vid, meta={**db.get_video(vid)["meta"], "teaser_id": tid})
        db.log(vid, f"Đã đăng Shorts dẫn về tập: https://youtube.com/shorts/{tid}")
        if info.get("t0") is not None and info.get("length"):
            set_short_cover(vid, ch["id"], tid, float(info["t0"]), float(info["length"]), headline)
    except Exception as e:
        db.log(vid, f"Chưa đăng được Shorts từ tập này: {e}")
        raise
    try:
        teaser_comment(vid, log=lambda m: db.log(vid, m))
    except Exception as e:  # noqa: BLE001 - the Short is up; its pinned comment is a nicety
        db.log(vid, f"Shorts: chưa ghim được bình luận ({str(e)[:160]}).")


def _script(c: str) -> str:
    o = ord(c)
    return "hira" if 0x3040 <= o <= 0x309F else "kata" if 0x30A0 <= o <= 0x30FF else "latin" if c.isascii() else "kanji"


def _cjk_lines(text: str, n: int) -> list[str]:
    """Japanese or Chinese text in n lines as even as can be: a number or a Latin word is never cut, a closing mark
    (、。？」) stays with what it closes, an opening one (「) with what it opens; a cut after a mark is preferred."""
    import itertools

    toks: list[str] = []
    for c in text:
        if toks and ((c.isascii() and c.isalnum() and toks[-1][-1].isascii() and toks[-1][-1].isalnum())
                     or c in "、。，！？!?」』）)・ー" or toks[-1][-1] in "「『（("):
            toks[-1] += c
        else:
            toks.append(c)
    best, score = [text], None
    for m in range(max(1, min(n, len(toks)) - 1), min(n, len(toks)) + 1):   # one line fewer when the marks give it
        for cuts in itertools.combinations(range(1, len(toks)), m - 1):
            parts = ["".join(toks[a:b]) for a, b in zip((0, *cuts), (*cuts, len(toks)))]
            # a cut inside a phrase may break a word: cheaper where the script changes (kanji / kana / digits), where
            # words mostly meet, than between two letters of one script
            blind = sum(0 if x[-1] in "、。，！？」』）" else 1 if _script(x[-1]) != _script(y[0]) else 4 for x, y in zip(parts, parts[1:]))
            sc = max(len(x) for x in parts) + 1.5 * blind
            if score is None or sc < score:
                best, score = parts, sc
    return best


def short_cover(vid: int, t0: float, length: float, headline: str, out: Path) -> Path | None:
    """A Short's own cover (9:16): the longest scene picture inside its stretch with its headline over it. Owner
    2026-12-20: a Short has a thumbnail too - not seen in the swipe feed, but on the channel's Shorts tab, in search and
    on the home grid, where viewers choose; YouTube otherwise takes any frame (subtitles and all)."""
    proj = project_dir(vid)
    try:
        spans = json.loads((proj / "scenes_at.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    t1 = t0 + length
    best, most = None, 0.0
    for i, sp in enumerate(spans):
        a, d = float(sp[0]), float(sp[1])
        inside = max(0.0, min(a + d, t1) - max(a, t0))
        pic = proj / "images" / f"{i:03d}.png"
        if inside > most and pic.exists() and not pic.with_suffix(".review").exists():
            best, most = pic, inside
    if not best:
        return None
    from PIL import Image, ImageFilter, ImageOps

    cfg = db.get_channel(db.get_video(vid)["channel_id"])["config"]
    words = str(headline).split()
    wide = sum(ord(c) > 0x2E80 for c in headline) > len(headline) / 3   # Japanese, Chinese: no spaces, letters twice as wide
    size = len(headline) * (2 if wide else 1)
    n = 1 if size <= 12 else 2 if size <= 26 else 3   # (compose draws three lines at most)
    if wide:   # the lines as even as they can be, cut between letters
        lines = _cjk_lines(headline.replace(" ", ""), n)
    else:
        target, lines = size / n, [""]
        for w in words:   # n lines of about equal length (the font is sized by the longest)
            if lines[-1] and len(lines[-1]) + len(w) / 2 > target and len(lines) < n:
                lines.append(w)
            else:
                lines[-1] = (lines[-1] + " " + w).strip()
    # the whole picture across the frame, below the words, on a blurred copy of itself (a 16:9 picture cut to 9:16
    # loses its sides: half a face)
    pic = Image.open(best).convert("RGB")
    bg = ImageOps.fit(pic, (720, 1280), Image.LANCZOS).filter(ImageFilter.GaussianBlur(26)).point(lambda x: int(x * 0.55))
    fg = ImageOps.fit(pic, (720, 540), Image.LANCZOS)   # (a little of a wide picture's sides goes, the middle stays)
    bg.paste(fg, (0, 1280 - 140 - fg.height))
    base = out.with_name(out.stem + ".base.png")
    bg.save(base)
    try:
        thumbnail.compose(base, out, lines, "", cfg.get("language") or "vi", "short", thumbnail.accent_from(best),
                          font=str(cfg.get("thumb_font") or ""))
    except Exception:  # noqa: BLE001 - the Short keeps YouTube's frame
        return None
    finally:
        base.unlink(missing_ok=True)
    return out if out.exists() else None


def set_short_cover(vid: int, cid: int, sid: str, t0: float, length: float, headline: str) -> None:
    """Draw the Short's cover and set it once YouTube has processed the Short (not before: it is then not applied).
    In the background: the Short is up either way."""
    def go():
        out = project_dir(vid) / f"cover_{sid}.jpg"
        if not short_cover(vid, t0, length, headline, out):
            return
        for _ in range(60):   # processing (every 30 s), or YouTube's limit on thumbnails (429: every 30 min, a few hours)
            try:
                st = youtube._service(cid).videos().list(part="status", id=sid).execute()["items"][0]["status"]
                if st.get("uploadStatus") == "processed":
                    youtube.set_thumbnail(cid, sid, out)
                    db.log(vid, f"Đã đặt ảnh bìa cho Short {sid}.")
                    return
                if st.get("uploadStatus") in ("failed", "rejected", "deleted"):
                    return
            except Exception as e:  # noqa: BLE001
                if "429" in str(e) or "too many thumbnails" in str(e).lower() or "quota" in str(e).lower():
                    # (and the day's quota: #142's Shorts kept YouTube's frame, 403 quotaExceeded, 2026-12-21)
                    db.log(vid, f"YouTube tạm giới hạn đặt ảnh bìa: Short {sid} thử lại sau 30 phút.")
                    time.sleep(1800)
                    continue
                db.log(vid, f"Chưa đặt được ảnh bìa cho Short {sid} ({str(e)[:160]}).")
                return
            time.sleep(30)

    threading.Thread(target=go, daemon=True).start()


def _director_pick(ch: dict, vid: int, v: dict, existing: list[str], log) -> None:
    """A video queued without a topic takes the director's first proposal not already made or queued, with his
    reasons and his view of the earlier videos (what kept viewers, what lost them, the comments, the series so far) in
    its notes for the writer. Owner 2026-12-20: "mỗi lần làm video mới thì đạo diễn nắm được nên làm gì" - before,
    only a video made from the page's proposal had it; one queued on its own got the earlier titles alone. The topic
    is left to the research step's own choice when the director has nothing (no AI, a failure)."""
    from . import topic_director

    if ch["config"].get("content_type") in ("book", "vietsub", "audiostory"):
        return
    try:
        got = topic_director.propose(ch)
    except Exception as e:  # noqa: BLE001 - the research step chooses alone
        log(f"Đạo diễn chưa đề xuất được ({str(e)[:160]}): AI tự chọn chủ đề.")
        return
    taken = {" ".join(str(t).lower().split()) for t in existing}
    pick = next((p for p in got.get("proposals") or [] if " ".join(p["topic"].lower().split()) not in taken), None)
    if not pick:
        return
    advice = " ".join(x for x in [got.get("assessment") or "",
                                  ("Giữ: " + "; ".join(got.get("keep") or [])) if got.get("keep") else "",
                                  ("Đổi: " + "; ".join(got.get("change") or [])) if got.get("change") else ""] if x)
    notes = "\n".join(x for x in (v.get("notes") or "", topic_director.note_for(pick["why"], advice)) if x.strip())
    v["topic"], v["notes"] = pick["topic"], notes
    db.update_video(vid, topic=pick["topic"], notes=notes)
    log(f"Đạo diễn chọn chủ đề: {pick['topic']} ({pick['why'][:200]})")


def pillar_playlist_name(ch: dict, pillar: str) -> str:
    """The playlist of a content pillar: a short name in the channel's language, chosen once per pillar and kept
    (data/channels/<cid>/playlists.json). Owner 2026-12-20: series and playlists keep viewers watching one video after
    another, which YouTube rewards; the hub used to file videos by pillar and nothing did since it was taken down."""
    from .pipeline import script

    f = config.DATA / "channels" / str(ch["id"]) / "playlists.json"
    try:
        names = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        names = {}
    key = " ".join(str(pillar).split())[:300]
    if names.get(key):
        return names[key]
    lang = languages.get(ch["config"].get("language") or "vi")["name"]
    got = script._ask("You name YouTube playlists.",
                      f"Channel: {ch['name']}\nContent pillar: {key}\nPlaylists already: {', '.join(names.values()) or '(none)'}\n\n"
                      f"Name the playlist for the videos of this pillar, in {lang}: 2 to 5 words a viewer would click, "
                      "plain and specific, different from the other playlists, no channel name, no emoji, no quotes.",
                      {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"], "additionalProperties": False},
                      max_tokens=300)
    name = " ".join(str(got.get("name") or "").strip().strip('"\'').split())[:80]
    if name:
        names[key] = name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(names, ensure_ascii=False, indent=1), encoding="utf-8")
    return name


def pillar_playlist_add(ch: dict, vid: int, yid: str, pillar: str) -> None:
    try:
        name = pillar_playlist_name(ch, pillar)
        if name:
            youtube.add_to_named_playlist(ch["id"], yid, name)
            db.log(vid, f"Đã thêm vào danh sách phát: {name}")
    except Exception as e:  # noqa: BLE001 - the video is up; the playlist is said, not fatal
        db.log(vid, f"Chưa thêm được vào danh sách phát ({str(e)[:160]}).")


def _drop_old_uploads(vid: int, new_youtube_id: str) -> None:
    """After a re-upload the owner asked to replace: delete the earlier copies - only now that the new one is
    up, and only the ones this video itself was published as. What could not be deleted stays listed."""
    v = db.get_video(vid)
    meta = dict(v["meta"])
    meta.pop("was", None)
    if _keep_old_facebook(meta) | (not meta.pop("delete_old", False)):
        db.update_video(vid, meta=meta)
        if not v["meta"].get("delete_old"):
            return
    cid, left_yt, left_fb = v["channel_id"], [], []
    for old in meta.get("youtube_before") or []:
        if not old or old == new_youtube_id:
            continue
        try:
            youtube.delete(cid, old)
            db.log(vid, f"Đã xoá bản cũ trên YouTube ({old}).")
        except Exception as e:  # noqa: BLE001
            left_yt.append(old)
            db.log(vid, f"Chưa xoá được bản cũ trên YouTube ({old}): {e}")
    posted_fb = bool((meta.get("fb") or {}).get("video_id"))
    for old in meta.get("fb_before") or []:
        if not posted_fb:  # the new copy did not reach the Page: the old one is all there is, keep it
            left_fb.append(old)
            continue
        try:
            facebook.delete(cid, str(old.get("video_id")))
            db.log(vid, f"Đã xoá bản cũ trên Facebook ({old.get('video_id')}).")
        except Exception as e:  # noqa: BLE001
            left_fb.append(old)
            db.log(vid, f"Chưa xoá được bản cũ trên Facebook ({old.get('video_id')}): {e}")
    meta["youtube_before"], meta["fb_before"] = left_yt, left_fb
    db.update_video(vid, meta=meta)
    if left_yt or left_fb:
        db.notify(vid, "error", f"Đã đăng lại nhưng chưa xoá được bản cũ: {v['title']}")


def _keep_old_facebook(meta: dict) -> bool:
    """No new post reached the Page: the last earlier one is still this video's post (comments, numbers)."""
    if (meta.get("fb") or {}).get("video_id") or not meta.get("fb_before"):
        return False
    meta["fb"] = meta["fb_before"][-1]
    meta["fb_before"] = meta["fb_before"][:-1]
    return True


def _is_short_itself(video: Path) -> bool:
    """A vertical video of 3 minutes or less is a Short on YouTube already: a teaser Short of it would be the same clip
    twice on the Shorts shelf (Sử Vui #80, a 56 s Douyin clip, got one)."""
    try:
        w, h, dur = vietsub.probe(video)
        return h > w and dur <= 180
    except Exception:  # noqa: BLE001 - unreadable: keep the channel's setting
        return False


def publish_facebook(vid: int, publish_at: str | None = None) -> None:
    """Post the finished video to the channel's Facebook Page. A failure here never undoes the YouTube
    upload: it is logged and the owner can press the button again."""
    v = db.get_video(vid)
    ch = db.get_channel(v["channel_id"])
    proj = project_dir(vid)
    if (v["meta"].get("fb") or {}).get("video_id"):
        return
    try:
        db.log(vid, "Đăng lên Trang Facebook...")
        film, track = proj / "final.mp4", ""
        try:   # the channel's Facebook-only music (Meta Sound Collection) under the voice, instead of YouTube's bed
            from .pipeline import dub

            film, track = dub.fb_cut(film, proj, ch["config"], f"{v['title']}\n{v['meta'].get('description') or ''}", vid, lambda m: db.log(vid, m))
        except Exception as e:  # noqa: BLE001 - the video goes up with the YouTube sound rather than not at all
            db.log(vid, f"Chưa làm được bản nhạc Facebook ({str(e)[:160]}): đăng với nhạc như YouTube.")
        w, h, dur = vietsub.probe(film)
        if h > w and dur <= 90 and not publish_at:   # a vertical clip (Douyin, Shorts): a Reel, where the Page's short videos are watched
            got = facebook.upload_reel(ch["id"], _going_up(vid, film, 90), post_words(vid, f"{v['title']}\n\n{full_description(v['meta'])}", "reels"), lambda m: db.log(vid, m))
        else:
            got = facebook.upload(ch["id"], _going_up(vid, film), v["title"], post_words(vid, full_description(v["meta"]), "facebook"), proj / "thumbnail.jpg", publish_at, lambda m: db.log(vid, m))
        if track:
            got = {**got, "music": track}
        meta = {k: val for k, val in db.get_video(vid)["meta"].items() if k not in ("fb_error", "fb_tries")}
        db.update_video(vid, meta={**meta, "fb": got})
        db.log(vid, f"Đã đăng lên Facebook: {got['url']}")
        db.notify(vid, "published", f"Đã đăng lên Facebook: {v['title']}")
    except Exception as e:  # noqa: BLE001
        from .pipeline import fb_guard

        # the guard's refusal, raised as it is or inside a FacebookError (the Graph call): both carry `until`
        until = float(getattr(e, "until", 0) or 0) if isinstance(e, fb_guard.Refused) or getattr(e, "code", None) == -1 else 0.0
        if until > time.time():   # the app's own daily limit for the Page: not a fault, it goes up by itself then
            when = time.strftime("%H:%M %d/%m", time.localtime(until))
            db.log(vid, f"Facebook: {str(e).removeprefix('Chưa làm: ')} Video sẽ tự đăng lên Trang lúc {when}.")
            db.update_video(vid, meta={**db.get_video(vid)["meta"], "fb_later": until, "fb_later_at": publish_at, "fb_error": f"Chờ đến {when} sẽ tự đăng"})
            db.notify(vid, "info", f"Facebook đủ lượt hôm nay, {when} tự đăng: {v['title']}")
            return
        meta = db.get_video(vid)["meta"]
        tries = int(meta.get("fb_tries") or 0) + 1
        if fb_transient(e) and tries <= FB_RETRIES:   # Facebook's own hiccup ("Please try again", mã 1/2): tried again later
            due = time.time() + FB_RETRY_GAP
            when = time.strftime("%H:%M", time.localtime(due))
            db.log(vid, f"Đăng Facebook lỗi tạm thời ({e}); lần thử {tries}/{FB_RETRIES}: app tự đăng lại lúc {when}.")
            db.update_video(vid, meta={**meta, "fb_tries": tries, "fb_later": due, "fb_later_at": publish_at, "fb_error": f"Facebook lỗi tạm thời, {when} tự thử lại"})
            return
        db.log(vid, f"Đăng Facebook lỗi: {e}")
        db.update_video(vid, meta={**meta, "fb_error": str(e)[:300]})
        db.notify(vid, "error", f"Đăng Facebook lỗi: {v['title']}")


FB_RETRIES, FB_RETRY_GAP = 3, 20 * 60


def fb_transient(e: Exception) -> bool:
    """A Facebook failure worth trying again by itself: its own "try again" (codes 1, 2, 4, 17, 341, 6000-range upload
    errors), a server error or a dropped connection - not a refused token, a missing right or a rejected video."""
    t = str(e).lower()
    if any(w in t for w in ("token", "permission", "quyền", "policy", "copyright", "bản quyền", "spam", "blocked", "đủ lượt")):
        return False
    return bool(re.search(r"try again|thử lại|temporar|timed? ?out|timeout|connection|reset by peer|\b5\d\d\b|mã (1|2|4|17|341|6\d{3})\b|code[\s\":]+(1|2|4|17|341|6\d{3})\b", t))


def retry_facebook() -> int:
    """Videos held back by the app's Facebook limit (fb_later): posted once their time has come."""
    n = 0
    for v in db.list_videos():
        m = v["meta"]
        due = float(m.get("fb_later") or 0)
        if not due or due > time.time() or (m.get("fb") or {}).get("video_id") or v["status"] not in ("published", "scheduled", "review"):
            continue
        db.update_video(v["id"], meta={k: x for k, x in m.items() if k not in ("fb_later", "fb_later_at")})
        publish_facebook(v["id"], m.get("fb_later_at"))
        n += 1
    return n


def refresh_facebook(cid: int) -> int:
    """Views, likes and comments of the channel's videos on its Page; also finds a post id that was not known yet."""
    count = 0
    for v in db.list_videos(cid):
        fb = v["meta"].get("fb") or {}
        if not fb.get("video_id"):
            continue
        fb = {**fb, "stats": {**facebook.stats(cid, fb["video_id"]), "at": time.time()}}
        if not fb.get("post_id"):
            fb.update(facebook.locate(cid, fb["video_id"]))
        db.update_video(v["id"], meta={**db.get_video(v["id"])["meta"], "fb": fb})
        count += 1
    return count


# ------------------------------------------------------------------ the weekly compilation
# On the channel's compile day, the latest episodes posted since the last compilation (made on this machine, their
# final.mp4 still here) are joined into one long video, with chapters in its description, the first episode's
# thumbnail, and posted at the channel's compile time. Kept in data/compilations.json: one per channel per week.
def _compile_file() -> Path:
    return config.DATA / "compilations.json"


def compile_week(ch: dict, log=print) -> str | None:
    import json as _json
    from .proc import run

    cfg = ch["config"]
    n = max(2, min(10, int(cfg.get("compile_count") or 5)))
    try:
        done = _json.loads(_compile_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        done = {}
    mine = done.get(str(ch["id"])) or {}
    since = float(mine.get("at") or 0)
    eps = [v for v in db.list_videos(ch["id"]) if v["status"] in ("published", "scheduled") and v.get("youtube_id") and not v["meta"].get("compilation")
           and float(v["meta"].get("published_at") or 0) > since and (project_dir(v["id"]) / "final.mp4").exists()]
    eps = sorted(eps, key=lambda v: float(v["meta"].get("published_at") or 0))[-n:]
    if len(eps) < 2:
        log(f"Bản gộp {ch['name']}: chưa đủ tập mới (cần ít nhất 2 tập đăng sau bản gộp trước).")
        return None
    out_dir = config.DATA / "compilations" / str(ch["id"])
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d")
    lst, out = out_dir / f"{stamp}.txt", out_dir / f"{stamp}.mp4"
    lst.write_text("".join(f"file '{str(project_dir(v['id']) / 'final.mp4').replace(chr(92), '/')}'\n" for v in eps), encoding="utf-8", newline="\n")
    log(f"Bản gộp {ch['name']}: ghép {len(eps)} tập...")
    run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)])
    # chapters: where each episode starts
    t, chapters = 0.0, []
    for v in eps:
        chapters.append(f"{int(t // 3600):02d}:{int(t % 3600 // 60):02d}:{int(t % 60):02d} {v['title']}" if t >= 3600 else f"{int(t // 60):02d}:{int(t % 60):02d} {v['title']}")
        try:
            t += float(run([config.find_tool("ffprobe") or "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(project_dir(v["id"]) / "final.mp4")]).strip() or 0)
        except Exception:  # noqa: BLE001 - a chapter list a little off is better than none
            t += 480
    mins = int(t // 60)
    lang = cfg.get("language") or "vi"
    first = eps[0]["title"] if len(eps[0]["title"]) <= 50 else eps[0]["title"][:50].rstrip() + "…"
    title = languages.text(lang, "compile_title", n=len(eps), title=first, mins=mins)
    desc = (languages.text(lang, "compile_desc") + "\n\n" + "\n".join(chapters)
            + "\n\n" + "\n".join(f"{v['title']}: https://youtu.be/{v['youtube_id']}" for v in eps))
    publish_at = next_slot(ch["id"], cfg.get("compile_time") or cfg.get("publish_time") or "20:00", cfg.get("compile_day") or "")
    thumb = project_dir(eps[0]["id"]) / "thumbnail.jpg"
    yid = youtube.upload(ch["id"], out, title[:100], desc[:4900], (eps[0]["meta"].get("tags") or [])[:15], cfg, publish_at, thumb if thumb.exists() else None, None, log, lambda f: None)
    done[str(ch["id"])] = {"at": time.time(), "week": dt.date.today().isocalendar()[:2], "youtube_id": yid, "episodes": [v["id"] for v in eps], "publish_at": publish_at}
    try:   # into the channel's "Trọn bộ" playlist (made the first time), when the channel files its videos in playlists
        youtube.add_to_named_playlist(ch["id"], yid, languages.text(lang, "compile_playlist"))
    except Exception as e:  # noqa: BLE001
        log(f"Bản gộp chưa vào danh sách phát: {e}")
    _compile_file().write_text(_json.dumps(done), encoding="utf-8")
    try:
        out.unlink()  # the episodes stay; the joined copy is on YouTube now
    except OSError:
        pass
    log(f"Đã đăng bản gộp {ch['name']}: https://youtu.be/{yid} ({'hẹn ' + publish_at if publish_at else 'ngay'})")
    db.notify(eps[-1]["id"], "published", f"Bản gộp {len(eps)} tập: {title[:80]}")
    return yid


# ------------------------------------------------------------------ 'Chuyện bạn kể'
# On the channel's chosen weekday: the comments under its latest videos are read, the AI picks the one memory that makes
# the best episode (a real, vivid story, nothing private or hurtful), and a video is queued from it, crediting the viewer
# by their display name. A memory is used once (data/viewer_stories.json). The viewer is thanked under their comment when
# the channel answers comments by itself.
_STORY_PICK = {
    "type": "object",
    "properties": {"pick": {"type": "string"}, "why": {"type": "string"}, "topic": {"type": "string"}, "notes": {"type": "string"}, "thanks": {"type": "string"}},
    "required": ["pick", "why", "topic", "notes", "thanks"], "additionalProperties": False,
}


def viewer_story(ch: dict, log=print) -> int | None:
    import json as _json
    from . import comments, llm

    cfg = ch["config"]
    f = config.DATA / "viewer_stories.json"
    try:
        used = _json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        used = {}
    seen = set(used.get(str(ch["id"]), {}).get("ids") or [])
    vids = sorted([v for v in db.list_videos(ch["id"]) if v.get("youtube_id") and v["status"] in ("published", "scheduled")], key=lambda v: v["id"])[-15:]
    cands = []
    for v in vids:
        try:
            for t in youtube.comment_threads(ch["id"], v["youtube_id"], limit=100):
                text = str(t.get("text") or "").strip()
                if t.get("own") or t["id"] in seen or len(text) < 150:
                    continue
                cands.append({"id": t["id"], "author": str(t.get("author_name") or t.get("name") or t.get("author") or "")[:60], "text": text[:1500], "under": v["title"], "vid": v["id"]})
        except Exception as e:  # noqa: BLE001 - one video's comments failing does not stop the rest
            log(f"Chuyện bạn kể: chưa đọc được bình luận ({e})")
    if not cands:
        log(f"Chuyện bạn kể {ch['name']}: chưa có bình luận kể chuyện nào đủ dài (từ 150 ký tự).")
        return None
    name = cfg.get("viewer_story_name") or "Chuyện bạn kể"
    out = llm.ask(
        "You run a storytelling channel. From viewers' comments, pick the ONE that is a real personal memory and would make the best episode "
        "for this channel: vivid, warm, fits the channel's world. Never pick one with private details (full names of others, addresses, phone "
        "numbers), hate, or anything that could hurt someone; if none fits, `pick` is \"\". `topic`: the episode's subject in the channel's "
        f"language, starting with '{name}: '. `notes`: instructions for the script writer, in Vietnamese: retell this memory faithfully in the "
        "channel's style, keep its key details, change nothing that makes it someone else's story, and at the start and the end thank the viewer "
        "by their display name as the one who sent it. `thanks`: a short reply to post under their comment, in their language, saying their "
        "memory became this week's episode.",
        "Channel: " + ch["name"] + chr(10) + "Niche: " + str(cfg.get("niche") or "") + chr(10) + "Comments (JSON):" + chr(10) + _json.dumps(cands[:60], ensure_ascii=False),
        _STORY_PICK, role="writer", max_tokens=3000)
    pick = next((c for c in cands if c["id"] == out.get("pick")), None)
    if not pick:
        log(f"Chuyện bạn kể {ch['name']}: AI không thấy bình luận nào hợp ({out.get('why', '')[:200]}).")
        return None
    notes = f"{out.get('notes', '')}{chr(10)}Người gửi: {pick['author']}. Ký ức gốc (giữ đúng tinh thần):{chr(10)}{pick['text']}"
    vid = db.create_video(ch["id"], str(out.get("topic") or f"{name}: {pick['under']}")[:200], notes[:4000])
    enqueue(vid)
    used.setdefault(str(ch["id"]), {"ids": []})["ids"] = list(seen | {pick["id"]})[-500:]
    used[str(ch["id"])]["week"] = list(dt.date.today().isocalendar()[:2])
    f.write_text(_json.dumps(used), encoding="utf-8")
    log(f"Chuyện bạn kể {ch['name']}: đã xếp tập từ ký ức của {pick['author']} (video {vid}).")
    db.notify(vid, "published", f"{name}: tập mới từ ký ức của {pick['author']}")
    if (cfg.get("auto_reply") or "off") == "auto" and out.get("thanks"):
        try:
            comments._post(ch["id"], pick["id"], str(out["thanks"])[:500])
        except Exception as e:  # noqa: BLE001
            log(f"Chuyện bạn kể: chưa gửi được lời cảm ơn ({e})")
    return vid


def _compile_loop() -> None:
    """Once an hour: the channels whose compile day is today, and that have no compilation this week yet."""
    import json as _json

    time.sleep(300)
    while True:
        try:
            from . import cloud

            if not cloud.gate():
                try:
                    done = _json.loads(_compile_file().read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    done = {}
                week = list(dt.date.today().isocalendar()[:2])
                for ch in db.list_channels():
                    cfg = ch["config"]
                    if cfg.get("handed_over") or not cfg.get("compile_day") or cfg.get("format") == "short":
                        continue
                    if dt.date.today().weekday() not in posting_days(cfg["compile_day"]) or list((done.get(str(ch["id"])) or {}).get("week") or []) == week:
                        continue
                    if working():   # after the video in hand
                        break
                    try:
                        compile_week(ch, lambda m: print(m))
                    except Exception as e:  # noqa: BLE001
                        print(f"Bản gộp {ch['name']} lỗi: {e}")
                    done = {**done, str(ch["id"]): {**(done.get(str(ch["id"])) or {}), "week": week}}   # tried this week: not again every hour
                    _compile_file().write_text(_json.dumps(done), encoding="utf-8")
                _viewer_stories_due(week)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(3600)


def _viewer_stories_due(week: list) -> None:
    import json as _json

    try:
        used = _json.loads((config.DATA / "viewer_stories.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        used = {}
    for ch in db.list_channels():
        cfg = ch["config"]
        if cfg.get("handed_over") or not cfg.get("viewer_story_day") or dt.date.today().weekday() not in posting_days(cfg["viewer_story_day"]):
            continue
        if list((used.get(str(ch["id"])) or {}).get("week") or []) == week:
            continue
        try:
            viewer_story(ch, lambda m: print(m))
        except Exception as e:  # noqa: BLE001
            print(f"Chuyện bạn kể {ch['name']} lỗi: {e}")
        used = {**used, str(ch["id"]): {**(used.get(str(ch["id"])) or {}), "week": week}}   # tried this week
        (config.DATA / "viewer_stories.json").write_text(_json.dumps(used), encoding="utf-8")


def _facebook_loop() -> None:
    """Keep the Facebook numbers of recent videos fresh (the automatic boost decides on them)."""
    time.sleep(100)
    while True:
        try:
            from . import cloud

            if cloud.gate():
                time.sleep(120)
                continue
            try:
                retry_quota_uploads()   # uploads stopped by YouTube's daily allowance (or a passing error): again
            except Exception:  # noqa: BLE001
                pass
            try:
                retry_shorts()   # Shorts that failed: again when due
            except Exception:  # noqa: BLE001
                pass
            try:
                retry_facebook()   # Facebook posts held back by the Page's daily limit: up when it frees
            except Exception:  # noqa: BLE001
                pass
            for ch in db.list_channels():
                if ch["config"].get("handed_over") or not facebook.info(ch["id"])["connected"]:
                    continue
                recent = [v for v in db.list_videos(ch["id"]) if (v["meta"].get("fb") or {}).get("video_id") and time.time() - float(v["meta"]["fb"].get("at") or 0) < 14 * 86400]
                if recent and time.time() - max(float((v["meta"]["fb"].get("stats") or {}).get("at") or 0) for v in recent) > 2 * 3600:
                    refresh_facebook(ch["id"])
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1200)


def _loop() -> None:
    try:   # a picture batch stopped while being prepared (a restart) is prepared again
        picbatch.resume()
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    while True:
        try:
            _work_once()
        except Exception:  # the only worker must survive anything, or every video would sit in the queue forever
            traceback.print_exc()
            time.sleep(5)


# When the AI account runs out of quota the queue waits instead of failing video after video.
_pause = {"until": 0.0, "reason": ""}
HOLD = config.DATA / "queue_hold.json"   # a pause by hand, kept over a restart (hold / resume_now)
UPDATE_HOLD = "Đang cập nhật chương trình"   # the update's own pause (updater.install): never carried over a restart


def _kept_hold() -> None:
    try:
        if not HOLD.exists():
            return
        reason = json.loads(HOLD.read_text(encoding="utf-8")).get("reason") or "Bạn đã tạm dừng hàng đợi."
        if reason.startswith(UPDATE_HOLD):   # written by a build before the fix: the update is over, the queue goes on
            HOLD.unlink(missing_ok=True)
            return
        _pause.update(until=time.time() + 10 * 365 * 86400, reason=reason, known=False, manual=True, quota=False)
    except (OSError, ValueError):
        pass


_kept_hold()


def pause_state() -> dict:
    if _pause.get("gate"):  # paused because the server did not accept this machine: over as soon as it does
        from . import cloud

        if not cloud.gate():
            return {"until": 0.0, "reason": ""}
    return dict(_pause) if _pause["until"] > time.time() else {"until": 0.0, "reason": ""}


def resume_now() -> None:
    llm._out.clear()  # try the chosen AI again
    _pause.update(until=0.0, reason="", manual=False, known=False)
    HOLD.unlink(missing_ok=True)
    _wake.set()


STAGE_NAMES = {"script": "viết kịch bản", "voice": "đọc giọng", "refs": "ảnh tham khảo", "images": "vẽ ảnh", "sheets": "duyệt ảnh mẫu", "thumbnail": "làm thumbnail",
               "sfx": "tiếng động", "sound": "nhạc nền", "render": "dựng video", "check": "kiểm tra file video", "download": "tải video gốc", "transcribe": "nghe lời thoại", "translate": "dịch phụ đề", "burn": "ghép phụ đề"}


def _where(vid: int) -> str:
    """Where the work stopped, for the pause notice: which video, which step, how far."""
    v = db.get_video(vid) or {}
    waiting = len([x for x in db.list_videos() if x["status"] == "queued"])
    name = (v.get("title") or v.get("topic") or f"video #{vid}")[:60]
    step = STAGE_NAMES.get(v.get("stage") or "", v.get("stage") or "bắt đầu")
    return f"Dừng ở video \"{name}\", bước {step} ({round(float(v.get('progress') or 0) * 100)}%)" + (f"; còn {waiting} video khác đang chờ." if waiting else ".")


# "Tắt máy khi xong video": once every video this session took is made and uploaded, the queue is empty and no GPU is
# rented any more, Windows is told to turn the PC off in SHUTDOWN_DELAY seconds (a notice says so; /api/shutdown/cancel
# or turning the switch off stops it). Never at start with nothing done: a PC that starts with Windows does not turn
# itself off again at once.
SHUTDOWN_DELAY = 120
_off = {"took": 0, "at": 0.0, "fired": False}


def _shutdown_due() -> str:
    """Why the PC may turn off now ("" when not)."""
    if not config.get("shutdown_when_done") or not _off["took"] or _off["fired"] or _worker["vid"] or _tails:
        return ""
    if any(v["status"] in ("queued", "running", "uploading") for v in db.list_videos()):
        return ""
    if config.rented():
        from . import rent

        if rent._s["pod"]:
            return ""   # the rented machine is given back first (idle_check)
    return f"xong {_off['took']} video, không còn việc"


def _shutdown_check() -> None:
    why = _shutdown_due()
    if not why:
        return
    _off.update(fired=True, at=time.time() + SHUTDOWN_DELAY)
    msg = f"Tắt máy khi xong video: {why}. Máy tắt sau {SHUTDOWN_DELAY // 60} phút (bấm Huỷ tắt máy để giữ máy chạy)."
    print(f"[shutdown] {msg}")
    try:
        db.notify(None, "info", msg)
    except Exception:  # noqa: BLE001
        pass
    if config.IS_WINDOWS:
        import subprocess

        try:
            subprocess.run(["shutdown", "/s", "/t", str(SHUTDOWN_DELAY), "/c", "Video Factory: xong video, máy sẽ tắt."],
                           check=False, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            print(f"[shutdown] {e}")


def shutdown_state() -> dict:
    return {"on": bool(config.get("shutdown_when_done")), "took": _off["took"], "pending": _off["fired"] and _off["at"] > time.time(),
            "at": _off["at"] if _off["fired"] else 0.0}


def shutdown_cancel() -> bool:
    """Stop a shutdown on its way; the next one waits for another video to be made."""
    was = _off["fired"] and _off["at"] > time.time()
    if _off["fired"] and config.IS_WINDOWS:
        import subprocess

        try:
            subprocess.run(["shutdown", "/a"], check=False, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError:
            pass
    _off.update(took=0, at=0.0, fired=False)
    return was


def _work_once() -> None:
    from . import cloud

    if config.rented():   # "GPU thuê": the rented machine is given back when no video wants it (also while paused)
        _rent_idle()
    _shutdown_check()
    try:
        picbatch.recheck()   # a batch's missing video failed or was cancelled: the others are not held for it
    except Exception:  # noqa: BLE001 - the queue goes on
        traceback.print_exc()
    if _batch_turn():   # a picture batch draws its videos side by side, taking the machine in turns
        return
    # a video still in its GPU steps, or two at once already (one finishing its render, one waiting for the render): wait
    # (a render on another machine holds nothing here: 2026-12-20 JP's pictures waited behind two 4090 renders)
    if _worker["vid"] or len([x for x in _tails if not picbatch.drawing_now(x) and x not in _on_peer]) >= 2:
        _wake.wait(timeout=3)
        _wake.clear()
        return
    why = cloud.gate()  # a locked worker makes videos only while the server accepts it
    if why:
        _pause.update(until=time.time() + 120, reason=why, known=False, manual=False, gate=True)
    elif _pause.get("gate"):
        _pause.update(until=0.0, reason="", gate=False)
    # waiting for the AI's allowance, and the AI has been given another sign-in meanwhile: no reason to wait on
    if _pause["until"] > time.time() and _pause.get("quota") and llm.signin_changed():
        _pause.update(until=0.0, reason="", quota=False)
    if _pause["until"] > time.time():
        _wake.wait(timeout=5)
        _wake.clear()
        return
    if config.rented():   # "GPU thuê": scripts first, then the GPU is rented; given back when no video wants it
        if _rent_turn():
            return
    elif not _tails and _lent_now():   # lent to another of the owner's machines (peers.grant, by the hour): nothing of its own, no update
        _wake.wait(timeout=10)
        _wake.clear()
        return
    try:  # a new build is installed between two videos, like a job of its own (updater.between_jobs) - never under a render
        from . import updater

        if not _tails and updater.between_jobs():
            _wake.wait(timeout=5)
            _wake.clear()
            return
    except Exception:  # noqa: BLE001 - the updater must never stop the queue
        traceback.print_exc()
    if _turn_held():   # a video stopped a moment ago keeps its turn until it is run again (or the hold ends)
        _wake.wait(timeout=3)
        _wake.clear()
        return
    v = db.next_queued()
    if not v:
        from . import hub

        try:
            if hub.claim_next():  # nothing of its own to do: take a video the server has for a channel this machine may run
                return
        except Exception:  # noqa: BLE001 - the server's queue is a bonus; the local one must keep running
            traceback.print_exc()
        # a video approved "for later" runs once the server has nothing else for this machine (or it is not linked)
        try:
            free = hub.server_empty() or not cloud.status().get("connected")
        except Exception:  # noqa: BLE001
            free = True
        v = db.next_queued(later=True) if free else None
        if not v:
            _wake.wait(timeout=3)
            _wake.clear()
            return
    vid = v["id"]
    lic = license.status()
    if not lic["valid"]:  # expired or tampered licence: do not process, and do not spin on the queue
        db.update_video(vid, status="error", error=lic["reason"] + " Liên hệ người cung cấp để gia hạn.")
        time.sleep(5)
        return
    if config.rented() and not pictures_only(v) and not _rent_ready(v):
        return
    if _to_writer(v):
        return   # its script is written beside; the line stays free for a video with machine work
    _off["took"] += 1
    # the video runs in its own thread: once past its GPU steps (gpu_done) the loop takes the next one meanwhile
    with _take_lock:   # the made-ahead thread may have taken it a moment ago: one video, one thread
        cur = db.get_video(vid) or {}
        if cur.get("status") != "queued" or _ahead["vid"] == vid:
            return
        _worker.update(ident=0, vid=vid)
        meta = dict(cur.get("meta") or {})
        if meta.pop("ahead", None):   # taken by the GPU line now: under way like any other (first again after a restart)
            db.update_video(vid, status="running", error="", meta=meta)
        else:
            db.update_video(vid, status="running", error="")
    started = threading.Event()
    threading.Thread(target=_run_job, args=(vid, v, started), daemon=True, name=f"video-{vid}").start()
    started.wait(timeout=10)


def _to_writer(v: dict) -> bool:
    """A video the queue takes that has no script yet is written by a script writer beside the line (as _writers_once
    does), not on the line itself: writing is Claude's work, and the line must stay free for a video whose pictures,
    render or thumbnail wait for a machine. Owner 2026-12-20: #137's re-render and thumbnail waited behind #141's
    script on the line, the 4090 idle. False (the line takes it, as before) when writing ahead is off, the writers are
    full, the AI is out, the GPU is rented (_rent_turn orders scripts there) or the channel has no script to write."""
    vid = v["id"]
    if config.get("write_ahead") is False or config.rented() or _ahead["until"] > time.time():
        return False
    if vid in _writers or vid == _ahead["vid"]:
        return False
    if load_storyboard(vid) and (v.get("stage") or "") not in ("script", "topic"):
        return False   # its script is written: what is left needs the machines (a script stopped half way is finished beside)
    if len(_writers) >= max(0, int(config.get("script_parallel") or 2)):
        return False
    ch = db.get_channel(v["channel_id"])
    if not ch or ch["config"].get("content_type") in ("vietsub", "audiostory"):
        return False
    with _take_lock:
        if (db.get_video(vid) or {}).get("status") != "queued" or vid == _worker["vid"]:
            return False
        _writers.add(vid)
        db.update_video(vid, status="running", error="")
    db.log(vid, "Viết kịch bản bên cạnh hàng đợi: máy vẫn rảnh cho video khác cần vẽ, dựng.")
    threading.Thread(target=_ahead_job, args=(vid, True), daemon=True, name=f"script-{vid}").start()
    return True


def _batch_turn() -> bool:
    """A picture batch drawing (picbatch.py): each of its videos queued to draw runs now, beside the others, in a thread
    of its own; their pictures take the machine in turns (images.drawing_on who=). No other video starts meanwhile.
    True when the queue has nothing else to do this turn."""
    b = picbatch.load()
    if b.get("state") != "drawing":
        return False
    if _pause["until"] > time.time() or not license.status()["valid"]:
        return False
    for x in b.get("order") or []:
        with _take_lock:
            v = db.get_video(x) or {}
            if v.get("status") != "queued" or not pictures_first(v) or x == _worker["vid"] or x in _tails or _ahead["vid"] == x:
                continue
            db.update_video(x, status="running", error="")
            _tails[x] = 0
        _off["took"] += 1

        def run(x=x, v=v):
            _tails[x] = threading.get_ident()
            _run_job(x, v, threading.Event())
        threading.Thread(target=run, daemon=True, name=f"video-{x}").start()
    return False   # the queue goes on beside the batch (other videos' scripts: no GPU)


# the steps in the order a video meets them, and from which of them each stage on (what is still ahead of it)
_STEP_ORDER = ["voice", "image", "voice", "clip", "image", "music"]   # (the voices may come after the pictures)
_STAGE_AT = {"": 0, "research": 0, "script": 0, "voice": 0, "refs": 1, "images": 1, "sheets": 1, "handoff": 3, "clips": 3, "thumbnail": 4, "sfx": 5, "sound": 5}
_STEP_FEATS = {"voice": {"tts", "align"}, "image": {"images"}, "clip": {"clips"}, "music": {"music", "sfx"}}


def _rent_ahead(v: dict) -> bool:
    """Is a step still ahead of this video (or the one it is in) to be done on the rented GPU?"""
    from . import rent

    ch = db.get_channel(v["channel_id"])
    if not ch:
        return False
    feats = rent.features_for(steps.effective(ch["config"], v.get("meta") or {}))
    return any(_STEP_FEATS[s] & feats for s in _STEP_ORDER[_STAGE_AT.get(v.get("stage") or "", 5):])


def _gpu_wanted() -> bool:
    """"GPU thuê": does a video want the rented GPU now or next? One in its GPU steps (past its script) with a rented
    step still ahead of it, or one waiting whose script is written and that has a rented step."""
    manual = _pause.get("manual") and _pause["until"] > time.time()
    if picbatch.keeps_rental() and not manual:   # a picture batch keeps its one rented machine until its last video is drawn
        return True
    if _worker["vid"] and not _audio_waits(_worker["vid"]):
        v = db.get_video(_worker["vid"]) or {}
        if (v.get("stage") or "") not in ("", "research", "script") and _rent_ahead(v):
            return True
    if manual:
        # paused by hand: a waiting video starts no GPU step until the owner resumes (Tập 4, 2026-12-07: the queue paused
        # before the clips to redraw pictures kept the rented 4090 paid and idle; it had to be given back by hand)
        return False
    return any(x["status"] == "queued" and not _audio_waits(x["id"]) and load_storyboard(x["id"]) and _rent_ahead({**x, "stage": ""})
               for x in db.list_videos())


def _audio_waits(vid: int) -> bool:
    """A video of a batch whose sound half has not begun, not in a GPU step of its own now (its voices, say): what it
    has rented ahead (its sound effects, its music) waits for the batch, and no rented GPU waits for its voices."""
    if not picbatch.audio_pending(vid):
        return False
    return (db.get_video(vid) or {}).get("stage") not in ("images", "refs", "sheets", "handoff", "clips", "thumbnail")


_rent_seen = {"at": 0.0}


def _rent_idle() -> None:
    from . import rent

    if not rent.live() and not rent._s["pod"] or time.time() - _rent_seen["at"] < 10:
        return
    _rent_seen["at"] = time.time()
    try:
        rent.idle_check(_gpu_wanted(), log=lambda m: print(f"[rent] {m}"))
    except Exception:  # noqa: BLE001 - the queue goes on; the machine deletes itself when idle anyway
        traceback.print_exc()


def _rent_turn() -> bool:
    """"GPU thuê" (app/rent.py), one turn of the queue: the machine is given back when no video wants it for a few
    minutes; while none is rented, every waiting video gets its script first (Claude needs no GPU, and a rented card
    waiting for a script is paid for nothing), one per turn, here. True when this turn was used."""
    from . import rent

    if rent.live() or _ahead["vid"] or config.get("write_ahead") is False:
        return False
    queued = sorted((x for x in db.list_videos() if x["status"] == "queued"), key=lambda x: (1 if x["meta"].get("later") else 0, x["id"]))
    # a video waiting only to be drawn on this machine and the lent ones rents nothing: it goes first. Written here
    # (in this loop, one per turn), the scripts of 42 queued videos would have come before Tập 4's pictures (2026-12-08)
    if any(pictures_only(x) and not x["meta"].get("later") for x in queued):
        return False
    for x in queued:
        ch = db.get_channel(x["channel_id"])
        sb = load_storyboard(x["id"])
        # a script written before the review stops were on: the director's part of the sets is made now, before a card
        # is rented (a rented machine never waits for it)
        if ch and sb and gates.on(ch["config"]) and steps.allowed(x.get("meta"), "frame") and sb.get("sets_key") != sets.key(sb) and (sb.get("review") or {}).get("passed") is not False                 and _ahead["failed"].get(x["id"], 0) <= time.time() and _sets_wanted(ch, ch["config"], sb, x["id"], len(sb.get("scenes") or [])):
            def note(m, v=x["id"]):
                db.log(v, m)
            note("GPU thuê: đạo diễn chọn bộ ảnh mẫu trước khi thuê card đồ hoạ.")
            try:
                _sets_ready(ch, sb, x["id"], note)
            except llm.QuotaError as e:   # the AI is out for now: the video is not held for it (made with the voices)
                _ahead["failed"][x["id"]] = e.retry_at or time.time() + 30 * 60
            except Exception as e:  # noqa: BLE001 - made with the voices instead, as before
                _ahead["failed"][x["id"]] = time.time() + 30 * 60
                note(f"Chưa lập được bộ ảnh mẫu trước khi thuê máy ({str(e)[:200]}); làm lúc đọc giọng.")
            return True
        # a script already written counts only once it passed its review: one stopped under the channel's minimum score
        # (tried again) is fixed and reviewed here too, before any card is rented
        if not ch or ch["config"].get("content_type") == "vietsub" or (sb and (sb.get("review") or {}).get("passed") is not False) or _ahead["failed"].get(x["id"], 0) > time.time():
            continue
        vid = x["id"]
        with _take_lock:
            if (db.get_video(vid) or {}).get("status") != "queued" or _ahead["vid"]:
                return False
            _ahead["vid"] = vid
            db.update_video(vid, status="running", error="")
        db.log(vid, "GPU thuê: viết kịch bản trước khi thuê card đồ hoạ.")
        _ahead_job(vid)   # the script (and a voice read on this machine's CPU); the video then waits in the queue again
        return True
    return False


def voice_after_pictures(cfg: dict) -> bool:
    """The owner, 2026-12-20 ("giọng nhanh hết credit"): the pictures and the thumbnail are made before the voices, so a
    video stopped or redone at its pictures has spent no voice credits. Not where the pictures are made from the voices:
    the 3D way (rig) and the channel's own footage (cut to each line's length)."""
    return bool(cfg.get("voice_after_pictures", True)) and not rig.on(cfg) and cfg.get("picture_source") != "footage"


def pictures_only(v: dict | None) -> bool:
    """The owner, 2026-12-07 ("tôi không thuê GPU"): a video run only to draw its pictures, on this machine or the
    machines lent to it. No GPU is rented for it, its voices are left for later, and it stops once its pictures are
    drawn (meta pictures_only)."""
    return bool(((v or {}).get("meta") or {}).get("pictures_only"))


def pictures_first(v: dict | None) -> bool:
    """A video of a picture batch (picbatch.py): its pictures drawn now on the batch's machine, its voices, sound and
    music later (meta pictures_first)."""
    return bool(((v or {}).get("meta") or {}).get("pictures_first"))


def _pic_prep(vid: int, log) -> None:
    """A batch video's work that needs no GPU, done before the machine is rented: the shared pictures' plan and the
    maps and charts (drawn here). Run in a thread of its own: the channel's AI and quality settings are per thread."""
    err = []

    def work() -> None:
        try:
            v = db.get_video(vid) or {}
            ch = db.get_channel(v.get("channel_id"))
            sb = load_storyboard(vid)
            if not ch or not sb or not sb.get("scenes"):
                return
            cfg = ch["config"]
            llm.use_channel(cfg)
            config.use_channel(cfg)
            scenes, n = sb["scenes"], len(sb["scenes"])
            if _reuse_on(cfg) and not sb.get("reuse_planned") and any(not scene_files(vid, i)[1].exists() for i in range(n)):
                log("Lô ảnh: chia nhóm cảnh dùng chung ảnh trước khi thuê GPU.")
                (reuse.plan_chapters if _hold_on(cfg) else reuse.plan)(ch, sb, {i for i in range(n) if scene_files(vid, i)[1].exists()}, log)
                save_storyboard(vid, sb)
            if graphics_on(cfg):
                from .pipeline import motion

                w, h = images.size_for(cfg["format"])
                stale_graphics(vid, scenes, log)
                todo = [i for i, sc in enumerate(scenes) if sc.get("graphic") and not scene_files(vid, i)[1].exists()]
                if todo:
                    log(f"Lô ảnh: dựng {len(todo)} bản đồ/biểu đồ trên máy này trước khi thuê GPU.")
                graphics_here(vid, scenes, todo, w, h, cfg.get("language") or "en", log)
        except Exception as e:  # noqa: BLE001
            err.append(e)

    t = threading.Thread(target=work, daemon=True, name=f"picprep-{vid}")
    t.start()
    t.join()
    if err:
        raise err[0]


_to_batch: dict[int, bool] = {}


class _Kept(Exception):
    pass


def _batch_thread(vid: int) -> None:
    """A video that joined its batch in the queue's own worker goes on in a thread of the batch (_batch_turn): the
    worker is free for other videos' scripts meanwhile (owner, 2026-12-19: "sao không làm song song")."""
    if _worker["vid"] == vid and pictures_first(db.get_video(vid)):
        _to_batch[vid] = True
        raise gates.GateStop("Lô: vẽ tiếp trong luồng của lô.")


def _pic_prep_here(vid: int, log) -> None:
    """The batch video's own work with no GPU, before its first picture (each step keeps what it made)."""
    try:
        _pic_prep(vid, log)
    except (Cancelled, gates.GateStop):
        raise
    except Exception as e:  # noqa: BLE001 - made in the run instead, as without a batch
        log(f"Lô: chưa chuẩn bị trước được ({str(e)[:200]}); làm trong lúc vẽ.")


def _batch_pictures_stop(vid: int, stepwise: bool) -> None:
    """A batch video's pictures are drawn: its run stops here (the batch's other videos still draw). It waits at its
    next step not let run (its voices when they are not read, else the next step that applies), or is queued again at
    once for one the batch let run (its run's stop does it: steps.waiting_confirmed)."""
    steps.done(vid, "images")
    v = db.get_video(vid) or {}
    ch = db.get_channel(v.get("channel_id") or 0) or {}
    cfg = ch.get("config") or {}
    sb = load_storyboard(vid) or {}
    voiced = all(scene_files(vid, i)[0].exists() for i in range(len(sb.get("scenes") or [])))
    with steps._lock:
        meta = {k: x for k, x in ((db.get_video(vid) or {}).get("meta") or {}).items() if k != "pictures_first"}
        nxt = "voice" if not voiced else next((s for s in steps.ORDER[steps.ORDER.index("images") + 1:]
                                              if steps.applies(s, cfg, config.load_settings())), "")
        if stepwise and nxt and not steps.confirmed(meta, nxt):
            meta["step_wait"] = {"step": nxt, "at": time.time()}
        db.update_video(vid, meta=meta)
    picbatch.drawn(vid)
    goes = stepwise and nxt and steps.confirmed(meta, nxt)
    raise (steps.StepStop if stepwise else gates.GateStop)(
        "Lô: đã vẽ xong ảnh. " + (f"Đi tiếp bước {steps.TITLE[nxt]} khi cả lô vẽ xong." if goes else
                                   f"Chờ bạn cho chạy bước {steps.TITLE.get(nxt, nxt)}." if nxt else ""))


def _pictures_stop(vid: int) -> None:
    """The pictures of a pictures-only run are drawn: the video waits at the pictures' stop (gate) with the mark taken
    off, so going on from there makes the rest as usual."""
    v = db.get_video(vid) or {}
    meta = {k: x for k, x in (v.get("meta") or {}).items() if k != "pictures_only"}
    db.update_video(vid, meta=meta)
    raise gates.GateStop("Đã vẽ xong ảnh (chỉ vẽ ảnh, không thuê GPU): video dừng ở bước duyệt ảnh.")


def _rent_ready(v: dict) -> bool:
    """"GPU thuê": a machine is up before a video that needs one starts (a failure to rent pauses the queue instead of
    failing the video: it waits, with what it has)."""
    from . import rent

    feats = rent.needed_features([v])
    if rent.live() or not feats & _STEP_FEATS["voice"]:   # a later rented step rents the machine when it comes (comfy.ensure_running)
        return True
    def log(m):
        db.log(v["id"], m)
    log.step = lambda t: db.update_video(v["id"], step=t)   # "GPU thuê: đang khởi động 6 phút · Retrying…" on the waiting video
    try:
        rent.ensure(log)
        db.update_video(v["id"], step="")
        return True
    except rent.RentError as e:
        reason = f"GPU thuê: {e}"
    except Exception as e:  # noqa: BLE001
        reason = f"GPU thuê lỗi: {str(e)[:300]}"
    _pause.update(until=time.time() + 15 * 60, reason=reason + " Hàng đợi thử lại sau 15 phút.", known=False, manual=False, quota=False)
    db.log(v["id"], reason)
    if not reason.startswith("GPU thuê: Máy GPU thuê được trả ngay"):   # pressed on purpose: said in the log, not raised as a fault
        db.notify(v["id"], "error", reason[:300])
    return False


def _run_job(vid: int, v: dict, started: threading.Event) -> None:
    if _worker["vid"] == vid:
        _worker["ident"] = threading.get_ident()
    started.set()
    me = threading.get_ident()
    proc.clear(me)
    llm.reset_usage()
    costs.begin()
    seg_start = time.time()
    WORKING_SINCE[vid] = seg_start   # the portal shows the time worked so far (hub._job_view)
    images._log_hook = lambda m, v=vid: db.log(v, m)   # "giữ mát" says its rests in this video's log
    gated = False
    try:
        for _turn in range(6):   # an owner's notes at a review stop: the noted parts were dropped, the run goes over the video again
            try:
                run_pipeline(vid)
                break
            except gates.Again as e:
                db.log(vid, f"Làm lại theo góp ý của bạn: {e}. Phần đã duyệt giữ nguyên, video tự đi tiếp.")
    except gates.GateStop as e:
        # the owner pressed Dừng at a review stop, or did not answer in time: the video waits there and the rented GPU
        # is given back now (the owner's rule: a stop never keeps the machine billing); an answer later starts it again
        db.update_video(vid, status="gate", error="")
        gated = True
        if vid in _to_batch:   # handed over to the batch's thread: no stop, the machine kept
            db.log(vid, str(e))
        else:
            db.log(vid, f"{e} Khi bạn duyệt, video chạy tiếp từ bước này.")
        try:
            from . import rent

            if vid in _to_batch:
                raise _Kept()

            # (kept while a picture batch still draws on it, or when this video is queued again at once: a step the
            # owner confirmed meanwhile, the batch's second half)
            if rent.live() and not picbatch.keeps_rental() and not (steps.waiting_confirmed(vid) and not picbatch.holding(vid)) \
                    and not any(x["id"] != vid and x["status"] == "queued" for x in db.list_videos()):
                rent.stop_now()
                rent.destroy("dừng ở bước duyệt")
        except _Kept:
            pass
        except Exception as e2:  # noqa: BLE001 - the idle timer gives it back anyway
            db.log(vid, f"Chưa trả được máy GPU ngay ({e2}); nó tự trả khi hết việc.")
    except Cancelled:
        if vid in _cancel:
            db.update_video(vid, status="cancelled")
            db.log(vid, "Đã huỷ.")
            _held.update(vid=vid, until=time.time() + HOLD_TURN_S)   # its turn kept a moment, for a run again
        else:  # the queue was put on hold: this video waits, with what it finished kept
            db.update_video(vid, status="queued", error="")
            db.log(vid, "Tạm dừng: video quay lại hàng đợi, phần đã làm xong được giữ lại.")
    except llm.QuotaError as e:
        # Not this video's fault: put it back (finished steps are kept) and wait for the quota to return.
        until = e.retry_at or time.time() + 30 * 60
        where = _where(vid)
        _pause.update(until=until, reason=f"{e} {where}", known=bool(e.retry_at), manual=False, quota=True)  # known: the AI itself said when it resets
        db.update_video(vid, status="queued", error="")
        db.log(vid, f"{e} {where} Hàng đợi tạm dừng, tự chạy tiếp lúc {time.strftime('%H:%M', time.localtime(until))}; phần đã làm xong được giữ lại.")
        db.notify(vid, "error", f"{e} {where} Hàng đợi tạm dừng tới {time.strftime('%H:%M', time.localtime(until))}.")
    except script.LowScore as e:
        # Not a fault to repair: the script is under the channel's minimum score, so nothing is produced from it. (No "LỖI"
        # line: the self-repair must not retry it or switch the review off to get it through.)
        db.log(vid, f"Dừng video: {e}")
        db.update_video(vid, status="error", error=str(e)[:1000])
        db.notify(vid, "error", f"Kịch bản chưa đạt điểm tối thiểu: {v['title'] or v['topic']}")
    except preflight_steps.PreflightError as e:
        # what a step needs is missing on this machine: a plain stop that says what to install (no "LỖI" line: the
        # self-repair must not switch the step off or to another engine to get past it)
        db.log(vid, f"Dừng video: {e}")
        db.update_video(vid, status="error", error=str(e)[:1000])
        db.notify(vid, "error", f"{v['title'] or v['topic']}: {str(e)[:300]}")
    except Exception as e:
        from . import rent

        if vid in _cancel:   # stopped by the owner, and the step it was in ended with a fault of its own (its program was
            # ended): #145, 2026-12-22, went down as an error and the self-repair started the stopped video again
            db.update_video(vid, status="cancelled", error="")
            db.log(vid, f"Đã huỷ. (Bước đang làm dừng giữa chừng: {str(e)[:120]})")
            _held.update(vid=vid, until=time.time() + HOLD_TURN_S)
            return
        cause = e
        while cause is not None and not isinstance(cause, rent.RentError):
            cause = cause.__cause__ or cause.__context__
        if cause is not None:   # the rented GPU could not be had for a step: the video waits with what it has, the queue retries
            reason = f"GPU thuê: {cause} Hàng đợi thử lại sau 15 phút."
            _pause.update(until=time.time() + 15 * 60, reason=reason, known=False, manual=False, quota=False)
            db.update_video(vid, status="queued", error="")
            db.log(vid, reason)
            db.notify(vid, "error", reason[:300])
            return
        # (ElevenLabs says it with HTTP 401 and "quota_exceeded": the account's characters for the month are used up)
        if re.search(r"HTTP 402|insufficient credit|requires credit|billing|payment required|quota_exceeded", str(e), re.I):
            # The image/voice/music account has no credit: not this video's fault, and the next ones would fail the same way.
            until = time.time() + 30 * 60
            reason = "Tài khoản nhà cung cấp API báo không có tiền (credit) để chạy. Kiểm tra số dư và API key đúng tài khoản đã nạp, vừa nạp thì chờ vài phút."
            reason = f"{reason} {_where(vid)}"
            _pause.update(until=until, reason=reason, known=False, manual=False, quota=False)
            db.update_video(vid, status="queued", error="")
            db.log(vid, f"{reason} Chi tiết: {str(e)[:300]}")
            db.notify(vid, "error", reason)
            return
        db.log(vid, f"LỖI: {e}")
        db.log(vid, traceback.format_exc()[-1500:])
        db.update_video(vid, status="error", error=str(e)[:1000])
        db.notify(vid, "error", f"Video lỗi: {v['title'] or v['topic']}\n{err_brief(e)}")
    finally:
        if gated:   # the owner answered "go" in the moment the stop was being made: it is taken now
            ans = ((db.get_video(vid) or {}).get("meta") or {}).get("gate_answer") or {}
            # (never one waiting for its picture batch: it would be run again and stopped again every few seconds)
            if (ans.get("action") == "go" or steps.waiting_confirmed(vid)) and not picbatch.holding(vid):
                enqueue(vid)
            elif _to_batch.pop(vid, None):   # handed over to the batch's own thread: the queue's worker goes on
                enqueue(vid)
        else:   # stopped for another reason (cancel, error, quota, the queue held): no review left open on the page
            gates.clear(vid)
        if _worker["vid"] == vid:
            _worker.update(vid=0, ident=0)
        _tails.pop(vid, None)
        config.use_channel(None)
        proc.clear(me)
        _stopping.pop(vid, None)
        _cancel.discard(vid)
        WORKING_SINCE.pop(vid, None)
        _record_cost(vid, time.time() - seg_start, llm.get_usage(), costs.end())
        llm.drop_usage()
        _wake.set()
        try:
            from . import updater

            updater.job_done()
        except Exception:  # noqa: BLE001
            pass


WORKING_SINCE: dict[int, float] = {}   # video id -> when the stretch of work now running began


def _record_cost(vid: int, work_sec: float, usage: dict, steps: dict | None = None) -> None:
    """Add this segment's processing time and token use to the video's running totals.

    One video can pass through the worker several times (it stops at the review and
    reference-image gates, then resumes), so these are cumulative. Time spent waiting
    for the owner at a gate is not counted — only the time the machine was working.
    """
    cur = db.get_video(vid)
    if not cur:
        return
    c = dict(cur["meta"].get("cost", {}))
    c["work_sec"] = round(c.get("work_sec", 0.0) + max(0.0, work_sec), 1)
    c["tokens_in"] = c.get("tokens_in", 0) + usage.get("input", 0)
    c["tokens_out"] = c.get("tokens_out", 0) + usage.get("output", 0)
    c["ai_calls"] = c.get("ai_calls", 0) + usage.get("calls", 0)
    c["ai_cost_usd"] = round(c.get("ai_cost_usd", 0.0) + usage.get("cost_usd", 0.0), 4)
    c["steps"] = costs.merge(c.get("steps", {}), steps or {})  # per step: AI tokens/money, API units/money
    c["api_cost_usd"] = round(sum(s.get("api_usd", 0.0) for s in c["steps"].values()), 4)
    db.update_video(vid, meta={**cur["meta"], "cost": c})


def requeue_interrupted() -> None:
    """Videos left mid-run (by a restart, or imported from an old install) resume: a running one goes
    back to the queue (it resumes from the cached stage), an uploading one waits for the owner."""
    changed = False
    for v in db.list_videos():
        if v["status"] == "uploading" and v.get("stage") == "short" and v.get("youtube_id"):
            db.update_video(v["id"], status="error", error="Short bị ngắt khi máy khởi động lại: máy tự làm lại.", meta={**v["meta"], "short_retry_at": time.time() + 60})
            continue
        if v["status"] in ("running", "uploading"):
            db.update_video(v["id"], status="queued" if v["status"] == "running" else "review")
            changed = True
    if changed:
        _wake.set()


# ---- made ahead: while one video holds the GPU (its pictures, clips, render), the next one in line gets its script
# (research, writing, the reviewing AI, the director) and, when its voice engine reads on the CPU, its voice. Only one
# video ahead, so the AI's allowance is not spent on videos far down the line. Whatever goes wrong there only puts the
# video back in the queue with what it finished kept: it never fails a video.
_ahead = {"vid": 0, "until": 0.0, "failed": {}}   # failed: video id -> when it may be tried ahead again
_ahead_tl = threading.local()
_take_lock = threading.Lock()   # taking a video (the main worker or the made-ahead thread): one at a time


def _ahead_only() -> bool:
    return bool(getattr(_ahead_tl, "on", False))


def _ahead_stop(vid: int, log, what: str) -> None:
    v = db.get_video(vid) or {}
    db.update_video(vid, status="queued", stage="", progress=max(0.1, float(v.get("progress") or 0)), meta={**(v.get("meta") or {}), "ahead": True})
    log(f"Đã làm sẵn {what} trong lúc máy bận vẽ ảnh video khác; video chờ card đồ hoạ rảnh để làm tiếp.")


def _writes_first(v: dict | None) -> bool:
    """A video of a channel that has its scripts written as soon as they are asked for (script_first)."""
    ch = db.get_channel(v["channel_id"]) if v else None
    return bool(ch and ch["config"].get("script_first") and ch["config"].get("content_type") != "vietsub")


def _ahead_once() -> None:
    if config.get("write_ahead") is False or _ahead["vid"] or _pause["until"] > time.time() or _ahead["until"] > time.time():
        return
    gpu = _worker["vid"]
    if not gpu:
        return  # nothing holds the GPU (a video only rendering does not): the queue takes the next video itself
    g = db.get_video(gpu)
    if not g:
        return
    try:
        from . import updater

        if updater.pending():
            return   # a new build waits for the moment between two videos: nothing new is started ahead meanwhile
    except Exception:  # noqa: BLE001
        pass
    queued = sorted((x for x in db.list_videos() if x["status"] == "queued" and not x["meta"].get("later")), key=lambda x: x["id"])
    # A channel that asks for its scripts first: every waiting video of it gets its script now, one after another (writing
    # does not use the GPU), whatever the video in hand is doing - not just the one next in line.
    nxt = next((x for x in queued if _writes_first(x) and not load_storyboard(x["id"]) and _ahead["failed"].get(x["id"], 0) <= time.time()), None)
    if not nxt:
        try:
            from . import hub

            if hub.any_script_first() and hub.claim_next(only=hub.script_first):   # such a video the server has for this machine alone: taken now, written next turn
                return
        except Exception:  # noqa: BLE001
            pass
        if (g.get("stage") or "") not in ("sheets", "images", "clips", "thumbnail", "sound", "render"):
            return  # only while the video in hand is drawing, making clips or rendering: never next to its own script or voice
        if any(load_storyboard(x["id"]) for x in queued if not _writes_first(x)):
            return  # one is already made ahead and waits
        # the next in line that has no script yet (the scripts a script_first channel wrote ahead do not count)
        under_way = lambda x: bool((x.get("stage") or "") or float(x.get("progress") or 0) > 0) and not x["meta"].get("ahead")  # noqa: E731
        nxt = next((x for x in sorted(queued, key=lambda x: (0 if under_way(x) else 1, x["id"])) if not load_storyboard(x["id"])), None)
        if not nxt:
            try:
                from . import hub

                hub.claim_next()  # a video the server has for a channel this machine may run
            except Exception:  # noqa: BLE001
                return
            nxt = db.next_queued()
        if not nxt or load_storyboard(nxt["id"]) or _ahead["failed"].get(nxt["id"], 0) > time.time():
            return
    ch = db.get_channel(nxt["channel_id"])
    if not ch or ch["config"].get("content_type") == "vietsub":
        return  # a subtitled video is mostly GPU work (speech to text): it waits for the GPU as before
    vid = nxt["id"]
    with _take_lock:   # the main worker may have taken it meanwhile (the GPU came free): then it is not made ahead
        if not _worker["vid"] or _worker["vid"] == vid or (db.get_video(vid) or {}).get("status") != "queued":
            return
        _ahead["vid"] = vid
        db.update_video(vid, status="running", error="")
    threading.Thread(target=_ahead_job, args=(vid,), daemon=True, name=f"ahead-{vid}").start()


# ---- scripts side by side (owner, 2026-12-19: "tối ưu app", three channels' scripts were written one after another,
# about an hour each, while the machines waited): besides the queue's own video and the one made ahead, up to
# `script_parallel` more videos waiting for a script have it written now (Claude only, no GPU). Each stops where its
# script is done (the owner's review, or the GPU) exactly as a video made ahead.
_writers: set[int] = set()


def _writers_once() -> None:
    if config.get("write_ahead") is False or _pause["until"] > time.time() or _ahead["until"] > time.time():
        return
    if not _worker["vid"] and not _tails and not _ahead["vid"]:
        return   # nothing under way: the queue takes the next video itself
    if len(_writers) >= max(0, int(config.get("script_parallel") or 2)):
        return
    try:
        from . import updater

        if updater.pending():
            return
    except Exception:  # noqa: BLE001
        pass
    for x in sorted((x for x in db.list_videos() if x["status"] == "queued" and not x["meta"].get("later")), key=lambda x: x["id"]):
        vid = x["id"]
        if vid in _writers or vid == _ahead["vid"] or vid == _worker["vid"] or load_storyboard(vid) or _ahead["failed"].get(vid, 0) > time.time():
            continue
        ch = db.get_channel(x["channel_id"])
        if not ch or ch["config"].get("content_type") in ("vietsub", "audiostory"):
            continue
        with _take_lock:
            if (db.get_video(vid) or {}).get("status") != "queued" or vid == _worker["vid"]:
                return
            _writers.add(vid)
            db.update_video(vid, status="running", error="")
        threading.Thread(target=_ahead_job, args=(vid, True), daemon=True, name=f"script-{vid}").start()
        return


def _ahead_job(vid: int, writer: bool = False) -> None:
    _ahead_tl.on = True
    tts.cpu_only(True)
    me = threading.get_ident()
    proc.clear(me)
    llm.reset_usage()
    costs.begin()
    t0 = time.time()
    try:
        run_pipeline(vid)
    except Cancelled:
        db.update_video(vid, status="cancelled" if vid in _cancel else "queued", error="")
    except gates.GateStop as e:   # it reached a stop (before a step, the storyboard): it waits there for the owner
        db.update_video(vid, status="gate", error="")
        db.log(vid, f"{e} Khi bạn duyệt, video chạy tiếp từ bước này.")
        if steps.waiting_confirmed(vid):
            db.update_video(vid, status="queued")
    except llm.QuotaError as e:   # the AI is out for now: nothing is made ahead until it is back
        _ahead["until"] = e.retry_at or time.time() + 30 * 60
        db.update_video(vid, status="queued", error="")
        db.log(vid, f"Chưa làm sẵn được: {e}. Video vẫn trong hàng đợi.")
    except script.LowScore as e:   # under the channel's minimum score: stopped here, as on the main line (not written again)
        db.log(vid, f"Dừng video: {e}")
        db.update_video(vid, status="error", error=str(e)[:1000])
        db.notify(vid, "error", f"Kịch bản chưa đạt điểm tối thiểu: {(db.get_video(vid) or {}).get('title') or (db.get_video(vid) or {}).get('topic') or vid}")
    except Exception as e:  # noqa: BLE001 - made ahead or not, the video is made as before
        _ahead["failed"][vid] = time.time() + 30 * 60   # not tried ahead again for a while: it waits for the GPU as before
        db.update_video(vid, status="queued", error="")
        db.log(vid, f"Chưa làm sẵn được ({str(e)[:200]}); video làm tiếp khi card đồ hoạ rảnh.")
    finally:
        v = db.get_video(vid)
        if v and v["status"] == "running":
            db.update_video(vid, status="queued")
        if writer:
            _writers.discard(vid)
        else:
            _ahead["vid"] = 0
        _ahead_tl.on = False
        tts.cpu_only(False)
        config.use_channel(None)
        proc.clear(me)
        _cancel.discard(vid)
        _record_cost(vid, time.time() - t0, llm.get_usage(), costs.end())
        llm.drop_usage()
        _wake.set()


def _ahead_loop() -> None:
    time.sleep(60)
    while True:
        for once in (_ahead_once, _writers_once):
            try:
                once()
            except Exception:  # noqa: BLE001 - never let it stop
                traceback.print_exc()
        time.sleep(30)


def clone_video_to_channel(src_vid: int, target_cid: int, enqueue: bool = True, log=print) -> int:
    """Clone an existing researched explainer video into another language channel (e.g. ja -> de / fr):
    adapts title, metadata, narration, spoken text and graphic labels via script.localize_storyboard(),
    reuses non-graphic background photos, and creates a new video ready for localized voice + graphics + render."""
    src_v = db.get_video(src_vid)
    if not src_v:
        raise ValueError(f"Không tìm thấy video #{src_vid}.")
    target_ch = db.get_channel(target_cid)
    if not target_ch:
        raise ValueError(f"Không tìm thấy kênh #{target_cid}.")
    sb = load_storyboard(src_vid)
    if not sb or not sb.get("scenes"):
        raise ValueError(f"Video #{src_vid} chưa có kịch bản (storyboard.json).")
    with llm.channel(target_ch["config"]):
        loc_sb = script.localize_storyboard(sb, target_ch, log=log)
    new_vid = db.create_video(target_cid, loc_sb.get("title") or src_v.get("topic") or "", notes=f"Nhân bản từ video #{src_vid}")
    dst_proj = project_dir(new_vid)
    src_proj = project_dir(src_vid)
    # Carry over verified research brief and reusable background pictures (graphic scenes will render fresh localized graphics)
    if (src_proj / "research.txt").exists():
        shutil.copyfile(src_proj / "research.txt", dst_proj / "research.txt")
    (dst_proj / "images").mkdir(parents=True, exist_ok=True)
    for i, sc in enumerate(loc_sb.get("scenes") or []):
        if sc.get("graphic"):
            continue
        src_img = scene_files(src_vid, i)[1]
        if src_img.exists():
            shutil.copyfile(src_img, scene_files(new_vid, i)[1])
    save_storyboard(new_vid, loc_sb)
    meta = {
        "cloned_from": src_vid,
        "description": loc_sb.get("description") or "",
        "tags": loc_sb.get("tags") or [],
        "hashtags": loc_sb.get("hashtags") or [],
        "title_options": loc_sb.get("title_options") or [],
        "scenes": len(loc_sb.get("scenes") or []),
    }
    db.update_video(new_vid, title=str(loc_sb.get("title") or "")[:100], status="queued" if enqueue else "script_review", meta=meta)
    db.log(new_vid, f"Đã nhân bản kịch bản từ video #{src_vid} sang kênh {target_ch['name']} ({target_ch['config'].get('language')}).")
    if enqueue:
        _wake.set()
    return new_vid


def start() -> None:
    requeue_interrupted()
    threading.Thread(target=_loop, daemon=True).start()
    threading.Thread(target=_ahead_loop, daemon=True, name="made-ahead").start()
    threading.Thread(target=_facebook_loop, daemon=True).start()
    threading.Thread(target=_compile_loop, daemon=True).start()
    time.sleep(0)
