"""Everything vf-gpu needs, read from the environment the pod was created with (nothing is written in the image)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ALL_FEATURES = ("images", "clips", "music", "tts", "sfx", "align")
# ...and the ones only pulled when the app names them (not part of "all"): lipsync = InfiniteTalk speaking clips (~21 GB)
# h3 = MiniMax H3 image-to-video (~70 GB from Hugging Face): the stills made into gentle clips, a talking shot redrawn to its sound
KNOWN_FEATURES = (*ALL_FEATURES, "lipsync", "h3")
HERE = Path(__file__).resolve().parent


def _features(raw: str) -> set[str]:
    got = {f.strip().lower() for f in raw.replace(";", ",").split(",") if f.strip()}
    if not got or "all" in got:
        return set(ALL_FEATURES)
    return {f for f in got if f in KNOWN_FEATURES}


@dataclass
class Settings:
    token: str
    data_dir: Path = Path("/workspace/vf-gpu")
    comfy_url: str = "http://127.0.0.1:8188"
    idle_minutes: float = 20.0
    features: set = field(default_factory=lambda: set(ALL_FEATURES))
    later: set = field(default_factory=set)   # pulled after the boot, beside the work (the app asks for them): ComfyUI still starts for them
    image_model: str = "flux3"   # the pictures' model (models.yaml image_model): flux3 = FLUX 3 Klein bf16, qwen21 = Qwen-Image 2.1 bf16
    workers_dir: Path = HERE.parent / "engine_workers"
    models_file: Path = HERE.parent / "models.yaml"
    voxcpm_python: str = "/opt/venvs/voxcpm/bin/python"
    voxcpm_model: Path = Path("/opt/engines/voxcpm/model")
    mmaudio_python: str = "/opt/venvs/mmaudio/bin/python"
    mmaudio_home: Path = Path("/opt/engines/mmaudio")
    whisper_python: str = "/opt/venvs/whisper/bin/python"
    whisper_models: Path = Path("/opt/engines/whisper")
    job_keep_hours: float = 6.0
    max_blob_mb: int = 2048
    max_hours: float = 8.0          # hard cap on the pod's life, whatever happens

    @property
    def state_dir(self) -> Path:
        return self.data_dir / "state"

    @property
    def jobs_dir(self) -> Path:
        return self.data_dir / "jobs"

    @property
    def blobs_dir(self) -> Path:
        return self.data_dir / "blobs"

    @classmethod
    def from_env(cls, env: dict | None = None) -> "Settings":
        e = os.environ if env is None else env
        token = str(e.get("VF_GPU_TOKEN") or "").strip()
        if len(token) < 24:
            raise SystemExit("VF_GPU_TOKEN is missing or too short (the app makes a random one for every rental).")
        s = cls(token=token)
        s.data_dir = Path(e.get("VF_DATA_DIR") or s.data_dir)
        s.comfy_url = str(e.get("VF_COMFY_URL") or s.comfy_url).rstrip("/")
        s.idle_minutes = float(e.get("VF_IDLE_MINUTES") or s.idle_minutes)
        s.features = _features(str(e.get("VF_FEATURES") or ""))
        s.later = {f for f in str(e.get("VF_LATER_FEATURES") or "").replace(" ", "").split(",") if f in KNOWN_FEATURES} - s.features
        s.image_model = str(e.get("VF_IMAGE_MODEL") or s.image_model).strip().lower() or "flux3"
        for name in ("workers_dir", "models_file", "voxcpm_model", "mmaudio_home", "whisper_models"):
            if e.get("VF_" + name.upper()):
                setattr(s, name, Path(e["VF_" + name.upper()]))
        for name in ("voxcpm_python", "mmaudio_python", "whisper_python"):
            if e.get("VF_" + name.upper()):
                setattr(s, name, str(e["VF_" + name.upper()]))
        s.job_keep_hours = float(e.get("VF_JOB_KEEP_HOURS") or s.job_keep_hours)
        s.max_hours = float(e.get("VF_MAX_HOURS") or s.max_hours)
        return s
