"""How much the app does on Facebook, and a full stop when Facebook pushes back.

2026-12-15 the owner's personal account was suspended after a burst of automated actions. Every Page hangs off
that one login, so losing it loses every Page. Hence:

- limits per kind of action, per Page and for the whole login: publishes a day, likes/replies an hour, a gap
  between two actions. A short wait is waited out; a long one refuses with the time it frees up.
- a brake: an answer that says the account or app is blocked (checkpoint, 368, a token that "cannot access the
  app till you log in") stops EVERY Facebook call until the owner clears it in Settings (or connects again);
  a rate-limit answer, or Graph's usage headers past 80 %, pauses everything for a while.
- a log of every write (and every refusal), shown in Settings.

Reads are only spaced, not logged. The pieces of one upload (`kind="part"`) pass once the upload itself was let in.
State lives in data/facebook_guard.json so a restart does not reset the counts.
"""
from __future__ import annotations

import json
import os
import threading
import time

from .. import config

LIMITS = {   # page_day / all_day / page_hour / all_hour: how many; gap: seconds between two of the whole login; wait: longest wait
    "publish": {"page_day": 4, "all_day": 16, "gap": 600, "wait": 1800},
    "delete": {"page_day": 3, "all_day": 8, "gap": 120, "wait": 600},
    "engage": {"page_hour": 15, "all_hour": 40, "gap": 30, "wait": 180},
    "write": {"all_hour": 30, "gap": 15, "wait": 180},
    "read": {"all_hour": 900, "gap": 1, "wait": 60},
}
LABEL = {"publish": "đăng bài/video", "delete": "xoá bài", "engage": "thích/trả lời bình luận", "write": "thao tác khác", "read": "đọc"}
RATE_CODES = {4, 17, 32, 613, 80001, 80002, 80004, 80005, 80006, 80008}
ACCOUNT_SUBCODES = {459, 460, 464, 490, 1404078}
PAUSE_RATE = 3600
PAUSE_USAGE = 1800
KEEP = 300

_lock = threading.RLock()
_now = time.time
_sleep = time.sleep


class Refused(RuntimeError):
    """The guard said no; `until` is when it may say yes (0: only when the owner clears the stop)."""
    def __init__(self, msg: str, until: float = 0.0):
        super().__init__(msg)
        self.until = until


def _file():
    return config.DATA / "facebook_guard.json"


def _load() -> dict:
    try:
        d = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d.setdefault("stop", None)       # {"at", "reason"}: everything off until cleared
    d.setdefault("pause", None)      # {"until", "reason"}: everything off until then
    d.setdefault("pages", {})        # cid -> {"at", "reason"}: that Page off until cleared
    d.setdefault("done", [])         # [[at, cid, kind]] of what was let through (reads only the last few)
    d.setdefault("log", [])          # [{"at", "cid", "kind", "what", "ok", "err"}]
    return d


def _save(d: dict) -> None:
    now = _now()   # reads matter for an hour, the rest for a day
    d["done"] = [x for x in d["done"] if x[0] > now - (3600 if x[2] == "read" else 86400)]
    d["log"] = d["log"][-KEEP:]
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")   # its own name: two writers never share one
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    for i in range(10):   # Windows refuses the swap while a reader has the file open (WinError 32, #105 2026-12-16)
        try:
            tmp.replace(f)
            return
        except PermissionError:
            if i == 9:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(0.05 * (i + 1))


def limits() -> dict:
    """LIMITS, with any number the Settings file's `fb_limits` ({kind: {name: number}}) sets instead."""
    out = {k: dict(v) for k, v in LIMITS.items()}
    for k, v in (config.load_settings().get("fb_limits") or {}).items():
        if k in out and isinstance(v, dict):
            out[k].update({n: float(x) for n, x in v.items() if isinstance(x, (int, float))})
    return out


def active() -> bool:
    """Off against a stand-in Graph server (tests): `fb_graph_url` set."""
    return not str(config.load_settings().get("fb_graph_url") or "").strip()


def _note(d: dict, cid, kind: str, what: str, ok: bool, err: str = "") -> None:
    d["log"].append({"at": _now(), "cid": cid, "kind": kind, "what": what[:120], "ok": ok, "err": err[:300]})


def _blocked(d: dict, cid) -> Refused | None:
    now = _now()
    if d["stop"]:
        return Refused(f"Đã dừng mọi việc trên Facebook: {d['stop']['reason']}. Khi tài khoản ổn lại, mở Cài đặt > Facebook để chạy lại.")
    if d["pause"] and d["pause"]["until"] > now:
        return Refused(f"Facebook đang tạm nghỉ đến {time.strftime('%H:%M %d/%m', time.localtime(d['pause']['until']))}: {d['pause']['reason']}.", d["pause"]["until"])
    p = d["pages"].get(str(cid)) if cid is not None else None
    if p:
        return Refused(f"Trang này đã bị dừng: {p['reason']}. Kết nối lại Trang hoặc mở lại ở Cài đặt > Facebook.")
    return None


def _free_at(d: dict, cid, kind: str, lim: dict) -> tuple[float, str]:
    """When the next `kind` may go: (time, why it waits)."""
    now, at, why = _now(), _now(), ""
    mine = [x for x in d["done"] if x[2] == kind]
    for name, span in (("page_day", 86400), ("all_day", 86400), ("page_hour", 3600), ("all_hour", 3600)):
        n = int(lim.get(name) or 0)
        if not n:
            continue
        rows = sorted(x[0] for x in mine if x[0] > now - span and (not name.startswith("page") or str(x[1]) == str(cid)))
        if len(rows) >= n:
            t = rows[len(rows) - n] + span
            if t > at:
                at, why = t, f"đã đủ {n} lượt {LABEL[kind]} trong {'24 giờ' if span == 86400 else '1 giờ'}{' trên Trang này' if name.startswith('page') else ' trên cả tài khoản'}"
    gap = float(lim.get("gap") or 0)
    if mine and gap:
        t = max(x[0] for x in mine) + gap
        if t > at:
            at, why = t, f"cách lần {LABEL[kind]} trước ít nhất {int(gap)} giây"
    return at, why


def acquire(cid, kind: str, what: str = "") -> None:
    """Let one action through: refuse when stopped, wait out a short limit, refuse a long one (Refused.until says when)."""
    if not active():
        return
    lim = limits().get(kind) or limits()["write"]
    while True:
        with _lock:
            d = _load()
            no = _blocked(d, cid)
            if no:
                if kind != "read":
                    _note(d, cid, kind, what, False, str(no))
                    _save(d)
                raise no
            at, why = _free_at(d, cid, kind, lim)
            wait = at - _now()
            if wait <= 0:
                d["done"].append([_now(), cid, kind])
                _save(d)
                return
            if wait > float(lim.get("wait") or 0):
                msg = f"Chưa làm: {why}. Làm lại sau {time.strftime('%H:%M %d/%m', time.localtime(at))}."
                if kind != "read":
                    _note(d, cid, kind, what, False, msg)
                    _save(d)
                raise Refused(msg, at)
        _sleep(min(wait, 30))


def check(cid=None) -> None:
    """Refuse when stopped or paused (for the pieces of an action already let in)."""
    if not active():
        return
    with _lock:
        no = _blocked(_load(), cid)
    if no:
        raise no


def result(cid, kind: str, what: str, ok: bool, err: str = "", code: int = 0, subcode: int = 0, usage: float = 0.0) -> None:
    """After a call: log a write; pull the brake on an answer that says blocked; pause when Graph says the budget is nearly used."""
    if not active():
        return
    low = err.lower()
    with _lock:
        d = _load()
        if kind not in ("read", "part") or not ok:
            _note(d, cid, kind, what, ok, err)
        if not ok:
            if code == 368 or subcode in ACCOUNT_SUBCODES or "log in to www.facebook.com" in low or "checkpoint" in low \
                    or (code == 190 and "cannot access the app" in low):
                d["stop"] = {"at": _now(), "reason": f"Facebook chặn tài khoản/ứng dụng ({err[:160]})"}
            elif code == 190 and "page that is not accessible" in low and cid is not None:
                d["pages"][str(cid)] = {"at": _now(), "reason": "Facebook nói Trang không còn truy cập được"}
            elif code in RATE_CODES:
                d["pause"] = {"until": _now() + PAUSE_RATE, "reason": f"Facebook báo gọi quá nhiều (mã {code})"}
        if usage >= 80 and not (d["pause"] and d["pause"]["until"] > _now()):
            d["pause"] = {"until": _now() + PAUSE_USAGE, "reason": f"đã dùng {int(usage)}% hạn mức gọi Facebook cho phép"}
        _save(d)


def usage_of(headers) -> float:
    """The highest percentage in Graph's usage headers (X-App-Usage, X-Page-Usage, X-Business-Use-Case-Usage)."""
    top = 0.0

    def walk(v):
        nonlocal top
        if isinstance(v, dict):
            for k, x in v.items():
                if k in ("call_count", "total_time", "total_cputime") and isinstance(x, (int, float)):
                    top = max(top, float(x))
                else:
                    walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    for h in ("X-App-Usage", "X-Page-Usage", "X-Business-Use-Case-Usage", "X-Ad-Account-Usage"):
        raw = headers.get(h) if headers else None
        if raw:
            try:
                walk(json.loads(raw))
            except ValueError:
                pass
    return top


def clear(reason: str = "") -> None:
    """The owner says Facebook is fine again: lift the stop, the pause and every Page stop."""
    with _lock:
        d = _load()
        d["stop"], d["pause"], d["pages"] = None, None, {}
        _note(d, None, "write", "Mở lại Facebook" + (f" ({reason})" if reason else ""), True)
        _save(d)


def stop(reason: str) -> None:
    """The owner stops every Facebook call by hand."""
    with _lock:
        d = _load()
        d["stop"] = {"at": _now(), "reason": reason}
        _save(d)


def status() -> dict:
    """For Settings: the brake, today's counts per kind against the limits, the latest writes."""
    with _lock:
        d = _load()
    now, lim = _now(), limits()
    counts = {k: {"day": sum(1 for x in d["done"] if x[2] == k and x[0] > now - 86400),
                  "hour": sum(1 for x in d["done"] if x[2] == k and x[0] > now - 3600)} for k in LIMITS}
    pause = d["pause"] if d["pause"] and d["pause"]["until"] > now else None
    return {"active": active(), "stop": d["stop"], "pause": pause, "pages": d["pages"], "counts": counts, "limits": lim,
            "labels": LABEL, "log": list(reversed(d["log"][-60:]))}
