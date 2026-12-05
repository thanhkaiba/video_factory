"""Tiny stdlib HTTP helpers (keeps the app's dependency list short)."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request


class HttpError(RuntimeError):
    pass


# Headers sent with every request to an address under one of these prefixes: the rented GPU (app/rent.py) wants its
# token on each call, ComfyUI's included, so every caller of request() gets it without knowing about it.
_AUTH: dict[str, dict] = {}


def set_auth(prefix: str, headers: dict | None) -> None:
    """Send `headers` with every request to `prefix`... (None: stop)."""
    prefix = prefix.rstrip("/")
    if headers:
        _AUTH[prefix] = dict(headers)
    else:
        _AUTH.pop(prefix, None)


def _auth_for(url: str) -> dict:
    for prefix, h in list(_AUTH.items()):
        if url == prefix or url.startswith(prefix + "/") or url.startswith(prefix + "?"):
            return h
    return {}


def request(url: str, method: str = "GET", params: dict | None = None, body=None, headers: dict | None = None, timeout: float = 120) -> bytes:
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    data = None
    # Cloudflare in front of some APIs (Replicate) rejects Python's default "Python-urllib/x" agent on
    # authenticated GETs with 403 "error code: 1010" (model lookups, prediction polling).
    hdrs = {"User-Agent": "VideoFactory", **_auth_for(url), **(headers or {})}
    if body is not None:
        if isinstance(body, (bytes, bytearray)):
            data = bytes(body)
        else:
            data = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
    elif method == "POST":
        data = b""
    req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
    from . import proc

    proc.check()  # cancelled work does not start another request...
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            got = resp.read()
        proc.check()  # ...and does not go on with the answer of the one it was waiting for
        return got
    except urllib.error.HTTPError as e:
        detail = e.read()[:300].decode("utf-8", "replace")
        raise HttpError(f"{method} {url} -> HTTP {e.code}: {detail}") from e
    except (urllib.error.URLError, OSError) as e:
        raise HttpError(f"Không kết nối được {url}: {getattr(e, 'reason', e)}") from e


def get_json(url: str, **kw):
    return json.loads(request(url, **kw))


def post_json(url: str, **kw):
    return json.loads(request(url, method="POST", **kw))


def alive(url: str, timeout: float = 2) -> bool:
    try:
        request(url, timeout=timeout)
        return True
    except HttpError as e:
        # Any HTTP status means the server is up.
        return "HTTP " in str(e)


def upload_file(url: str, field: str, filename: str, data: bytes, extra: dict | None = None, timeout: float = 120) -> dict:
    """multipart/form-data POST of one file, returning the JSON reply."""
    import uuid

    boundary = uuid.uuid4().hex
    parts = []
    for k, v in (extra or {}).items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{filename}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode() + data + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return json.loads(request(url, method="POST", body=b"".join(parts), headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}, timeout=timeout))
