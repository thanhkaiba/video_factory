"""System page: what is installed, what is missing, and one-click installers."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from .. import config
from .. import languages, llm
from ..pipeline import fonts, images, music, render, script, tts
from . import comfy, tasks

FFMPEG_ZIP = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
COMFY_ZIP = "https://github.com/comfyanonymous/ComfyUI/archive/refs/heads/master.zip"
HF = "https://huggingface.co/{repo}/resolve/main/{path}"

# ComfyUI model sets: (repo, path in repo, folder under ComfyUI/models)
MODEL_SETS = {
    "qwen21": {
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
        "size_gb": 20,
        "title": "FLUX 3 Klein (ảnh, 16 bước, ~20 GB, cần token Hugging Face)",
        "min_vram": 20,
        "gated": "black-forest-labs/flux-3-image-klein-comfy",
        "files": [
            ("black-forest-labs/flux-3-image-klein-comfy", "diffusion_models/flux3-image-klein-bf16.safetensors", "diffusion_models"),
            ("black-forest-labs/flux-3-image-klein-comfy", "text_encoders/qwen3vl_4b_bf16.safetensors", "text_encoders"),
            ("black-forest-labs/flux-3-image-klein-comfy", "vae/flux2-vae.safetensors", "vae"),
        ],
    },
    "flux3_base": {
        "size_gb": 11,
        "title": "FLUX 3 Klein Base (50 bước, chậm hơn, thêm ~11 GB, cần token Hugging Face)",
        "min_vram": 20,
        "gated": "black-forest-labs/flux-3-image-klein-comfy",
        "files": [
            ("black-forest-labs/flux-3-image-klein-comfy", "diffusion_models/flux3-image-klein-base-bf16.safetensors", "diffusion_models"),
            ("black-forest-labs/flux-3-image-klein-comfy", "text_encoders/qwen3vl_4b_bf16.safetensors", "text_encoders"),
            ("black-forest-labs/flux-3-image-klein-comfy", "vae/flux2-vae.safetensors", "vae"),
        ],
    },
    "z_image_turbo": {
        "size_gb": 21,
        "title": "Z-Image Turbo (ảnh, ~21 GB, cho card 12-16 GB VRAM)",
        "min_vram": 0,
        "files": [
            ("Comfy-Org/z_image_turbo", "split_files/diffusion_models/z_image_turbo_bf16.safetensors", "diffusion_models"),
            ("Comfy-Org/z_image_turbo", "split_files/text_encoders/qwen_3_4b.safetensors", "text_encoders"),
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
        "size_gb": 20,
        "title": "ACE-Step 1.5 XL Turbo (sinh nhạc nền, ~20 GB)",
        "min_vram": 12,
        "group": "Nhạc nền",
        "files": [
            ("Comfy-Org/ace_step_1.5_ComfyUI_files", "split_files/diffusion_models/acestep_v1.5_xl_turbo_bf16.safetensors", "diffusion_models"),
            ("Comfy-Org/ace_step_1.5_ComfyUI_files", "split_files/text_encoders/qwen_0.6b_ace15.safetensors", "text_encoders"),
            ("Comfy-Org/ace_step_1.5_ComfyUI_files", "split_files/text_encoders/qwen_4b_ace15.safetensors", "text_encoders"),
            ("Comfy-Org/ace_step_1.5_ComfyUI_files", "split_files/vae/ace_1.5_vae.safetensors", "vae"),
        ],
    },
}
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
        if MODEL_SETS[key].get("gated") and not config.get("hf_token"):
            raise RuntimeError("Chưa có Hugging Face token. " + HF_GUIDE)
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


def install_many(keys: list[str]):
    """One task that downloads several model sets in order."""

    def fn(log):
        for k in keys:
            log("== " + MODEL_SETS[k]["title"].split(" (")[0])
            install_models(k)(log)

    return fn


INSTALLERS = {
    "ffmpeg": ("Cài FFmpeg", install_ffmpeg),
    "comfyui": ("Cài ComfyUI", install_comfy),
    "tts_vieneu": ("Cài VieNeu-TTS", install_vieneu),
    "tts_f5vi": ("Cài F5-TTS Vietnamese", install_f5),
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
        tier = "Không có GPU NVIDIA đủ mạnh"
        settings.update(music_backend="library")
        notes.append("Máy này không sinh ảnh local được. Cách dùng: ở tab Cài đặt, trỏ \"Địa chỉ ComfyUI\" sang máy có GPU trong cùng mạng (bật ComfyUI bên đó với tham số --listen), còn máy này lo kịch bản, giọng đọc, dựng và đăng.")
    elif vram < 12:
        tier = "GPU 8-11 GB"
        settings.update(image_workflow="z_image_turbo.json", music_backend="library", comfy_extra_args="--lowvram")
        models = ["z_image_turbo"]
        notes.append("Z-Image Turbo chạy được nhưng chậm vì phải đẩy bớt model sang RAM. Nhạc lấy từ thư mục data/music.")
    elif vram < 20:
        tier = "GPU 12-16 GB"
        settings.update(image_workflow="z_image_turbo.json", music_backend="comfyui")
        models = ["z_image_turbo", "ace_step"]
        notes.append("Clip video AI (Wan 2.2 14B) quá nặng cho mức VRAM này nên để tắt.")
    elif vram < 32:
        tier = "GPU 20-24 GB"
        settings.update(image_workflow="qwen_image_2_1.json", music_backend="comfyui")
        models = ["qwen21", "ace_step", "wan22_i2v"]
        clips = 3
    else:
        tier = "GPU từ 32 GB"
        settings.update(image_workflow="qwen_image_2_1_bf16.json", music_backend="comfyui", image_long_edge=1920, clip_height=720)
        models = ["qwen21_bf16", "ace_step", "wan22_i2v"]
        clips = 5
    if "wan22_i2v" in models and ram and ram < 48:
        models.remove("wan22_i2v")
        clips = 0
        notes.append(f"RAM {ram:.0f} GB hơi ít để hoán đổi hai model Wan 2.2 (nên có từ 48 GB), nên clip video AI để tắt.")
    if vram >= 20 and ram >= 64:
        notes.append("Máy đủ RAM để thử bản đầy đủ qwen_image_2_1_bf16 hoặc ảnh 1920 x 1088 nếu muốn nét hơn và chấp nhận chậm hơn.")
    if ram and ram < 16:
        notes.append(f"RAM {ram:.0f} GB là thấp; nên có từ 32 GB để ComfyUI chạy ổn.")
    missing = [k for k in models if _models_status(k)["ok"] is not True]
    need = sum(MODEL_SETS[k]["size_gb"] for k in missing) + (0 if comfy.installed() or not models else 10)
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
    }


def apply_recommendation(download: bool) -> dict:
    rec = recommend()
    config.save_settings(rec["settings"])
    if download and rec["missing"]:
        if not (config.comfy_dir() / "main.py").exists():
            def both(log):
                install_comfy(log)
                install_many(rec["missing"])(log)

            tasks.start("recommended", "Cài ComfyUI và tải model đề xuất", both)
        else:
            tasks.start("recommended", "Tải model đề xuất", install_many(rec["missing"]))
    return rec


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
        {"group": "Hình ảnh", "key": "comfyui", "title": "ComfyUI", "ok": comfy_ok or comfy_up, "detail": ("Đang chạy" if comfy_up else "Đã cài, chưa chạy (tự bật khi cần)") if (comfy_ok or comfy_up) else "Chưa cài", "install": True},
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
        {"group": "Giọng đọc tiếng Việt", "key": "tts_vieneu", "title": "VieNeu-TTS v3 Turbo (giọng có sẵn + nhân bản, chạy CPU)", **engine("vieneu"), "install": True},
        {"group": "Giọng đọc tiếng Việt", "key": "tts_f5vi", "title": "F5-TTS Vietnamese 1000h (nhân bản giọng, ~3 GB + PyTorch)", **engine("f5vi"), "install": True},
        {"group": "Giọng đọc tiếng Nhật", "key": "tts_aivis", "title": "AivisSpeech (tự nhiên nhất)", **engine("aivis"), "link": "https://aivis-project.com/", "hint": "Tải và mở AivisSpeech; engine tự chạy ở cổng 10101."},
        {"group": "Giọng đọc tiếng Nhật", "key": "tts_voicevox", "title": "VOICEVOX (giọng nhân vật)", **engine("voicevox"), "link": "https://voicevox.hiroshiba.jp/", "hint": "Tải và mở VOICEVOX; engine tự chạy ở cổng 50021."},
        *[{"group": "Phụ đề & thumbnail", "key": "fonts_" + code, "title": "Font " + lang["label"], **font(code), "install": bool(lang["fonts"]["download"])} for code, lang in languages.all().items()],
        {"group": "Nhạc nền", "key": "music", "title": "Thư viện nhạc có sẵn (dự phòng)", "ok": None if not tracks else True, "detail": f"{tracks} file trong data/music" if tracks else "Trống: chép file nhạc vào data/music/<mood>/ (không bắt buộc)"},
        {"group": "YouTube", "key": "youtube", "title": "OAuth client của Google", "ok": bool(config.get("youtube_client_secret")), "detail": "Đã nhập" if config.get("youtube_client_secret") else "Chưa nhập client_secret.json", "settings": True},
    ]
    return rows
