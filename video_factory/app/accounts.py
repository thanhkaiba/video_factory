"""Who may use the app: Google accounts with two roles.

    owner ("admin tổng"): the first account that signs in. Sees and changes everything, gives admins their channels,
                          the themes they may use and the factory modes (this machine / a rented GPU) open to them.
    admin:                works on the channels given to them; cannot change the machine's settings or the accounts,
                          and never sees whether the owner is online.

    data/accounts.json  {users: {email: {name, picture, role, channels: [cid], themes: [...], modes: [...], disabled, added}},
                         sessions: {token: {email, exp}}}

Nobody has signed in yet: the app stays open as before. Once the owner has, every browser must sign in (a script on
this machine, which sends no browser headers, still reaches the API: it can read the data files anyway).
Sign-in uses the Google OAuth client of the settings ("google_login_client", else the YouTube client_secret.json the
portal handed over: a Desktop client, so the sign-in completes in a browser on this machine).
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import threading
import time
import urllib.parse
import urllib.request

from . import config

THEMES = ("full", "calm", "funny", "none")
MODES = ("local", "rent")
SESSION_DAYS = 30
_lock = threading.Lock()
_seen: dict[str, float] = {}
_pending: dict[str, dict] = {}   # OAuth state -> {verifier, redirect, at}


def _file():
    return config.DATA / "accounts.json"


def load() -> dict:
    try:
        d = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d.setdefault("users", {})
    d.setdefault("sessions", {})
    return d


def _save(d: dict) -> None:
    f = _file()
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(f)


def enabled() -> bool:
    return bool(load()["users"])


def user_for(token: str | None) -> dict | None:
    if not token:
        return None
    d = load()
    s = d["sessions"].get(token)
    if not s or s.get("exp", 0) < time.time():
        return None
    u = d["users"].get(s["email"])
    if not u or u.get("disabled"):
        return None
    _seen[s["email"]] = time.time()
    return {**u, "email": s["email"]}


def logout(token: str | None) -> None:
    with _lock:
        d = load()
        if d["sessions"].pop(token or "", None):
            _save(d)


# --- Google sign-in -------------------------------------------------------------------------------------------
def _client() -> dict:
    raw = config.get("google_login_client") or config.get("youtube_client_secret") or ""
    try:
        d = json.loads(raw) if raw else {}
    except ValueError:
        d = {}
    c = d.get("web") or d.get("installed") or {}
    if not c.get("client_id"):
        raise ValueError("Chưa có Google OAuth client: dán client_secret.json ở Cài đặt › Tài khoản › Google.")
    return c


def start(origin: str) -> str:
    """The Google page to sign in on; it comes back to /api/auth/google/callback."""
    c = _client()
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(24)
    redirect = origin.rstrip("/") + "/api/auth/google/callback"
    now = time.time()
    for k in [k for k, v in _pending.items() if now - v["at"] > 900]:
        _pending.pop(k, None)
    _pending[state] = {"verifier": verifier, "redirect": redirect, "at": now}
    q = {"client_id": c["client_id"], "redirect_uri": redirect, "response_type": "code", "scope": "openid email profile",
         "state": state, "code_challenge": challenge, "code_challenge_method": "S256", "prompt": "select_account"}
    return (c.get("auth_uri") or "https://accounts.google.com/o/oauth2/auth") + "?" + urllib.parse.urlencode(q)


def finish(state: str, code: str) -> str:
    """Google sent the browser back: the account it names is signed in (a new session token), or refused."""
    p = _pending.pop(state or "", None)
    if not p:
        raise PermissionError("Phiên đăng nhập đã hết hạn: bấm đăng nhập lại.")
    c = _client()
    body = urllib.parse.urlencode({"code": code, "client_id": c["client_id"], "client_secret": c.get("client_secret", ""),
                                   "redirect_uri": p["redirect"], "grant_type": "authorization_code", "code_verifier": p["verifier"]}).encode()
    req = urllib.request.Request(c.get("token_uri") or "https://oauth2.googleapis.com/token", data=body, headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=30) as r:
        tok = json.loads(r.read())
    part = tok["id_token"].split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))   # straight from Google's token endpoint over TLS
    email = str(claims.get("email") or "").lower()
    if not email or not claims.get("email_verified", True):
        raise PermissionError("Tài khoản Google này chưa xác minh email.")
    with _lock:
        d = load()
        u = d["users"].get(email)
        if not d["users"]:   # the first account is the owner
            u = d["users"][email] = {"role": "owner", "channels": [], "themes": list(THEMES), "modes": list(MODES), "added": time.time()}
        if not u or u.get("disabled"):
            raise PermissionError(f"{email} chưa được admin tổng cấp quyền vào app.")
        u.update(name=claims.get("name") or u.get("name") or email, picture=claims.get("picture") or u.get("picture") or "", last_login=time.time())
        token = secrets.token_urlsafe(32)
        d["sessions"] = {k: v for k, v in d["sessions"].items() if v.get("exp", 0) > time.time()}
        d["sessions"][token] = {"email": email, "exp": time.time() + SESSION_DAYS * 86400}
        _save(d)
    _seen[email] = time.time()
    return token


# --- a name and password (owner 2026-12-16: from other PCs on the home network, by the machine's IP) ------------
# Kept beside the Google accounts as a user without "@": its password only as a salted PBKDF2 hash. Five wrong tries
# from one address lock that address out for a minute.
_fails: dict[str, list[float]] = {}


def _hash(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000).hex()


def set_password(user: str, password: str, role: str = "owner") -> None:
    user = user.strip().lower()
    if not user or "@" in user or len(password) < 4:
        raise ValueError("Tên đăng nhập không có @, mật khẩu ít nhất 4 ký tự.")
    salt = secrets.token_bytes(16)
    with _lock:
        d = load()
        u = d["users"].setdefault(user, {"role": role, "name": user, "channels": [], "themes": list(THEMES), "modes": list(MODES), "added": time.time()})
        u["local"], u["pw"] = True, {"salt": salt.hex(), "hash": _hash(password, salt)}
        d["sessions"] = {k: v for k, v in d["sessions"].items() if v["email"] != user}   # a new password signs everyone out
        _save(d)


def password_login(user: str, password: str, ip: str) -> str:
    import hmac

    now = time.time()
    tries = [t for t in _fails.get(ip, []) if now - t < 60]
    if len(tries) >= 5:
        raise PermissionError("Sai quá 5 lần, thử lại sau 1 phút.")
    user = (user or "").strip().lower()
    u = load()["users"].get(user) or {}
    pw = u.get("pw") or {}
    ok = bool(pw) and not u.get("disabled") and hmac.compare_digest(_hash(password or "", bytes.fromhex(pw["salt"])), pw["hash"])
    if not ok:
        _fails[ip] = tries + [now]
        raise PermissionError("Sai tên đăng nhập hoặc mật khẩu.")
    _fails.pop(ip, None)
    token = secrets.token_urlsafe(32)
    with _lock:
        d = load()
        d["sessions"][token] = {"email": user, "exp": now + SESSION_DAYS * 86400}
        d["users"][user]["last_login"] = now
        _save(d)
    _seen[user] = now
    return token


# --- the owner's page: accounts and what each admin may do ------------------------------------------------------
def view(me: dict | None) -> dict:
    """Every account; an admin does not see the owner's presence."""
    d, now = load(), time.time()
    owner_view = not me or me.get("role") == "owner"
    out = []
    for email, u in d["users"].items():
        row = {"email": email, **{k: u.get(k) for k in ("name", "picture", "role", "channels", "themes", "modes", "disabled", "last_login")}}
        if owner_view or u.get("role") != "owner":
            row["online"] = now - _seen.get(email, 0) < 120
            row["seen"] = _seen.get(email) or u.get("last_login")
        else:
            row["last_login"] = None
        out.append(row)
    out.sort(key=lambda r: (r["role"] != "owner", r.get("name") or r["email"]))
    return {"users": out, "themes": THEMES, "modes": MODES}


def save_user(email: str, patch: dict) -> None:
    email = email.strip().lower()
    if "@" not in email:
        raise ValueError("Email không hợp lệ.")
    with _lock:
        d = load()
        u = d["users"].get(email)
        if u and u.get("role") == "owner":
            raise ValueError("Không đổi được quyền của admin tổng.")
        u = d["users"].setdefault(email, {"role": "admin", "channels": [], "themes": list(THEMES), "modes": list(MODES), "added": time.time()})
        if "channels" in patch:
            u["channels"] = sorted({int(c) for c in patch["channels"]})
        if "themes" in patch:
            u["themes"] = [t for t in THEMES if t in patch["themes"]] or ["none"]
        if "modes" in patch:
            u["modes"] = [m for m in MODES if m in patch["modes"]]
        if "disabled" in patch:
            u["disabled"] = bool(patch["disabled"])
            if u["disabled"]:
                d["sessions"] = {k: v for k, v in d["sessions"].items() if v["email"] != email}
        _save(d)


def remove_user(email: str) -> None:
    with _lock:
        d = load()
        u = d["users"].get(email.lower())
        if not u:
            return
        if u.get("role") == "owner":
            raise ValueError("Không xoá được admin tổng.")
        d["users"].pop(email.lower())
        d["sessions"] = {k: v for k, v in d["sessions"].items() if v["email"] != email.lower()}
        _save(d)


# --- what an admin may reach -------------------------------------------------------------------------------------
OWNER_ONLY = ("/api/settings", "/api/accounts", "/api/system", "/api/selfheal", "/api/setup", "/api/faces", "/api/update", "/api/license", "/api/handover", "/api/cloud")


def allowed(u: dict, method: str, path: str, channel_of_video) -> bool:
    if u.get("role") == "owner":
        return True
    write = method not in ("GET", "HEAD", "OPTIONS")
    if path.startswith(OWNER_ONLY) and (write or path.startswith(("/api/accounts", "/api/system", "/api/selfheal"))):
        return path.startswith("/api/accounts") and not write
    if path.startswith("/api/studio/peers"):   # borrowing the owner's machines: the owner only
        return False
    mine = set(u.get("channels") or [])
    parts = path.split("/")
    if len(parts) > 3 and parts[2] == "channels" and parts[3].isdigit():
        return int(parts[3]) in mine
    if len(parts) > 4 and parts[2] == "studio" and parts[3] == "channels" and parts[4].isdigit():   # a channel's branding
        return int(parts[4]) in mine
    if len(parts) > 3 and parts[2] == "videos" and parts[3].isdigit():
        return channel_of_video(int(parts[3])) in mine
    if len(parts) > 2 and parts[1] in ("files", "thumb") and parts[2].isdigit():
        return channel_of_video(int(parts[2])) in mine
    return True
