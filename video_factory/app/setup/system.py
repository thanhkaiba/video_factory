"""System page: what is installed, what is missing, and one-click installers."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .. import config, db
from .. import languages, llm
from ..pipeline import fonts, images, music, render, script, sfx, tts
from . import comfy, tasks

FFMPEG_ZIP = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
COMFY_ZIP = "https://github.com/comfyanonymous/ComfyUI/archive/refs/heads/master.zip"
HF = "https://huggingface.co/{repo}/resolve/main/{path}"

# ComfyUI model sets: (repo, path in repo, folder under ComfyUI/models)
MODEL_SETS = {
    "qwen21": {
        "workflow": "qwen_image_2_1.json",
        "size_gb": 17,
        "title": "Qwen-Image-2.1 (ảnh đẹp nhất, ~17 GB, nên có 20-24 GB VRAM)",
        "min_vram": 20,
        "files": [
            ("Comfy-Org/Qwen-Image-2.1", "diffusion_models/qwen_image_2.1_int8_convrot.safetensors", "diffusion_models"),
            ("Comfy-Org/Qwen-Image-2.1", "text_encoders/qwen3vl_8b_int8_convrot.safetensors", "text_encoders"),
            ("Comfy-Org/Qwen-Image-2.1", "vae/qwen_image_2.1_vae_bf16.safetensors", "vae"),
        ],
    },
    "qwen21_turbo": {
        "workflow": "qwen_image_2_1_turbo.json",
        "size_gb": 7,
        "title": "Qwen-Image-2.1 Turbo (8 bước, nhanh hơn khoảng 3 lần, thêm ~7 GB)",
        "min_vram": 20,
        "files": [
            ("Comfy-Org/Qwen-Image-2.1", "diffusion_models/qwen_image_2.1_turbo_int8_convrot.safetensors", "diffusion_models"),
            ("Comfy-Org/Qwen-Image-2.1", "text_encoders/qwen3vl_8b_int8_convrot.safetensors", "text_encoders"),
            ("Comfy-Org/Qwen-Image-2.1", "vae/qwen_image_2.1_vae_bf16.safetensors", "vae"),
        ],
    },
    "qwen21_bf16": {
        "workflow": "qwen_image_2_1_bf16.json",
        "size_gb": 32,
        "title": "Qwen-Image-2.1 bản đầy đủ bf16 (~32 GB, 24 GB VRAM + nhiều RAM, chậm hơn)",
        "min_vram": 24,
        "files": [
            ("Comfy-Org/Qwen-Image-2.1", "diffusion_models/qwen_image_2.1_bf16.safetensors", "diffusion_models"),
            ("Comfy-Org/Qwen-Image-2.1", "text_encoders/qwen3vl_8b_bf16.safetensors", "text_encoders"),
            ("Comfy-Org/Qwen-Image-2.1", "vae/qwen_image_2.1_vae_bf16.safetensors", "vae"),
        ],
    },
    "flux3": {
        "workflow": "flux3_klein.json",
        "size_gb": 20,
        "title": "FLUX 3 Klein (ảnh, 16 bước, ~20 GB, cần token Hugging Face)",
        "min_vram": 20,
        "keeps_faces": True,  # reads character portraits (ReferenceLatent): faces stay the same, free
        "gated": "black-forest-labs/flux-3-image-klein-comfy",
        "files": [
            ("black-forest-labs/flux-3-image-klein-comfy", "diffusion_models/flux3-image-klein-bf16.safetensors", "diffusion_models"),
            ("black-forest-labs/flux-3-image-klein-comfy", "text_encoders/qwen3vl_4b_bf16.safetensors", "text_encoders"),
            ("black-forest-labs/flux-3-image-klein-comfy", "vae/flux2-vae.safetensors", "vae"),
        ],
    },
    # the same model compressed to 8 bits by its makers: about half the memory (fits a 16 GB card with room for reference
    # pictures), pictures nearly the same
    "flux3_int8": {
        "workflow": "flux3_klein_int8.json",
        "size_gb": 10,
        "title": "FLUX 3 Klein int8 (ảnh, giữ mặt nhân vật, ~10 GB, hợp card 16 GB, cần token Hugging Face)",
        "min_vram": 12,
        "keeps_faces": True,
        "gated": "black-forest-labs/flux-3-image-klein-comfy",
        "files": [
            ("black-forest-labs/flux-3-image-klein-comfy", "diffusion_models/flux3-image-klein-int8-convrot.safetensors", "diffusion_models"),
            ("black-forest-labs/flux-3-image-klein-comfy", "text_encoders/qwen3vl_4b_int8_convrot.safetensors", "text_encoders"),
            ("black-forest-labs/flux-3-image-klein-comfy", "vae/flux2-vae.safetensors", "vae"),
        ],
    },
    "flux3_base": {
        "workflow": "flux3_klein_base.json",
        "size_gb": 11,
        "title": "FLUX 3 Klein Base (50 bước, chậm hơn, thêm ~11 GB, cần token Hugging Face)",
        "min_vram": 20,
        "keeps_faces": True,
        "full_gb": 31,  # with the text encoder and VAE when FLUX 3 Klein is not there yet
        "gated": "black-forest-labs/flux-3-image-klein-comfy",
        "files": [
            ("black-forest-labs/flux-3-image-klein-comfy", "diffusion_models/flux3-image-klein-base-bf16.safetensors", "diffusion_models"),
            ("black-forest-labs/flux-3-image-klein-comfy", "text_encoders/qwen3vl_4b_bf16.safetensors", "text_encoders"),
            ("black-forest-labs/flux-3-image-klein-comfy", "vae/flux2-vae.safetensors", "vae"),
        ],
    },
    "z_image_turbo": {
        "workflow": "z_image_turbo.json",
        "size_gb": 21,
        "title": "Z-Image Turbo (ảnh, ~21 GB, cho card 12-16 GB VRAM)",
        "min_vram": 0,
        "files": [
            ("Comfy-Org/z_image_turbo", "split_files/diffusion_models/z_image_turbo_bf16.safetensors", "diffusion_models"),
            ("Comfy-Org/z_image_turbo", "split_files/text_encoders/qwen_3_4b.safetensors", "text_encoders"),
            ("Comfy-Org/z_image_turbo", "split_files/vae/ae.safetensors", "vae"),
        ],
    },
    # the same model in 8-bit (half the size, nearly the same pictures): fits a 12 GB card whole, and its RAM
    "z_image_turbo_fp8": {
        "workflow": "z_image_turbo_fp8.json",
        "size_gb": 12,
        "title": "Z-Image Turbo fp8 (ảnh, ~12 GB, vừa card 12 GB VRAM)",
        "min_vram": 0,
        "files": [
            ("Kijai/Z-Image_comfy_fp8_scaled", "z-image-turbo_fp8_scaled_e4m3fn_KJ.safetensors", "diffusion_models"),
            ("Comfy-Org/z_image_turbo", "split_files/text_encoders/qwen_3_4b_fp8_mixed.safetensors", "text_encoders"),
            ("Comfy-Org/z_image_turbo", "split_files/vae/ae.safetensors", "vae"),
        ],
    },
    "wan22_i2v": {
        "size_gb": 38,
        "title": "Wan 2.2 14B image-to-video + LoRA 4 bước (clip AI cho cảnh nhấn, ~38 GB)",
        "min_vram": 16,
        "group": "Hiệu ứng video AI",
        "files": [
            ("Comfy-Org/Wan_2.2_ComfyUI_Repackaged", "split_files/diffusion_models/wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors", "diffusion_models"),
            ("Comfy-Org/Wan_2.2_ComfyUI_Repackaged", "split_files/diffusion_models/wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors", "diffusion_models"),
            ("Comfy-Org/Wan_2.2_ComfyUI_Repackaged", "split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors", "loras"),
            ("Comfy-Org/Wan_2.2_ComfyUI_Repackaged", "split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors", "loras"),
            ("Comfy-Org/Wan_2.2_ComfyUI_Repackaged", "split_files/vae/wan_2.1_vae.safetensors", "vae"),
            ("Comfy-Org/Wan_2.1_ComfyUI_repackaged", "split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors", "text_encoders"),
        ],
    },
    "ace_step": {
        "size_gb": 30,
        "title": "ACE-Step 1.5 XL (sinh nhạc nền, ~30 GB)",
        "min_vram": 12,
        "group": "Nhạc nền",
        "files": [
            ("Comfy-Org/ace_step_1.5_ComfyUI_files", "split_files/diffusion_models/acestep_v1.5_xl_turbo_bf16.safetensors", "diffusion_models"),
            ("Comfy-Org/ace_step_1.5_ComfyUI_files", "split_files/diffusion_models/acestep_v1.5_xl_sft_bf16.safetensors", "diffusion_models"),
            ("Comfy-Org/ace_step_1.5_ComfyUI_files", "split_files/text_encoders/qwen_0.6b_ace15.safetensors", "text_encoders"),
            ("Comfy-Org/ace_step_1.5_ComfyUI_files", "split_files/text_encoders/qwen_4b_ace15.safetensors", "text_encoders"),
            ("Comfy-Org/ace_step_1.5_ComfyUI_files", "split_files/vae/ace_1.5_vae.safetensors", "vae"),
        ],
    },
    # sounds the free libraries do not have, made on this machine and listened to before use (pipeline/sfx.py). Free for
    # commercial use under Stability's Community License while the owner's yearly revenue is under 1M USD.
    "stable_audio": {
        "size_gb": 6,
        "title": "Stable Audio Open 1.0 (tạo tiếng động trên máy khi thư viện không có, ~6 GB)",
        "min_vram": 8,
        "group": "Tiếng động",
        "files": [
            ("Comfy-Org/stable-audio-open-1.0_repackaged", "stable-audio-open-1.0.safetensors", "checkpoints"),
            ("google-t5/t5-base", "model.safetensors", "text_encoders"),
        ],
        "rename": {"model.safetensors": "t5_base.safetensors"},   # the name ComfyUI's workflow asks for
    },
    # Stability's model made for sound effects (2026): far more lifelike than Stable Audio Open, 8 steps; used in its
    # place when installed. Same licence (Stability AI Community License). Needs ComfyUI 0.22 or later.
    "stable_audio_3": {
        "size_gb": 3.5,
        "title": "Stable Audio 3 Small-SFX (tiếng động giống thật hơn nhiều, ~3,5 GB, cần ComfyUI mới)",
        "min_vram": 6,
        "group": "Tiếng động",
        "files": [
            ("Comfy-Org/stable-audio-3", "checkpoints/stable_audio_3_small_sfx.safetensors", "checkpoints"),
            ("Comfy-Org/stable-audio-3", "text_encoders/t5gemma_b_b_ul2.safetensors", "text_encoders"),
        ],
    },
}


def _file_name(key: str, path: str) -> str:
    """The name a model file has on this machine (a set may rename a file whose name in its repo says nothing)."""
    name = Path(path).name
    return (MODEL_SETS[key].get("rename") or {}).get(name, name)
F5_REPO = "hynt/F5-TTS-Vietnamese-ViVoice"


HF_GUIDE = (
    "Model này cần đăng nhập Hugging Face (miễn phí): "
    "1) Tạo tài khoản tại huggingface.co. "
    "2) Mở trang model (nút bên phải), bấm \"Agree and access repository\". "
    "3) Vào huggingface.co/settings/tokens, bấm \"Create new token\", chọn loại Read, chép token (bắt đầu bằng hf_). "
    "4) Dán token vào tab Cài đặt, mục Hugging Face token, bấm Lưu, rồi quay lại đây bấm Cài / tải."
)


def _venv_python(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if config.IS_WINDOWS else "bin/python")


def gpus() -> list[dict]:
    """Every NVIDIA GPU: name, VRAM in GB, driver version."""
    from .. import smi

    out = smi.query("name,memory.total,driver_version", timeout=15)
    if out is None:
        return []
    try:
        rows = []
        for line in out.strip().splitlines():
            name, mem, driver = [x.strip() for x in line.split(",")][:3]
            rows.append({"name": name, "vram_gb": round(int(mem) / 1024, 1), "driver": driver})
        return rows
    except Exception:
        return []


def gpu() -> dict:
    """The strongest NVIDIA GPU (image generation uses one card)."""
    rows = gpus()
    if not rows:
        return {"ok": False, "detail": "Không thấy GPU NVIDIA (nvidia-smi). Sinh ảnh local cần GPU NVIDIA."}
    best = max(rows, key=lambda r: r["vram_gb"])
    extra = f" (+{len(rows) - 1} GPU khác)" if len(rows) > 1 else ""
    return {"ok": True, "detail": f"{best['name']}, {best['vram_gb']:.0f} GB VRAM{extra}", "vram_gb": best["vram_gb"]}


def _hf_headers() -> dict:
    tok = config.get("hf_token")
    return {"Authorization": f"Bearer {tok}"} if tok else {}


ENGINE_PYTHON = "3.12"  # the version every AI package publishes Windows builds for


UV_ZIP = "https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip"


def _uv(log=None) -> list[str] | None:
    """The uv binary, which creates environments on a Python it downloads itself.

    In the packaged .exe, sys.executable is VideoFactory.exe, not Python: `sys.executable -m uv` would
    just start a second copy of the app. So call uv.exe directly: tools\\uv\\uv.exe (where run.bat puts it),
    the pip-installed one when running from source, one on PATH, or (on Windows) download it to tools\\uv.
    """
    local = config.TOOLS / "uv" / ("uv.exe" if config.IS_WINDOWS else "uv")
    if local.exists():
        return [str(local)]
    if not getattr(sys, "frozen", False):
        try:
            import uv

            return [uv.find_uv_bin()]
        except (ImportError, FileNotFoundError):
            pass
    found = shutil.which("uv")
    if found:
        return [found]
    if not config.IS_WINDOWS or log is None:
        return None
    try:
        log("Tải uv (công cụ tạo môi trường Python)...")
        work = config.TOOLS / "uv" / "_dl"
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True, exist_ok=True)
        tasks.download(UV_ZIP, work / "uv.zip", log)
        tasks.unzip(work / "uv.zip", work / "x")
        exe = next((work / "x").rglob("uv.exe"), None)
        if exe is None:
            raise RuntimeError("bản tải về không có uv.exe")
        shutil.copy2(exe, local)
        shutil.rmtree(work, ignore_errors=True)
        return [str(local)]
    except Exception as e:  # noqa: BLE001
        log(f"Không tải được uv: {e}")
        return None


def _make_venv(venv: Path, log) -> None:
    """An environment for a heavy engine, always on ENGINE_PYTHON whatever Python runs the app.

    A machine with a very new (or old) Python has no prebuilt packages for torch, onnxruntime and friends;
    uv fetches a standalone Python 3.12 for these environments, so the user's own Python does not matter.
    """
    if _venv_python(venv).exists():
        return
    uv = _uv(log)
    if uv:
        try:
            log(f"Tạo môi trường Python {ENGINE_PYTHON} riêng cho thành phần này...")
            tasks.shell([*uv, "venv", "--python", ENGINE_PYTHON, venv], log)
        except RuntimeError:
            shutil.rmtree(venv, ignore_errors=True)
            if getattr(sys, "frozen", False):
                raise RuntimeError(f"Không tạo được môi trường Python {ENGINE_PYTHON} (kiểm tra mạng rồi bấm Cài lại).")
            log(f"Không tải được Python {ENGINE_PYTHON} riêng; dùng Python đang chạy chương trình ({sys.version.split()[0]}).")
    elif getattr(sys, "frozen", False):  # the .exe carries no Python of its own to run `-m venv` with
        raise RuntimeError("Không có uv để tạo môi trường Python (kiểm tra mạng rồi bấm Cài lại).")
    if not _venv_python(venv).exists():
        tasks.shell([sys.executable, "-m", "venv", venv], log)
    if not _venv_python(venv).exists():  # never report success on an environment that is not there
        raise RuntimeError(f"Không thấy {_venv_python(venv)} sau khi tạo môi trường.")


def _pip(py: Path, args: list[str], log) -> None:
    uv = _uv()
    has_pip = subprocess.run([str(py), "-m", "pip", "--version"], stdin=subprocess.DEVNULL, capture_output=True).returncode == 0
    if uv and not has_pip:  # environments made by uv carry no pip of their own
        tasks.shell([*uv, "pip", "install", "--python", py, *args], log)
    else:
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
    _make_venv(venv, log)
    py = _venv_python(venv)
    log("Cài PyTorch (vài GB, có thể mất 10-20 phút)...")
    _pip(py, ["torch", "torchvision", "torchaudio", "--index-url", _torch_index()], log)
    _pip(py, ["-r", d / "requirements.txt"], log)


def install_models(key: str):
    def fn(log):
        if MODEL_SETS[key].get("gated") and not config.get("hf_token"):
            raise RuntimeError("Chưa có Hugging Face token. " + HF_GUIDE)
        if not (config.comfy_dir() / "main.py").exists():
            raise RuntimeError("Hãy cài ComfyUI trước (hoặc đặt đường dẫn ComfyUI có sẵn ở trang Cài đặt).")
        for repo, path, folder in MODEL_SETS[key]["files"]:
            dest = comfy.models_dir() / folder / _file_name(key, path)
            if dest.exists():
                log(f"Đã có {dest.name}")
                continue
            tasks.download(HF.format(repo=repo, path=path), dest, log, _hf_headers())

    return fn


def install_musicgen(log) -> None:
    """Background music on this machine (MusicGen small): no API, no download host that can be blocked."""
    venv = config.TOOLS / "engines" / "musicgen" / ".venv"
    _make_venv(venv, log)
    py = _venv_python(venv)
    _pip(py, ["torch", "--index-url", _torch_index()], log)
    _pip(py, ["transformers>=4.45", "scipy", "numpy"], log)
    log("Tải model MusicGen lần đầu và tạo thử một đoạn nhạc ngắn...")
    from .. import providers

    test = config.DATA / "tmp" / "musicgen_test.mp3"
    test.parent.mkdir(parents=True, exist_ok=True)
    providers.generate_music("local_musicgen", "calm acoustic guitar", "calm", 30, test)
    test.unlink(missing_ok=True)


# MMAudio (sound effects from the scene's picture or clip), at the version its worker was written against
MMAUDIO_ZIP = "https://github.com/hkchengrex/MMAudio/archive/974010a026c731054592d8f777218bd9d85a6c24.zip"


def install_mmaudio(log) -> None:
    """Sound effects made from what each scene shows. Its own environment; the weights (~6 GB with its CLIP) are
    fetched by a first test sound, so a video never waits for them."""
    venv = sfx.mm_home() / ".venv"
    _make_venv(venv, log)
    py = _venv_python(venv)
    log("Cài PyTorch cho MMAudio (vài GB)...")
    _pip(py, ["torch", "torchvision", "torchaudio", "--index-url", _torch_index()], log)
    _pip(py, [f"mmaudio @ {MMAUDIO_ZIP}"], log)
    log("Tải model MMAudio lần đầu (~6 GB) và tạo thử một tiếng động...")
    test = sfx.mm_home() / "test.wav"
    test.unlink(missing_ok=True)
    got = sfx.mm_run([{"key": "t", "prompt": "a wooden door knock", "negative": sfx.MM_NEG, "seconds": 3.0, "seed": 1, "out": str(test)}], log)
    if not (got.get("t") or {}).get("ok") or not test.exists():
        raise RuntimeError("MMAudio chưa tạo được tiếng thử: " + str((got.get("t") or {}).get("error") or "không rõ lỗi"))
    test.unlink(missing_ok=True)
    log("MMAudio đã chạy được.")


def _clap_ok() -> bool:
    """Cheap: the listener's own environment is here, or an engine was already found able to listen (no probe run)."""
    v = sfx.clap_home() / ".venv"
    return _venv_python(v).exists() or bool(sfx._EARS.get("py"))


def install_clap(log) -> None:
    """The sound step's ears: CLAP (laion/clap-htsat-unfused) in a small environment of its own, so a machine whose GPU
    work is rented (no ComfyUI, no voice engine) can still listen to each sound effect before it goes into a video.
    PyTorch for the CPU is enough: a few dozen short sounds per video."""
    venv = sfx.clap_home() / ".venv"
    _make_venv(venv, log)
    py = _venv_python(venv)
    log("Cài PyTorch (bản CPU) và transformers cho tai nghe tiếng động...")
    _pip(py, ["torch", "torchaudio", "--index-url", "https://download.pytorch.org/whl/cpu"], log)
    _pip(py, ["transformers", "numpy"], log)
    log("Tải model CLAP lần đầu (~600 MB)...")
    cache = sfx.clap_home() / "hf"
    model = config.get("sfx_listen_model") or "laion/clap-htsat-unfused"
    r = subprocess.run([str(py), "-c", "import sys; from transformers import ClapModel, ClapProcessor; "
                        "ClapModel.from_pretrained(sys.argv[1]); ClapProcessor.from_pretrained(sys.argv[1])", model],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env={**os.environ, "HF_HOME": str(cache)}, timeout=3600)
    if r.returncode != 0:
        raise RuntimeError("CLAP chưa tải được: " + (r.stderr or r.stdout)[-300:])
    sfx._EARS.clear()
    if not sfx.ears():
        raise RuntimeError("Đã cài nhưng máy vẫn chưa nghe được tiếng động (CLAP).")
    log("Máy đã nghe được tiếng động (CLAP).")


def install_vieneu(log) -> None:
    venv = config.TOOLS / "engines" / "vieneu" / ".venv"
    _make_venv(venv, log)
    _pip(_venv_python(venv), ["vieneu"], log)
    log("Tải model giọng đọc lần đầu (chạy thử một câu)...")
    tts.vieneu_voices(refresh=True)


def install_kokoro(log) -> None:
    """Kokoro-82M: natural English voices on this machine (GPU when there is one), free, Apache 2.0."""
    venv = config.TOOLS / "engines" / "kokoro" / ".venv"
    _make_venv(venv, log)
    py = _venv_python(venv)
    _pip(py, ["torch", "--index-url", _torch_index()], log)
    _pip(py, ["kokoro>=0.9.4", "misaki[en]", "soundfile", "numpy"], log)
    # the English text model misaki reads with: it would fetch it with pip at the first line, and an environment
    # made by uv has no pip
    _pip(py, ["en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"], log)
    log("Tải model Kokoro lần đầu và đọc thử một câu...")
    test = config.DATA / "tmp" / "kokoro_test.wav"
    test.parent.mkdir(parents=True, exist_ok=True)
    tts._kokoro_synth([("This is a short test of the English voice.", test)], {"language": "en", "tts_voice": "af_heart"}, lambda n: None)
    if not test.exists() or test.stat().st_size < 1000:
        raise RuntimeError("Kokoro đã cài nhưng chưa đọc được câu thử.")
    test.unlink(missing_ok=True)


def install_depth(log) -> None:
    """2.5D parallax: Depth Anything V2 Small (Apache 2.0) reads how far each part of a picture is, on the CPU, so the
    camera's glide over a still moves the near parts more than the far ones. Its own environment, a CPU build of torch."""
    from ..pipeline import parallax

    venv = config.TOOLS / "engines" / "depth" / ".venv"
    _make_venv(venv, log)
    py = _venv_python(venv)
    _pip(py, ["torch", "--index-url", "https://download.pytorch.org/whl/cpu"], log)
    _pip(py, ["transformers>=4.45", "pillow", "numpy", "opencv-python-headless"], log)
    log("Tải model chiều sâu lần đầu và thử một ảnh...")
    parallax.self_test(log)


def install_motion(log) -> None:
    """Motion graphics (HyperFrames by HeyGen, Apache 2.0): chapter cards, names, the opening line and animated maps,
    drawn in HTML and rendered frame by frame. Its own folder: a portable Node.js (the newest 22.x from nodejs.org),
    the hyperframes CLI and GSAP from npm at fixed versions, and the Chrome the CLI downloads. No telemetry."""
    import io
    import zipfile

    from .. import http
    from ..pipeline import motion

    if not config.IS_WINDOWS:
        raise RuntimeError("Đồ hoạ chuyển động hiện chỉ cài tự động trên Windows.")
    root = motion.root()
    root.mkdir(parents=True, exist_ok=True)
    if not motion.node().exists():
        log("Tìm bản Node.js 22 mới nhất...")
        index = json.loads(http.request("https://nodejs.org/dist/index.json", timeout=60))

        def ver(v: str) -> tuple:
            return tuple(int(x) for x in v.lstrip("v").split("."))
        pick = max((r for r in index if r["version"].startswith("v22.") and ver(r["version"]) >= (22, 19, 0) and "win-x64-zip" in r.get("files", [])),
                   key=lambda r: ver(r["version"]))["version"]
        log(f"Tải Node.js {pick} (khoảng 35 MB)...")
        raw = http.request(f"https://nodejs.org/dist/{pick}/node-{pick}-win-x64.zip", timeout=900)
        tmp = root / "node_unzip"
        shutil.rmtree(tmp, ignore_errors=True)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            z.extractall(tmp)
        inner = next(tmp.iterdir())
        shutil.rmtree(root / "node", ignore_errors=True)
        inner.rename(root / "node")
        shutil.rmtree(tmp, ignore_errors=True)
    npm = motion.node().parent / "node_modules" / "npm" / "bin" / "npm-cli.js"
    if not (root / "package.json").exists():
        (root / "package.json").write_text('{"name": "vf-motion", "private": true}', encoding="utf-8")
    log(f"Cài HyperFrames {motion.HF_VERSION} và GSAP {motion.GSAP_VERSION}...")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    p = subprocess.run([str(motion.node()), str(npm), "install", "--no-audit", "--no-fund", f"hyperframes@{motion.HF_VERSION}", f"gsap@{motion.GSAP_VERSION}",
                        "d3-geo@3", "d3-array@3", "topojson-client@3", "world-atlas@2"],   # (the exact maps: geomap.py)
                       cwd=root, env=motion.env(), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800, creationflags=flags)
    if p.returncode != 0:
        raise RuntimeError(f"npm install lỗi: {(p.stderr or p.stdout)[-400:]}")
    log("Tải trình duyệt dựng hình (Chrome headless, khoảng 150 MB)...")
    p = subprocess.run([str(motion.node()), str(motion.cli()), "browser", "ensure"], cwd=root, env=motion.env(), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=1800, creationflags=flags)
    if p.returncode != 0:
        raise RuntimeError(f"Chưa tải được trình duyệt: {(p.stderr or p.stdout)[-400:]}")
    try:   # the real sea lanes for the maps (geomap.py); the maps draw straight lanes without it
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "searoute"], capture_output=True, timeout=900, creationflags=flags)
    except Exception:  # noqa: BLE001
        pass
    from ..pipeline import geomap

    geomap.fetch_relief(log)
    log("Dựng thử một thẻ chương...")
    motion.self_test(log)


def install_fish(log) -> None:
    """Fish Audio S2 Pro, installed the way its project documents (uv sync), on this machine - Windows included,
    as an experiment: the project itself only lists Linux and WSL, and asks for a 24 GB card. Then its voices:
    the model has none of its own, so the VieNeu presets are lent to it as reference recordings."""
    import io
    import zipfile

    from .. import http
    from . import fish

    g = gpu()
    vram = float(g.get("vram_gb") or 0)
    if not g["ok"]:
        raise RuntimeError("Fish S2 Pro cần card NVIDIA. Máy này không có.")
    if vram < 23:
        log(f"CẢNH BÁO: card của máy này có {vram:.0f} GB, Fish S2 Pro ghi cần ít nhất 24 GB. Vẫn cài để thử; nếu model không nạp được, lỗi sẽ hiện ở bước bật máy chủ.")
    if config.IS_WINDOWS:
        log("Lưu ý: dự án Fish chỉ ghi hỗ trợ Linux/WSL. Đây là cài thử trực tiếp trên Windows.")
    free = shutil.disk_usage(config.TOOLS).free / 1e9
    if free < 22:
        raise RuntimeError(f"Cần khoảng 22 GB trống (model 11 GB + thư viện), ổ đĩa còn {free:.0f} GB.")
    fish.stop()
    if not (fish.SRC / "tools" / "api_server.py").exists():
        log("Tải mã nguồn fish-speech...")
        raw = http.request(f"https://github.com/fishaudio/fish-speech/archive/{fish.COMMIT}.zip", timeout=600)
        fish.ROOT.mkdir(parents=True, exist_ok=True)
        tmp = fish.ROOT / "unzip"
        shutil.rmtree(tmp, ignore_errors=True)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            z.extractall(tmp)
        inner = next(p for p in tmp.iterdir() if p.is_dir())
        shutil.rmtree(fish.SRC, ignore_errors=True)
        inner.rename(fish.SRC)
        shutil.rmtree(tmp, ignore_errors=True)
    uv = _uv(log)
    if not uv:
        raise RuntimeError("Không có công cụ uv để tạo môi trường Python cho Fish (kiểm tra mạng rồi bấm Cài lại).")
    idx = str(config.get("torch_index") or "cu128")
    extra = idx if idx in ("cu126", "cu128", "cu129") else "cu128"
    log(f"Cài thư viện của Fish (PyTorch {extra} và các gói khác, vài GB)...")
    tasks.shell([*uv, "sync", "--python", "3.12", "--extra", extra], log, cwd=fish.SRC)
    if not (fish.WEIGHTS / "codec.pth").exists() or not list(fish.WEIGHTS.glob("model-*.safetensors")):
        log("Tải model Fish S2 Pro (khoảng 11 GB)...")
        tasks.shell([fish.python_exe(), "-c", "from huggingface_hub import snapshot_download; snapshot_download('fishaudio/s2-pro', local_dir=r'%s')" % fish.WEIGHTS], log)
    log("Bật thử máy chủ Fish...")
    fish.ensure(log)
    log("Model đã nạp được trên card của máy này.")
    try:
        n = tts.fish_import_vieneu(log)
        log(f"Thêm {n} giọng mẫu từ VieNeu. Fish hiện có {len(tts.fish_voices(refresh=True))} giọng.")
    except tts.TTSError as e:
        log(f"Chưa tạo được giọng mẫu: {e}")
    finally:
        fish.stop()  # leave the card free; it starts again by itself when a video needs a voice


def install_voxcpm(log) -> None:
    """VoxCPM2 (openbmb, Apache 2.0) for "Giọng của tôi": the owner's own recordings, one per feeling, read on an
    NVIDIA card. Its own environment (PyTorch CUDA + voxcpm 2.x) and the model (~5 GB) in tools/engines/voxcpm."""
    g = gpu()
    if not g["ok"]:
        raise RuntimeError("VoxCPM2 cần card NVIDIA. Máy này không có.")
    vram = float(g.get("vram_gb") or 0)
    if vram and vram < 8:
        log(f"Lưu ý: card {vram:.0f} GB đọc được nhưng chậm (vài lần thời lượng câu). Card 12 GB trở lên đọc nhanh hơn nhiều.")
    free = shutil.disk_usage(config.TOOLS).free / 1e9
    if free < 15:
        raise RuntimeError(f"Cần khoảng 15 GB trống (model + PyTorch), ổ đĩa còn {free:.0f} GB.")
    venv = config.TOOLS / "engines" / "voxcpm" / ".venv"
    _make_venv(venv, log)
    py = _venv_python(venv)
    log("Cài PyTorch (vài GB, có thể mất 10-20 phút)...")
    _pip(py, ["torch", "torchaudio", "--index-url", _torch_index()], log)
    _pip(py, ["voxcpm>=2,<3", "soundfile", "numpy"], log)
    model = tts.voxcpm_model_dir()
    if not (model / "config.json").exists():
        log("Tải model VoxCPM2 (openbmb/VoxCPM2)...")
        tasks.shell([py, "-c", "from huggingface_hub import snapshot_download; snapshot_download('openbmb/VoxCPM2', local_dir=r'%s')" % model], log)
    log("Nạp thử model một lần...")
    job = config.DATA / "tmp" / "voxcpm_check.json"
    job.parent.mkdir(parents=True, exist_ok=True)
    tts._run_worker("voxcpm", "voxcpm_worker.py", {"mode": "check", "model_dir": str(model)}, job, lambda n: None)
    job.unlink(missing_ok=True)
    log("Xong. Tải bộ giọng ở portal (Giọng của tôi), rồi chọn engine VoxCPM2 và giọng đó trong cài đặt kênh.")


def install_fish_voices(log) -> None:
    """Fish S2 Pro has no voices of its own: lend it the VieNeu presets as reference recordings."""
    from . import fish

    fish.ensure(log)
    try:
        n = tts.fish_import_vieneu(log)
        log(f"Xong: thêm {n} giọng mẫu. Máy chủ Fish hiện có {len(tts.fish_voices(refresh=True))} giọng.")
    finally:
        fish.stop()


def install_vietsub(log) -> None:
    """Downloader (yt-dlp), speech recognition (faster-whisper) and reading subtitles burned into the picture
    (RapidOCR) for Vietsub channels, in their own environment."""
    venv = config.TOOLS / "engines" / "vietsub" / ".venv"
    _make_venv(venv, log)
    _pip(_venv_python(venv), ["yt-dlp", "faster-whisper", "rapidocr", "onnxruntime", "opencv-python-headless"], log)
    log("Xong. Model nhận dạng lời nói sẽ tự tải ở video đầu tiên (bản small khoảng 500 MB).")


def install_f5(log) -> None:
    base = config.TOOLS / "engines" / "f5vi"
    venv = base / ".venv"
    _make_venv(venv, log)
    py = _venv_python(venv)
    log("Cài PyTorch cho F5-TTS...")
    # Pinned: from torchaudio 2.9 on, loading audio needs the separate torchcodec package, which F5-TTS does not install.
    _pip(py, ["torch==2.8.0", "torchaudio==2.8.0", "--index-url", _torch_index()], log)
    _pip(py, ["f5-tts"], log)
    model = base / "model"
    tasks.download(HF.format(repo=F5_REPO, path="model_last.pt"), model / "model_last.pt", log, _hf_headers())
    # The repo ships its vocabulary as config.json; F5-TTS expects it as vocab.txt.
    tasks.download(HF.format(repo=F5_REPO, path="config.json"), model / "vocab.txt", log, _hf_headers())


def install_many(keys: list[str]):
    """One task that downloads several model sets in order."""

    def fn(log):
        for k in keys:
            log("== " + MODEL_SETS[k]["title"].split(" (")[0])
            install_models(k)(log)

    return fn


def _npm() -> str | None:
    found = shutil.which("npm")
    if found:
        return found
    cand = Path(os.environ.get("ProgramFiles") or "C:/Program Files") / "nodejs" / "npm.cmd"
    return str(cand) if cand.exists() else None


def install_claude_code(log) -> None:
    """Node.js (through winget when missing) and then the Claude Code CLI."""
    if not _npm():
        if not config.IS_WINDOWS or not shutil.which("winget"):
            raise RuntimeError("Chưa có Node.js. Tải và cài bản LTS ở https://nodejs.org rồi bấm cài lại.")
        log("Cài Node.js LTS bằng winget (có thể hiện hộp thoại xin quyền của Windows)...")
        tasks.shell(["winget", "install", "-e", "--id", "OpenJS.NodeJS.LTS", "--accept-source-agreements", "--accept-package-agreements"], log)
    npm = _npm()
    if not npm:
        raise RuntimeError("Đã cài Node.js nhưng chưa tìm thấy npm. Đóng chương trình, chạy lại run.bat rồi bấm cài lại.")
    # Node.js just installed: this program still has the PATH it started with, and npm's install script calls `node`
    node_dir = str(Path(npm).parent)
    if node_dir.lower() not in os.environ.get("PATH", "").lower():
        os.environ["PATH"] = node_dir + os.pathsep + os.environ.get("PATH", "")
    _unlock_npm_package("@anthropic-ai/claude-code", log)
    # npm 11 no longer runs a package's install script unless told to; Claude Code's puts the real claude.exe in place,
    # and without it a stub stays that Windows refuses ("not compatible with the version of Windows")
    # npm remembers it too, so an update of Claude Code made outside the app does not break it again
    try:
        tasks.shell([npm, "config", "set", "allow-scripts=@anthropic-ai/claude-code", "--location=user"], log)
    except Exception:  # noqa: BLE001 - an npm too old to know the setting runs scripts anyway
        pass
    tasks.shell([npm, "install", "-g", "--allow-scripts=@anthropic-ai/claude-code", "@anthropic-ai/claude-code"], log)
    if not llm.available("claude_code")[0]:
        raise RuntimeError("Đã cài xong nhưng chưa thấy lệnh claude. Đóng chương trình và chạy lại run.bat.")
    exe = llm._exe("claude")
    r = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL, creationflags=0x08000000 if config.IS_WINDOWS else 0)
    if r.returncode != 0:
        raise RuntimeError(f"Đã cài nhưng lệnh claude chưa chạy được: {((r.stderr or r.stdout or '').strip())[-300:]}")
    log(f"Claude Code chạy được: {(r.stdout or '').strip()[:80]}")
    log("Đã cài Claude Code. Bước tiếp: bấm \"Mở cửa sổ đăng nhập\".")


def open_claude_login() -> None:
    """Open a console running `claude`, where the user signs in through the browser."""
    exe = llm._exe("claude")
    if not exe:
        raise RuntimeError("Chưa cài Claude Code.")
    if config.IS_WINDOWS:
        subprocess.Popen(f'start "Claude Code - dang nhap" cmd /k "{exe}"', shell=True)
    else:
        raise RuntimeError("Hãy mở Terminal và chạy lệnh: claude")


def check_claude_login() -> None:
    """One tiny real call. Success proves Claude Code is installed and signed in."""
    schema = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"], "additionalProperties": False}
    llm.ask("Reply with the requested JSON only.", "Set ok to true.", schema, provider="claude_code", max_tokens=200)
    patch = {"claude_ok": True}
    if not llm.available("anthropic")[0] and config.get("llm_provider") == "anthropic":
        patch["llm_provider"] = "claude_code"  # no API key: let Claude Code write the scripts too
    config.save_settings(patch)


def setup_steps() -> dict:
    """State of the guided first-time setup, one entry per step."""
    has_cli, has_key, has_codex = llm.available("claude_code")[0], llm.available("anthropic")[0], llm.available("codex")[0]
    signed_in = bool(config.get("claude_ok")) and has_cli
    writer = llm.provider_for("writer")
    ai_state = "codex" if writer == "codex" and has_codex else "ok" if signed_in else "key" if has_key else "login" if has_cli else "missing"
    rec = current_recommendation()
    analysed = REC_FILE.exists()
    ff = config.ffmpeg_ready()
    # ComfyUI and local models are only needed when something is actually generated locally: the
    # recommendation lists models AND the chosen image/music source is not an API provider.
    local = bool(rec["models"]) and "comfyui" in (config.get("image_backend"), config.get("music_backend"))
    local_models = rec["models"] if local else []
    core_missing = ([] if ff else ["FFmpeg"]) + ([] if not local or comfy.installed() or images.comfy_alive() else ["ComfyUI"]) + [m["title"].split(" (")[0] for m in local_models if not m["installed"]]
    voices = {k: tts.health(k)[0] for k in ("vieneu", "f5vi", "aivis", "voicevox", "kokoro", "voxcpm")}
    # Machines that do not generate images locally get one more step: the API key images (and music) go through.
    api_step = []
    if analysed and not rec["settings"].get("image_workflow"):
        from .. import providers

        backend = config.get("image_backend")
        keys = config.get("provider_keys") or {}
        names = list(dict.fromkeys(p["key"] for p in providers.catalog("image")))
        api_step = [{"key": "apikey", "title": "Nhập API key để tạo ảnh và nhạc", "names": names, "saved": [n for n in names if keys.get(n)],
                     "done": providers.ready(backend)[0] or (backend == "comfyui" and (comfy.installed() or images.comfy_alive())),
                     "image": (providers.get(backend) or {}).get("label", ""), "music": (providers.get(config.get("music_backend")) or {}).get("label", "")}]
    channels = len(db.list_channels())
    steps = [
        {"key": "claude", "title": "Chọn AI viết kịch bản (Claude Code, Codex hoặc Claude API key)", "done": ai_state in ("ok", "key", "codex"),
         "state": ai_state, "codex": has_codex},
        {"key": "analyse", "title": "Phân tích cấu hình máy và chọn model", "done": analysed, "by": rec.get("by", "")},
        {"key": "install", "title": "Cài FFmpeg, ComfyUI và tải model đã chọn" if local else "Cài FFmpeg (ảnh/nhạc lấy qua API nên không cần ComfyUI hay model)", "done": analysed and not core_missing, "missing": core_missing, "need_gb": rec["need_gb"] if local else 0},
        *api_step,
        {"key": "voice", "title": "Cài giọng đọc", "done": any(voices.values()), "voices": voices},
        {"key": "youtube", "title": "Kết nối YouTube (có thể làm sau)", "done": bool(config.get("youtube_client_secret")), "optional": True},
        {"key": "channel", "title": "Tạo kênh đầu tiên", "done": channels > 0},
    ]
    return {"steps": steps, "rec": rec, "tasks": tasks.all_tasks(), "setup_done": bool(config.get("setup_done"))}


def _fish_row(vram: float) -> dict:
    """The Fish S2 Pro line of the System page: what is installed, and an honest warning for this machine's card."""
    from . import fish

    warn = []
    if vram and vram < 23:
        warn.append(f"Card máy này {vram:.0f} GB, model ghi cần ít nhất 24 GB: có thể không nạp được. Vẫn cài thử được.")
    if config.IS_WINDOWS:
        warn.append("Dự án Fish chỉ ghi hỗ trợ Linux/WSL; đây là cài thử thẳng trên Windows.")
    ok = fish.installed()
    return {"group": "Giọng đọc diễn cảm (thử nghiệm)", "key": "tts_fish", "title": "Fish Audio S2 Pro (diễn cảm xúc theo chỉ dẫn; ~22 GB ổ đĩa; chỉ dùng cá nhân, phi thương mại)",
            "ok": ok or None, "detail": ("Đã cài. Tự bật khi kênh dùng giọng Fish, tự tắt khi đọc xong." if ok else "Chưa cài.") + (" CẢNH BÁO: " + " ".join(warn) if warn else ""),
            "install": True, "optional": True, "link": "https://huggingface.co/fishaudio/s2-pro", "link_text": "Trang model và giấy phép"}


def _unlock_npm_package(pkg: str, log) -> None:
    """A program of the package still running (a Claude Code left open, a call that hung) locks its .exe and npm cannot
    replace it (EBUSY). Windows lets a running program file be renamed: it is moved aside, npm writes a fresh one, and
    the old one is deleted at the next install once nothing uses it any more."""
    if not config.IS_WINDOWS:
        return
    import os
    import time as _t

    root = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "npm" / "node_modules" / Path(pkg)
    if not root.exists():
        return
    moved = 0
    for f in list(root.rglob("*.exe")) + list(root.rglob("*.exe.old-*")):
        if ".old-" in f.name:
            try:
                f.unlink()
            except OSError:
                pass
            continue
        try:
            f.rename(f.with_name(f"{f.name}.old-{int(_t.time())}"))
            moved += 1
        except OSError:
            pass
    if moved:
        log(f"Đã dời {moved} file chương trình cũ đang bị giữ sang bên để cài bản mới.")


def install_codex(log) -> None:
    """The Codex CLI (npm), installed again over a broken one too."""
    npm = _npm()
    if not npm:
        raise RuntimeError("Chưa có Node.js/npm: cài Claude Code trước (nó cài Node.js), hoặc cài Node.js LTS ở https://nodejs.org.")
    _unlock_npm_package("@openai/codex", log)
    tasks.shell([npm, "install", "-g", "--allow-scripts=@openai/codex", "@openai/codex"], log)
    if not llm.available("codex")[0]:
        raise RuntimeError("Đã cài xong nhưng chưa thấy lệnh codex. Đóng chương trình rồi mở lại.")


INSTALLERS = {
    "claude_code": ("Cài Claude Code", install_claude_code),
    "codex": ("Cài Codex CLI", install_codex),
    "ffmpeg": ("Cài FFmpeg", install_ffmpeg),
    "comfyui": ("Cài ComfyUI", install_comfy),
    "tts_vieneu": ("Cài VieNeu-TTS", install_vieneu),
    "tts_kokoro": ("Cài Kokoro (giọng tiếng Anh)", install_kokoro),
    "depth": ("Cài hiệu ứng chiều sâu 2.5D cho ảnh", install_depth),
    "motion": ("Cài đồ hoạ chuyển động (HyperFrames)", install_motion),
    "vietsub": ("Cài bộ tải video và nhận dạng lời nói", install_vietsub),
    "tts_f5vi": ("Cài F5-TTS Vietnamese", install_f5),
    "tts_fish": ("Cài Fish Audio S2 Pro (thử nghiệm)", install_fish),
    "tts_voxcpm": ("Cài VoxCPM2 (Giọng của tôi)", install_voxcpm),
    "tts_fish_voices": ("Tạo giọng mẫu cho Fish từ các giọng VieNeu", install_fish_voices),
    "music_local": ("Cài MusicGen trên máy", install_musicgen),
    "sfx_mmaudio": ("Cài MMAudio (tiếng động theo hình)", install_mmaudio),
    "sfx_clap": ("Cài tai nghe tiếng động (CLAP)", install_clap),
    "tts_aivis": ("Cài AivisSpeech Engine (giọng tiếng Nhật)", lambda log: __import__("app.setup.jpvoice", fromlist=["x"]).install("aivis")(log)),
    "tts_voicevox": ("Cài VOICEVOX Engine (giọng tiếng Nhật)", lambda log: __import__("app.setup.jpvoice", fromlist=["x"]).install("voicevox")(log)),
}


def run_installer(key: str) -> dict:
    if key.startswith("model_") and key[6:] in MODEL_SETS:
        title, fn = "Tải " + MODEL_SETS[key[6:]]["title"].split(" (")[0], install_models(key[6:])
    elif key.startswith("fonts_") and key[6:] in languages.all():
        title, fn = "Tải font " + languages.get(key[6:])["label"], install_fonts(key[6:])
    elif key in INSTALLERS:
        title, fn = INSTALLERS[key]
    else:
        raise KeyError(key)
    return tasks.start(key, title, fn)


# --- recommendation for this machine -------------------------------------------
def ram_gb() -> float:
    try:
        if config.IS_WINDOWS:
            import ctypes

            class MemStatus(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in ("ullTotalPhys", "ullAvailPhys", "ullTotalPageFile", "ullAvailPageFile", "ullTotalVirtual", "ullAvailVirtual", "ullAvailExtendedVirtual")]

            st = MemStatus()
            st.dwLength = ctypes.sizeof(MemStatus)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
            return st.ullTotalPhys / 2**30
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal"):
                return int(line.split()[1]) / 2**20
    except Exception:
        pass
    return 0.0


def recommend() -> dict:
    """Settings suggested for the hardware this copy of the app runs on. Tiers are rules of thumb, not measurements."""
    g = gpu()
    vram, ram = float(g.get("vram_gb") or 0), ram_gb()
    free = shutil.disk_usage(config.ROOT).free / 2**30
    notes: list[str] = []
    settings = {"video_encoder": "auto", "image_long_edge": 1344, "clip_height": 480}
    if vram >= 8:
        settings["image_backend"] = "comfyui"
    models: list[str] = []
    clips = 0
    if vram < 8:
        tier = "GPU yếu / không có GPU NVIDIA đủ mạnh"
        for k in ("image_long_edge", "clip_height"):  # nothing drawn here: leave the owner's choice alone
            settings.pop(k, None)
        notes.append("GPU dưới 8 GB VRAM khó sinh ảnh local đẹp. Cách hợp nhất: dùng NHÀ CUNG CẤP API cho ảnh (trang Kết nối nhập API key, vd Replicate · FLUX schnell ~$0.003/ảnh, rồi chọn nguồn đó ở Cài đặt) — nhanh, đẹp, không lo VRAM.")
        notes.append("Phương án khác: trỏ \"Địa chỉ ComfyUI\" sang một máy có GPU mạnh trong cùng mạng (bật ComfyUI bên đó với --listen). Giọng đọc (VieNeu, chạy CPU) và dựng video (NVENC nếu có card) vẫn chạy tốt ngay trên máy này.")
        notes.append("Nhạc nền cũng lấy qua API (Replicate MusicGen, dùng chung API key với ảnh). Clip video AI (Wan) để tắt vì cần 12 GB+ VRAM.")
    elif vram < 11.5:   # a "12 GB" card reports 11.9
        tier = "GPU 8-11 GB"
        settings.update(image_workflow="z_image_turbo_fp8.json", music_backend="library", comfy_extra_args="--lowvram")
        models = ["z_image_turbo_fp8"]
        notes.append("Z-Image Turbo chạy được nhưng chậm vì phải đẩy bớt model sang RAM. Muốn nhanh và đẹp hơn mà khỏi lo VRAM: dùng API ảnh (Replicate · FLUX schnell, rẻ) ở trang Kết nối. Nhạc lấy từ thư mục data/music.")
    elif vram < 20:
        tier = "GPU 12-16 GB"
        # 8-bit Z-Image: the whole model on the card (the 16-bit one spills into RAM on 12 GB and runs slow)
        small = vram < 14
        if small or (ram and ram < 48):   # one video at a time: two at once run a small card or 32 GB of RAM out
            settings.update(overlap_jobs=False, write_ahead=False)
        settings.update(image_workflow="z_image_turbo_fp8.json" if small else "z_image_turbo.json", music_backend="comfyui", comfy_extra_args="")
        models = ["z_image_turbo_fp8" if small else "z_image_turbo", "ace_step"]
        notes.append("Clip video AI (Wan 2.2 14B) quá nặng cho mức VRAM này nên để tắt.")
        notes.append("Card này chưa đủ chạy model giữ mặt nhân vật trên máy (cần từ 20 GB). Muốn nhân vật giữ đúng mặt giữa các cảnh: nhập API key fal.ai hoặc Replicate ở trang Kết nối rồi chọn model giữ mặt trong Thiết lập kênh.")
    elif vram < 32:
        tier = "GPU 20-31 GB"
        # FLUX 3 Klein reads each character's portrait, so faces, build and clothes stay the same in every
        # scene; for story channels that matters more than the small extra polish of Qwen-Image 2.1.
        settings.update(image_workflow="flux3_klein.json", music_backend="comfyui", image_long_edge=1920 if vram >= 24 else 1344)
        models = ["flux3", "ace_step", "wan22_i2v"]
        clips = 3
        notes.append(f"Ảnh: FLUX 3 Klein{', 1920 x 1088' if vram >= 24 else ''} — vẽ được theo ảnh chân dung nhân vật nên giữ đúng mặt, dáng, quần áo ở mọi cảnh, miễn phí. Cần token Hugging Face (app hướng dẫn ngay trên trang chủ).")
        notes.append("Kênh không có nhân vật lặp lại (cảnh vật, tư liệu): Qwen-Image 2.1 cho ảnh chi tiết hơn một chút, chọn ở Cài đặt nếu muốn.")
    else:
        tier = "GPU từ 32 GB"
        settings.update(image_workflow="flux3_klein_base.json", music_backend="comfyui", image_long_edge=1920, clip_height=720)
        models = ["flux3_base", "ace_step", "wan22_i2v"]
        clips = 5
        notes.append("Ảnh: FLUX 3 Klein Base (50 bước, 1920 x 1088) — bản đầy đủ, chi tiết nhất, vẫn giữ đúng mặt nhân vật theo ảnh chân dung. Cần token Hugging Face (app hướng dẫn ngay trên trang chủ).")
    if "wan22_i2v" in models and ram and ram < 48:
        models.remove("wan22_i2v")
        clips = 0
        notes.append(f"RAM {ram:.0f} GB hơi ít để hoán đổi hai model Wan 2.2 (nên có từ 48 GB), nên clip video AI để tắt.")
    if 20 <= vram < 32 and ram >= 64:
        notes.append("Máy nhiều RAM: muốn ảnh chi tiết hơn và chấp nhận chậm gấp khoảng 3 lần thì chọn FLUX 3 Klein Base (50 bước) ở Cài đặt, vẫn giữ mặt nhân vật.")
    if ram and ram < 16:
        notes.append(f"RAM {ram:.0f} GB là thấp; nên có từ 32 GB để ComfyUI chạy ổn.")
    missing = [k for k in models if _models_status(k)["ok"] is not True]
    need = sum(MODEL_SETS[k].get("full_gb", MODEL_SETS[k]["size_gb"]) for k in missing) + (0 if comfy.installed() or not models else 10)
    if need > free:
        notes.append(f"Ổ đĩa còn {free:.0f} GB, cần khoảng {need:.0f} GB cho các model đề xuất. Hãy dọn ổ đĩa hoặc bỏ bớt model.")
    return {
        "machine": {"gpu": g["detail"] if g["ok"] else "Không có GPU NVIDIA", "vram_gb": round(vram, 1), "ram_gb": round(ram, 1), "disk_free_gb": round(free)},
        "tier": tier,
        "settings": settings,
        "models": [{"key": k, "title": MODEL_SETS[k]["title"], "size_gb": MODEL_SETS[k]["size_gb"], "installed": k not in missing} for k in models],
        "missing": missing,
        "need_gb": round(need),
        "ai_clips": clips,
        "notes": notes,
        "faces": faces_mode(settings.get("image_workflow")),
    }


def faces_mode(workflow: str | None) -> str:
    """'local' when the recommended image model keeps character faces on this machine, else ''."""
    return "local" if workflow and any(m.get("workflow") == workflow and m.get("keeps_faces") for m in MODEL_SETS.values()) else ""


REC_FILE = config.DATA / "recommendation.json"


def machine_facts() -> dict:
    import platform

    return {
        "os": platform.platform(),
        "cpu": platform.processor() or platform.machine(),
        "cpu_threads": os.cpu_count(),
        "ram_gb": round(ram_gb(), 1),
        "nvidia_gpus": gpus(),
        "disk_free_gb": round(shutil.disk_usage(config.ROOT).free / 2**30),
        "video_encoder": render.encoder() if config.find_tool("ffmpeg") else "unknown (FFmpeg not installed yet)",
    }


def generation_history(limit: int = 15) -> list[dict]:
    """The last videos this machine worked on: how long each stage took, how it ended, what went wrong."""
    out = []
    for v in db.list_videos()[:limit]:
        cost = v["meta"].get("cost") or {}
        steps = {k: round(float(s.get("sec") or 0)) for k, s in (cost.get("steps") or {}).items() if s.get("sec")}
        if not steps and v["status"] != "error":
            continue
        out.append({"status": v["status"], "work_sec": round(float(cost.get("work_sec") or 0)), "stage_sec": steps,
                    "duration_sec": round(float(v["meta"].get("duration") or 0)), "error": (v.get("error") or "")[:200]})
    return out


def ai_recommend() -> dict:
    """Ask Claude Code (or the configured AI) to pick models for this machine from the app's own catalogue."""
    provider = "claude_code" if llm.available("claude_code")[0] else llm.provider_for("writer") if llm.ready("writer") else None
    base = recommend()
    if not provider:
        raise RuntimeError("Chưa có Claude Code trên máy (và chưa cấu hình AI nào khác). Cài Claude Code rồi thử lại, hoặc dùng đề xuất theo quy tắc bên dưới.")
    image_wf = images.list_workflows("image")
    catalogue = [
        {"key": k, "what": m["title"], "download_gb": m["size_gb"], "min_vram_gb": m["min_vram"], "image_workflow": m.get("workflow"), "needs_hugging_face_login": bool(m.get("gated")), "keeps_character_faces": bool(m.get("keeps_faces"))}
        for k, m in MODEL_SETS.items()
    ]
    schema = {
        "type": "object",
        "properties": {
            "image_workflow": {"type": "string", "enum": image_wf},
            "image_long_edge": {"type": "integer", "enum": [1344, 1920]},
            "music_backend": {"type": "string", "enum": ["comfyui", "library", "api"]},
            "clip_height": {"type": "integer", "enum": [480, 720]},
            "ai_clips": {"type": "integer"},
            "models": {"type": "array", "items": {"type": "string", "enum": list(MODEL_SETS)}},
            "comfy_extra_args": {"type": "string"},
            "summary": {"type": "string"},
            "reasons": {"type": "array", "items": {"type": "string"}},
            "warnings": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["image_long_edge", "music_backend", "clip_height", "ai_clips", "models", "comfy_extra_args", "summary", "reasons", "warnings"],
        "additionalProperties": False,
    }
    system = (
        "You configure a local AI video production app for the machine described by the user. Everything runs "
        "through ComfyUI on ONE NVIDIA GPU: image generation, optional image-to-video clips (Wan 2.2 14B with a "
        "4-step LoRA, two 14 GB models swapped through system RAM) and optional background music (ACE-Step 1.5 XL). "
        "Voice synthesis and video assembly run on CPU and are not your concern.\n\n"
        "Choose only from the catalogue. Rules: a model set must fit the GPU's VRAM (min_vram_gb) and the free disk "
        "(sum of download_gb plus about 10 GB for ComfyUI and PyTorch if images are generated locally); the chosen "
        "image_workflow must be the image_workflow of one model set you list in `models`; list the music set only "
        "with music_backend=comfyui and the Wan set only when ai_clips > 0 (0-6 clips per video); prefer the "
        "highest-quality option that leaves headroom rather than one that barely fits. The app makes story videos "
        "with recurring characters: when the GPU can run a set with keeps_character_faces=true, choose it for images "
        "(the same face, build and clothes in every scene matters more to viewers than a small gain in polish), the "
        "fuller/slower variant only with clear VRAM and RAM headroom; its Hugging Face login is fine (the app guides "
        "the owner through it) - mention it in warnings. Otherwise do not pick a set that needs a Hugging Face login; "
        "`comfy_extra_args` is normally empty (use --lowvram only below 12 GB VRAM). With a weak GPU (under about "
        "8 GB VRAM) or no usable NVIDIA GPU, return an empty `models` list, leave `image_workflow` out, music_backend=api (never say music comes from the local library in that case), ai_clips=0, and in "
        "warnings recommend generating BOTH images and background music through an API provider instead (music: Replicate MusicGen, same key as images) — the app supports this on "
        "the 'Kết nối' page (e.g. Replicate · FLUX schnell, very cheap, no VRAM needed) — or pointing ComfyUI at "
        "another machine's GPU. Note that voice (VieNeu, CPU) and rendering (NVENC) still run fine on the machine. "
        "Write `summary` (two sentences), `reasons` (one per decision, naming the hardware number that drove it) "
        "and `warnings` in plain Vietnamese for a non-technical owner: never mention field or setting names such as "
        "ai_clips, music_backend, image_workflow or comfy_extra_args — say 'clip video AI', 'nhạc nền', 'ảnh' instead."
    )
    prompt = (
        f"MACHINE\n{json.dumps(machine_facts(), ensure_ascii=False, indent=1)}\n\n"
        f"WHAT THIS MACHINE HAS MADE (newest first; seconds per stage, errors)\n{json.dumps(generation_history(), ensure_ascii=False, indent=1)}\n"
        "Use this history: a stage that is very slow, or errors such as out of memory (OOM, CUDA), mean the current set-up is too heavy "
        "for this machine; long successful runs with headroom mean it can take more. Say so in `reasons`.\n\n"
        f"CATALOGUE OF MODEL SETS\n{json.dumps(catalogue, ensure_ascii=False, indent=1)}\n\n"
        f"The app's built-in rule of thumb would choose: workflow {base['settings'].get('image_workflow')}, models {[m['key'] for m in base['models']]}, "
        f"{base['ai_clips']} AI clips. Agree or improve on it for this specific machine."
    )
    out = llm.ask(system, prompt, schema, provider=provider, max_tokens=4000)
    if provider == "claude_code":
        config.save_settings({"claude_ok": True})  # it just answered, so it is installed and signed in

    # Never trust the answer blindly: keep only catalogue entries and repair anything inconsistent.
    models = [k for k in dict.fromkeys(out.get("models") or []) if k in MODEL_SETS]
    wf = out.get("image_workflow") if out.get("image_workflow") in image_wf else base["settings"].get("image_workflow")
    owner = next((k for k, m in MODEL_SETS.items() if m.get("workflow") == wf), None)
    has_gpu = bool(gpus())
    # The schema forces the AI to name a workflow even when it (rightly) lists no model for a weak GPU.
    # An empty model list, or under 8 GB VRAM, means "no local images": do not re-add the workflow's model.
    local = has_gpu and float(gpu().get("vram_gb") or 0) >= 8 and bool(models)
    if not local:
        models, wf = [], None
    elif owner and owner not in models:
        models.insert(0, owner)
    clips = max(0, min(6, int(out.get("ai_clips") or 0))) if "wan22_i2v" in models else 0
    music = "comfyui" if out.get("music_backend") == "comfyui" and "ace_step" in models else "library"
    settings = {"video_encoder": "auto", "image_long_edge": 1920 if out.get("image_long_edge") == 1920 else 1344, "clip_height": 720 if out.get("clip_height") == 720 else 480}
    if local:
        settings["music_backend"] = music
    else:
        for k in ("image_long_edge", "clip_height"):  # images come from an API: leave the owner's choice alone
            settings.pop(k, None)
    if wf and local:
        settings.update(image_backend="comfyui", image_workflow=wf, comfy_extra_args=str(out.get("comfy_extra_args") or "").strip())
    missing = [k for k in models if _models_status(k)["ok"] is not True]
    need = sum(MODEL_SETS[k].get("full_gb", MODEL_SETS[k]["size_gb"]) for k in missing) + (0 if comfy.installed() or not models else 10)
    rec = {
        **base,
        "by": llm.PROVIDERS[provider].split(" (")[0],
        "summary": str(out.get("summary", "")),
        "settings": settings,
        "models": [{"key": k, "title": MODEL_SETS[k]["title"], "size_gb": MODEL_SETS[k]["size_gb"], "installed": k not in missing} for k in models],
        "missing": missing,
        "need_gb": round(need),
        "ai_clips": clips,
        "notes": [str(x) for x in (out.get("reasons") or [])] + [str(x) for x in (out.get("warnings") or [])],
        "facts": machine_facts(),
        "faces": faces_mode(settings.get("image_workflow")),
    }
    REC_FILE.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return rec


def rule_recommend() -> dict:
    """Save the built-in rule-of-thumb suggestion as this machine's recommendation (no AI available)."""
    rec = {**recommend(), "by": "", "summary": ""}
    REC_FILE.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return rec


def current_recommendation() -> dict:
    """The AI's saved recommendation when there is one (with install status refreshed), else the rule of thumb."""
    if REC_FILE.exists():
        try:
            rec = json.loads(REC_FILE.read_text(encoding="utf-8"))
            if "faces" not in rec:  # saved before the recommendation knew about face keeping
                raise KeyError("faces")
            for m in rec["models"]:
                m["installed"] = _models_status(m["key"])["ok"] is True
            rec["missing"] = [m["key"] for m in rec["models"] if not m["installed"]]
            rec["need_gb"] = round(sum(MODEL_SETS[k].get("full_gb", MODEL_SETS[k]["size_gb"]) for k in rec["missing"]) + (0 if comfy.installed() or not rec["models"] else 10))
            rec["machine"]["disk_free_gb"] = round(shutil.disk_usage(config.ROOT).free / 2**30)
            return rec
        except (ValueError, KeyError):
            pass
    return {**recommend(), "by": "", "summary": ""}


def use_api_sources() -> dict:
    """On a machine that generates nothing locally, point images and music at the cheapest API
    provider that already has a key. Called after the recommendation is applied and after a key is saved."""
    from .. import providers

    rec = current_recommendation()
    patch: dict = {}
    if not rec["settings"].get("image_workflow") and not comfy.installed():
        first = lambda kind: next((p["id"] for p in providers.catalog(kind) if providers.key_for(p)), None)
        if config.get("image_backend") == "comfyui" and first("image"):
            patch["image_backend"] = first("image")
        music = config.get("music_backend")
        if music in ("comfyui", "none") or (music == "library" and not any(config.MUSIC.glob("*.*"))):
            patch["music_backend"] = first("music") or "none"
    if patch:
        config.save_settings(patch)
    return patch


def apply_recommendation(download: bool) -> dict:
    rec = current_recommendation()
    patch = {**rec["settings"], "setup_done": True}
    if llm.available("claude_code")[0] and not llm.available("anthropic")[0] and llm.provider_for("writer") == "anthropic":
        patch["writer_ai"] = "claude_code/claude-opus-5-5"  # no API key but Claude Code is signed in: use it for scripts too
    config.save_settings(patch)
    use_api_sources()
    need_ffmpeg = config.IS_WINDOWS and not config.ffmpeg_ready()
    if download and (rec["missing"] or need_ffmpeg):
        need_comfy = bool(rec["models"]) and not (config.comfy_dir() / "main.py").exists()

        def everything(log):  # in the order the app needs them
            if need_ffmpeg:
                log("== FFmpeg")
                install_ffmpeg(log)
            if need_comfy:
                log("== ComfyUI")
                install_comfy(log)
            if rec["missing"]:
                install_many(rec["missing"])(log)

        tasks.start("recommended", "Cài và tải phần còn thiếu theo đề xuất", everything)
    return rec


# --- status -------------------------------------------------------------------
def _models_status(key: str) -> dict:
    if not (config.comfy_dir() / "main.py").exists():
        if config.get("comfy_dir"):
            return {"ok": False, "detail": "Thư mục ComfyUI trong Cài đặt không có main.py."}
        return {"ok": False, "detail": "Cần cài ComfyUI trước. Nếu ComfyUI của bạn chạy ở nơi khác, hãy tự tải model trong đó."}
    missing = [_file_name(key, p) for _, p, folder in MODEL_SETS[key]["files"] if not (comfy.models_dir() / folder / _file_name(key, p)).exists()]
    return {"ok": not missing, "detail": "Đủ file" if not missing else "Thiếu: " + ", ".join(missing)}


def status() -> list[dict]:
    ff, fp = config.find_tool("ffmpeg"), config.find_tool("ffprobe")
    g = gpu()
    comfy_ok = comfy.installed()
    uses_comfy = "comfyui" in (config.get("image_backend"), config.get("music_backend"))  # else ComfyUI is optional
    comfy_up = images.comfy_alive()
    tracks = music.library_count()
    vram = g.get("vram_gb", 0)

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
        {"group": "AI viết và duyệt kịch bản", "key": "ai_writer", "title": "AI viết kịch bản: " + llm.describe("writer"), "ok": llm.ready("writer"), "detail": llm.available(llm.provider_for("writer"))[1] + ("" if llm.ready("writer") else " · đang dùng kịch bản mẫu"), "settings": True},
        {"group": "AI viết và duyệt kịch bản", "key": "ai_reviewer", "title": "AI duyệt kịch bản: " + llm.describe("reviewer"), "ok": llm.ready("reviewer"), "detail": llm.available(llm.provider_for("reviewer"))[1], "settings": True},
        {"group": "Hình ảnh", "key": "comfyui", "title": "ComfyUI", "ok": comfy_ok or comfy_up, "detail": ("Đang chạy" if comfy_up else "Đã cài, chưa chạy (tự bật khi cần)") if (comfy_ok or comfy_up) else ("Chưa cài" if uses_comfy else "Không cần: ảnh và nhạc đang lấy qua API"), "install": True, "optional": not uses_comfy},
        *[
            {
                "group": m.get("group", "Hình ảnh"),
                "key": "model_" + k,
                "title": m["title"] + (" · hợp với máy này" if vram and vram >= m["min_vram"] and (k != "z_image_turbo" or vram < 20) else ""),
                **_models_status(k),
                "install": True,
                "optional": True,
                **({"guide": HF_GUIDE, "link": f"https://huggingface.co/{m['gated']}", "link_text": "Trang model"} if m.get("gated") and not config.get("hf_token") else {}),
            }
            for k, m in MODEL_SETS.items()
        ],
        {"group": "Kênh sub video", "key": "vietsub", "title": "Tải video nguồn (yt-dlp), nhận dạng lời nói (faster-whisper) và đọc phụ đề trên hình (RapidOCR)", "ok": (config.TOOLS / "engines" / "vietsub" / ".venv").exists() or None,
         "detail": "Đã cài" if (config.TOOLS / "engines" / "vietsub" / ".venv").exists() else "Chưa cài - chỉ cần khi có kênh loại Sub video nước ngoài", "install": True, "optional": True},
        {"group": "Giọng đọc tiếng Anh", "key": "tts_kokoro", "title": "Kokoro (giọng Mỹ và Anh tự nhiên, miễn phí, ~2,5 GB kèm PyTorch, chạy GPU NVIDIA hoặc CPU)", **engine("kokoro"), "install": True, "optional": True},
        {"group": "Giọng đọc tiếng Việt", "key": "tts_vieneu", "title": "VieNeu-TTS v3 Turbo (giọng có sẵn + nhân bản, chạy CPU)", **engine("vieneu"), "install": True},
        {"group": "Nhạc nền", "key": "music_local", "title": "MusicGen trên máy (nhạc nền miễn phí, ~3 GB, chạy GPU NVIDIA hoặc CPU)", "ok": tts.engine_python("musicgen").exists(), "detail": "đã cài" if tts.engine_python("musicgen").exists() else "chưa cài", "install": True},
        {"group": "Giọng đọc tiếng Việt", "key": "tts_f5vi", "title": "F5-TTS Vietnamese 1000h (nhân bản giọng, ~3 GB + PyTorch)", **engine("f5vi"), "install": True},
        {"group": "Giọng của tôi", "key": "tts_voxcpm", "title": "VoxCPM2 (đọc bằng bộ giọng mẫu theo cảm xúc của bạn; ~15 GB ổ đĩa kèm PyTorch; cần card NVIDIA)", **engine("voxcpm"),
         "install": True, "optional": True, "link": "https://huggingface.co/openbmb/VoxCPM2", "link_text": "Trang model"},
        _fish_row(vram),
        {"group": "Giọng đọc diễn cảm (thử nghiệm)", "key": "tts_fish_voices", "title": "Giọng mẫu cho Fish, mượn từ các giọng VieNeu (Fish không có giọng sẵn)", **engine("fish_voices"), "install": True, "optional": True},
        {"group": "Giọng đọc tiếng Nhật", "key": "tts_aivis", "title": "AivisSpeech (tự nhiên nhất)", **engine("aivis"), "install": True, "link": "https://aivis-project.com/", "hint": "Bấm Cài: app tự tải AivisSpeech Engine (~0,3 GB + giọng mặc định), giải nén và tự bật ở cổng 10101 khi cần."},
        {"group": "Giọng đọc tiếng Nhật", "key": "tts_voicevox", "title": "VOICEVOX (giọng nhân vật)", **engine("voicevox"), "install": True, "link": "https://voicevox.hiroshiba.jp/", "hint": "Bấm Cài: app tự tải VOICEVOX Engine (bản NVIDIA ~3 GB nếu máy có card NVIDIA, bản CPU ~1,9 GB), giải nén và tự bật ở cổng 50021 khi cần."},
        *[{"group": "Phụ đề & thumbnail", "key": "fonts_" + code, "title": "Font " + lang["label"], **font(code), "install": bool(lang["fonts"]["download"])} for code, lang in languages.all().items()],
        {"group": "Tiếng động", "key": "sfx_clap", "title": "Tai nghe tiếng động (CLAP): máy nghe thử từng tiếng động trước khi dùng; thiếu nó thì bước âm thanh DỪNG (~1 GB, chạy bằng CPU)",
         "ok": _clap_ok(), "detail": "đã có" if _clap_ok() else "chưa có: bấm Cài", "install": True},
        {"group": "Tiếng động", "key": "sfx_mmaudio", "title": "MMAudio (tạo tiếng động theo đúng hình và clip của cảnh, ~10 GB kèm PyTorch, cần card NVIDIA 8 GB; model chỉ được phép dùng phi thương mại - CC BY-NC)",
         "ok": sfx.mm_ready() or None, "detail": "đã cài" if sfx.mm_ready() else "chưa cài",
         "install": True, "optional": True, "link": "https://github.com/hkchengrex/MMAudio", "link_text": "Trang model"},
        {"group": "Nhạc nền", "key": "music", "title": "Thư viện nhạc có sẵn (dự phòng)", "ok": None if not tracks else True, "detail": f"{tracks} file trong data/music" if tracks else "Trống: chép file nhạc vào data/music/<mood>/ (không bắt buộc)"},
        {"group": "YouTube", "key": "youtube", "title": "OAuth client của Google", "ok": bool(config.get("youtube_client_secret")), "detail": "Đã nhập" if config.get("youtube_client_secret") else "Chưa nhập client_secret.json", "settings": True},
    ]
    return rows
