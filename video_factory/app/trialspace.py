"""The free trial bench: FLUX 3 Klein on Black Forest Labs' public demo Space (Hugging Face ZeroGPU), for trying a
brief before a GPU is rented. Each Hugging Face account has a small daily quota there; the team's tokens (settings:
`hf_token`, then `hf_trial_tokens`, one per line, any number) are used one after another, a spent one passed over for
the rest of the day. For trials only: the videos themselves are drawn on the rented GPU, through the picture check.

    from app import trialspace
    png = trialspace.generate(prompt, 1344, 768, refs=[Path(...), ...], seed=7)
"""
from __future__ import annotations

import json
import random
import re
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from . import config

SPACE = "https://black-forest-labs-flux-3-image-klein.hf.space/gradio_api"
_spent: dict[str, float] = {}   # token -> when its quota ran out (asked again after 20 hours)


class Spent(RuntimeError):
    """The free quota is used up (for one token, or for all of them)."""


def tokens() -> list[str]:
    """The team's tokens, the machine's own first, each once; [""] (anonymous) when there is none."""
    got = [str(config.get("hf_token") or "").strip(), *re.split(r"[\s,;]+", str(config.get("hf_trial_tokens") or ""))]
    return list(dict.fromkeys(t for t in got if t)) or [""]


def _req(url: str, token: str, data: bytes | None = None, ctype: str = "application/json", timeout: int = 180) -> bytes:
    head = {"User-Agent": "python-client", **({"Authorization": f"Bearer {token}"} if token else {}), **({"Content-Type": ctype} if data else {})}
    return urllib.request.urlopen(urllib.request.Request(url, data=data, headers=head), timeout=timeout).read()


def _draw(token: str, prompt: str, width: int, height: int, refs: list[Path], seed: int) -> bytes:
    files = []
    for f in refs:
        b = uuid.uuid4().hex
        body = (f'--{b}\r\nContent-Disposition: form-data; name="files"; filename="ref{Path(f).suffix}"\r\nContent-Type: image/png\r\n\r\n'
                ).encode() + Path(f).read_bytes() + f"\r\n--{b}--\r\n".encode()
        path = json.loads(_req(SPACE + "/upload", token, body, f"multipart/form-data; boundary={b}"))[0]
        files.append({"image": {"path": path, "meta": {"_type": "gradio.FileData"}}, "caption": None})
    data = [prompt, files, "Distilled (16 steps)", int(seed), False, int(width), int(height), 16, 1.0, False]
    eid = json.loads(_req(SPACE + "/call/generate", token, json.dumps({"data": data}).encode()))["event_id"]
    text = _req(SPACE + f"/call/generate/{eid}", token, timeout=560).decode("utf-8", "replace")
    event = [x for x in text.splitlines() if x.startswith("event:")][-1]
    last = [x for x in text.splitlines() if x.startswith("data:")][-1][5:].strip()
    if "complete" not in event:
        if "quota" in last.lower() or "runs limit" in last.lower():
            raise Spent(last[:200])
        raise RuntimeError(f"trial space: {last[:300]}")
    return _req(json.loads(last)[0]["url"], token)


def generate(prompt: str, width: int, height: int, refs: list[Path] | None = None, seed: int | None = None) -> bytes:
    """One picture (PNG bytes) from the demo Space. Raises Spent when every token's quota is used up."""
    seed = seed if seed is not None else random.randint(1, 2**31 - 1)
    pool = tokens()
    for t in pool:
        if time.time() - _spent.get(t, 0) < 20 * 3600:
            continue
        try:
            return _draw(t, prompt, width, height, list(refs or []), seed)
        except Spent:
            _spent[t] = time.time()
    raise Spent(f"the free quota of all {len(pool)} Hugging Face token(s) is used up for today")
