"""Runs inside tools/engines/vietsub/.venv (yt-dlp + faster-whisper). One job file in, one result file out.

  list        {"mode": "list", "url": ..., "limit": N, "result": path}
              -> {"entries": [{"id", "url", "title", "duration", "uploader", "platform"}]}
  download    {"mode": "download", "url": ..., "out": video path, "max_height": 1080, "ffmpeg": dir, "result": path}
              -> {"id", "url", "title", "duration", "uploader", "platform", "description"}
  transcribe  {"mode": "transcribe", "audio": path, "lang": "" | "zh" | "ru" ..., "model": "small", "models": dir, "result": path}
              -> {"language": "ru", "segments": [{"start", "end", "text"}]}

Prints "DONE <n>" lines as progress (percent for download and transcribe).
"""
import json
import sys


def _entry(e: dict, fallback_url: str = "") -> dict:
    return {
        "id": str(e.get("id") or ""),
        "url": e.get("webpage_url") or e.get("url") or fallback_url,
        "title": e.get("title") or "",
        "duration": e.get("duration") or 0,
        "uploader": e.get("uploader") or e.get("channel") or e.get("uploader_id") or "",
        "platform": e.get("ie_key") or e.get("extractor_key") or "",
        "description": (e.get("description") or "")[:2000],
    }


def do_list(job: dict) -> dict:
    import yt_dlp

    opts = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist", "playlistend": int(job.get("limit") or 15), "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(job["url"], download=False)
    if info.get("_type") in ("playlist", "multi_video") or "entries" in info:
        base = {"uploader": info.get("uploader") or info.get("channel") or info.get("title") or "", "extractor_key": info.get("extractor_key") or ""}
        return {"entries": [_entry({**base, **{k: v for k, v in e.items() if v}}) for e in (info.get("entries") or []) if e]}
    return {"entries": [_entry(info, job["url"])]}  # a single video


def do_download(job: dict) -> dict:
    import yt_dlp

    def hook(d):
        if d.get("status") == "downloading" and (d.get("total_bytes") or d.get("total_bytes_estimate")):
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            print(f"DONE {int(100 * d.get('downloaded_bytes', 0) / total)}", flush=True)

    h = int(job.get("max_height") or 1080)
    opts = {
        "quiet": True, "no_warnings": True, "noplaylist": True,
        "format": "bv*+ba/b",
        "format_sort": [f"res:{h}"],  # the largest picture whose SHORT side is at most this (a vertical 1080x1920 qualifies)
        "merge_output_format": "mp4",
        "outtmpl": job["out"],
        "progress_hooks": [hook],
        "retries": 5,
    }
    if job.get("ffmpeg"):
        opts["ffmpeg_location"] = job["ffmpeg"]
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(job["url"], download=True)
    return _entry(info, job["url"])


def _split(seg, text: str, max_sec: float = 6.0, max_chars: int = 84) -> list[dict]:
    """One recognised segment as subtitle-sized pieces: a long sentence is cut at punctuation (or, failing
    that, where it gets too long), using the time of each word."""
    words = [w for w in (getattr(seg, "words", None) or []) if (w.word or "").strip()]
    if not words or (seg.end - seg.start <= max_sec and len(text) <= max_chars):
        return [{"start": round(seg.start, 2), "end": round(seg.end, 2), "text": text}]
    out, cur = [], []
    for k, w in enumerate(words):
        cur.append(w)
        piece = "".join(x.word for x in cur).strip()
        long_enough = cur[-1].end - cur[0].start >= 2.2 or len(piece) >= 28
        at_break = piece[-1:] in ",.;:?!，。；：？！、…" and long_enough
        too_long = cur[-1].end - cur[0].start >= max_sec or len(piece) >= max_chars
        if (at_break or too_long) and k < len(words) - 1:
            out.append({"start": round(cur[0].start, 2), "end": round(cur[-1].end, 2), "text": piece})
            cur = []
    if cur:
        piece = "".join(x.word for x in cur).strip()
        if out and (len(piece) < 12 or cur[-1].end - cur[0].start < 0.8):  # do not leave a crumb on its own
            out[-1] = {"start": out[-1]["start"], "end": round(cur[-1].end, 2), "text": (out[-1]["text"] + " " + piece).strip()}
        else:
            out.append({"start": round(cur[0].start, 2), "end": round(cur[-1].end, 2), "text": piece})
    return out


def do_transcribe(job: dict) -> dict:
    from faster_whisper import WhisperModel

    model = WhisperModel(job.get("model") or "small", device="auto", compute_type="auto", download_root=job.get("models") or None)
    # The app hands over 16 kHz mono 16-bit wav: read it directly, so nothing depends on the audio decoder
    # (PyAV) that faster-whisper would otherwise use, whose releases do not always match.
    import wave

    import numpy as np

    with wave.open(job["audio"], "rb") as w:
        audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    segments, info = model.transcribe(audio, language=job.get("lang") or None, vad_filter=True, beam_size=5, condition_on_previous_text=False, word_timestamps=True)
    out, total = [], max(1.0, float(info.duration or 1))
    for s in segments:
        text = (s.text or "").strip()
        if text:
            out.extend(_split(s, text))
        print(f"DONE {int(100 * min(1.0, s.end / total))}", flush=True)
    return {"language": info.language, "segments": out}


def main() -> None:
    job = json.loads(open(sys.argv[1], encoding="utf-8").read())
    result = {"list": do_list, "download": do_download, "transcribe": do_transcribe}[job["mode"]](job)
    with open(job["result"], "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False)


if __name__ == "__main__":
    main()
