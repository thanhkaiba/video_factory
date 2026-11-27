"""F5-TTS Vietnamese worker. Runs inside tools/engines/f5vi/.venv, not the app venv.

Usage: python f5_worker.py job.json
The job lists texts and output paths; the model is loaded once for all of them.
Prints "DONE <n>" after each finished item so the app can show progress.
"""
import json
import sys
from pathlib import Path


def main() -> None:
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    model_dir = Path(job["model_dir"])
    ckpt = next(iter(sorted(model_dir.rglob("*.pt")) + sorted(model_dir.rglob("*.safetensors"))), None)
    vocab = next(iter(model_dir.rglob("vocab.txt")), None)
    if not ckpt or not vocab:
        sys.exit(f"Missing checkpoint or vocab.txt in {model_dir}")

    from f5_tts.api import F5TTS

    tts = F5TTS(model="F5TTS_Base", ckpt_file=str(ckpt), vocab_file=str(vocab))
    for i, item in enumerate(job["items"]):
        # The Vietnamese fine-tune was trained on lowercase text.
        tts.infer(
            ref_file=job["ref_audio"],
            ref_text=job["ref_text"].lower(),
            gen_text=item["text"].lower(),
            file_wave=item["out"],
            speed=job.get("speed", 1.0),
        )
        print(f"DONE {i + 1}", flush=True)


if __name__ == "__main__":
    main()
