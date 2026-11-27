"""System page: what is installed, what is missing, and one-click installers."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from .. import config
from ..pipeline import fonts, images, render, script, tts
from . import comfy, tasks

FFMPEG_ZIP = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
COMFY_ZIP = "https://github.com/comfyanonymous/ComfyUI/archive/refs/heads/master.zip"
HF = "https://huggingface.co/{repo}/resolve/main/{path}"

# ComfyUI model sets: (repo, path in repo, folder under ComfyUI/models)
MODEL_SETS = {
    "z_image_turbo": {
        "title": "Z-Image Turbo (ảnh, ~21 GB, chạy được từ 12 GB VRAM)",
        "workflow": "z_image_turbo.json",
        "files": [
            ("Comfy-Org/z_image_turbo", "split_files/diffusion_models/z_image_turbo_bf16.safetensors", "diffusion_models"),
            ("Comfy-Org/z_image_turbo", "split_files/text_encoders/qwen_3_4b.safetensors", "text_encoders"),
            ("Comfy-Org/z_image_turbo", "split_files/vae/ae.safetensors", "vae"),
        ],
    },
}
F5_REPO = "hynt/F5-TTS-Vietnamese-ViVoice"


def _venv_python(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if config.IS_WINDOWS else "bin/python")


def gpu() -> dict:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return {"ok": False, "detail": "Không thấy GPU NVIDIA (nvidia-smi). Sinh ảnh local cần GPU NVIDIA."}
    try:
        out = subprocess.run([exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=15).stdout.strip()
        name, mem = [x.strip() for x in out.splitlines()[0].split(",")]
        return {"ok": True, "detail": f"{name}, {int(mem) / 1024:.0f} GB VRAM", "vram_gb": int(mem) / 1024}
    except Exception as e:
        return {"ok": False, "detail": f"nvidia-smi lỗi: {e}"}


def _hf_headers() -> dict:
    tok = config.get("hf_token")
    return {"Authorization": f"Bearer {tok}"} if tok else {}


def _pip(py: Path, args: list[str], log) -> None:
    tasks.shell([py, "-m", "pip", "install", "--disable-pip-version-check", *args], log)


def _torch_index() -> str:
    idx = config.get("torch_index") or "cu128"
    return "https://download.pytorch.org/whl/" + (idx if gpu()["ok"] else "cpu")


# --- installers ---------------------------------------------------------------
def install_ffmpeg(log) -> None:
    if not config.IS_WINDOWS:
        raise RuntimeError("Trên Linux/macOS hãy cài bằng trình quản lý gói: apt install ffmpeg / brew install ffmpeg")
    zip_path = config.TOOLS / "ffmpeg.zip"
    tasks.download(FFMPEG_ZIP, zip_path, log)
    log("Giải nén...")
    tasks.unzip(zip_path, config.TOOLS / "ffmpeg")
    zip_path.unlink(missing_ok=True)


def install_fonts(lang: str):
    def fn(log):
        for fname, _, url in fonts.missing_downloads(lang):
            tasks.download(url, config.FONTS / fname, log)

    return fn


def install_comfy(log) -> None:
    d = config.comfy_dir()
    if not (d / "main.py").exists():
        zip_path = config.TOOLS / "comfyui.zip"
        tasks.download(COMFY_ZIP, zip_path, log)
        log("Giải nén ComfyUI...")
        tasks.unzip(zip_path, d)
        zip_path.unlink(missing_ok=True)
    venv = d / ".venv"
    if not _venv_python(venv).exists():
        tasks.shell([sys.executable, "-m", "venv", venv], log)
    py = _venv_python(venv)
    log("Cài PyTorch (vài GB, có thể mất 10-20 phút)...")
    _pip(py, ["torch", "torchvision", "torchaudio", "--index-url", _torch_index()], log)
    _pip(py, ["-r", d / "requirements.txt"], log)


def install_models(key: str):
    def fn(log):
        if not (config.comfy_dir() / "main.py").exists():
            raise RuntimeError("Hãy cài ComfyUI trước (hoặc đặt đường dẫn ComfyUI có sẵn ở trang Cài đặt).")
        for repo, path, folder in MODEL_SETS[key]["files"]:
            dest = comfy.models_dir() / folder / Path(path).name
            if dest.exists():
                log(f"Đã có {dest.name}")
                continue
            tasks.download(HF.format(repo=repo, path=path), dest, log, _hf_headers())

    return fn


def install_vieneu(log) -> None:
    venv = config.TOOLS / "engines" / "vieneu" / ".venv"
    if not _venv_python(venv).exists():
        tasks.shell([sys.executable, "-m", "venv", venv], log)
    _pip(_venv_python(venv), ["vieneu"], log)
    log("Tải model giọng đọc lần đầu (chạy thử một câu)...")
    tts.vieneu_voices(refresh=True)


def install_f5(log) -> None:
    base = config.TOOLS / "engines" / "f5vi"
    venv = base / ".venv"
    if not _venv_python(venv).exists():
        tasks.shell([sys.executable, "-m", "venv", venv], log)
    py = _venv_python(venv)
    log("Cài PyTorch cho F5-TTS...")
    _pip(py, ["torch", "torchaudio", "--index-url", _torch_index()], log)
    _pip(py, ["f5-tts"], log)
    model = base / "model"
    tasks.download(HF.format(repo=F5_REPO, path="model_last.pt"), model / "model_last.pt", log, _hf_headers())
    # The repo ships its vocabulary as config.json; F5-TTS expects it as vocab.txt.
    tasks.download(HF.format(repo=F5_REPO, path="config.json"), model / "vocab.txt", log, _hf_headers())


INSTALLERS = {
    "ffmpeg": ("Cài FFmpeg", install_ffmpeg),
    "fonts_vi": ("Tải font tiếng Việt", install_fonts("vi")),
    "fonts_ja": ("Tải font tiếng Nhật", install_fonts("ja")),
    "comfyui": ("Cài ComfyUI", install_comfy),
    "model_z_image_turbo": ("Tải model Z-Image Turbo", install_models("z_image_turbo")),
    "tts_vieneu": ("Cài VieNeu-TTS", install_vieneu),
    "tts_f5vi": ("Cài F5-TTS Vietnamese", install_f5),
}


def run_installer(key: str) -> dict:
    if key not in INSTALLERS:
        raise KeyError(key)
    title, fn = INSTALLERS[key]
    return tasks.start(key, title, fn)


# --- status -------------------------------------------------------------------
def _models_status(key: str) -> dict:
    if not (config.comfy_dir() / "main.py").exists():
        if config.get("comfy_dir"):
            return {"ok": False, "detail": "Thư mục ComfyUI trong Cài đặt không có main.py."}
        return {"ok": False, "detail": "Cần cài ComfyUI trước. Nếu ComfyUI của bạn chạy ở nơi khác, hãy tự tải model trong đó."}
    missing = [Path(p).name for _, p, folder in MODEL_SETS[key]["files"] if not (comfy.models_dir() / folder / Path(p).name).exists()]
    return {"ok": not missing, "detail": "Đủ file" if not missing else "Thiếu: " + ", ".join(missing)}


def status() -> list[dict]:
    ff, fp = config.find_tool("ffmpeg"), config.find_tool("ffprobe")
    g = gpu()
    comfy_ok = comfy.installed()
    comfy_up = images.comfy_alive()
    music = sum(1 for p in config.MUSIC.rglob("*") if p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg", ".flac"})

    def engine(key):
        ok, detail = tts.health(key)
        return {"ok": ok, "detail": detail}

    def font(lang):
        miss = fonts.missing_downloads(lang)
        path, family = fonts.pick(lang)
        if not miss:
            return {"ok": True, "detail": "Đã tải"}
        return {"ok": None if path else False, "detail": f"Đang dùng font hệ thống: {family}" if path else "Chưa có font phù hợp"}

    rows = [
        {"group": "Cơ bản", "key": "python", "title": "Python", "ok": sys.version_info >= (3, 10), "detail": sys.version.split()[0]},
        {"group": "Cơ bản", "key": "ffmpeg", "title": "FFmpeg (dựng video)", "ok": bool(ff and fp), "detail": ff or "Chưa có", "install": config.IS_WINDOWS},
        {"group": "Cơ bản", "key": "gpu", "title": "GPU", **{k: g[k] for k in ("ok", "detail")}},
        {"group": "Cơ bản", "key": "encoder", "title": "Bộ mã hoá video", "ok": True, "detail": render.encoder() if ff else "-"},
        {"group": "Cơ bản", "key": "claude", "title": "Claude API key (kịch bản)", "ok": script.has_key(), "detail": "Đã nhập" if script.has_key() else "Chưa nhập: đang dùng kịch bản mẫu", "settings": True},
        {"group": "Hình ảnh", "key": "comfyui", "title": "ComfyUI", "ok": comfy_ok or comfy_up, "detail": ("Đang chạy" if comfy_up else "Đã cài, chưa chạy (tự bật khi cần)") if (comfy_ok or comfy_up) else "Chưa cài", "install": True},
        {"group": "Hình ảnh", "key": "model_z_image_turbo", "title": MODEL_SETS["z_image_turbo"]["title"], **_models_status("z_image_turbo"), "install": True},
        {"group": "Giọng đọc tiếng Việt", "key": "tts_vieneu", "title": "VieNeu-TTS v3 Turbo (giọng có sẵn + nhân bản, chạy CPU)", **engine("vieneu"), "install": True},
        {"group": "Giọng đọc tiếng Việt", "key": "tts_f5vi", "title": "F5-TTS Vietnamese 1000h (nhân bản giọng, ~3 GB + PyTorch)", **engine("f5vi"), "install": True},
        {"group": "Giọng đọc tiếng Nhật", "key": "tts_aivis", "title": "AivisSpeech (tự nhiên nhất)", **engine("aivis"), "link": "https://aivis-project.com/", "hint": "Tải và mở AivisSpeech; engine tự chạy ở cổng 10101."},
        {"group": "Giọng đọc tiếng Nhật", "key": "tts_voicevox", "title": "VOICEVOX (giọng nhân vật)", **engine("voicevox"), "link": "https://voicevox.hiroshiba.jp/", "hint": "Tải và mở VOICEVOX; engine tự chạy ở cổng 50021."},
        {"group": "Phụ đề & thumbnail", "key": "fonts_vi", "title": "Font tiếng Việt (Be Vietnam Pro)", **font("vi"), "install": True},
        {"group": "Phụ đề & thumbnail", "key": "fonts_ja", "title": "Font tiếng Nhật (Noto Sans CJK JP)", **font("ja"), "install": True},
        {"group": "Phụ đề & thumbnail", "key": "music", "title": "Nhạc nền", "ok": None if not music else True, "detail": f"{music} file trong data/music" if music else "Trống: chép file nhạc vào data/music/<mood>/ (không bắt buộc)"},
        {"group": "YouTube", "key": "youtube", "title": "OAuth client của Google", "ok": bool(config.get("youtube_client_secret")), "detail": "Đã nhập" if config.get("youtube_client_secret") else "Chưa nhập client_secret.json", "settings": True},
    ]
    return rows
