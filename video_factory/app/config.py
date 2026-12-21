"""Paths and user settings (stored in data/settings.json)."""
from __future__ import annotations

import json
import os
import shutil
import sys
import threading
from contextlib import contextmanager
from pathlib import Path

# Every child process (voice workers, pip, ComfyUI) must read and print UTF-8. On Windows a piped
# Python otherwise uses the legacy code page and crashes on the first Vietnamese or Japanese character it prints.
os.environ.setdefault("PYTHONUTF8", "1")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")

# Packaged .exe (build.bat) vs. running from source. When frozen, writable files (data, tools,
# models, languages.json) live NEXT TO the .exe so they persist and can be copied between installs,
# while read-only resources (workflows, engine_workers, static) come from the PyInstaller bundle.
if getattr(sys, "frozen", False):
    BASE = Path(sys.executable).resolve().parent
    BUNDLE = Path(getattr(sys, "_MEIPASS", BASE))
else:
    BASE = BUNDLE = Path(__file__).resolve().parent.parent
ROOT = BASE
DATA = Path(os.environ.get("VF_DATA_DIR", BASE / "data"))
TOOLS = BASE / "tools"
WORKFLOWS = BUNDLE / "workflows"
ENGINE_WORKERS = BUNDLE / "engine_workers"
LANGUAGES_FILE = BASE / "languages.json"
PROJECTS = DATA / "projects"
FONTS = DATA / "fonts"
MUSIC = DATA / "music"
VOICES = DATA / "voices"  # reference clips for voice cloning
SETTINGS_FILE = DATA / "settings.json"
IS_WINDOWS = sys.platform.startswith("win")

for _d in (DATA, TOOLS, PROJECTS, FONTS, MUSIC, VOICES):
    _d.mkdir(parents=True, exist_ok=True)

# In the packaged app, languages.json is user-editable and lives next to the .exe; seed it from the
# bundle on first run so adding a language works the same as from source.
if getattr(sys, "frozen", False):
    for _name in ("languages.json", "providers.json"):
        _dst = BASE / _name
        _src = BUNDLE / _name
        if not _dst.exists() and _src.exists():
            try:
                shutil.copyfile(_src, _dst)
            except OSError:
                pass

DEFAULTS: dict = {
    # Claude
    "anthropic_api_key": "",
    # Sign-ins for the AI command-line tools on a machine nobody logs in to by hand (normally read from the server):
    "claude_code_token": "",  # what `claude setup-token` prints: a one-year token for the owner's Claude subscription
    "codex_api_key": "",  # an API key for Codex (CODEX_API_KEY)
    "codex_auth_json": "",  # or the contents of ~/.codex/auth.json from a machine signed in with ChatGPT
    "claude_model": "claude-opus-5-5",
    "claude_effort": "medium",
    "writer_ai": "",  # "provider/model" — picks AI and model together ("" = derive from legacy below)
    "reviewer_ai": "",  # "" = same as writer; else "provider/model"
    "fallback_ai": "claude_code/claude-opus-5-5",  # used when the chosen AI runs out of quota ("" = wait instead)
    "llm_provider": "anthropic",  # legacy (read as fallback)
    "codex_model": "",  # Codex model (empty = Codex CLI default); applies whenever Codex is used
    "reviewer_provider": "same",  # legacy
    "reviewer_model": "",  # legacy
    "review_rounds": 1,
    # Images
    "image_backend": "comfyui",  # comfyui | placeholder | <provider id from providers.json>
    "provider_budgets": {},  # {provider name: USD the owner loaded}; shown against tracked spend
    # The cloud portal: this machine as a worker that the owner drives from a web page on Firebase
    "cloud_enabled": False,
    "worker_locked": False,
    "logs_auto_send": True,  # a paired worker sends a full log bundle to the portal once a day and after a failure  # set once this machine has paired with the portal by code: from then on it only works as a worker
    "cloud_pairing": "",  # the pairing code the portal issued for this machine (holds its own key)
    "cloud_mode": "",  # "" = a worker of the portal | "sync" = runs by itself and only puts its channels on the server
    "cloud_db_url": "",  # the project's Realtime Database address
    "cloud_owner_uid": "",  # the owner's user id, shown by the portal after signing in
    "cloud_worker_name": "",  # how this machine is called in the portal
    "cloud_roles": "both",  # what this machine does: both | gpu (makes videos, asks an AI machine to write) | ai (only writes for the others)
    "cloud_bucket": "",  # Firebase Storage bucket, for showing videos in the portal
    "cloud_service_account": "",  # JSON key of a service account of the project (stays on this machine)
    "cloud_storage_url": "",  # empty = Firebase Storage itself; another address is only for testing
    "fb_app_id": "",  # the owner's Meta app, for logging in to Facebook from this app
    "fb_app_secret": "",
    "fb_graph_url": "",  # empty = Facebook itself; another address is only for testing
    "auto_update": "idle",  # off | idle (install a new version when nothing is being made) | now (pause the queue and install at once)
    "sfx_web": True,  # sound effects with no other source are taken from a free public-domain library on the web
    "provider_keys": {},  # {replicate, openai, fal, bfl, elevenlabs: "<api key>"} for API providers
    "comfy_url": "http://127.0.0.1:8188",
    # other machines on this network whose ComfyUI draws pictures and thumbnails too (images.helpers), e.g.
    # "http://192.168.1.20:8188"; their ComfyUI runs with --listen and the port open to the network
    "comfy_helpers": "",
    # "Dùng máy phụ": the owner's other machines that are free draw this machine's pictures too, through the hub
    # (app/helper.py); help_* says which work they may take (only the pictures and thumbnails so far)
    "helpers_on": False,
    "help_images": True,
    "help_hf_space": False,   # scene pictures also drawn on the free FLUX 3 Klein Space with hf_token (images.SPACE)
    "help_audio": False,
    "help_clips": False,
    "help_script": False,
    "helper_machines": "",   # only these machines (ids, comma separated); empty = any free one
    # this machine draws pictures for another of the owner's machines when it has nothing of its own to do
    "lend_gpu": True,
    "login_alarm": False,   # say out loud when Claude Code is signed out (loginalarm.py): off, the owner 2026-12-07
    "peer_commands": True,   # the owner's other machines may send this one commands (app/peers.py tell): on by default
    "comfy_dir": "",  # empty = tools/ComfyUI
    "comfy_autostart": True,
    "comfy_extra_args": "",
    "image_workflow": "qwen_image_2_1.json",
    "image_long_edge": 1344,  # 1344 -> 1344x768, 1920 -> 1920x1088
    "image_qa": True,  # Claude looks at each image and asks for a retry when it is off
    "lan_access": False,    # other PCs on the home network may open the app by this machine's IP (always signed in; needs a restart)
    "video_pin": True,      # each video opens on this machine's own page only with its PIN (the portal shows it)
    "pin_secret": "",       # signs "this browser typed the PIN" (made once, never shown)
    "overlap_jobs": True,   # the next video starts while this one renders (off on a machine short of memory)
    "write_ahead": True,    # the next video's script is written while this one holds the graphics card
    "keep_cool": False,   # the graphics card rests between jobs once it reaches keep_cool_hot degrees, until keep_cool_ok
    "keep_cool_hot": 85,
    "keep_cool_ok": 78,
    "image_steps": 0,  # sampling steps for local pictures; 0 = what the workflow says
    # each staged scene's place rendered in 3D (blockout.py, Blender) from the shot's camera, given as the layout reference
    "blockout_refs": True,
    "ref_megapixels_max": 0.6,  # the most one reference picture gets (a full megapixel doubled a picture's time)
    "image_sec_per_scene": 110,  # the picture stage's time budget per scene still to draw; past it, rejected pictures are not drawn again
    "image_qa_retries": 2,  # how many times to re-generate an image the QA rejects (bad hands etc.)
    "redraw_cap": 3,  # checked tries a scene picture may use in all, across restarts (redraws.py); the owner's flag gives them back
    # free local face keeping (setup/faces.py): set up by itself on GPUs that run FLUX 3 Klein
    "local_faces_auto": True,
    "local_faces_done": False,
    "local_faces_state": "",  # running | token_none | token_bad | token_terms | disk | comfy_busy | comfy_unknown | error | done | not_eligible
    "local_faces_msg": "",
    "local_faces_nodes_ok": False,
    "local_faces_token_ok": False,
    "local_faces_tested": False,
    "face_max_shots": 10,  # close shots per video drawn from character portraits (the costly reference model)
    "continuity_redraws": 8,  # scenes the whole-video continuity check may redraw, once each
    "torch_index": "cu128",
    "hf_token": "",
    "borrow_pairing": "",   # a pairing code used only to ask the owner's other machines to draw (cloud.borrowing): the machine stays its own
    "hf_trial_tokens": "",   # the team's other Hugging Face tokens, one per line: the free trial bench only (trialspace.py)
    "asr_model": "small",  # faster-whisper model that recognises speech in Vietsub source videos
    # Voice engines (HTTP)
    "aivis_url": "http://127.0.0.1:10101",
    "fish_url": "http://127.0.0.1:8080",  # a Fish Audio S2 Pro server (fish-speech tools/api_server.py) running in WSL or Docker
    "voicevox_url": "http://127.0.0.1:50021",
    "openai_tts_url": "",
    "openai_tts_key": "",
    "audd_token": "",   # AudD music recognition (used first when set; the owner's pick after ACRCloud blocked the signup)
    "acr_host": "",     # ACRCloud music recognition (copyrighted music under a dubbed film, pipeline/musiccheck.py)
    "acr_key": "",
    "acr_secret": "",
    # Render
    "video_encoder": "auto",  # auto | h264_nvenc | libx264
    "fps": 30,
    "crossfade": 0.4,
    "music_volume": 0.08,
    "music_backend": "comfyui",  # comfyui (ACE-Step) | library (data/music) | none
    "music_workflow": "music_ace_step_1_5_xl_turbo.json",
    "video_workflow": "video_wan2_2_i2v.json",  # image -> short AI clip for highlighted scenes
    "clip_height": 480,  # 480 or 720
    # YouTube
    "youtube_client_secret": "",  # JSON text of the OAuth client (Desktop app)
    "handoff_lan": True,       # a video handed to another machine goes over the local network first (Storage only if that fails)
    "handoff_lan_port": 8766,  # the port this machine offers its handed-over videos on (only that folder, each file behind its own key)
    "google_login_client": "",  # JSON of the Google OAuth client used to sign in to the app (empty: the YouTube client)
    "claude_ok": False,  # a test call through Claude Code succeeded (so it is signed in)
    "setup_done": False,  # first-run setup (machine analysis) finished or skipped
    "onboard_done": False,
    "local_image": None, "local_voice": None, "local_music": None,   # this machine's own models offered in Xưởng (None: unless machine_mode is "rent")
    "machine_mode": "",  # chosen on first run: "local" (models on this machine's card) or "rent" (GPU rented by the hour: the machine pages are hidden)  # the first-run "import from an old install" card was used or dismissed
    # Self-healing (app/selfheal.py): watch video generation, apply safe workarounds, report or fix bugs
    "selfheal_enabled": True,  # watch failures and apply safe workarounds (retry, reinstall a tool, switch image source)
    "selfheal_ai": "claude_code/claude-sonnet-5-5",  # the AI that diagnoses failures ("provider/model")
    "selfheal_report": False,  # email an error report (keys and personal paths removed) to the developer
    "selfheal_dev": False,  # developer machine: Claude fixes the code in selfheal_repo and opens a pull request
    "selfheal_repo": "",  # path to a git clone of the app's repository (developer machine only)
    "selfheal_max_fixes": 3,  # code fixes per day at most
    # "GPU thuê" (app/rent.py): every GPU step (pictures, AI clips, music, VoxCPM2, MMAudio, Whisper) runs on a GPU rented
    # by the hour for the batch, then the machine is destroyed. This machine keeps the script, the edit, the render and
    # the uploads. Off by default; only with the portal (cloud) off.
    "gpu_rent": False,
    "gpu_image_model": "flux3",     # the pictures' model on the rented machine: flux3 (Klein) | qwen21 (Qwen-Image 2.1)
    "gpu_provider": "vast",         # vast | runpod: the first one asked (Vast.ai: more cards, cheaper)
    "gpu_fallback": True,           # no card at the price on the first provider: try the other one (when it has a key)
    "gpu_runpod_key": "",           # RunPod API key (or env VF_RUNPOD_API_KEY)
    "gpu_vast_key": "",             # Vast.ai API key (or env VF_VAST_API_KEY)
    "gpu_type": "RTX 4090, RTX 5090",   # cards accepted, cheapest first (RunPod gets "NVIDIA GeForce ..." added)
    "gpu_max_price": 0.7,           # USD an hour at most; a dearer card is not rented
    "gpu_min_ram_gb": 64,           # the host's RAM (Wan 2.2 14B is loaded through it)
    "gpu_min_reliability": 0.98,    # Vast.ai: the host's record
    "gpu_min_inet_mbps": 500,       # Vast.ai: ~75 GB of models come from R2 at every boot
    "gpu_image": "ghcr.io/thanhkaiba/vf-gpu:latest",
    "gpu_disk_gb": 150,             # the models of a full batch are ~75 GB, plus the image and the work
    "gpu_idle_minutes": 20,         # the rented machine deletes itself after this long without a request AND with nothing left to do
    "gpu_max_hours": 8,             # ...and after this long whatever happens
    "gpu_boot_minutes": 45,         # longest wait for it to be ready (models pulled, ComfyUI up)
    "gpu_registry_auth": "",        # RunPod: id of saved registry credentials, when the image on GHCR is private
    "gpu_r2_endpoint": "",          # Cloudflare R2 (S3 API) holding the models: https://<account>.r2.cloudflarestorage.com
    "gpu_r2_key_id": "",            # a READ-ONLY R2 token for the models bucket (or env R2_ACCESS_KEY_ID / R2_SECRET_ACCESS_KEY / R2_ENDPOINT)
    "gpu_r2_secret": "",
    "gpu_r2_work_bucket": "vf-work",   # where the rented machine copies every result (the safety net, app/r2.py)
    "gpu_r2_work_endpoint": "",     # (empty: the models' endpoint)
    "gpu_r2_work_key_id": "",       # an R2 token limited to the work bucket (read and write)
    "gpu_r2_work_secret": "",
    "gpu_cf_api_token": "",         # optional: a Cloudflare API token that may make R2 temporary credentials (the rented
                                    # machine then gets keys for its rental only, limited to r/, instead of the bucket's key)
    "gpu_destroy_key": "",          # optional: a key the machine uses to delete itself (else the provider's own pod key)
    "shutdown_when_done": False,    # turn this PC off once every video is made and uploaded and no GPU is rented
    "autostart": False,             # start with Windows, hidden (a portal worker always does)
    "port": 8765,
}

_lock = threading.Lock()


def _read_unlocked() -> dict:
    data = dict(DEFAULTS)
    if SETTINGS_FILE.exists():
        try:
            data.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            pass
    return data


def load_settings() -> dict:
    with _lock:
        return _read_unlocked()


def save_settings(patch: dict) -> dict:
    # Read-modify-write under one lock so concurrent saves don't clobber each other's changes.
    with _lock:
        current = _read_unlocked()
        current.update({k: v for k, v in patch.items() if k in DEFAULTS})
        SETTINGS_FILE.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    return current


# Values the server handed to this machine (API keys and the like, when it is paired with the portal).
# They live in memory only: nothing read from the server is written to this machine's settings file.
OVERLAY: dict = {}
# Settings a channel overrides (its quality, its image model), for the thread working on one of its videos
# only: the job runner for a whole video, a request thread for one picture or thumbnail of it.
_run = threading.local()
QUALITY = {"hd": {"image_long_edge": 1344, "clip_height": 480}, "fhd": {"image_long_edge": 1920, "clip_height": 720}}


# A channel's Xưởng says, step by step, where each step's machine work runs: this machine ("local") or the rented GPU
# ("rent"); a step given to an API runs at that API whatever this says. "where" {step: "local"|"rent"} per step, else
# the channel's "factory" for all, else the machine's own choice (""). A video's thread switches as it goes (use_step).
STEPS = ("voice", "image", "clip", "music")
STEP_OF_STAGE = {"voice": "voice", "transcribe": "voice", "dub": "voice", "refs": "image", "images": "image", "sheets": "image",
                 "thumbnail": "image", "clips": "clip", "sfx": "music", "sound": "music"}


def step_where(cfg: dict, step: str) -> str:
    if step == "music" and cfg.get("sound_on_peer"):
        # the channel's "nhạc và tiếng động trên máy mượn" (owner, 2026-12-19): the sound step's music, sound effects
        # and their listening go to another of the owner's machines as jobs; this machine needs none of them installed
        return "peer"
    w = cfg.get("where") if isinstance(cfg.get("where"), dict) else {}
    if w.get(step) in ("local", "rent", "peer"):   # peer: the owner's other machines only (app/peers.py), not this one
        return w[step]
    return cfg["factory"] if cfg.get("factory") in ("local", "rent") else ""


def step_rented(cfg: dict, step: str) -> bool:
    """Does this step of the channel's videos run on the rented GPU?"""
    w = step_where(cfg, step)
    if w:
        return w == "rent"
    s = load_settings()
    return s.get("machine_mode") == "rent" if s.get("machine_mode") else bool(s.get("gpu_rent"))


def channel_overrides(cfg: dict, step: str = "") -> dict:
    out = dict(QUALITY.get(str(cfg.get("quality") or ""), {}))
    if cfg.get("image_workflow"):
        out["image_workflow"] = cfg["image_workflow"]
    w = step_where(cfg, step or "image")   # outside a step (a portrait, a redrawn picture): where its pictures are drawn
    if w:
        out["gpu_rent"] = w == "rent"
    if w == "peer":   # drawn by the owner's other machines, never here: their 16 GB cards take Klein int8
        out.update(peer_only=True, helpers_on=True, help_images=True, image_workflow="flux3_klein_int8.json")
        # the voice, the sounds and the music are sent there as jobs (app/peerjob.py); a video's step may name the
        # machine (app/steps.py: where_peer), else any free one
        picks = cfg.get("where_peer") if isinstance(cfg.get("where_peer"), dict) else {}
        out["peer_pick"] = str(picks.get(step or "image") or "*")
        if step in ("voice", "music"):
            out["peer_step"] = True
        if step == "clip":
            out["help_clips"] = True
    if cfg.get("gpu_provider") in ("vast", "runpod"):
        out["gpu_provider"] = cfg["gpu_provider"]
    if cfg.get("image_provider") == "flow":   # pictures drawn on Google Flow (app/flowdraw.py): no ComfyUI is leased for them
        out["flow_images"] = True
    if cfg.get("image_qa") in ("on", "off"):   # the AI's look at each picture and clip, for this channel ("": the machine's)
        out["image_qa"] = cfg["image_qa"] == "on"
    if cfg.get("clip_quality") in CLIP_QUALITY:   # "mid": Wan 2.2 at 720p, its first steps without the speed LoRA
        out.update(clip_quality=cfg["clip_quality"], clip_height=CLIP_QUALITY[cfg["clip_quality"]][1])
    return out


def use_channel(cfg: dict | None) -> None:
    """This thread now works for that channel (None: for no channel)."""
    _run.vals = channel_overrides(cfg) if cfg else {}


def use_step(cfg: dict | None, stage: str) -> None:
    """A video's thread enters a stage: its step's place (this machine or the rented GPU) applies from now on (and to
    the threads it starts, which copy these values)."""
    _run.vals = channel_overrides(cfg, STEP_OF_STAGE.get(stage, "")) if cfg else {}


@contextmanager
def for_channel(cfg: dict | None):
    prev = getattr(_run, "vals", {})
    use_channel(cfg)
    try:
        yield
    finally:
        _run.vals = prev


# While "GPU thuê" is on, the GPU work runs on the rented machine with the models it pulls there, whatever this machine
# (or a channel) would pick for itself: FLUX 3 Klein bf16 (a 24 GB card, never the int8 of the 16 GB laptop), Wan 2.2
# fp8_scaled, ACE-Step SFT. No other machine draws (no helpers, no lending). The machine's address (comfy_url) is put in
# REMOTE by app/rent.py while one is rented.
RENTED = {"image_workflow": "flux3_klein.json", "video_workflow": "video_wan2_2_i2v.json", "music_workflow": "music_ace_step_1_5_xl_sft.json",
          "comfy_helpers": "", "helpers_on": False, "lend_gpu": False, "comfy_autostart": False}
REMOTE: dict = {}
# "gpu_image_model": the pictures' model on the rented machine (it pulls only that one: VF_IMAGE_MODEL)
RENTED_IMAGE = {"flux3": "flux3_klein.json", "qwen21": "qwen_image_2_1_bf16.json"}
# A channel's "clip_quality" (owner, 2026-12-08: "đổi cấu hình sang trung gian"): the clip workflow and height. "mid" runs
# Wan 2.2's first 2 of 8 steps without the 4-step LoRA at CFG 3.5 (the motion is set in the early high-noise steps, and
# the LoRA at CFG 1 is what makes clips stand still), then the LoRA for the rest; same model files, ~3x the GPU time.
CLIP_QUALITY = {"fast": ("video_wan2_2_i2v.json", 480), "mid": ("video_wan2_2_i2v_hybrid.json", 720)}


def rented_image_model() -> str:
    m = str(load_settings().get("gpu_image_model") or "flux3")
    return m if m in RENTED_IMAGE else "flux3"


def rented() -> bool:
    """Is "GPU thuê" on? (for the channel this thread works for, when it chose; else for the machine)"""
    vals = getattr(_run, "vals", None) or {}
    return bool(vals["gpu_rent"] if "gpu_rent" in vals else load_settings().get("gpu_rent"))


def get(key: str):
    settings = load_settings()
    if rented():
        if key in REMOTE:
            return REMOTE[key]
        if key == "image_workflow":
            return RENTED_IMAGE[rented_image_model()]
        if key == "video_workflow":
            q = (getattr(_run, "vals", None) or {}).get("clip_quality") or settings.get("clip_quality")
            return CLIP_QUALITY.get(str(q or ""), (RENTED[key],))[0]
        if key in RENTED:
            return RENTED[key]
    vals = getattr(_run, "vals", None)
    if vals and key in vals:
        return vals[key]
    own = settings.get(key, DEFAULTS.get(key))
    if key in OVERLAY:
        if key == "provider_keys":
            return {**(own or {}), **{k: v for k, v in OVERLAY[key].items() if v}}
        return OVERLAY[key] or own
    return own


def comfy_dir() -> Path:
    custom = get("comfy_dir")
    return Path(custom) if custom else TOOLS / "ComfyUI"


_found_tools: dict[str, str | None] = {}


def _on_path(exe: str) -> list[Path]:
    out: list[Path] = []
    for d in os.environ.get("PATH", "").split(os.pathsep):
        p = Path(d.strip().strip('"')) / exe
        if d.strip() and p.is_file() and p not in out:
            out.append(p)
    return out


def _ffmpeg_capable(path: Path) -> bool:
    """Old builds bundled by other programs (ImageMagick ships ffmpeg 4.2) lack filters the renderer uses."""
    import subprocess

    try:
        r = subprocess.run([str(path), "-hide_banner", "-filters"], capture_output=True, text=True, errors="replace",
                           timeout=20, stdin=subprocess.DEVNULL, creationflags=0x08000000 if IS_WINDOWS else 0)
        return " xfade " in r.stdout
    except (OSError, subprocess.SubprocessError):
        return False


def find_tool(name: str) -> str | None:
    """Locate ffmpeg/ffprobe as a pair from one build that the renderer can use: the copy in tools/ first,
    then each ffmpeg on PATH in order. A build is used only if its ffmpeg has the filters the renderer needs
    (ImageMagick ships ffmpeg 4.2 without xfade, often first on PATH) and an ffprobe sits next to it.
    None means no usable build: the setup page then offers to install one into tools/.
    """
    if name not in ("ffmpeg", "ffprobe"):
        return shutil.which(name)
    hit = _found_tools.get(name)
    if hit and Path(hit).is_file():
        return hit
    ext = ".exe" if IS_WINDOWS else ""
    cands = [p for p in (TOOLS / "ffmpeg" / "bin" / f"ffmpeg{ext}", TOOLS / "ffmpeg" / f"ffmpeg{ext}") if p.is_file()]
    cands += [p for p in _on_path(f"ffmpeg{ext}") if p not in cands]
    for ff in cands:
        probe = ff.parent / f"ffprobe{ext}"
        if probe.is_file() and _ffmpeg_capable(ff):
            _found_tools.update(ffmpeg=str(ff), ffprobe=str(probe))  # only a usable pair is cached
            return _found_tools[name]
    return None


def ffmpeg_ready() -> bool:
    """A usable ffmpeg + ffprobe pair exists (what setup checks before calling FFmpeg installed)."""
    return bool(find_tool("ffmpeg") and find_tool("ffprobe"))
