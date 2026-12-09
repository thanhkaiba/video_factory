"""Before a step runs, what it needs is checked on the machine that runs it - and the video STOPS with a plain
Vietnamese message instead of going on without it.

The owner, 2026-12-09: "lỗi đã gặp thì không được lặp lại". The sound step had chosen the sound effects by their names
alone because the machine had no CLAP to listen with (sfx.ears() was None, and it went on quietly); MMAudio, VoxCPM,
ComfyUI's models, an ffprobe that is not there fail the same way: late, or silently. Each step has a function here that
returns the list of problems ([] = the step can run), and require() stops the video before anything is spent.

Every function looks only at THIS machine, so it can run on any of the owner's machines: the per-step machine chooser
calls it here for this machine, and on a peer through the peer's own API (the same function runs there). `where`:
  None     the channel's own choice for the step (config.step_where: "local", "rent", "peer" or "" = this machine)
  "local"  as if this machine ran the whole step itself - what a candidate machine is asked
  "rent"   the rented GPU runs the models; this machine still needs what stays here (ffmpeg, the R2 keys, the ears)
  "peer"   the owner's other machines run the models (their own preflight answers for them) - only for PEER_STEPS
"""
from __future__ import annotations

import socket
import time

from . import config

STEPS = ("voice", "image", "clip", "music", "render")


class PreflightError(RuntimeError):
    pass


def machine_name() -> str:
    return str(config.get("cloud_worker_name") or "").strip() or socket.gethostname() or "này"


# The steps the pipeline really sends to the owner's other machines when a channel (or a video's step, app/steps.py)
# says "peer" (config.channel_overrides): the pictures through their ComfyUI, the voice and the sound step (MMAudio,
# CLAP, the music) as jobs (app/peerjob.py). For the others "peer" still runs HERE, so this machine is checked.
PEER_STEPS = {"image", "voice", "music"}


def _where(cfg: dict, step: str, where: str | None) -> str:
    if where:
        return where
    if step == "render":
        return "local"   # the render always runs here
    w = config.step_where(cfg, step)
    if w == "peer" and step not in PEER_STEPS:
        return "local"
    return w if w in ("rent", "peer") else "local"


_CAPS: dict = {}


def _caps() -> dict:
    """What this machine has (hub.caps: engines, models, keys), read at most once a minute: it asks each engine."""
    from . import hub

    if hub._mem.get("caps"):
        return hub._mem["caps"]
    if not _CAPS.get("v") or time.time() - _CAPS.get("at", 0) > 60:
        _CAPS.update(v=hub.caps(), at=time.time())
    return _CAPS["v"]


def _hub_problems(cfg: dict, prefixes: tuple[str, ...]) -> list[str]:
    """What hub.problems (the portal's long-tested 'can this machine make this channel's videos') says about one step."""
    try:
        from . import hub

        return [p["text"] for p in hub.problems(cfg, _caps()) if p["text"].startswith(prefixes)]
    except Exception:  # noqa: BLE001 - a broken check never stops a video by itself: the step still fails loudly
        return []


def _ffmpeg(what: str) -> list[str]:
    out = []
    for tool in ("ffmpeg", "ffprobe"):
        if not config.find_tool(tool):
            out.append(f"thiếu {tool} ({what}): vào Hệ thống → Cài FFmpeg")
    return out


def _rent_keys() -> list[str]:
    from . import rent

    out = []
    if not all(rent._secret(s, e) for s, e in (("gpu_r2_endpoint", "R2_ENDPOINT"), ("gpu_r2_key_id", "R2_ACCESS_KEY_ID"),
                                               ("gpu_r2_secret", "R2_SECRET_ACCESS_KEY"))):
        out.append("GPU thuê: chưa có địa chỉ và khoá R2 để máy thuê tải model (Cài đặt → GPU thuê)")
    name = str(config.get("gpu_provider") or "vast")
    key = rent._secret("gpu_vast_key", "VF_VAST_API_KEY") if name == "vast" else rent._secret("gpu_runpod_key", "VF_RUNPOD_API_KEY")
    if not key:
        out.append(f"GPU thuê: chưa có API key của {name} (Cài đặt → GPU thuê)")
    return out


def voice(cfg: dict, where: str | None = None) -> list[str]:
    """The voice engine (and its voice) the channel reads with; ffmpeg finishes every line here."""
    from .pipeline import tts

    w = _where(cfg, "voice", where)
    out = _ffmpeg("đọc giọng")
    eng = tts.engine_for(cfg)
    if w == "rent":
        out += _rent_keys()
    if eng == "voxcpm":   # read here or on the rented GPU, the voice's recordings come from this machine
        from . import myvoice

        name = str(cfg.get("tts_voice") or "")
        have = myvoice.names()
        if not (name or have):
            out.append("VoxCPM2: kênh chưa chọn giọng và máy chưa có giọng nào (portal → Giọng của tôi)")
        elif name and name not in have:
            out.append(f"VoxCPM2: máy chưa có giọng \"{name}\" (portal → Giọng của tôi)")
        if w == "local" and not tts.voxcpm_installed():
            out.append("VoxCPM2 chưa cài trên máy (Hệ thống → Cài VoxCPM2)")
    elif w == "local":
        out += _hub_problems(cfg, ("Giọng đọc", "Ngôn ngữ"))
    return out


def image(cfg: dict, where: str | None = None) -> list[str]:
    """ComfyUI and every model file of the channel's picture workflow (or the image API's key)."""
    w = _where(cfg, "image", where)
    out = _qa_ai(cfg)
    if w == "rent":
        return out + _rent_keys()
    if w == "peer":
        return out   # each peer answers for its drawing; the checks run here
    return out + _hub_problems(cfg, ("Ảnh", "Giữ mặt", "Chất lượng"))


def _qa_ai(cfg: dict) -> list[str]:
    """The AI that looks at every picture runs on THIS machine wherever the picture is drawn. Without it the pictures
    went through unchecked (jobs: qa = image_qa and script.has_key()) - Tập 4's collages came back that way."""
    from . import llm

    qa = cfg["image_qa"] == "on" if cfg.get("image_qa") in ("on", "off") else bool(config.get("image_qa"))
    if not qa or str(cfg.get("image_provider") or config.get("image_backend") or "") == "placeholder":
        return []
    try:
        with llm.channel(cfg):
            ok = llm.ready("writer")
    except Exception:  # noqa: BLE001
        return []
    return [] if ok else ["Kiểm ảnh: AI kiểm ảnh chưa dùng được trên máy (đăng nhập Claude Code hoặc nhập key ở Cài đặt): ảnh sẽ không được kiểm"]


def clip(cfg: dict, where: str | None = None) -> list[str]:
    """Wan 2.2 (and InfiniteTalk for lip sync) when the channel makes AI clips."""
    if int(cfg.get("ai_clips") or 0) <= 0 and not cfg.get("lip_sync"):
        return []
    w = _where(cfg, "clip", where)
    if w == "rent":
        return _rent_keys()
    if w == "peer":
        return []
    out = []
    try:
        caps = _caps()
        if int(cfg.get("ai_clips") or 0) > 0 and not (caps.get("models") or {}).get("wan22_i2v"):
            out.append("Clip AI: máy thiếu model Wan 2.2 (Hệ thống → model Wan 2.2)")
    except Exception:  # noqa: BLE001
        pass
    return out


def _sfx_problems(cfg: dict, w: str) -> list[str]:
    from .pipeline import sfx

    if not cfg.get("sfx", True) or cfg.get("sfx_api"):
        return []   # no sound effects, or each made for exactly its words by an API (nothing to listen to)
    if w == "peer":
        return []   # the step on another of the owner's machines: it listens there, and answers for it (lender())
    out = []
    # the listening runs HERE whoever makes the sounds (sfx.find: "chosen and listened to here, as always")
    reason = sfx.no_ears_reason()
    if reason:
        out.append(reason)
    if w == "local" and not config.rented() and sfx.mm_python().exists() and not sfx.mm_ready() \
            and sfx._GEN_FAILED.get("mmaudio", 0) < time.time():
        out.append("MMAudio cài dở: thiếu file weights (Hệ thống → Cài MMAudio lại)")
    return out


def music(cfg: dict, where: str | None = None) -> list[str]:
    """The step 'sound': the music model and the sound effects' ears (CLAP)."""
    w = _where(cfg, "music", where)
    out = _ffmpeg("trộn âm thanh")
    if w == "rent":
        out += _rent_keys()
    elif w == "local":
        out += _hub_problems(cfg, ("Nhạc",))
    return out + _sfx_problems(cfg, w)


def render(cfg: dict, where: str | None = None) -> list[str]:
    """ffmpeg and ffprobe as a usable pair (ffprobe reads each voice's length: Tập 4 stopped on one)."""
    return _ffmpeg("dựng video")


CHECKS = {"voice": voice, "image": image, "clip": clip, "music": music, "render": render}


def lender(step: str, cfg: dict) -> list[str]:
    """What THIS machine lacks to run `step` for another of the owner's machines (GET /api/peer/preflight): only the
    part that runs here for it. The voice's recordings, the picture check's AI and the mix stay on the machine that
    asks, so they are not asked here."""
    cfg = {**_defaults(), **(cfg or {})}
    out: list[str] = []
    if step == "voice":
        from .pipeline import tts

        if tts.engine_for(cfg) == "voxcpm" and not tts.voxcpm_installed():
            out.append("VoxCPM2 chưa cài trên máy (Hệ thống → Cài VoxCPM2)")
    elif step == "music":
        out += _hub_problems(cfg, ("Nhạc",))
        if cfg.get("sfx", True) and not cfg.get("sfx_api"):
            from .pipeline import sfx

            reason = sfx.no_ears_reason()
            if reason:
                out.append(reason)
    elif step == "image":
        out += _hub_problems(cfg, ("Ảnh", "Giữ mặt", "Chất lượng"))
    elif step == "clip":
        out += clip(cfg, "local")
    return list(dict.fromkeys(out))


def check(step: str, cfg: dict, where: str | None = None) -> list[str]:
    """The problems of one step on this machine ([] = it can run). Unknown steps have none."""
    fn = CHECKS.get(step)
    if not fn:
        return []
    cfg = {**_defaults(), **(cfg or {})}
    return list(dict.fromkeys(fn(cfg, where)))


def check_all(cfg: dict, steps=STEPS, where: dict | None = None) -> dict[str, list[str]]:
    """{step: problems} for the steps that have any."""
    out = {}
    for s in steps:
        got = check(s, cfg, (where or {}).get(s))
        if got:
            out[s] = got
    return out


LABEL = {"voice": "Đọc giọng", "image": "Vẽ ảnh", "clip": "Clip AI", "music": "Âm thanh", "render": "Dựng video"}


def message(problems: dict[str, list[str]]) -> str:
    return f"Máy {machine_name()} chưa đủ để chạy: " + " · ".join(
        f"{LABEL.get(s, s)}: {'; '.join(p)}" for s, p in problems.items())


def steps_left(vid: int, scenes: list[dict], v: dict | None = None) -> tuple[str, ...]:
    """The steps a video still has to run: a voice or a picture already made is not asked for again (a video taken up
    on another machine after its voices were read needs no voice engine there); a pictures-only run is pictures."""
    from . import jobs

    if jobs.pictures_only(v):
        return ("image",)
    files = [jobs.scene_files(vid, i) for i in range(len(scenes))]
    return tuple(s for s, todo in (("voice", any(not f[0].exists() for f in files)), ("image", any(not f[1].exists() for f in files)),
                                   ("clip", True), ("music", True), ("render", True)) if todo)


def require(cfg: dict, steps=STEPS, log=None) -> None:
    """Stop (PreflightError) before the steps run when this machine lacks what they need; the message says what and
    how to fix it. Called once a video's script is approved, before any voice is read or GPU rented."""
    got = check_all(cfg, steps)
    if got:
        msg = message(got)
        if log:
            log(msg)
        raise PreflightError(msg)


def _defaults() -> dict:
    try:
        from . import db

        return dict(db.CHANNEL_DEFAULTS)
    except Exception:  # noqa: BLE001
        return {}
