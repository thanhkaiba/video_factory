"""Sound effects made on this machine with MMAudio (hkchengrex/MMAudio), from the scene's own picture or AI clip and a
description. Runs inside MMAudio's own Python (tools/engines/mmaudio/.venv), not the app's.

Usage: python mmaudio_worker.py job.json
  job = {"home": "<folder the weights live in>", "variant": "large_44k_v2", "steps": 25, "cfg": 4.5,
         "items": [{"key": "...", "prompt": "four slow strikes on a hanging iron bar", "negative": "music, speech",
                    "seconds": 8, "video": "<clip.mp4>" | "", "image": "<picture.png>" | "", "seed": 1, "out": "<x.wav>"}]}
A clip is heard as it moves (sound in sync with what happens in it); a still picture gives the place and the things in
it; neither gives the description alone. The model is loaded once for all items. Prints "DONE <n>" as it goes and writes
{key: {"ok": true} | {"error": "..."}} to job["result"].
"""
import json
import os
import sys
from pathlib import Path


def main() -> None:
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    home = Path(job["home"])
    home.mkdir(parents=True, exist_ok=True)
    os.chdir(home)   # MMAudio keeps its weights at ./weights and ./ext_weights
    os.environ.setdefault("HF_HOME", str(home / "hf"))   # its CLIP comes from the Hugging Face hub

    import numpy as np
    import soundfile
    import torch
    from mmaudio.eval_utils import all_model_cfg, generate, load_image, load_video
    from mmaudio.model.flow_matching import FlowMatching
    from mmaudio.model.networks import get_my_mmaudio
    from mmaudio.model.utils.features_utils import FeaturesUtils
    from mmaudio.utils.download_utils import download_model_if_needed

    torch.backends.cuda.matmul.allow_tf32 = True
    torch.backends.cudnn.allow_tf32 = True
    model = all_model_cfg[job.get("variant") or "large_44k_v2"]
    # fetched once (its own download checks the whole file's md5 on every call: not done when the file is there)
    for p in (model.model_path, model.vae_path, model.bigvgan_16k_path, model.synchformer_ckpt):
        if p is not None and not Path(p).exists():
            download_model_if_needed(Path(p))
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    bf16 = dev == "cuda" and torch.cuda.get_device_capability()[0] >= 8   # bfloat16 only where the card has it
    dtype = torch.bfloat16 if bf16 and not job.get("fp32") else torch.float32
    net = get_my_mmaudio(model.model_name).to(dev, dtype).eval()
    net.load_weights(torch.load(model.model_path, map_location=dev, weights_only=True))
    feats = FeaturesUtils(tod_vae_ckpt=model.vae_path, synchformer_ckpt=model.synchformer_ckpt, enable_conditions=True,
                          mode=model.mode, bigvgan_vocoder_ckpt=model.bigvgan_16k_path, need_vae_encoder=False).to(dev, dtype).eval()
    seq = model.seq_cfg
    fm = FlowMatching(min_sigma=0, inference_mode="euler", num_steps=int(job.get("steps") or 25))
    print("READY", flush=True)

    out = {}
    for n, it in enumerate(job["items"]):
        try:
            seconds = max(1.0, min(float(it.get("seconds") or 8.0), 12.0))
            clip = sync = None
            still = False
            if it.get("video") and Path(it["video"]).exists():
                info = load_video(Path(it["video"]), seconds)
                seconds = info.duration_sec
                clip, sync = info.clip_frames.unsqueeze(0), info.sync_frames.unsqueeze(0)
            elif it.get("image") and Path(it["image"]).exists():
                from PIL import Image

                rgb = Path(it["image"]).with_suffix(".rgb.png")
                Image.open(it["image"]).convert("RGB").save(rgb)   # load_image takes the file's own channels (RGBA breaks it)
                try:
                    info = load_image(rgb)
                finally:
                    rgb.unlink(missing_ok=True)
                clip, sync, still = info.clip_frames.unsqueeze(0), info.sync_frames.unsqueeze(0), True
            seq.duration = seconds
            net.update_seq_lengths(seq.latent_seq_len, seq.clip_seq_len, seq.sync_seq_len)
            rng = torch.Generator(device=dev)
            rng.manual_seed(int(it.get("seed") or 1))
            with torch.inference_mode():
                audio = generate(clip, sync, [it.get("prompt") or ""], negative_text=[it.get("negative") or ""], feature_utils=feats,
                                 net=net, fm=fm, rng=rng, cfg_strength=float(job.get("cfg") or 4.5), image_input=still)
            wave = audio.float().cpu()[0].numpy()   # (channels, samples)
            soundfile.write(it["out"], np.ascontiguousarray(wave.T), seq.sampling_rate)
            out[it["key"]] = {"ok": True, "seconds": round(seconds, 2)}
        except Exception as e:  # noqa: BLE001 - one sound not made, the rest still are
            out[it["key"]] = {"error": f"{type(e).__name__}: {str(e)[:200]}"}
        print(f"DONE {n + 1}", flush=True)
    Path(job["result"]).write_text(json.dumps(out), encoding="utf-8")


if __name__ == "__main__":
    main()
