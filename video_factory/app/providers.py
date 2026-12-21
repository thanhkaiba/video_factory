"""API providers for image / voice / music, as an alternative to local ComfyUI and voice engines.

The catalog lives in providers.json (editable, no code change to add one). API keys live in
settings under "provider_keys" (one per provider's "key" field). Each provider names a "driver"
(the code path below). Prices in the catalog are reference values only.
"""
from __future__ import annotations

import base64
import time
from pathlib import Path

from . import config, costs, http


class ProviderError(RuntimeError):
    pass


def _catalog_file() -> Path:
    return config.ROOT / "providers.json"


def all_providers() -> list[dict]:
    """The owner's providers.json, plus entries a newer app version ships that the file does not have yet
    (the file next to the exe is seeded once and then belongs to the owner)."""
    import json

    def read(path: Path) -> list[dict]:
        try:
            return json.loads(path.read_text(encoding="utf-8")).get("providers", [])
        except (OSError, ValueError):
            return []

    mine = read(_catalog_file())
    shipped = read(config.BUNDLE / "providers.json") if config.BUNDLE != config.ROOT else []
    have = {p.get("id") for p in mine}
    return mine + [p for p in shipped if p.get("id") not in have]


def catalog(kind: str) -> list[dict]:
    """Providers of one kind (image|voice|music), cheapest first; priceless ones last."""
    items = [p for p in all_providers() if p.get("kind") == kind]
    return sorted(items, key=lambda p: (p.get("price") is None, p.get("price") or 0.0))


def get(pid: str) -> dict | None:
    return next((p for p in all_providers() if p.get("id") == pid), None)


def key_for(provider: dict) -> str:
    k = provider.get("key", "")
    val = (config.get("provider_keys") or {}).get(k, "")
    if not val and k in ("hf_token", "huggingface"):
        val = str(config.get("hf_token") or "").strip()
        if not val:
            from . import trialspace

            val = next((t for t in trialspace.tokens() if t), "")
    return val


def ready(pid: str) -> tuple[bool, str]:
    p = get(pid)
    if not p:
        return False, "Không có nhà cung cấp này"
    if p.get("engine"):  # runs on this machine: needs its engine installed, not an API key
        from .pipeline import tts

        return (True, "Sẵn sàng") if tts.engine_python(p["engine"]).exists() else (False, f"Chưa cài {p.get('label', pid)} (trang Hệ thống)")
    if not key_for(p):
        return False, f"Chưa nhập API key cho {p.get('key')}"
    return True, "Sẵn sàng"


def _aspect(w: int, h: int) -> str:
    return "16:9" if w > h else "9:16" if h > w else "1:1"


# --- drivers: images ---------------------------------------------------------
def _replicate_create(base: str, model: str, inp: dict, auth: dict) -> dict:
    """Start a prediction. Official models run at /models/{owner}/{name}/predictions; community models
    (meta/musicgen) 404 there and need a version id, so fall back to the model's latest version."""
    hdr = {**auth, "Prefer": "wait"}
    if ":" in model:  # "owner/name:version" pins a version
        return http.post_json(f"{base}/predictions", body={"version": model.split(":", 1)[1], "input": inp}, headers=hdr, timeout=90)
    try:
        return http.post_json(f"{base}/models/{model}/predictions", body={"input": inp}, headers=hdr, timeout=90)
    except http.HttpError as e:
        if "HTTP 404" not in str(e):
            raise
    ver = (http.get_json(f"{base}/models/{model}", headers=auth, timeout=30).get("latest_version") or {}).get("id")
    if not ver:
        raise ProviderError(f"Replicate: model {model} không có phiên bản nào để chạy.")
    return http.post_json(f"{base}/predictions", body={"version": ver, "input": inp}, headers=hdr, timeout=90)


def _replicate_run(model: str, inp: dict, key: str, timeout: float = 300):
    """Create a prediction (Prefer: wait), poll to a terminal state, return its output."""
    base = "https://api.replicate.com/v1"
    auth = {"Authorization": f"Bearer {key or 'proxy'}"}
    resp = _replicate_create(base, model, inp, auth)
    start = time.time()
    while resp.get("status") in ("starting", "processing"):
        if time.time() - start > timeout:
            raise ProviderError(f"Replicate chạy quá {int(timeout)}s chưa xong.")
        get_url = (resp.get("urls") or {}).get("get")
        if not get_url:
            raise ProviderError(f"Replicate trả về thiếu địa chỉ theo dõi: {str(resp)[:200]}")
        time.sleep(2)
        resp = http.get_json(get_url, headers=auth, timeout=30)
    if resp.get("status") != "succeeded":
        raise ProviderError(f"Replicate lỗi: {resp.get('error') or resp.get('status')}")
    out = resp.get("output")
    if not out:
        raise ProviderError("Replicate chạy xong nhưng không có kết quả (có thể bị lọc nội dung). Thử đổi prompt.")
    return out


def _download(url: str, out: Path) -> None:
    out.write_bytes(http.request(url, timeout=180))


def _data_uri(images: list[Path], together: bool) -> list[str]:
    """Reference pictures as small JPEG data URIs (Replicate recommends under 1 MB each). With `together`
    they are placed side by side in one picture, for models that accept a single reference."""
    import io

    from PIL import Image

    pics = []
    for path in images:
        im = Image.open(path).convert("RGB")
        im.thumbnail((768, 768))
        pics.append(im)
    if together and len(pics) > 1:
        h = min(p.height for p in pics)
        pics = [p.resize((round(p.width * h / p.height), h)) for p in pics]
        sheet = Image.new("RGB", (sum(p.width for p in pics), h), "white")
        x = 0
        for p in pics:
            sheet.paste(p, (x, 0))
            x += p.width
        sheet.thumbnail((1536, 1536))
        pics = [sheet]
    out = []
    for im in pics:
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
        out.append("data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode())
    return out


def takes_refs(pid: str) -> bool:
    return bool((get(pid) or {}).get("ref"))


def generate_image(pid: str, prompt: str, negative: str, width: int, height: int, out: Path, refs: list[Path] | None = None) -> None:
    p = get(pid) or _unknown(pid)
    key = key_for(p)
    driver = p.get("driver")
    if driver == "replicate":
        inp = {"prompt": prompt, "output_format": "png", "aspect_ratio": _aspect(width, height), **p.get("input", {})}
        if refs and p.get("ref"):  # reference pictures of the characters: the model keeps their faces
            uris = _data_uri(refs, together=not p.get("ref_list"))
            inp[p["ref"]] = uris if p.get("ref_list") else uris[0]
        res = _replicate_run(p["model"], inp, key)
        _download(res[0] if isinstance(res, list) else res, out)
    elif driver == "fal":
        data = http.post_json(
            f"https://fal.run/{p['model']}",
            body={"prompt": prompt, "image_size": {"width": width, "height": height}, "num_images": 1, **p.get("input", {})},
            headers={"Authorization": f"Key {key}"}, timeout=300,
        )
        imgs = data.get("images") or []
        if not imgs:
            raise ProviderError(f"fal.ai không trả về ảnh: {str(data)[:200]}")
        _download(imgs[0]["url"], out)
    elif driver == "openai_image":
        size = f"{width}x{height}" if (width, height) in ((1024, 1024), (1024, 1536), (1536, 1024)) else "1536x1024" if width > height else "1024x1536"
        data = http.post_json(
            "https://api.openai.com/v1/images/generations",
            body={"model": p["model"], "prompt": prompt, "size": size, "n": 1}, headers={"Authorization": f"Bearer {key}"}, timeout=300,
        )
        item = data["data"][0]
        if item.get("b64_json"):
            out.write_bytes(base64.b64decode(item["b64_json"]))
        else:
            _download(item["url"], out)
    elif driver == "bfl":
        base = "https://api.bfl.ai/v1"
        hdr = {"x-key": key}
        job = http.post_json(f"{base}/{p['model']}", body={"prompt": prompt, "width": width, "height": height, "output_format": "png"}, headers=hdr, timeout=60)
        poll = job.get("polling_url") or f"{base}/get_result?id={job['id']}"
        start = time.time()
        while True:
            if time.time() - start > 300:
                raise ProviderError("BFL chạy quá 300s chưa xong.")
            r = http.get_json(poll, headers=hdr, timeout=30)
            st = r.get("status")
            if st == "Ready":
                _download(r["result"]["sample"], out)
                break
            if st in ("Error", "Content Moderated", "Request Moderated", "Task not found"):
                raise ProviderError(f"BFL lỗi: {st}")
            time.sleep(2)
    elif driver == "hf_space":
        from . import trialspace

        w = max(256, min(1920, (int(width) // 16) * 16))
        h = max(256, min(1920, (int(height) // 16) * 16))
        try:
            raw = trialspace.generate(prompt, w, h, refs=refs)
        except trialspace.Spent as e:
            raise ProviderError(f"Đã hết hạn mức miễn phí hôm nay của HF Token ({e}). Thêm token phụ hoặc đổi nguồn ảnh.") from e
        except Exception as e:  # noqa: BLE001
            raise ProviderError(f"Hugging Face ZeroGPU lỗi: {e}") from e
        _write_normalized_png(raw, out)
    elif driver == "huggingface":
        _hf_inference_draw(p["model"], prompt, negative, width, height, key, out, extra=p.get("input") or {})
    else:
        raise ProviderError(f"Driver ảnh không hỗ trợ: {driver}")
    costs.add_api(pid, 1)  # priced per image


def _write_normalized_png(raw: bytes, out: Path) -> None:
    import io
    from PIL import Image

    out.parent.mkdir(parents=True, exist_ok=True)
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    im.save(out, "PNG")


def _hf_inference_draw(model: str, prompt: str, negative: str, width: int, height: int, primary_key: str, out: Path, extra: dict | None = None) -> None:
    import json
    import urllib.error
    import urllib.request
    from . import trialspace

    tokens = list(dict.fromkeys(t for t in [primary_key, *trialspace.tokens()] if t))
    if not tokens:
        raise ProviderError("Chưa nhập Hugging Face Token (hf_...). Vào Cài đặt hoặc bấm Nhập HF Token.")
    w = max(256, min(1536, (int(width) // 16) * 16))
    h = max(256, min(1536, (int(height) // 16) * 16))
    params: dict = {"width": w, "height": h, **(extra or {})}
    if negative:
        params["negative_prompt"] = negative
    payload = json.dumps({"inputs": prompt, "parameters": params}).encode("utf-8")
    endpoints = [
        f"https://router.huggingface.co/hf-inference/models/{model}",
        f"https://api-inference.huggingface.co/models/{model}",
    ]
    last_err = ""
    for tok in tokens:
        for url in endpoints:
            for try_i in range(2):
                req = urllib.request.Request(
                    url,
                    data=payload,
                    headers={
                        "Authorization": f"Bearer {tok}",
                        "Content-Type": "application/json",
                        "Accept": "image/png",
                        "User-Agent": "VideoFactory/1.0",
                    },
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(req, timeout=180) as resp:
                        ctype = (resp.headers.get("Content-Type") or "").lower()
                        raw = resp.read()
                    if "application/json" in ctype:
                        parsed = json.loads(raw.decode("utf-8", "replace"))
                        item = parsed[0] if isinstance(parsed, list) and parsed else parsed
                        b64 = item.get("image") or item.get("b64_json") if isinstance(item, dict) else (item if isinstance(item, str) else "")
                        if not b64:
                            raise ProviderError(f"Hugging Face trả về JSON không có ảnh: {str(parsed)[:200]}")
                        raw = base64.b64decode(b64.split(",", 1)[-1])
                    _write_normalized_png(raw, out)
                    return
                except urllib.error.HTTPError as e:
                    detail = ""
                    try:
                        detail = e.read().decode("utf-8", "replace")[:240]
                    except Exception:  # noqa: BLE001
                        detail = str(e)
                    last_err = f"HTTP {e.code}: {detail}"
                    if e.code == 503 and try_i == 0:
                        time.sleep(8)
                        continue
                    if e.code in (404, 410):
                        break  # try fallback endpoint
                    if e.code in (401, 402, 429):
                        break  # rotate to next HF token if available
                    raise ProviderError(f"Hugging Face ({model}) lỗi {last_err}") from e
                except Exception as e:  # noqa: BLE001
                    last_err = str(e)
                    break
            else:
                continue
            if "HTTP 401" in last_err or "HTTP 402" in last_err or "HTTP 429" in last_err:
                break  # skip fallback URL on auth/quota error, rotate token
    raise ProviderError(f"Hugging Face ({model}) chưa vẽ được ({last_err or 'kiểm tra HF Token và quyền Inference Providers'}).")


# --- drivers: voice ----------------------------------------------------------
def synthesize_voice(pid: str, text: str, voice: str, speed: float, out: Path, before: str = "", after: str = "", story: bool = False) -> None:
    p = get(pid) or _unknown(pid)
    key = key_for(p)
    driver = p.get("driver")
    if driver == "openai_tts":
        audio = http.request(
            "https://api.openai.com/v1/audio/speech", method="POST",
            body={"model": p["model"], "voice": voice or p.get("voice", "alloy"), "input": text, "response_format": "wav", "speed": max(0.25, min(4.0, speed or 1.0))},
            headers={"Authorization": f"Bearer {key}"}, timeout=300,
        )
        out.write_bytes(audio)
    elif driver == "elevenlabs":
        vid = voice or p.get("voice") or ""
        if not vid:
            raise ProviderError("ElevenLabs cần Voice ID (điền vào ô Giọng trong Thiết lập kênh).")
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{vid}?output_format=pcm_24000"
        # A storyteller, not an announcer: lower stability lets the voice move with the line, a little style
        # exaggeration gives it colour. The engine reads at the channel's pace itself (0.7-1.2).
        settings = {"stability": 0.4 if story else 0.5, "similarity_boost": 0.75, "speed": round(max(0.7, min(1.2, speed or 1.0)), 2)}
        body = {"text": text, "model_id": p["model"], "voice_settings": settings}
        if not p.get("tags"):  # the v2 family: style, and the neighbouring lines for a continuous intonation
            settings.update(style=0.3 if story else 0.1, use_speaker_boost=True)
            if before:
                body["previous_text"] = before
            if after:
                body["next_text"] = after
        try:
            audio = http.request(url, method="POST", body=body, headers={"xi-api-key": key}, timeout=300)
        except http.HttpError as e:
            if not any(c in str(e) for c in ("400", "422")):
                raise
            # a model or plan that refuses one of the extras: the plain request still gives a voice
            audio = http.request(url, method="POST", body={"text": text, "model_id": p["model"]}, headers={"xi-api-key": key}, timeout=300)
        _pcm_to_wav(audio, 24000, out)
    else:
        raise ProviderError(f"Driver giọng không hỗ trợ: {driver}")
    costs.add_api(pid, len(text) / 1000)  # priced per thousand characters


def _pcm_to_wav(pcm: bytes, rate: int, out: Path) -> None:
    import wave

    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)


# --- drivers: music ----------------------------------------------------------
def generate_music(pid: str, prompt: str, mood: str, seconds: float, out: Path) -> None:
    p = get(pid) or _unknown(pid)
    key = key_for(p)
    if p.get("driver") == "replicate_music":
        inp = {"prompt": f"{prompt}. {mood} instrumental background music, no vocals".strip(". "), "duration": int(max(8, min(seconds, 30))), "output_format": "mp3", **p.get("input", {})}
        res = _replicate_run(p["model"], inp, key, timeout=600)
        _download(res[0] if isinstance(res, list) else res, out)
    elif p.get("driver") == "elevenlabs_music":
        # One instrumental track (the service makes at most five minutes at a time; the renderer loops a shorter track).
        length = max(10.0, min(seconds, float(p.get("max_seconds") or 300)))
        body = {"prompt": f"{prompt}. {mood} instrumental background music for a narrated film, no vocals".strip(". "),
                "music_length_ms": int(length * 1000), "force_instrumental": True}
        if p.get("model"):
            body["model_id"] = p["model"]
        audio = http.request("https://api.elevenlabs.io/v1/music", method="POST", params={"output_format": "mp3_44100_128"},
                             body=body, headers={"xi-api-key": key}, timeout=900)
        if len(audio) < 20000:  # an error page or an empty answer, not a track
            raise ProviderError("ElevenLabs không trả về bản nhạc.")
        out.write_bytes(audio)
    elif p.get("driver") == "local_musicgen":  # this machine's GPU: no API, no download host to be blocked
        _local_music(p, f"{prompt}. {mood} instrumental background music, no vocals".strip(". "), seconds, out)
    else:
        raise ProviderError(f"Driver nhạc không hỗ trợ: {p.get('driver')}")
    if not p.get("engine"):  # a local engine costs nothing and has no account to show
        costs.add_api(pid, 1)  # priced per track


def _local_music(p: dict, prompt: str, seconds: float, out: Path) -> None:
    """A track from the local MusicGen engine (tools/engines/musicgen), about 85 s, looped by the renderer."""
    from .pipeline import tts
    from .proc import ProcError, run

    wav = out.with_suffix(".gen.wav")
    job = {"prompt": prompt, "seconds": min(max(seconds, 30), 85), "out": str(wav), "model": p.get("model") or "facebook/musicgen-small",
           "cache": str(config.TOOLS / "engines" / p["engine"] / "hf")}
    try:
        tts._run_worker(p["engine"], "musicgen_worker.py", job, out.with_suffix(".job.json"), lambda n: None)
        run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(wav), "-af", "loudnorm=I=-18:TP=-1.5", "-ar", "44100", "-b:a", "192k", str(out)])
    except (tts.TTSError, ProcError) as e:
        raise ProviderError(str(e)) from e
    finally:
        wav.unlink(missing_ok=True)
        out.with_suffix(".job.json").unlink(missing_ok=True)


def generate_sfx(pid: str, text: str, seconds: float, out: Path) -> None:
    """One short sound effect from a description (mp3)."""
    p = get(pid) or _unknown(pid)
    if p.get("driver") != "elevenlabs_sfx":
        raise ProviderError(f"Driver tiếng động không hỗ trợ: {p.get('driver')}")
    audio = http.request(
        "https://api.elevenlabs.io/v1/sound-generation", method="POST",
        body={"text": text, "duration_seconds": round(max(0.5, min(seconds, 30)), 1), "prompt_influence": 0.5, "model_id": p.get("model") or "eleven_text_to_sound_v2"},
        headers={"xi-api-key": key_for(p)}, timeout=120,
    )
    out.write_bytes(audio)
    costs.add_api(pid, 1)


def _unknown(pid: str):
    raise ProviderError(f"Không tìm thấy nhà cung cấp '{pid}' trong providers.json")
