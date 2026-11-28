"""Time-limited, machine-locked licence for the app.

Every copy runs free for TRIAL_DAYS (30) from its first start on a given computer.
After that it needs a licence file data/license.key to keep making videos.

Both the trial file (data/.trial) and the licence file store an HMAC-SHA256 signature
over their contents, so dates cannot be changed without knowing _SECRET. The signature
also covers a machine code, so a key (or trial) made for one computer does not work when
the whole folder is copied to another computer.

Line format (one line):  <date>;<machine>;<signature>
  - license.key: <date> = expiry (YYYY-MM-DD). <machine> = the machine code it is tied
    to, or empty for a universal key that runs on any computer.
  - .trial:      <date> = first-run date on this computer. <machine> = this computer.

Machine code: a short fingerprint of the computer (Windows MachineGuid / Linux machine-id),
hashed so the real id is never exposed. The app shows it to the user; the admin bakes it
into the key with make_license.py.

Honest limits: this only bites if you ship the app as a compiled .exe (build.bat). As
plain .py, anyone can read _SECRET, change the machine code, or delete the check. No
program running on someone else's computer can be made truly un-copyable.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import os
import platform

from . import config

# The signing secret. Three ways to set it, in priority order:
#   1. env var VF_LICENSE_SECRET  — used when generating keys on another machine (e.g. Linux),
#      and by the GitHub Actions build which bakes it into the .exe.
#   2. the literal below           — change it before building locally, or let CI replace it.
# Keep it private: anyone who has it can make keys. The SAME value must be used to build the
# app and to generate keys, or the keys will not validate.
_DEFAULT_SECRET = "video-factory-change-this-secret-2026"
_SECRET = (os.environ.get("VF_LICENSE_SECRET") or _DEFAULT_SECRET).encode()


def using_default_secret() -> bool:
    return _SECRET == _DEFAULT_SECRET.encode()

TRIAL_DAYS = 30

_FILE = config.DATA / "license.key"
_TRIAL = config.DATA / ".trial"


def machine_id() -> str:
    """A short, stable code for this computer (not the raw hardware id)."""
    raw = ""
    try:
        if config.IS_WINDOWS:
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as k:
                raw = winreg.QueryValueEx(k, "MachineGuid")[0]
        else:
            from pathlib import Path

            p = Path("/etc/machine-id")
            raw = p.read_text().strip() if p.exists() else ""
    except Exception:
        raw = ""
    raw = raw or platform.node() or "unknown"
    return hashlib.sha256(b"vf-machine:" + raw.encode()).hexdigest()[:12].upper()


def sign(payload: str) -> str:
    return hmac.new(_SECRET, payload.encode(), hashlib.sha256).hexdigest()


def make_key(date: str, machine: str = "") -> str:
    """Build a licence line valid until `date`, tied to `machine` (empty = any computer)."""
    dt.date.fromisoformat(date)  # validate
    machine = machine.strip().upper()
    return f"{date};{machine};{sign(f'{date};{machine}')}"


def write_key(date: str, machine: str = "") -> str:
    text = make_key(date, machine)
    _FILE.write_text(text, encoding="utf-8")
    return text


def _parse(raw: str) -> tuple[dt.date, str, bool] | None:
    """Return (date, machine, legacy) if the signature checks out, else None.

    Accepts the new '<date>;<machine>;<sig>' format and the old '<date>.<sig>' format
    written by earlier builds (signature over the date alone). An old file is reported
    with legacy=True so the caller can migrate it instead of rejecting it."""
    raw = raw.strip()
    parts = raw.split(";")
    if len(parts) == 3:
        date_s, machine, sig = parts
        if not hmac.compare_digest(sig, sign(f"{date_s};{machine}")):
            return None
        try:
            return dt.date.fromisoformat(date_s), machine, False
        except ValueError:
            return None
    if ";" not in raw and "." in raw:  # legacy build: <date>.<sig>
        date_s, _, sig = raw.partition(".")
        if not hmac.compare_digest(sig, sign(date_s)):
            return None
        try:
            return dt.date.fromisoformat(date_s), "", True
        except ValueError:
            return None
    return None


def status() -> dict:
    """{'limited','valid','until','days_left','trial','machine','reason'} — the whole app reads this."""
    today = dt.date.today()
    me = machine_id()
    base = {"limited": True, "machine": me}

    # 1. an explicit licence file takes priority over the trial
    if _FILE.exists():
        parsed = _parse(_FILE.read_text(encoding="utf-8"))
        if not parsed:
            return {**base, "valid": False, "until": "", "days_left": None, "trial": False, "reason": "Tệp bản quyền không hợp lệ hoặc đã bị sửa."}
        until, machine, legacy = parsed
        if legacy:  # old-format key had no machine lock: keep it working as a universal key
            machine = ""
        if machine and machine != me:
            return {**base, "valid": False, "until": until.isoformat(), "days_left": None, "trial": False, "reason": f"Bản quyền này cấp cho máy khác (mã máy của máy này: {me}). Cần mã riêng cho máy này."}
        days = (until - today).days
        if days < 0:
            return {**base, "valid": False, "until": until.isoformat(), "days_left": days, "trial": False, "reason": f"Bản quyền đã hết hạn ngày {until.isoformat()}."}
        return {**base, "valid": True, "until": until.isoformat(), "days_left": days, "trial": False, "reason": ""}

    # 2. otherwise the 30-day trial, tied to this computer
    if _TRIAL.exists():
        parsed = _parse(_TRIAL.read_text(encoding="utf-8"))
        if not parsed:
            return {**base, "valid": False, "until": "", "days_left": None, "trial": True, "reason": "Tệp dùng thử (.trial) đã bị sửa. Cần mã bản quyền để chạy tiếp."}
        start, machine, legacy = parsed
        if legacy:
            # Upgraded from an older build: keep the same start date, bind the trial to this machine now.
            machine = me
            try:
                _TRIAL.write_text(make_key(start.isoformat(), me), encoding="utf-8")
            except OSError:
                pass
        if machine != me:
            # The folder was copied from another computer: that trial does not apply here.
            return {**base, "valid": False, "until": "", "days_left": None, "trial": True, "reason": f"Bản dùng thử này thuộc máy khác. Máy này (mã {me}) cần mã bản quyền riêng để chạy."}
    else:
        start = today
        try:
            _TRIAL.write_text(make_key(today.isoformat(), me), encoding="utf-8")
        except OSError:
            pass  # read-only disk: treat this run as the start, do not lock the user out
    end = start + dt.timedelta(days=TRIAL_DAYS)
    days = (end - today).days
    if days < 0:
        return {**base, "valid": False, "until": end.isoformat(), "days_left": days, "trial": True, "reason": f"Hết thời gian dùng thử {TRIAL_DAYS} ngày (từ {start.isoformat()})."}
    return {**base, "valid": True, "until": end.isoformat(), "days_left": days, "trial": True, "reason": ""}


def install_key(text: str) -> dict:
    """Save a licence key pasted by the user (after checking its signature). Returns the new status."""
    text = (text or "").strip()
    if not text:
        raise ValueError("Chưa nhập mã bản quyền.")
    if _parse(text) is None:
        raise ValueError("Mã bản quyền không hợp lệ (sai mã, dán thiếu, hoặc không phải mã của bản này).")
    _FILE.write_text(text, encoding="utf-8")
    return status()


def remove_key() -> dict:
    """Delete the licence key (back to the trial). Returns the new status."""
    try:
        _FILE.unlink()
    except FileNotFoundError:
        pass
    return status()


def active() -> bool:
    return status()["valid"]
