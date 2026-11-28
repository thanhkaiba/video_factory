"""Time-limited licence for the app.

Every copy runs free for TRIAL_DAYS (30) from its first start. After that it needs a
licence file data/license.key (one line:  <YYYY-MM-DD>.<signature>) to keep making
videos. The signature is HMAC-SHA256(_SECRET, date), so neither the trial start date
nor the licence expiry can be changed without knowing _SECRET. Issue keys with
make_license.py, and change _SECRET below to your own random string first.

Priority: a valid data/license.key wins; otherwise the 30-day trial applies.

Honest limits: this only bites if you ship the app as a compiled .exe (build.bat).
As plain .py, anyone can read _SECRET, delete the check, or delete data/.trial to
restart the 30 days. No program running on someone else's computer can be made truly
un-copyable; this only stops casual copying and enforces the trial / expiry date.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac

from . import config

# CHANGE THIS to your own long random string before you build and share the app.
_SECRET = b"video-factory-change-this-secret-2026"

TRIAL_DAYS = 30

_FILE = config.DATA / "license.key"
_TRIAL = config.DATA / ".trial"


def sign(text: str) -> str:
    return hmac.new(_SECRET, text.encode(), hashlib.sha256).hexdigest()


def write_key(date: str) -> str:
    """Create a licence that is valid up to and including `date` (YYYY-MM-DD). Returns the key text."""
    dt.date.fromisoformat(date)  # validate
    text = f"{date}.{sign(date)}"
    _FILE.write_text(text, encoding="utf-8")
    return text


def _signed_date(raw: str) -> dt.date | None:
    """Parse a '<date>.<sig>' line and return the date only if the signature matches."""
    date, _, sig = raw.strip().partition(".")
    try:
        parsed = dt.date.fromisoformat(date)
    except ValueError:
        return None
    return parsed if hmac.compare_digest(sig, sign(date)) else None


def _trial_start() -> dt.date | None:
    """First-run date (signed). Created on the first call; None only if the file was tampered with."""
    if _TRIAL.exists():
        return _signed_date(_TRIAL.read_text(encoding="utf-8"))
    today = dt.date.today().isoformat()
    try:
        _TRIAL.write_text(f"{today}.{sign(today)}", encoding="utf-8")
    except OSError:
        pass  # cannot persist (read-only disk): treat this run as the start, do not lock the user out
    return dt.date.today()


def status() -> dict:
    """{'limited', 'valid', 'until', 'days_left', 'trial', 'reason'} — the whole app reads this."""
    today = dt.date.today()
    # 1. an explicit licence file takes priority over the trial
    if _FILE.exists():
        raw = _FILE.read_text(encoding="utf-8").strip()
        until = _signed_date(raw)
        if until is None:
            return {"limited": True, "valid": False, "until": raw.partition(".")[0], "days_left": None, "trial": False, "reason": "Tệp bản quyền không hợp lệ hoặc đã bị sửa."}
        days = (until - today).days
        if days < 0:
            return {"limited": True, "valid": False, "until": until.isoformat(), "days_left": days, "trial": False, "reason": f"Bản quyền đã hết hạn ngày {until.isoformat()}."}
        return {"limited": True, "valid": True, "until": until.isoformat(), "days_left": days, "trial": False, "reason": ""}
    # 2. otherwise the 30-day trial
    start = _trial_start()
    if start is None:
        return {"limited": True, "valid": False, "until": "", "days_left": None, "trial": True, "reason": "Tệp dùng thử (.trial) đã bị sửa. Cần tệp bản quyền để chạy tiếp."}
    end = start + dt.timedelta(days=TRIAL_DAYS)
    days = (end - today).days
    if days < 0:
        return {"limited": True, "valid": False, "until": end.isoformat(), "days_left": days, "trial": True, "reason": f"Hết thời gian dùng thử {TRIAL_DAYS} ngày (từ {start.isoformat()})."}
    return {"limited": True, "valid": True, "until": end.isoformat(), "days_left": days, "trial": True, "reason": ""}


def active() -> bool:
    return status()["valid"]
