"""VoxCPM2 worker ("Giọng của tôi"). Runs inside tools/engines/voxcpm/.venv, not the app venv.

Usage: python voxcpm_worker.py job.json
  job = {"mode": "check", "model_dir"}                      load the model once (after installing)
  job = {"model_dir", "refs": {"<voice>/<feeling>": {"wav", "text"}}, "cfg_value", "steps", "optimize",
         "items": [{"out", "ref": "<voice>/<feeling>", "parts": [text, ...]}]}
Each item is one output wav, read from the recording of its voice and feeling, part by part (a part is a few
sentences of about 300 characters: the model keeps a voice steadier over a short stretch), then joined.

The model is loaded once for the whole job - every voice of a video comes in one job; the prompt of each
voice and feeling is built once (build_prompt_cache) and used again for every line that needs it. The card's cache is emptied between parts: on a 6 GB card memory
piles up otherwise, spills into the computer's RAM and reading gets about six times slower.
Prints "DONE <n>" after each finished item.
"""
import json
import sys
from pathlib import Path


def main() -> None:
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    import numpy as np
    import soundfile as sf
    import torch
    from voxcpm import VoxCPM

    model = VoxCPM(voxcpm_model_path=job["model_dir"], zipenhancer_model_path=None, enable_denoiser=False,
                   optimize=bool(job.get("optimize", False)))
    tts = model.tts_model
    if job.get("mode") == "check":
        print("OK model loaded, sample rate", tts.sample_rate, flush=True)
        return
    rate = int(tts.sample_rate)
    caches: dict = {}

    def cache(key: str):
        if key not in caches:
            ref = job["refs"][key]
            if not str(ref.get("text") or "").strip():
                # no words for the recording: the voice alone (reference mode), so a "(sad, crying)" instruction at the
                # start of the text can set how it is said - used to make a voice's nine feelings from one recording
                caches[key] = tts.build_prompt_cache(reference_wav_path=ref["wav"])
            else:
                # the recording both as the voice to clone (reference) and as the start the speech continues from
                caches[key] = tts.build_prompt_cache(prompt_text=ref["text"], prompt_wav_path=ref["wav"], reference_wav_path=ref["wav"])
        return caches[key]

    gap = np.zeros(int(rate * 0.12), dtype=np.float32)  # a short breath between the parts of one line
    for i, item in enumerate(job["items"]):
        key = item["ref"]
        pieces = []
        for k, text in enumerate(item["parts"]):
            if k:
                pieces.append(gap)
            wav, _, _ = tts.generate_with_prompt_cache(target_text=text, prompt_cache=cache(key), inference_timesteps=int(job.get("steps", 10)),
                                                       cfg_value=float(job.get("cfg_value", 2.0)), retry_badcase=True)
            pieces.append(wav.squeeze(0).float().cpu().numpy())
            del wav
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        sf.write(item["out"], np.concatenate(pieces) if pieces else np.zeros(rate // 10, dtype=np.float32), rate)
        print(f"DONE {i + 1}", flush=True)


if __name__ == "__main__":
    main()
