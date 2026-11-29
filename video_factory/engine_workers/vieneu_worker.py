"""VieNeu-TTS worker. Runs inside tools/engines/vieneu/.venv, not the app venv.

Usage: python vieneu_worker.py job.json
  job = {"mode": "voices", "out": "voices.json"}
  job = {"mode": "synth", "items": [{"text", "out"}], "voice": "...", "ref_audio": "..."}
Prints "DONE <n>" after each finished item.
"""
import json
import sys
from pathlib import Path


def main() -> None:
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    from vieneu import Vieneu

    tts = Vieneu()
    if job.get("mode") == "voices":
        voices = [{"id": vid, "name": label} for label, vid in tts.list_preset_voices()]
        Path(job["out"]).write_text(json.dumps(voices, ensure_ascii=False), encoding="utf-8")
        return
    kwargs = {}
    if job.get("ref_audio"):
        kwargs["ref_audio"] = job["ref_audio"]
    elif job.get("voice"):
        kwargs["voice"] = job["voice"]
    try:  # delivery tags ([cười], [thở dài]) are understood from version 3 on; an older model would read them out
        from importlib.metadata import version

        tags = int(version("vieneu").split(".")[0]) >= 3
    except Exception:
        tags = False
    import re

    for i, item in enumerate(job["items"]):
        text = item["text"] if tags else re.sub(r"\[(?:cười|thở dài|hắng giọng)\]\s*", "", item["text"])
        audio = tts.infer(text, **kwargs)
        tts.save(audio, item["out"])
        print(f"DONE {i + 1}", flush=True)


if __name__ == "__main__":
    main()
