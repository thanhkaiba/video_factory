"""Listening to sound effects before they go into a video. Runs inside an engine's own Python (ComfyUI's, or another
engine venv that has torch and transformers), not the app's.

Usage: python clap_worker.py job.json
  job = {"ffmpeg": "<path>", "model": "laion/clap-htsat-unfused", "cache": "<hf cache dir>", "out": "scores.json",
         "items": [{"key": "...", "path": "<audio file>", "want": "door slamming shut", "negatives": ["music", ...],
                    "start": 0, "seconds": 8}]}
CLAP hears a recording and reads a description, and says how well they match. For each item it scores the recording
against the wanted sound and against things it must not be (music, speech, a game effect...): `p` is the share the
wanted sound wins among them (0-1), `cos` the raw match. Prints "DONE <n>" as it goes; writes all scores to `out`.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

SR = 48000


def _wave(ffmpeg: str, path: str, start: float, seconds: float):
    import numpy as np

    raw = subprocess.run([ffmpeg, "-v", "error", "-ss", f"{start:.2f}", "-t", f"{seconds:.2f}", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         stdin=subprocess.DEVNULL, capture_output=True, check=True).stdout
    a = np.frombuffer(raw, dtype=np.float32).copy()
    if a.size < SR // 4:
        raise ValueError("too short")
    return a


def _vec(x):
    """The embedding, whatever shape this transformers version returns it in."""
    if hasattr(x, "pooler_output") and x.pooler_output is not None:
        x = x.pooler_output
    elif hasattr(x, "text_embeds"):
        x = x.text_embeds
    elif hasattr(x, "audio_embeds"):
        x = x.audio_embeds
    return x / x.norm(dim=-1, keepdim=True)


def main() -> None:
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    if job.get("cache"):
        os.environ.setdefault("HF_HOME", job["cache"])
    import torch
    from transformers import ClapModel, ClapProcessor

    name = job.get("model") or "laion/clap-htsat-unfused"
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model = ClapModel.from_pretrained(name).to(dev).eval()
    proc = ClapProcessor.from_pretrained(name)
    out = {}
    for n, it in enumerate(job["items"]):
        try:
            wave = _wave(job["ffmpeg"], it["path"], float(it.get("start") or 0), float(it.get("seconds") or 8))
            texts = [f"the sound of {it['want']}"] + [f"the sound of {x}" for x in it.get("negatives") or []]
            with torch.inference_mode():
                t_in = proc(text=texts, return_tensors="pt", padding=True)
                t = _vec(model.get_text_features(**{k: v.to(dev) for k, v in t_in.items()}))
                # a "must not be" too close in meaning to the wanted sound is no rival ("an animal" for "a dog whining",
                # "a bell ringing" for "a bicycle bell"): only the ones that are really something else stay
                keep = [0] + [i for i in range(1, len(texts)) if float(t[i] @ t[0]) < float(job.get("near") or 0.55)]
                t, texts = t[keep], [texts[i] for i in keep]
                try:
                    a_in = proc(audio=[wave], sampling_rate=SR, return_tensors="pt")
                except TypeError:
                    a_in = proc(audios=[wave], sampling_rate=SR, return_tensors="pt")
                a = _vec(model.get_audio_features(**{k: v.to(dev) for k, v in a_in.items() if k in ("input_features", "is_longer")}))
                cos = (a @ t.T)[0]
                p = torch.softmax(cos * 33.0, dim=0)
            out[it["key"]] = {"cos": round(float(cos[0]), 4), "p": round(float(p[0]), 4), "best_other": texts[1 + int(cos[1:].argmax())][13:] if len(texts) > 1 else ""}
        except Exception as e:  # noqa: BLE001 - one unreadable file is skipped, the rest are scored
            out[it["key"]] = {"error": str(e)[:200]}
        print(f"DONE {n + 1}", flush=True)
    Path(job["out"]).write_text(json.dumps(out), encoding="utf-8")


if __name__ == "__main__":
    main()
