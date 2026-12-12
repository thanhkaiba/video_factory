"""Fetch an engine's weights from Hugging Face, the way the app's installer does (app/setup/system.py). Runs in that
engine's own Python, on its own (`python -I fetch.py <engine> <dest> <json options>`): nothing from vf_gpu is imported.

  voxcpm   snapshot of openbmb/VoxCPM2 into <dest>                       (system.install_voxcpm)
  mmaudio  MMAudio's checkpoints into <dest>/weights, <dest>/ext_weights, its CLIP into <dest>/hf
           (what mmaudio_worker.py fetches at its first run, done here on the CPU so a video never waits)
  whisper  faster-whisper models into <dest> (download_root, as vietsub_worker.py reads them)
  <other>  with {"repo": ..., "files": [...]}: those files of the repo, at the same paths under <dest>
"""
import json
import os
import sys
from pathlib import Path


def voxcpm(dest: Path, opt: dict) -> None:
    from huggingface_hub import snapshot_download

    snapshot_download(opt.get("repo") or "openbmb/VoxCPM2", local_dir=str(dest))


def mmaudio(dest: Path, opt: dict) -> None:
    os.chdir(dest)
    os.environ.setdefault("HF_HOME", str(dest / "hf"))
    from mmaudio.eval_utils import all_model_cfg
    from mmaudio.model.utils.features_utils import FeaturesUtils
    from mmaudio.utils.download_utils import download_model_if_needed

    model = all_model_cfg[opt.get("variant") or "large_44k_v2"]
    for p in (model.model_path, model.vae_path, model.bigvgan_16k_path, model.synchformer_ckpt):
        if p is not None and not Path(p).exists():
            download_model_if_needed(Path(p))
    # its CLIP (and anything else it reads from the hub) is fetched by building the feature extractor once
    FeaturesUtils(tod_vae_ckpt=model.vae_path, synchformer_ckpt=model.synchformer_ckpt, enable_conditions=True, mode=model.mode,
                  bigvgan_vocoder_ckpt=model.bigvgan_16k_path, need_vae_encoder=False)


def whisper(dest: Path, opt: dict) -> None:
    os.environ.setdefault("HF_HOME", str(dest / "hf"))
    from faster_whisper import WhisperModel

    for name in opt.get("models") or ["large-v3"]:
        WhisperModel(name, device="cpu", compute_type="int8", download_root=str(dest))


def files(dest: Path, opt: dict) -> None:
    """Single files of one Hugging Face repo into the same folders under <dest> (ComfyUI's models/): repos such as
    Comfy-Org/MiniMax-H3 hold every precision of a model, far too much to take whole."""
    from huggingface_hub import hf_hub_download

    for f in opt["files"]:
        hf_hub_download(opt["repo"], f, local_dir=str(dest))


def main() -> None:
    name, dest = sys.argv[1], Path(sys.argv[2])
    opt = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
    dest.mkdir(parents=True, exist_ok=True)
    {"voxcpm": voxcpm, "mmaudio": mmaudio, "whisper": whisper}.get(name, files if opt.get("files") else None)(dest, opt)
    print(f"fetched {name} into {dest}", flush=True)


if __name__ == "__main__":
    main()
