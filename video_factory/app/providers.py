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
    try:
        import json

        return json.loads(_catalog_file().read_text(encoding="utf-8")).get("providers", [])
    except (OSError, ValueError):
        return []


def catalog(kind: str) -> list[dict]:
    """Providers of one kind (image|voice|music), cheapest first; priceless ones last."""
    items = [p for p in all_providers() if p.get("kind") == kind]
    return sorted(items, key=lambda p: (p.get("price") is None, p.get("price") or 0.0))


def get(pid: str) -> dict | None:
    return next((p for p in all_providers() if p.get("id") == pid), None)


def key_for(provider: dict) -> str:
    return (config.get("provider_keys") or {}).get(provider.get("key", ""), "")


def ready(pid: str) -> tuple[bool, str]:
    p = get(pid)
    if not p:
        return False, "Không có nhà cung cấp này"
    if not key_for(p):
        return False, f"Chưa nhập API key cho {p.get('key')}"
    return True, "Sẵn sàng"


def _aspect(w: int, h: int) -> str:
    return "16:9" if w > h else "9:16" if h > w else "1:1"


# --- drivers: images ---------------------------------------------------------
def _replicate_run(model: str, inp: dict, key: str, timeout: float = 300):
    """Create a prediction (Prefer: wait), poll to a terminal state, return its output."""
    base = "https://api.replicate.com/v1"
    auth = {"Authorization": f"Bearer {key or 'proxy'}"}
    resp = http.post_json(f"{base}/models/{model}/predictions", body={"input": inp}, headers={**auth, "Prefer": "wait"}, timeout=90)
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


def generate_image(pid: str, prompt: str, negative: str, width: int, height: int, out: Path) -> None:
    p = get(pid) or _unknown(pid)
    key = key_for(p)
    driver = p.get("driver")
    if driver == "replicate":
        inp = {"prompt": prompt, "output_format": "png", "aspect_ratio": _aspect(width, height), **p.get("input", {})}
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
    else:
        raise ProviderError(f"Driver ảnh không hỗ trợ: {driver}")
    costs.add_api(pid, 1)  # priced per image


# --- drivers: voice ----------------------------------------------------------
def synthesize_voice(pid: str, text: str, voice: str, speed: float, out: Path) -> None:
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
        audio = http.request(
            f"https://api.elevenlabs.io/v1/text-to-speech/{vid}?output_format=pcm_24000", method="POST",
            body={"text": text, "model_id": p["model"]}, headers={"xi-api-key": key}, timeout=300,
        )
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
    else:
        raise ProviderError(f"Driver nhạc không hỗ trợ: {p.get('driver')}")
    costs.add_api(pid, 1)  # priced per track


def _unknown(pid: str):
    raise ProviderError(f"Không tìm thấy nhà cung cấp '{pid}' trong providers.json")
