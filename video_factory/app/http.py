"""Tiny stdlib HTTP helpers (keeps the app's dependency list short)."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request


class HttpError(RuntimeError):
    pass


def request(url: str, method: str = "GET", params: dict | None = None, body=None, headers: dict | None = None, timeout: float = 120) -> bytes:
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    data = None
    hdrs = dict(headers or {})
    if body is not None:
        if isinstance(body, (bytes, bytearray)):
            data = bytes(body)
        else:
            data = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
    elif method == "POST":
        data = b""
    req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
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
