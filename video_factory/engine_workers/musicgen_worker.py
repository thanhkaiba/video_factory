"""MusicGen worker. Runs inside tools/engines/musicgen/.venv, not the app venv.

Usage: python musicgen_worker.py job.json
  job = {"prompt": "...", "seconds": 84, "out": "music.wav", "model": "facebook/musicgen-small", "cache": "<hf cache dir>"}
Background music made on this machine's GPU (or CPU): no API, no download host to be blocked. MusicGen
writes about 30 s at a time, so a longer track is a few 30 s parts joined with crossfades; the renderer
loops the result under the whole video. Prints "DONE <n>" after each part.
"""
import json
import os
import sys
from pathlib import Path

PART = 30.0  # seconds per generation (what the model was trained on)
FADE = 3.0  # crossfade between parts


def main() -> None:
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    if job.get("cache"):
        os.environ.setdefault("HF_HOME", job["cache"])
    import numpy as np
    import scipy.io.wavfile
    import torch
    from transformers import AutoProcessor, MusicgenForConditionalGeneration

    name = job.get("model") or "facebook/musicgen-small"
    proc = AutoProcessor.from_pretrained(name)
    # float32 on purpose: GTX 16xx cards produce NaNs in float16
    model = MusicgenForConditionalGeneration.from_pretrained(name).to("cuda" if torch.cuda.is_available() else "cpu")
    sr = model.config.audio_encoder.sampling_rate
    seconds = max(10.0, min(180.0, float(job.get("seconds") or 60)))
    parts = max(1, min(6, round((seconds - FADE) / (PART - FADE))))
    track = None
    fade = int(FADE * sr)
    for k in range(parts):
        inputs = proc(text=[job["prompt"]], padding=True, return_tensors="pt").to(model.device)
        with torch.inference_mode():
            a = model.generate(**inputs, do_sample=True, guidance_scale=3.0, max_new_tokens=int(PART * 50))[0, 0].float().cpu().numpy()
        if not np.isfinite(a).all() or float(np.abs(a).max()) < 1e-4:
            raise RuntimeError("MusicGen produced silence or NaN")
        a = a / float(np.abs(a).max()) * 0.9
        if track is None:
            track = a
        else:  # equal-power-ish crossfade so the seam is not heard
            ramp = np.linspace(0.0, 1.0, fade)
            track = np.concatenate([track[:-fade], track[-fade:] * (1 - ramp) + a[:fade] * ramp, a[fade:]])
        print(f"DONE {k + 1}", flush=True)
    head = min(len(track), int(1.5 * sr))  # soft start
    track[:head] *= np.linspace(0.0, 1.0, head)
    scipy.io.wavfile.write(job["out"], sr, (track * 32767).astype(np.int16))


if __name__ == "__main__":
    main()
