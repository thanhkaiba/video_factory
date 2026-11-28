"""Optional time-limited licence for the app.

The licence is a single line in data/license.key:  <YYYY-MM-DD>.<signature>
The signature is HMAC-SHA256(_SECRET, date), so the expiry date cannot be changed
without knowing _SECRET. Give each person you share the app with their own key made
by make_license.py, and change _SECRET below to your own random string first.

Honest limits: this only matters if you ship the app as a compiled .exe (build.bat).
As long as app/license.py is shipped as plain .py, anyone can read _SECRET or delete
this check. There is no way to make a program that runs on someone else's computer
truly un-copyable; this just stops casual copying and enforces a trial/expiry date.

No data/license.key at all = no limit (so your own copy always runs).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac

from . import config

# CHANGE THIS to your own long random string before you build and share the app.
_SECRET = b"video-factory-change-this-secret-2026"

_FILE = config.DATA / "license.key"


def sign(date: str) -> str:
    return hmac.new(_SECRET, date.encode(), hashlib.sha256).hexdigest()


def write_key(date: str) -> str:
    """Create a licence that is valid up to and including `date` (YYYY-MM-DD). Returns the key text."""
    dt.date.fromisoformat(date)  # validate
    text = f"{date}.{sign(date)}"
    _FILE.write_text(text, encoding="utf-8")
    return text


def status() -> dict:
    """{'limited', 'valid', 'until', 'days_left', 'reason'} — the whole app reads this."""
    if not _FILE.exists():
        return {"limited": False, "valid": True, "until": "", "days_left": None, "reason": ""}
    raw = _FILE.read_text(encoding="utf-8").strip()
    date, _, sig = raw.partition(".")
    try:
        until = dt.date.fromisoformat(date)
    except ValueError:
        return {"limited": True, "valid": False, "until": date, "days_left": None, "reason": "Tệp bản quyền không hợp lệ."}
    if not hmac.compare_digest(sig, sign(date)):
        return {"limited": True, "valid": False, "until": date, "days_left": None, "reason": "Chữ ký bản quyền không khớp (tệp đã bị sửa)."}
    days = (until - dt.date.today()).days
    if days < 0:
        return {"limited": True, "valid": False, "until": date, "days_left": days, "reason": f"Bản quyền đã hết hạn ngày {date}."}
    return {"limited": True, "valid": True, "until": date, "days_left": days, "reason": ""}


def active() -> bool:
    return status()["valid"]
