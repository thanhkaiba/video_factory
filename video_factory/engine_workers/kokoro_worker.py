"""Kokoro worker (English, and a few voices of other languages). Runs inside tools/engines/kokoro/.venv, not the app venv.

Usage: python kokoro_worker.py job.json
  job = {"items": [{"text", "out"}], "voice": "af_heart", "speed": 1.0, "cache": "<hf cache dir>"}
Kokoro-82M (Apache 2.0) reads natural English on this machine's GPU (or CPU), with no account and no cost per line.
The first letter of a voice says its language: a = American English, b = British English, e = Spanish, f = French,
p = Brazilian Portuguese. Prints "DONE <n>" after each finished item.
"""
import json
import os
import sys
from pathlib import Path

SR = 24000


def main() -> None:
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    if job.get("cache"):
        os.environ.setdefault("HF_HOME", job["cache"])
    import numpy as np
    import soundfile as sf
    import torch
    from kokoro import KPipeline

    voice = job.get("voice") or "af_heart"
    lang = voice[0] if voice[:1] in ("a", "b", "e", "f", "p", "i", "h") else "a"
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    pipe = KPipeline(lang_code=lang, repo_id="hexgrad/Kokoro-82M", device=dev)
    speed = max(0.6, min(1.5, float(job.get("speed") or 1.0)))
    for i, item in enumerate(job["items"]):
        parts = [(audio.detach().float().cpu().numpy() if hasattr(audio, "cpu") else np.asarray(audio, dtype=np.float32)).reshape(-1)
                 for _, _, audio in pipe(item["text"], voice=voice, speed=speed, split_pattern=r"\n+") if audio is not None]
        if not parts:
            raise RuntimeError(f"no audio for line {i + 1}")
        gap = np.zeros(int(SR * 0.12), dtype=np.float32)   # a breath between the pieces of a long line
        wave = np.concatenate([x for p in parts for x in (p, gap)][:-1])
        sf.write(item["out"], wave, SR)
        print(f"DONE {i + 1}", flush=True)


if __name__ == "__main__":
    main()
