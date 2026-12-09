"""Before a video is made: how many hours it will take and what it will cost, with the channel's factory as it is now.

  estimate(cfg, plan, hist, settings)   pure: the numbers, step by step, from a plan and the measured history
  plan_from_storyboard(cfg, sb, ...)    what a storyboard asks for: scenes, seconds of voice, motion and speaking clips
  typical_plan(cfg, plans, videos)      a video not written yet: the channel's recent storyboards, else its target length
  for_channel(cid) / for_video(vid)     the same, read from this machine's data (the API endpoints)

Where a step runs ("where" in Xưởng) decides what it costs: the rented GPU bills its hours (boot + work + the idle
grace before it is given back, plus the boots that failed and were paid all the same), the owner's other machines
("peer") and this one ("local") cost nothing but take hours, an API bills its units. The AI's money comes from what the
channel's finished videos spent, per scene. Every number says whether it was measured (rent_log.jsonl, the videos'
meta) or is a fallback constant; the fallbacks below say where they came from.
"""
from __future__ import annotations

import json
import math
import wave
from pathlib import Path

# --- fallbacks, used until the history has its own numbers ---------------------------------------------------------
# Measured on a rented RTX 4090 (Vast, ~$0.44/h) during Tập 4 of Rơm Vàng, 2026-12-08, unless said otherwise.
FALLBACK = {
    "price": 0.44,              # USD an hour, the 4090 rented for Tập 4
    "boot_s": 16.8 * 60,        # ready after 16.8 min, 9.5 of them pulling 60.7 GB of models (clips + lip sync)
    "image_s": 19.5,            # one FLUX 3 Klein picture: median of the rentals in rent_log.jsonl, 2026-12-01..08
    "clip_fast_s": 58.0,        # one Wan 2.2 clip, fast tier (480p, 4 steps): rent_log rentals 64279269 / 64312544
    "clip_mid_s": 423.0,        # one Wan 2.2 clip, mid tier (720p, 81 frames, 2 CFG + 6 distilled steps): Tập 4
    "lipsync_window_s": 65.0,   # one 81-frame InfiniteTalk window at 480p: 292 s at 1280x720 in Tập 4, 480p expected
                                # ~4-5x faster (not measured yet); 480p is what lip sync runs at now
    "tts_item_s": 6.6,          # one VoxCPM2 line on a rented 4090 (rent_log: 187 lines in 1239 s)
    "music_track_s": 45.0,      # one ACE-Step track (rent_log: 22 s for 60 s of music, 70 s for longer ones)
    "sfx_s": 95.0,              # MMAudio, the whole video's sound effects in one call (rent_log, ~20 effects)
}
# This machine's own card, before it has history: the same rough pace as jobs._DEFAULT_PACE
LOCAL = {"image_s": 14.0, "clip_s": 90.0, "lipsync_window_s": 292.0, "tts_item_s": 5.0, "music_track_s": 240.0, "sfx_s": 120.0}
VOXCPM_LOCAL_RTF = 40.0         # VoxCPM2 on the 1660 PC: ~40x slower than real time (owner's notes, 2026-12-05)
API_SEC = {"image": 8.0, "voice": 1.5, "music": 60.0}   # seconds an API takes per picture / scene / track
# Seconds of the stages that are not GPU work, before this machine has finished a video (as jobs._DEFAULT_PACE):
# (fixed, per scene)
PACE = {"research": (60, 0), "script": (150, 4), "thumbnail": (45, 0), "sound": (240, 1), "render": (20, 5)}
PER_SCENE = ("script", "render")   # stages whose history is scaled by the scene count (the others: whole-stage medians)
# Redo allowances: the AI check sends pictures and clips back. Tập 2 of Rơm Vàng drew 367 pictures for 211 scenes
# (1.7 a scene with the check on); in Tập 4 about 1 motion clip in 3 was rejected and made again.
PICS_PER_SCENE = {True: 1.7, False: 1.05}
CLIP_REDO = 1 / 3
PEER_FACTOR = 1.0     # the peers (4090 / 5070) are assumed as fast as the rented 4090: nothing measured there yet
GRACE_S = 180         # rent.GRACE: seconds without GPU work before the rented machine is given back
CHARS_PER_S = 15.0    # narration characters per second of voice, before a storyboard has its audio
SEC_PER_SCENE = 9.0   # seconds of film per scene, before the channel has a finished video (as jobs.new_video_seconds)
# lip sync windows (pipeline/lipsync.py): 81 frames at 25 fps, each next window takes 9 frames over
FPS, WINDOW, MOTION, LIPSYNC_MAX_S = 25, 81, 9, 12.0
DONE = ("review", "scheduled", "published")
STAGE_LABEL = {"research": "Tìm tư liệu", "script": "Kịch bản", "voice": "Giọng đọc", "images": "Vẽ ảnh", "clips": "Clip động",
               "lipsync": "Nhép miệng", "thumbnail": "Thumbnail", "sound": "Nhạc & tiếng động", "render": "Dựng video",
               "upload": "Đăng", "rent_boot": "Khởi động máy thuê"}


def _median(xs: list[float]) -> float | None:
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def windows(seconds: float) -> int:
    """InfiniteTalk windows for a line of that many seconds (as lipsync.workflow counts them)."""
    frames = int(math.ceil(max(0.0, seconds) * FPS)) + 1
    return 1 + max(0, math.ceil((frames - WINDOW) / (WINDOW - MOTION)))


# --- the measured history ------------------------------------------------------------------------------------------
def rent_rates(rows: list[dict], need: set[str] | None = None, recent: int = 60) -> dict:
    """{key: (value, samples)} measured from rent_log.jsonl rows: price, boot, seconds per picture / clip / window /
    line / track, and what the boots that failed cost per rental that worked. A key is missing when nothing measured it."""
    rows = [r for r in rows if r.get("pod")][-recent:]
    ready = [r for r in rows if r.get("ready_at")]
    out: dict[str, tuple[float, int]] = {}

    def put(key: str, xs: list[float]) -> None:
        m = _median(xs)
        if m is not None:
            out[key] = (round(m, 4), len(xs))

    put("price", [float(r["price"]) for r in ready[-10:] if r.get("price")])
    boots = [r for r in ready if r.get("boot_s")]
    heavy = {"clips", "lipsync"} & (need or set())
    if heavy:   # Wan and InfiniteTalk pull 60 GB more than the pictures alone: boots that pulled them
        like = [r for r in boots if heavy & set(r.get("features") or [])]
        boots = like if len(like) >= 2 else boots
    put("boot_s", [float(r["boot_s"]) for r in boots])

    def rate(kind: str, per: str = "n", least: int = 3, keep=lambda r, st: True) -> list[float]:
        xs = []
        for r in ready:
            st = (r.get("stats") or {}).get(kind) or {}
            n = float(st.get(per) or 0)
            if n >= least and st.get("seconds") and keep(r, st):
                xs.append(float(st["seconds"]) / n)
        return xs

    put("image_s", rate("image", least=5))
    # "clip" held the speaking clips too until they were noted apart ("lipsync"): a rental with lip sync and no
    # "lipsync" entry mixed both and says nothing about either
    def motion(r: dict, st: dict, mid: bool) -> bool:
        mixed = "lipsync" in (r.get("features") or []) and "lipsync" not in (r.get("stats") or {})
        tall = float(st.get("p720") or 0) >= float(st.get("n") or 1)
        return not mixed and tall == mid
    put("clip_fast_s", rate("clip", keep=lambda r, st: motion(r, st, False)))
    put("clip_mid_s", rate("clip", least=2, keep=lambda r, st: motion(r, st, True)))
    put("lipsync_window_s", rate("lipsync", per="windows", least=2))
    put("tts_item_s", rate("tts", per="items", least=30))
    put("music_track_s", rate("music", least=1))
    put("sfx_s", rate("sfx", least=1))
    failed = [r for r in rows if not r.get("ready_at")]
    if ready:
        out["failed_usd"] = (round(sum(float(r.get("cost") or 0) for r in failed) / len(ready), 4), len(failed))
        out["failed_h"] = (round(sum(float(r.get("hours") or 0) for r in failed) / len(ready), 4), len(failed))
    return out


def _done(videos: list[dict], cid: int | None) -> list[dict]:
    """Finished videos with their per-step ledger and scene count: the channel's own, else every one on this machine."""
    ok = [v for v in videos if v.get("status") in DONE and (v.get("meta") or {}).get("scenes")
          and ((v.get("meta") or {}).get("cost") or {}).get("steps")]
    mine = [v for v in ok if cid is not None and v.get("channel_id") == cid]
    return sorted(mine or ok, key=lambda v: -int(v.get("id") or 0))[:8]


def stage_history(videos: list[dict], cid: int | None) -> dict:
    """{stage: {"sec", "sec_scene", "ai_scene", "api_scene", "n"}}: medians over the finished videos."""
    rows: dict[str, list[tuple[float, float, float, float]]] = {}
    for v in _done(videos, cid):
        n = int(v["meta"]["scenes"])
        for name, s in v["meta"]["cost"]["steps"].items():
            if isinstance(s, dict):
                rows.setdefault(name, []).append((float(s.get("sec") or 0), float(s.get("sec") or 0) / n,
                                                  float(s.get("ai_usd") or 0) / n, float(s.get("api_usd") or 0) / n))
    return {k: {"sec": _median([a for a, *_ in xs]), "sec_scene": _median([b for _, b, *_ in xs]),
                "ai_scene": _median([c for *_, c, _ in xs]), "api_scene": _median([d for *_, d in xs]), "n": len(xs)}
            for k, xs in rows.items()}


# --- the plan: what the video asks for -------------------------------------------------------------------------------
def _clips_on(cfg: dict, settings: dict) -> bool:
    return int(cfg.get("ai_clips") or 0) > 0 and (cfg.get("image_provider") or settings.get("image_backend") or "comfyui") == "comfyui"


def plan_from_storyboard(cfg: dict, sb: dict, audio_s: list[float | None] | None = None, settings: dict | None = None) -> dict:
    """What this storyboard asks for, with the channel's settings now: the scenes, seconds of voice, the motion clips
    and speaking clips the clip step would make (the same choice as jobs: the director's "clip", lip sync, the cap)."""
    from .jobs import wan_fits
    from .pipeline import lipsync

    settings = settings or {}
    scenes = list(sb.get("scenes") or [])
    audio_s = list(audio_s or [])
    secs = [float(audio_s[i]) if i < len(audio_s) and audio_s[i] else len(str(sc.get("narration") or "")) / CHARS_PER_S
            for i, sc in enumerate(scenes)]
    motion, talk_n, talk_w = 0, 0, 0
    if _clips_on(cfg, settings):
        def talks(sc: dict) -> bool:
            return bool(cfg.get("lip_sync")) and lipsync.wanted(sc) and sc.get("clip") != "motion"

        wanted = [i for i, sc in enumerate(scenes) if sc.get("clip") != "still"
                  and (sc.get("video_prompt") and (talks(sc) or wan_fits(sc) or sc.get("clip") == "motion")
                       or sc.get("clip") == "lipsync" and talks(sc))][: int(cfg.get("ai_clips") or 0)]
        for i in wanted:
            if talks(scenes[i]) and secs[i] <= LIPSYNC_MAX_S:
                talk_n += 1
                talk_w += windows(secs[i])
            elif not talks(scenes[i]):
                motion += 1
    chapters = {str(sc.get("chapter") or "") for sc in scenes if sc.get("chapter")}
    return {"scenes": len(scenes), "voice_s": round(sum(secs), 1), "chars": sum(len(str(sc.get("narration") or "")) for sc in scenes),
            "motion": motion, "lipsync": talk_n, "lipsync_windows": talk_w, "tracks": max(1, len(chapters)),
            "cast": len(sb.get("cast") or []), "places": len(sb.get("places") or []), "source": "storyboard"}


def typical_plan(cfg: dict, plans: list[dict], videos: list[dict] | None = None, cid: int | None = None,
                 settings: dict | None = None) -> dict:
    """A video not written yet: the median of the channel's recent storyboards (counted with today's settings), else
    the channel's target length cut into scenes as long as its finished videos' (or 9 s)."""
    if plans:
        keys = ("scenes", "voice_s", "chars", "motion", "lipsync", "lipsync_windows", "tracks", "cast", "places")
        out = {k: round(_median([float(p.get(k) or 0) for p in plans]) or 0, 1) for k in keys}
        for k in keys:
            if k != "voice_s":
                out[k] = int(round(out[k]))
        return {**out, "source": "history", "from": len(plans)}
    target = float(cfg.get("duration_sec") or 50) if cfg.get("format") == "short" else float(cfg.get("duration_min") or 8) * 60
    done = [v for v in (videos or []) if v.get("status") in DONE and (v.get("meta") or {}).get("scenes") and (v.get("meta") or {}).get("duration")]
    mine = [v for v in done if v.get("channel_id") == cid] or done
    sps = _median([float(v["meta"]["duration"]) / int(v["meta"]["scenes"]) for v in mine[:8]]) or SEC_PER_SCENE
    scenes = max(4, round(target / max(1.5, sps)))
    clips = int(cfg.get("ai_clips") or 0) if _clips_on(cfg, settings or {}) else 0
    talk = min(round(scenes * 0.2), clips) if clips and cfg.get("lip_sync") else 0
    motion = min(round(scenes * 0.15), max(0, clips - talk)) if clips else 0
    return {"scenes": scenes, "voice_s": target, "chars": int(target * CHARS_PER_S), "motion": motion, "lipsync": talk,
            "lipsync_windows": talk, "tracks": max(1, round(target / 180)), "cast": 4, "places": 4, "source": "target"}


# --- where each step runs ----------------------------------------------------------------------------------------------
def where(cfg: dict, step: str, settings: dict) -> str:
    """"rent" | "peer" | "local" for a step's machine work (config.step_where, else the machine's own choice)."""
    w = cfg.get("where") if isinstance(cfg.get("where"), dict) else {}
    if w.get(step) in ("local", "rent", "peer"):
        return w[step]
    if cfg.get("factory") in ("local", "rent"):
        return cfg["factory"]
    mode = settings.get("machine_mode")
    return "rent" if (mode == "rent" if mode else settings.get("gpu_rent")) else "local"


def _voice_engine(cfg: dict) -> str:
    if cfg.get("tts_engine"):
        return str(cfg["tts_engine"])
    try:
        from . import languages

        return str(languages.get(cfg.get("language") or "vi").get("default_engine") or "")
    except Exception:  # noqa: BLE001
        return ""


# --- the estimate ----------------------------------------------------------------------------------------------------
def estimate(cfg: dict, plan: dict, hist: dict | None = None, settings: dict | None = None, prices: dict | None = None) -> dict:
    """The hours and the money of one video of this channel. hist: {"rent": rent_log rows, "videos": [video rows],
    "cid": the channel}; prices: {provider id: USD per unit} for the APIs. Pure: reads nothing."""
    hist, settings, prices = hist or {}, settings or {}, prices or {}
    scenes = max(1, int(plan.get("scenes") or 0))
    img_backend = cfg.get("image_provider") or settings.get("image_backend") or "comfyui"
    music_backend = cfg.get("music_provider") or cfg.get("music_backend") or settings.get("music_backend") or "comfyui"
    engine = _voice_engine(cfg)
    qa = cfg["image_qa"] == "on" if cfg.get("image_qa") in ("on", "off") else bool(settings.get("image_qa", True))
    place = {s: where(cfg, s, settings) for s in ("voice", "image", "clip", "music")}
    need = set()
    if img_backend == "comfyui" and place["clip"] == "rent" and (plan.get("motion") or plan.get("lipsync")):
        need |= {"clips"} | ({"lipsync"} if plan.get("lipsync") else set())
    measured = rent_rates(hist.get("rent") or [], need)
    basis: dict[str, str] = {}

    def r(key: str) -> float:   # a rented-GPU rate: measured, else the fallback
        if key in measured:
            basis[key] = f"đo ({measured[key][1]} mẫu)"
            return measured[key][0]
        basis[key] = "mặc định"
        return FALLBACK[key]

    def rate(step: str, key: str) -> float:   # seconds per unit where the step runs
        w = place[step]
        if w == "local":
            basis.setdefault(f"local_{key}", "mặc định (máy này)")
            return LOCAL.get(key, LOCAL.get(key.replace("_fast", "").replace("_mid", ""), 90.0))
        return r(key) * (PEER_FACTOR if w == "peer" else 1.0)

    sh = stage_history(hist.get("videos") or [], hist.get("cid"))
    rows: list[dict] = []

    def row(stage: str, where_: str, sec: float, units: str = "", api_usd: float = 0.0, gpu_work_s: float = 0.0, ai_from: str = "") -> None:
        h = sh.get(ai_from or stage) or {}   # the AI's money of that stage in the finished videos, per scene
        ai = (h.get("ai_scene") or 0.0) * scenes
        rows.append({"stage": stage, "label": STAGE_LABEL.get(stage, stage), "where": where_, "sec": round(sec), "units": units,
                     "ai_usd": round(ai, 3), "api_usd": round(api_usd, 3), "gpu_work_s": round(gpu_work_s)})

    def plain(stage: str) -> float:   # a stage that is not GPU work: this machine's history, else the rough pace
        h = sh.get(stage)
        if h and h.get("sec"):
            basis[f"{stage}_sec"] = f"đo ({h['n']} video)"
            return float(h["sec_scene"] * scenes if stage in PER_SCENE else h["sec"])
        basis[f"{stage}_sec"] = "mặc định"
        fixed, per = PACE[stage]
        return fixed + per * scenes

    if cfg.get("research", True) or cfg.get("content_type") == "story":
        row("research", "ai", plain("research"))
    row("script", "ai", plain("script"))

    # the voice: an API by the character, VoxCPM2 on a GPU by the line, another engine on this machine
    voice_s = float(plan.get("voice_s") or scenes * SEC_PER_SCENE)
    if prices.get(engine) is not None and engine not in ("voxcpm",):
        usd = float(plan.get("chars") or voice_s * CHARS_PER_S) / 1000 * float(prices[engine])
        row("voice", "api", API_SEC["voice"] * scenes, f"{int(plan.get('chars') or 0):,} ký tự", api_usd=usd)
    elif engine == "voxcpm":
        w = place["voice"]
        sec = voice_s * VOXCPM_LOCAL_RTF if w == "local" else rate("voice", "tts_item_s") * scenes
        row("voice", w, sec, f"{scenes} câu", gpu_work_s=sec if w == "rent" else 0)
    else:
        sec = LOCAL["tts_item_s"] * scenes
        row("voice", "local", sec, f"{scenes} câu")
    h = sh.get("voice") or {}
    if rows[-1]["where"] != "api" and h.get("api_scene"):   # voices of the cast on an API (seen in the history)
        rows[-1]["api_usd"] = round(h["api_scene"] * scenes, 3)

    # the pictures: every scene, the ones the check sends back, the character sheets and places of the sets flow
    per = PICS_PER_SCENE[bool(qa)]
    sheets = (3 * int(plan.get("cast") or 0) + 2 * int(plan.get("places") or 0)) if (cfg.get("owner_gates") or cfg.get("gates_auto")) else 0
    pics = round(scenes * per) + sheets
    if img_backend == "comfyui":
        w = place["image"]
        sec = rate("image", "image_s") * pics
        row("images", w, sec, f"~{pics} ảnh", gpu_work_s=sec if w == "rent" else 0)
    elif img_backend == "placeholder":
        row("images", "none", 1.0 * scenes, "ảnh giả lập")
    else:
        row("images", "api", API_SEC["image"] * pics, f"~{pics} ảnh", api_usd=pics * float(prices.get(img_backend) or 0))

    # the clips: motion clips at the channel's tier, speaking clips by their windows, the rejected ones made again
    redo = 1 + (CLIP_REDO if qa else 0)
    motion, talk, wins = int(plan.get("motion") or 0), int(plan.get("lipsync") or 0), int(plan.get("lipsync_windows") or 0)
    if not _clips_on(cfg, settings):   # the channel's clips turned off since the plan was counted
        motion = talk = 0
    elif not cfg.get("lip_sync"):
        talk = 0
    if motion or talk:
        w = place["clip"]
        tier = "clip_mid_s" if cfg.get("clip_quality") == "mid" else "clip_fast_s"
        if motion:
            sec = rate("clip", tier) * motion * redo
            row("clips", w, sec, f"{motion} clip{' (trung gian 720p)' if tier == 'clip_mid_s' else ''} + ~{round(motion * (redo - 1))} làm lại",
                gpu_work_s=sec if w == "rent" else 0)
        if talk:
            sec = rate("clip", "lipsync_window_s") * wins * redo
            # the clip step's AI money ("clips" in the ledger) is booked once: on the motion clips' row when there is one
            row("lipsync", w, sec, f"{talk} cảnh nói, {wins} đoạn 81 khung", gpu_work_s=sec if w == "rent" else 0,
                ai_from="-" if motion else "clips")

    row("thumbnail", "ai", plain("thumbnail"))

    # the sound: the music (a track a chapter) and the sound effects on a GPU, else an API, then the mix
    tracks = int(plan.get("tracks") or 1)
    gpu_sound, api_music, w = 0.0, 0.0, place["music"]
    if music_backend == "comfyui":
        gpu_sound = rate("music", "music_track_s") * tracks
    elif music_backend not in ("library", "none"):
        api_music = float(prices.get(music_backend) or 0)
    if cfg.get("sfx", True) and w in ("rent", "peer"):
        gpu_sound += rate("music", "sfx_s")
    sec = max(plain("sound"), gpu_sound + 60)
    row("sound", w if gpu_sound else ("api" if api_music else "local"), sec, f"{tracks} bản nhạc" if music_backend == "comfyui" else "",
        api_usd=api_music, gpu_work_s=gpu_sound if w == "rent" else 0)
    row("render", "local", plain("render"))
    for extra in ("upload",):
        if (sh.get(extra) or {}).get("sec"):
            row(extra, "local", float(sh[extra]["sec"]))

    # the rented GPU: rented when its first step starts, kept while a rented step is still ahead of the video (jobs.
    # _gpu_wanted: paid while the peers or this machine work in between), given back GRACE_S after its last step
    price = r("price")
    used = [i for i, x in enumerate(rows) if x["gpu_work_s"]]
    work = sum(x["gpu_work_s"] for x in rows)
    rent = {"rentals": 1 if used else 0, "price": price, "work_h": round(work / 3600, 2)}
    if used:
        boot = r("boot_s")
        idle = sum(x["sec"] for x in rows[used[0]: used[-1] + 1] if not x["gpu_work_s"])
        f_usd = measured.get("failed_usd", (0.0, 0))[0]
        f_h = measured.get("failed_h", (0.0, 0))[0]
        basis["failed_boots"] = f"đo ({measured['failed_usd'][1]} lần hỏng)" if "failed_usd" in measured else "không có số đo"
        hours = (boot + idle + GRACE_S + work) / 3600
        rent.update(boot_min=round(boot / 60, 1), idle_h=round(idle / 3600, 2), hours=round(hours, 2),
                    usd=round(hours * price + f_usd, 2), failed_usd=round(f_usd, 2))
        # its own row: the boot (and the boots that fail first) is waited for; the idle hours and the grace only paid
        rows.insert(used[0], {"stage": "rent_boot", "label": STAGE_LABEL["rent_boot"], "where": "rent", "sec": round(boot + f_h * 3600),
                              "units": f"chờ trong lúc thuê ~{idle / 3600:.1f} giờ" if idle >= 360 else "", "ai_usd": 0.0, "api_usd": 0.0,
                              "gpu_work_s": 0, "gpu_usd": round((boot + idle + GRACE_S) / 3600 * price + f_usd, 3)})
    for x in rows:
        x.setdefault("gpu_usd", round(x["gpu_work_s"] / 3600 * price, 3))
        x["hours"] = round(x["sec"] / 3600, 2)
    total = {"hours": round(sum(x["sec"] for x in rows) / 3600, 1),
             "gpu_usd": round(sum(x["gpu_usd"] for x in rows), 2),
             "api_usd": round(sum(x["api_usd"] for x in rows), 2),
             "ai_usd": round(sum(x["ai_usd"] for x in rows), 2)}
    total["usd"] = round(total["gpu_usd"] + total["api_usd"] + total["ai_usd"], 2)
    writer = str(cfg.get("writer_ai") or settings.get("writer_ai") or "").split("/", 1)[0]
    basis["ai_usd"] = f"đo ({len(_done(hist.get('videos') or [], hist.get('cid')))} video)" if sh else "chưa có video nào làm xong"
    return {"plan": plan, "where": place, "steps": rows, "rent": rent, "total": total, "basis": basis,
            "redo": {"pictures_per_scene": per, "clip_redo": round(redo - 1, 2)},
            "ai_subscription": writer in ("claude_code", "codex"),
            "notes": ["Chưa tính thời gian chờ bạn duyệt ở các bước dừng."]}


# --- read from this machine's data -----------------------------------------------------------------------------------
def _audio_seconds(proj: Path, n: int) -> list[float | None]:
    out: list[float | None] = []
    for i in range(n):
        try:
            with wave.open(str(proj / "audio" / f"{i:03d}.wav"), "rb") as w:
                out.append(w.getnframes() / float(w.getframerate() or 1))
        except (OSError, EOFError, wave.Error):
            out.append(None)
    return out


def _context() -> tuple[dict, dict, dict]:
    from . import config, db, providers, rent

    rows = []
    try:
        rows = [json.loads(x) for x in rent.HISTORY.read_text(encoding="utf-8").splitlines() if x.strip()]
    except (OSError, ValueError):
        pass
    prices = {p["id"]: p.get("price") for p in providers.all_providers() if p.get("id")}
    return {"rent": rows, "videos": db.list_videos()}, config.load_settings(), prices


def _plan_of(cfg: dict, vid: int, settings: dict) -> dict | None:
    from . import config

    f = config.PROJECTS / str(vid) / "storyboard.json"
    try:
        sb = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not sb.get("scenes"):
        return None
    return plan_from_storyboard(cfg, sb, _audio_seconds(f.parent, len(sb["scenes"])), settings)


def for_channel(cid: int) -> dict:
    """The next video of the channel, with its settings now."""
    from . import db

    ch = db.get_channel(cid)
    if not ch:
        raise KeyError("Không có kênh này")
    hist, settings, prices = _context()
    cfg = ch["config"]
    plans = []
    for v in sorted((v for v in hist["videos"] if v["channel_id"] == cid and v["status"] != "cancelled"), key=lambda v: -v["id"]):
        p = _plan_of(cfg, v["id"], settings)
        if p:
            plans.append(p)
        if len(plans) >= 3:
            break
    return estimate(cfg, typical_plan(cfg, plans, hist["videos"], cid, settings), {**hist, "cid": cid}, settings, prices)


def for_video(vid: int) -> dict:
    """This video: its own storyboard when it has one, else as the channel's next; with what it has cost so far."""
    from . import db

    v = db.get_video(vid)
    if not v:
        raise KeyError("Không có video này")
    ch = db.get_channel(v["channel_id"]) or {"config": {}}
    hist, settings, prices = _context()
    cfg = ch["config"]
    plan = _plan_of(cfg, vid, settings)
    if plan is None:
        return {**for_channel(v["channel_id"]), "video": vid}
    out = estimate(cfg, plan, {**hist, "cid": v["channel_id"]}, settings, prices)
    c = (v.get("meta") or {}).get("cost") or {}
    out["spent"] = {"hours": round(float(c.get("work_sec") or 0) / 3600, 1), "ai_usd": round(float(c.get("ai_cost_usd") or 0), 2),
                    "api_usd": round(float(c.get("api_cost_usd") or 0), 2)}
    out["video"] = vid
    return out
