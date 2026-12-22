"""Runs inside tools/engines/vietsub/.venv (yt-dlp + faster-whisper). One job file in, one result file out.

  list        {"mode": "list", "url": ..., "limit": N, "result": path}
              -> {"entries": [{"id", "url", "title", "duration", "uploader", "platform"}]}
  download    {"mode": "download", "url": ..., "out": video path, "max_height": 1080, "ffmpeg": dir, "result": path}
              -> {"id", "url", "title", "duration", "uploader", "platform", "description"}
  transcribe  {"mode": "transcribe", "audio": path, "lang": "" | "zh" | "ru" ..., "model": "small", "models": dir, "result": path}
              -> {"language": "ru", "segments": [{"start", "end", "text"}]}

  tts         {"mode": "tts", "lines": [{"i", "text"}], "voice": "vi-VN-HoaiMyNeural", "rate": "+0%", "out_dir": dir, "result": path}
              -> {"files": {"<i>": mp3 path}, "failed": [i...]}   (Edge TTS; its service drops connections now and then)
  separate    {"mode": "separate", "audio": wav, "out_dir": dir, "models": dir, "model": "UVR-MDX-NET-Inst_HQ_3.onnx", "stem": "Instrumental"|"Vocals"|"both", "result": path}
              -> {"background": wav path}   (the speech taken out, the music and sound effects kept)
  ocr         {"mode": "ocr", "video": path, "times": [s...] | "every": 0.25, "crop": [x0, y0, x1, y1] | None, "result": path}
              -> {"W", "H", "fps", "frames": [{"time", "items": [{"t", "s", "x0", "y0", "x1", "y1"}]}]}   (RapidOCR)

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

    # The app hands over 16 kHz mono 16-bit wav: read it directly, so nothing depends on the audio decoder
    # (PyAV) that faster-whisper would otherwise use, whose releases do not always match.
    import wave

    import numpy as np

    with wave.open(job["audio"], "rb") as w:
        audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    def run(device: str, compute: str) -> dict:
        model = WhisperModel(job.get("model") or "small", device=device, compute_type=compute, download_root=job.get("models") or None)
        segments, info = model.transcribe(audio, language=job.get("lang") or None, vad_filter=True, beam_size=5, condition_on_previous_text=False, word_timestamps=True)
        out, total = [], max(1.0, float(info.duration or 1))
        for s in segments:
            text = (s.text or "").strip()
            if text:
                out.extend(_split(s, text))
            print(f"DONE {int(100 * min(1.0, s.end / total))}", flush=True)
        return {"language": info.language, "segments": out}

    try:
        return run("auto", "auto")
    except RuntimeError as e:
        # an NVIDIA card without the CUDA libraries faster-whisper loads (cublas64_12.dll, cuDNN; 2026-12-13 on the 1660):
        # the CPU, int8, as faster-whisper's README advises when CUDA is not set up
        if not any(w in str(e).lower() for w in ("cublas", "cudnn", "cuda", ".dll", "libcu")):
            raise
        print("CPU fallback: " + str(e)[:160], flush=True)
        return run("cpu", "int8")


def do_tts(job: dict) -> dict:
    import asyncio
    import os

    import edge_tts

    lines = job["lines"]
    os.makedirs(job["out_dir"], exist_ok=True)
    # the text of each line as read: a line kept from an earlier try only when its text is the same
    import json as _json
    stamp = os.path.join(job["out_dir"], "texts.json")
    old = None   # no record (a folder from before this): its lines are kept as they are
    try:
        with open(stamp, encoding="utf-8") as f:
            old = _json.load(f)
    except (OSError, ValueError):
        pass
    for item in lines if old is not None else []:
        if old.get(str(item["i"])) != item["text"] or old.get("_voice") != [job.get("voice"), job.get("rate")]:
            try:
                os.remove(os.path.join(job["out_dir"], f"line_{int(item['i']):04d}.mp3"))
            except OSError:
                pass
    old = old or {}
    old.update({str(x["i"]): x["text"] for x in lines})
    old["_voice"] = [job.get("voice"), job.get("rate")]
    with open(stamp, "w", encoding="utf-8") as f:
        _json.dump(old, f, ensure_ascii=False)
    files, failed = {}, []

    async def one(item) -> None:
        path = os.path.join(job["out_dir"], f"line_{int(item['i']):04d}.mp3")
        if os.path.isfile(path) and os.path.getsize(path) > 0:
            files[str(item["i"])] = path   # read on an earlier try of the same lines (a retry asked them all again: #68)
            return
        for attempt in range(4):   # the service closes connections now and then (edge-tts 7.4 says so: retry)
            try:
                await edge_tts.Communicate(item["text"], job.get("voice") or "vi-VN-HoaiMyNeural", rate=job.get("rate") or "+0%",
                                           max_retries=3, retry_delay=1.5).save(path)
                if os.path.getsize(path) > 0:
                    files[str(item["i"])] = path
                    return
            except Exception:  # noqa: BLE001
                await asyncio.sleep(2 + 3 * attempt)
        failed.append(int(item["i"]))

    async def run() -> None:
        sem = asyncio.Semaphore(4)

        async def guarded(k, item):
            async with sem:
                await one(item)
            print(f"DONE {int(100 * (k + 1) / max(1, len(lines)))}", flush=True)

        await asyncio.gather(*(guarded(k, x) for k, x in enumerate(lines)))

    asyncio.run(run())
    return {"files": files, "failed": sorted(failed)}


def do_separate(job: dict) -> dict:
    from audio_separator.separator import Separator

    both = job.get("stem") == "both"   # the instrumental and the vocals in one pass
    sep = Separator(output_dir=job["out_dir"], model_file_dir=job.get("models") or None, output_single_stem=None if both else (job.get("stem") or "Instrumental"), output_format="WAV")
    sep.load_model(model_filename=job.get("model") or "UVR-MDX-NET-Inst_HQ_3.onnx")
    print("DONE 10", flush=True)
    out = sep.separate(job["audio"])
    import os

    files = [f if os.path.isabs(f) else os.path.join(job["out_dir"], f) for f in out]
    print("DONE 100", flush=True)
    if both:
        return {"background": next(f for f in files if "(Instrumental)" in os.path.basename(f)),
                "vocals": next(f for f in files if "(Vocals)" in os.path.basename(f))}
    return {"background": files[0]}


def _reader(job: dict):
    """RapidOCR, on the graphics card when this environment has DirectML ("gpu"), else on the CPU with `threads`."""
    from rapidocr import RapidOCR

    p = {}
    if job.get("close"):
        # a close-up of the subtitle strip, every box the finder sees kept (its own 0.5 score cut-off off) and
        # the strip enlarged: a thin second line (Korean under Chinese) is found only so, and only about half the time
        p.update({"Global.text_score": 0.0, "Det.limit_type": "min", "Det.limit_side_len": 1100})
    if job.get("threads"):
        p["EngineConfig.onnxruntime.intra_op_num_threads"] = int(job["threads"])
    if job.get("gpu"):
        import onnxruntime

        if "DmlExecutionProvider" in onnxruntime.get_available_providers():
            p["EngineConfig.onnxruntime.use_dml"] = True
    return RapidOCR(params=p) if p else RapidOCR()


def _ocr_part(args: tuple) -> dict:
    job, k = args
    return _ocr_run({**job, "part": k}, quiet=True)


def do_ocr(job: dict) -> dict:
    """_ocr_run, the film shared out between `parts` processes when asked (another machine reading it for this one)."""
    parts = int(job.get("parts") or 1)
    if parts <= 1:
        return _ocr_run(job)
    import multiprocessing as mp

    got = []
    with mp.get_context("spawn").Pool(min(parts, 8)) as pool:   # (many short pieces: the bar moves, and no process waits for the slowest)
        pieces = parts * 6
        for r in pool.imap_unordered(_ocr_part, [({**job, "of": pieces}, k) for k in range(pieces)]):
            got.append(r)
            print(f"DONE {int(100 * len(got) / pieces)}", flush=True)
    frames = sorted((f for r in got for f in r["frames"]), key=lambda f: f["time"])
    return {**got[0], "frames": frames}


def _ocr_run(job: dict, quiet: bool = False) -> dict:
    """Text burned into the picture (RapidOCR, PP-OCR models on onnxruntime). Either at the given `times`, or every
    `every` seconds through the whole video; `crop` [x0, y0, x1, y1] limits the reading to that strip (much faster).
    Boxes come back in the coordinates of the whole frame."""
    import cv2

    eng = _reader(job)
    part, of = int(job.get("part") or 0), int(job.get("of") or 1)
    say = (lambda n: None) if quiet else (lambda n: print(f"DONE {n}", flush=True))
    cap = cv2.VideoCapture(job["video"])
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    x0, y0, x1, y1 = [int(v) for v in (job.get("crop") or [0, 0, W, H])]
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
    min_score = float(job.get("min_score") or 0.5)

    def read(img, t: float) -> dict:
        r = eng(img[y0:y1, x0:x1])
        items, other = [], []
        if r.boxes is not None:
            for b, txt, s in zip(r.boxes, r.txts, r.scores):
                xs, ys = [p[0] for p in b], [p[1] for p in b]
                box = {"x0": int(min(xs)) + x0, "x1": int(max(xs)) + x0, "y0": int(min(ys)) + y0, "y1": int(max(ys)) + y0}
                if float(s) < min_score or not str(txt).strip():
                    # text the model could not read (Korean or Thai under a Chinese line): only where it is, so the
                    # cover can take it in too (#71, 2026-12-14: the Korean line under the plate stayed bare)
                    other.append(box)
                    continue
                items.append({"t": str(txt).strip(), "s": round(float(s), 3), **box})
        return {"time": round(t, 3), "items": items, "other": other}

    frames = []
    if job.get("times"):
        times = sorted(float(t) for t in job["times"])
        times = times[len(times) * part // of:len(times) * (part + 1) // of]
        for k, t in enumerate(times):
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
            ok, img = cap.read()
            if ok:
                frames.append(read(img, t))
            say(int(100 * (k + 1) / len(times)))
    else:
        step = max(1, int(round(fps * float(job.get("every") or 0.25))))
        # a part starts and ends on a frame the whole reading would read: the parts together are the same frames
        i = (n * part // of) // step * step if part else 0
        end = (n * (part + 1) // of) // step * step if part + 1 < of else None
        if i:
            cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        while end is None or i < end:
            if i % step == 0:
                ok, img = cap.read()
                if not ok:
                    break
                frames.append(read(img, i / fps))
                if n and len(frames) % 20 == 0:
                    say(min(99, int(100 * i / n)))
            elif not cap.grab():
                break
            i += 1
        say(100)
    cap.release()
    return {"W": W, "H": H, "fps": fps, "frames": frames}


def main() -> None:
    job = json.loads(open(sys.argv[1], encoding="utf-8").read())
    result = {"list": do_list, "download": do_download, "transcribe": do_transcribe, "tts": do_tts, "separate": do_separate, "ocr": do_ocr}[job["mode"]](job)
    with open(job["result"], "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False)


if __name__ == "__main__":
    main()
