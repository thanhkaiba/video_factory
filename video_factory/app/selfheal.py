"""Self-healing: watch video generation, work around failures, and report or fix the bugs behind them.

Every install:
  * reads new log lines; a failed video ("LỖI: ...") or a degraded step ("Không sinh được ...") becomes an incident
  * triage in code first: an account without credit or quota is only reported (the queue already pauses);
    a network hiccup gets one retry; a missing ffmpeg or font is reinstalled, then the video is retried
  * anything else: the self-heal AI (default Claude Sonnet 5.5) picks ONE action from a fixed safe list
    (retry, reinstall a tool, switch the channel's image source, nothing). It never runs commands.
  * with the owner's consent, an error report (secrets and personal paths removed) is emailed to the developer

Developer machine only (selfheal_dev + a git clone in selfheal_repo):
  * Claude Code (Sonnet 5.5) fixes the code on an autofix/* branch with file tools only; the app checks that
    the code still compiles, pushes the branch and opens a pull request. Nothing reaches main or the
    customers until the developer merges it.
  * once the PR is merged the build runs; when the new release is out and no video is running, the app
    updates itself, and after the restart the videos that failed on that bug are retried once.

Limits: one retry per video per bug, selfheal_max_fixes code fixes per day, 10 reports per day.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
import traceback
from pathlib import Path

from . import config, db, http, llm, updater

STATE_FILE = config.DATA / "selfheal.json"
REPORT_URL = "https://api.web3forms.com/submit"
# Replaced at build time from the VF_REPORT_KEY repository secret (a Web3Forms access key: it can only
# send mail to the developer's own address, so shipping it inside the exe exposes nothing else).
_REPORT_KEY = "__VF_REPORT_KEY__"
POLL_SEC = 30
PR_POLL_SEC = 300
MAX_REPORTS_PER_DAY = 10
CLAUDE_TIMEOUT = 1800

ACCOUNT = re.compile(r"HTTP 402|requires credit|insufficient credit|credit balance|không có tiền|hết tiền|usage limit|hit your limit|"
                     r"quota|hạn mức|billing|payment required|API key không hợp lệ|Unauthenticated|HTTP 401", re.I)
# (and the AI's CLI being updated on this machine: for a minute an old copy refuses the model, or the program file is
# gone. 2026-12-10 17:34: the AI read it as "Claude Code too old" and switched the channel's writer to Codex)
TRANSIENT = re.compile(r"timed? ?out|quá \d+ ?(s|giây|phút)|Không kết nối được|Connection (reset|aborted|refused)|"
                       r"HTTP 5\d\d|HTTP 429|Temporary failure|Remote end closed|"
                       r"does not support this model; version [\d.]+ or newer is required|is not recognized as an internal or external command", re.I)
WARNING = re.compile(r"^(Không sinh được|Chưa tải được|Không tải được|Không đặt được|Bỏ qua bước AI duyệt|Bỏ qua kiểm ảnh)", re.I)
TOOLISH = re.compile(r"ffmpeg|ffprobe|filter", re.I)
FONTISH = re.compile(r"font|\.ttf", re.I)
# Incident statuses
OPEN = ("new", "working")

_lock = threading.Lock()
_busy = threading.Lock()  # one incident handled at a time
_last_pr_poll = 0.0


# --- state --------------------------------------------------------------------
def _state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save_state(st: dict) -> None:
    STATE_FILE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def _today_count(st: dict, key: str) -> int:
    day = time.strftime("%Y-%m-%d")
    c = st.get(key) or {}
    return c.get("n", 0) if c.get("day") == day else 0


def _bump(st: dict, key: str) -> None:
    day = time.strftime("%Y-%m-%d")
    st[key] = {"day": day, "n": _today_count(st, key) + 1}


# --- incidents ----------------------------------------------------------------
def signature(text: str) -> str:
    """The same bug in different videos gives the same signature: ids, numbers, urls and paths are masked."""
    t = text.splitlines()[0] if text else ""
    t = re.sub(r"https?://\S+", "<url>", t)
    t = re.sub(r"[A-Za-z]:\\(?:[^\\\n'\"]*\\)*[^\\\s'\"]*", "<path>", t)  # Windows paths, spaces allowed in folders
    t = re.sub(r"(?<![\w<])/[\w.\-/]+", "<path>", t)
    t = re.sub(r"\b[0-9a-z]{20,}\b", "<id>", t)
    t = re.sub(r"\d+", "N", t)
    return t.strip().lower()[:200]


def _row(r) -> dict:
    d = dict(r)
    d["actions"] = json.loads(d.get("actions") or "[]")
    return d


def list_incidents(limit: int = 50) -> list[dict]:
    with db.conn() as c:
        return [_row(r) for r in c.execute("SELECT * FROM incidents ORDER BY id DESC LIMIT ?", (limit,))]


def _get(iid: int) -> dict | None:
    with db.conn() as c:
        r = c.execute("SELECT * FROM incidents WHERE id=?", (iid,)).fetchone()
        return _row(r) if r else None


def _update(iid: int, **fields) -> None:
    if "actions" in fields:
        fields["actions"] = json.dumps(fields["actions"], ensure_ascii=False)
    fields["updated_at"] = time.time()
    cols = ", ".join(f"{k}=?" for k in fields)
    with db.conn() as c:
        c.execute(f"UPDATE incidents SET {cols} WHERE id=?", (*fields.values(), iid))


def _act(inc: dict, what: str, **extra) -> None:
    """Record one step taken on an incident (shown on the Self-heal page)."""
    inc["actions"].append({"ts": time.time(), "what": what, **extra})
    _update(inc["id"], actions=inc["actions"])


def _open_incident(video_id: int | None, kind: str, message: str, detail: str) -> dict | None:
    """Create an incident, or attach this video to the open one with the same signature."""
    sig = signature(message)
    with db.conn() as c:
        same = c.execute("SELECT * FROM incidents WHERE sig=? ORDER BY id DESC LIMIT 1", (sig,)).fetchone()
        if same and same["status"] == "ignored":
            return None  # the owner chose to ignore this bug
        # A bug seen again after its fix shipped is a new incident (the fix did not work); otherwise attach.
        if same and same["status"] != "fixed" and time.time() - (same["ts"] or 0) < 7 * 86400:
            inc = _row(same)
            vids = {a.get("video") for a in inc["actions"] if a.get("what") == "seen"}
            if video_id not in vids:
                inc["actions"].append({"ts": time.time(), "what": "seen", "video": video_id})
                c.execute("UPDATE incidents SET actions=?, updated_at=? WHERE id=?", (json.dumps(inc["actions"], ensure_ascii=False), time.time(), inc["id"]))
            inc["_repeat"] = True
            return inc
        cur = c.execute(
            "INSERT INTO incidents(video_id, ts, kind, sig, message, detail, status, actions, updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (video_id, time.time(), kind, sig, message[:2000], detail[-6000:], "new", json.dumps([{"ts": time.time(), "what": "seen", "video": video_id}]), time.time()),
        )
        iid = cur.lastrowid
    return _get(iid)


# --- scanning -----------------------------------------------------------------
def _scan() -> list[tuple[dict, int | None]]:
    """New incidents from log lines written since the last scan (the first run starts from now)."""
    st = _state()
    with db.conn() as c:
        top = c.execute("SELECT COALESCE(MAX(id), 0) FROM logs").fetchone()[0]
        last = st.get("last_log")
        if last is None or last > top:
            st["last_log"] = top
            _save_state(st)
            return []
        rows = [dict(r) for r in c.execute("SELECT id, video_id, msg FROM logs WHERE id>? ORDER BY id", (last,))]
    found = []
    for i, r in enumerate(rows):
        msg = r["msg"] or ""
        if msg.startswith("LỖI: "):
            # jobs logs the traceback (its last 1500 characters) right after the "LỖI:" line
            tb = next((x["msg"] for x in rows[i + 1:i + 3] if x["video_id"] == r["video_id"] and not (x["msg"] or "").startswith("LỖI")), "")
            ctx = "\n".join(x["msg"] for x in rows[max(0, i - 15):i] if x["video_id"] == r["video_id"])
            inc = _open_incident(r["video_id"], "error", msg[5:], f"{ctx}\n\n{tb}")
        elif WARNING.search(msg):
            ctx = "\n".join(x["msg"] for x in rows[max(0, i - 8):i] if x["video_id"] == r["video_id"])
            inc = _open_incident(r["video_id"], "warning", msg, ctx)
        else:
            continue
        if inc:
            found.append((inc, r["video_id"]))
    if rows:
        st = _state()
        st["last_log"] = rows[-1]["id"]
        _save_state(st)
    return found


# --- workarounds (every install) ------------------------------------------------
def _retry(inc: dict, vid: int | None, why: str) -> bool:
    """Put a failed video back in the queue: once per video per incident."""
    from . import jobs

    if not vid:
        return False
    v = db.get_video(vid)
    if not v or v["status"] != "error":
        return False
    if any(a.get("what") == "retry" and a.get("video") == vid for a in inc["actions"]):
        return False
    _act(inc, "retry", video=vid, why=why)
    db.log(vid, f"Tự sửa lỗi: chạy lại video ({why}).")
    jobs.enqueue(vid)
    return True


def _retries(iid: int, vid: int | None) -> int:
    return sum(a.get("what") == "retry" and a.get("video") == vid for a in (_get(iid) or {}).get("actions") or [])


def _quiet_log(m: str, replace: bool = False) -> None:
    pass


def _install(tool: str, inc: dict) -> bool:
    from .setup import system

    try:
        if tool == "ffmpeg":
            system.install_ffmpeg(_quiet_log)
            config._found_tools.clear()
            ok = config.ffmpeg_ready()
        else:
            v = db.get_video(inc["video_id"]) if inc.get("video_id") else None
            ch = db.get_channel(v["channel_id"]) if v else None
            lang = (ch or {}).get("config", {}).get("language") or "vi"
            system.install_fonts(lang)(_quiet_log)
            ok = True
        _act(inc, "install", tool=tool, ok=ok)
        return ok
    except Exception as e:  # noqa: BLE001
        _act(inc, "install", tool=tool, ok=False, error=str(e)[:300])
        return False


AI_CHOICES = ("claude_code/claude-opus-5-5", "anthropic/claude-opus-5-5", "codex/")


def _context(vid: int | None) -> tuple[dict | None, dict]:
    v = db.get_video(vid) if vid else None
    ch = db.get_channel(v["channel_id"]) if v else None
    return ch, (ch or {}).get("config", {}) if ch else {}


def accounts_in(text: str) -> set[str]:
    """The API accounts (provider "key" names) a failure message is about, e.g. 'replicate' for
    "Nhà cung cấp ảnh 'replicate_flux_schnell' lỗi: ... HTTP 402"."""
    from . import providers

    found = {p.get("key") for p in providers.all_providers() if p.get("id") and p["id"] in text}
    found |= {k for k in (config.get("provider_keys") or {}) if re.search(rf"\b{re.escape(k)}\b", text, re.I)}
    return {k for k in found if k}


def setting_options(vid: int | None, dead_accounts: set[str] | None = None) -> list[dict]:
    """Setting changes that could get a video past a failure, built ONLY from what this machine can use
    right now (providers with a saved API key, installed voice engines, signed-in AIs). Each option is
    {id, label, scope: channel|global, key, value}; the AI may pick one, it can never invent one.
    Providers on a `dead_accounts` account (no credit there) are left out: another model on it cannot help."""
    from . import languages, providers
    from .pipeline import tts

    ch, cfg = _context(vid)
    keys = config.get("provider_keys") or {}
    dead = dead_accounts or set()
    has_key = lambda p: bool(keys.get(p.get("key", ""))) and p.get("key") not in dead  # noqa: E731
    # The owner pays for a provider that charges: switching to one is never done for them (a GPU hiccup once moved a
    # 268-picture video to a paid image service). Only free ones are offered: another engine on this machine, or one
    # without a price.
    free = lambda p: not p.get("price")  # noqa: E731
    opts: list[dict] = []

    def add(oid: str, label: str, scope: str, key: str, value) -> None:
        if scope == "channel" and not ch:
            return
        cur = cfg.get(key, db.CHANNEL_DEFAULTS.get(key)) if scope == "channel" else config.get(key)
        if cur != value:
            opts.append({"id": oid, "label": label, "scope": scope, "key": key, "value": value})

    # images: another API provider that has a key
    cur_img = cfg.get("image_provider") or config.get("image_backend")
    for p in providers.catalog("image"):
        if p["id"] != cur_img and has_key(p) and free(p):
            add(f"image:{p['id']}", f"Nguồn ảnh của kênh → {p['label']}", "channel", "image_provider", p["id"])
    if cfg.get("face_provider"):
        add("face:off", "Tắt giữ khuôn mặt nhân vật (ảnh tham chiếu)", "channel", "face_provider", "")
    # music: another provider with a key, the local library, or no music
    cur_music = cfg.get("music_provider") or config.get("music_backend")
    for p in providers.catalog("music"):
        if p["id"] != cur_music and has_key(p) and free(p):
            add(f"music:{p['id']}", f"Nhạc nền của kênh → {p['label']}", "channel", "music_provider", p["id"])
    if any(config.MUSIC.glob("*.mp3")) or any(config.MUSIC.glob("*.wav")):
        add("music:library", "Nhạc nền lấy từ thư viện data/music", "channel", "music_provider", "library")
    # never "no music" or "no sounds": the video already goes on without them when they fail once, and turning them off
    # for the channel took the music out of every later video over one CUDA error on a rented machine (Rơm Vàng)
    # voice: another installed / reachable engine for the channel's language, or a voice API with a key
    if ch:
        lang = cfg.get("language") or "vi"
        spec = languages.get(lang)
        cur_tts = cfg.get("tts_engine") or spec.get("default_engine")
        for e in [*spec.get("engines", []), "openai"]:
            if e not in (cur_tts, "dummy"):
                try:
                    usable = tts.health(e)[0]
                except Exception:  # noqa: BLE001
                    usable = False
                if usable:
                    add(f"voice:{e}", f"Giọng đọc của kênh → {e}", "channel", "tts_engine", e)
        for p in providers.catalog("voice"):
            if p["id"] != cur_tts and has_key(p) and free(p):
                add(f"voice:{p['id']}", f"Giọng đọc của kênh → {p['label']}", "channel", "tts_engine", p["id"])
    # script AIs: another signed-in AI for writing; the reviewer falls back to the writer, or is turned off
    with llm.channel(cfg):
        writer_v = cfg.get("writer_ai") or config.get("writer_ai")
        rev_ok = llm.available(llm.provider_for("reviewer"))[0]
    for v in AI_CHOICES:
        if v != writer_v and llm.available(v.split("/", 1)[0])[0]:
            add(f"writer:{v}", f"AI viết kịch bản của kênh → {v}", "channel", "writer_ai", v)
    if not rev_ok:
        add("reviewer:same", "AI duyệt kịch bản (mặc định) dùng giống AI viết", "global", "reviewer_ai", "")
        if cfg.get("reviewer_ai"):
            add("reviewer:channel_same", "AI duyệt kịch bản của kênh dùng giống AI viết", "channel", "reviewer_ai", "")
    if ch and cfg.get("ai_review", True):
        add("review:off", "Tắt bước AI duyệt kịch bản cho kênh", "channel", "ai_review", False)
    # (the picture check is never switched off to get a video through: it is what keeps the pictures right)
    if cfg.get("ai_clips"):
        add("clips:off", "Tắt clip video AI cho kênh", "channel", "ai_clips", 0)
    if ch and cfg.get("marketing", True):
        add("marketing:off", "Tắt bước làm tiêu đề/ảnh bìa nâng cao cho kênh", "channel", "marketing", False)
    if ch and cfg.get("voice_direction", True):
        add("voice_direction:off", "Tắt bước chỉnh nhịp đọc theo cảnh cho kênh", "channel", "voice_direction", False)
    return opts


# Which option groups fit a failure, by words in the message: used when no AI can choose.
_GUESS = [
    (re.compile(r"duyệt kịch bản|reviewer", re.I), ["reviewer:same", "reviewer:channel_same", "review:off"]),
    (re.compile(r"khuôn mặt|face|tham chiếu", re.I), ["face:off"]),
    (re.compile(r"tiếng động|sfx|sound effect", re.I), ["sfx:off"]),
    (re.compile(r"nhạc|music", re.I), ["music:"]),
    (re.compile(r"giọng|voice|tts|vieneu|f5", re.I), ["voice:"]),
    (re.compile(r"clip|wan|i2v", re.I), ["clips:off"]),
    (re.compile(r"ảnh|image|flux|replicate|fal", re.I), ["image:"]),
    (re.compile(r"kịch bản|script|dàn ý|outline", re.I), ["writer:"]),
]


def guess_option(text: str, opts: list[dict]) -> dict | None:
    for rx, prefixes in _GUESS:
        if rx.search(text):
            for pre in prefixes:
                hit = next((o for o in opts if o["id"] == pre or (pre.endswith(":") and o["id"].startswith(pre))), None)
                if hit:
                    return hit
    return None


WORKAROUND_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["action", "reason", "code_bug"],
    "properties": {
        "action": {"type": "string", "enum": ["retry", "install_ffmpeg", "install_fonts", "change_setting", "none"]},
        "option_id": {"type": "string", "description": "for change_setting: the id of ONE option from the list"},
        "reason": {"type": "string", "description": "one or two sentences in Vietnamese for the app owner"},
        "code_bug": {"type": "boolean", "description": "true when the failure comes from a bug in the app's own code"},
    },
}


def _ai_target() -> tuple[str | None, str | None]:
    v = config.get("selfheal_ai") or ""
    prov, _, model = v.partition("/")
    if prov in llm.PROVIDERS and llm.available(prov)[0]:
        return prov, model or None
    if prov == "claude_code" and llm.available("anthropic")[0]:
        return "anthropic", model or None  # same model through the API key when Claude Code is not installed
    return None, None


def _ai_workaround(inc: dict, vid: int | None, opts: list[dict], account: bool) -> dict | None:
    prov, model = _ai_target()
    if not prov:
        _act(inc, "ai_unavailable")
        return None
    v = db.get_video(vid) if vid else None
    system = ("You keep a video-generation desktop app running for its owner. Something failed. Pick exactly ONE action "
              "from the allowed list that is most likely to get videos working again with the least loss of quality, "
              "or 'none' if nothing on the list would help. For change_setting, choose an option id from the list; never "
              "invent one. Prefer switching to an equivalent provider over turning a feature off. Say whether the failure "
              "is a bug in the app's own code (then a setting change is only a stopgap).")
    lines = "\n".join(f"- {o['id']}: {o['label']}" for o in opts) or "- (none)"
    prompt = (f"App version: {updater.version()}\nKind: {'video failed' if inc['kind'] == 'error' else 'a step was skipped, the video still finished'}\n"
              f"Stage: {(v or {}).get('stage', '')}\n" + ("The provider account has NO CREDIT or quota: retrying will not help; only switching to another provider can.\n" if account else "")
              + f"Error:\n{inc['message'][:1500]}\n\nRecent log and traceback:\n{inc.get('detail', '')[-3000:]}\n\n"
              f"Machine: ffmpeg usable={config.ffmpeg_ready()}.\n"
              "Allowed actions: retry (run the video again from where it stopped), install_ffmpeg, install_fonts, "
              f"change_setting (option_id = one of these):\n{lines}\nnone.")
    try:
        ans = llm.ask(system, prompt, WORKAROUND_SCHEMA, provider=prov, model=model, max_tokens=4000)
    except Exception as e:  # noqa: BLE001
        _act(inc, "ai_error", error=str(e)[:300])
        return None
    if ans.get("action") == "change_setting" and not any(o["id"] == ans.get("option_id") for o in opts):
        ans["action"] = "none"
    _act(inc, "ai_decision", action=ans.get("action"), target=ans.get("option_id", ""), reason=ans.get("reason", ""), code_bug=bool(ans.get("code_bug")))
    return ans


def apply_setting(inc: dict, vid: int | None, opt: dict, why: str) -> bool:
    """Change one setting (channel or global), remembering the old value so it can be undone."""
    ch, cfg = _context(vid)
    if opt["scope"] == "channel":
        if not ch:
            return False
        old = cfg.get(opt["key"], db.CHANNEL_DEFAULTS.get(opt["key"]))
        db.save_channel(ch["id"], ch["name"], {**cfg, opt["key"]: opt["value"]})
    else:
        old = config.get(opt["key"])
        config.save_settings({opt["key"]: opt["value"]})
    _act(inc, "setting_changed", scope=opt["scope"], channel=ch["id"] if ch and opt["scope"] == "channel" else None,
         key=opt["key"], old=old, new=opt["value"], label=opt["label"], why=why)
    where = f"kênh {ch['name']}: " if ch and opt["scope"] == "channel" else ""
    db.notify(vid, "error", f"Tự sửa lỗi đã đổi cài đặt ({where}{opt['label']}). Hoàn tác được ở trang Tự sửa lỗi.")
    return True


def revert(iid: int) -> int:
    """Undo every setting this incident changed (newest first). Returns how many were restored."""
    inc = _get(iid)
    if not inc:
        raise KeyError(iid)
    n = 0
    for a in reversed(inc["actions"]):
        if a.get("what") != "setting_changed" or a.get("reverted"):
            continue
        if a["scope"] == "channel":
            ch = db.get_channel(a["channel"]) if a.get("channel") else None
            if ch:
                db.save_channel(ch["id"], ch["name"], {**ch["config"], a["key"]: a["old"]})
        else:
            config.save_settings({a["key"]: a["old"]})
        a["reverted"] = True
        n += 1
    if n:
        _act(inc, "reverted", count=n)
    return n


def _apply(inc: dict, vid: int | None, ans: dict, opts: list[dict]) -> bool:
    """Carry out the chosen action. True when something changed on the machine (a tool reinstalled or a
    setting changed); a plain retry is not a workaround, so it returns False."""
    a = ans.get("action")
    failed = inc["kind"] == "error"
    if a == "retry":
        _retry(inc, vid, "AI đề xuất chạy lại")
        return False
    if a in ("install_ffmpeg", "install_fonts"):
        tool = a.split("_", 1)[1]
        if _install(tool, inc):
            if failed:
                _retry(inc, vid, f"đã cài lại {tool}")
            return True
        return False
    if a == "change_setting":
        opt = next((o for o in opts if o["id"] == ans.get("option_id")), None)
        if opt and apply_setting(inc, vid, opt, ans.get("reason", "")):
            if failed:  # a skipped step only needs the setting for the next videos
                _retry(inc, vid, opt["label"])
            return True
    return False


# --- error report email (with the owner's consent) ----------------------------------
def _report_key() -> str:
    return "" if _REPORT_KEY.startswith("__") else _REPORT_KEY


def redact(text: str) -> str:
    """Remove saved secrets, e-mail addresses and the Windows user name from text that leaves the machine."""
    secrets = [config.get(k) for k in ("anthropic_api_key", "hf_token", "openai_tts_key", "youtube_client_secret", "cloud_pairing", "borrow_pairing")]
    secrets += list((config.get("provider_keys") or {}).values())
    secrets += str(config.get("hf_trial_tokens") or "").replace(",", " ").replace(";", " ").split()
    for s in secrets:
        if s and len(str(s)) >= 8:
            text = text.replace(str(s), "<secret>")
    text = re.sub(r"(Bearer|token|key)[=: ]+[A-Za-z0-9_\-.]{16,}", r"\1 <secret>", text, flags=re.I)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "<email>", text)
    text = re.sub(r"(?i)([A-Z]:\\Users\\)[^\\\s]+", r"\1<user>", text)
    return text


def _report(inc: dict) -> None:
    key = _report_key()
    if not key or not config.get("selfheal_report") or config.get("selfheal_dev"):
        return
    if any(a.get("what") == "reported" for a in inc["actions"]):
        return
    st = _state()
    if _today_count(st, "reports") >= MAX_REPORTS_PER_DAY:
        return
    from . import license

    body = (f"Phiên bản: {updater.version()}\nMáy: {license.status().get('machine', '')}\nLoại: {inc['kind']}\n"
            f"Chữ ký lỗi: {inc['sig']}\n\nLỗi:\n{inc['message']}\n\nLog gần nhất:\n{inc.get('detail', '')[-4000:]}\n\n"
            f"Các bước tự sửa đã làm:\n" + "\n".join(f"- {a.get('what')} {a.get('action', '')} {a.get('reason', '')}" for a in inc["actions"]))
    try:
        http.post_json(REPORT_URL, body={"access_key": key, "subject": redact(f"[Video Factory {updater.version()}] {inc['sig'][:90]}"),
                                         "from_name": "Video Factory", "message": redact(body)}, timeout=30)
        _act(inc, "reported")
        _bump(st, "reports")
        _save_state(st)
    except Exception as e:  # noqa: BLE001
        _act(inc, "report_error", error=str(e)[:200])


# --- developer machine: fix the code and open a pull request ---------------------------
def _run(cmd: list[str], cwd: Path, timeout: float = 300, stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([str(c) for c in cmd], cwd=cwd, input=stdin, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, creationflags=0x08000000 if config.IS_WINDOWS else 0)


def dev_status() -> dict:
    """Whether this machine can fix code: developer mode on, a clean git clone, git, gh and claude available."""
    if not config.get("selfheal_dev"):
        return {"ready": False, "detail": "Chế độ nhà phát triển đang tắt."}
    repo = Path(config.get("selfheal_repo") or "")
    if not (repo / ".git").exists():
        return {"ready": False, "detail": "Chưa chỉ thư mục chứa bản clone git của mã nguồn."}
    missing = [n for n in ("git", "gh") if not shutil.which(n)] + ([] if llm._exe("claude") else ["claude"])
    if missing:
        return {"ready": False, "detail": "Thiếu lệnh: " + ", ".join(missing)}
    return {"ready": True, "detail": str(repo)}


def _python() -> str | None:
    return shutil.which("py") or shutil.which("python") or shutil.which("python3")


FIX_PROMPT = """You are fixing a bug in Video Factory, the app in this repository (Python package in video_factory/app,
web UI in video_factory/app/static). The packaged .exe hit the failure below on {version}.

Error:
{message}

Recent log lines and traceback from the app:
{detail}

Find the root cause in the code and fix it with the smallest change that makes this failure stop for every user.
Rules:
- Edit only files under video_factory/. Do not touch .github/, secrets, licence code or version files.
- Do not weaken checks to hide the error, and do not add retries that only mask a code bug.
- If the cause is outside the code (no credit on an account, network down, wrong API key), change nothing.
Finish with one short paragraph: the cause, the fix, and how you know it is right."""


def _fix(inc: dict) -> None:
    """Developer machine: let Claude fix the code on a branch, check it compiles, open a pull request."""
    st = _state()
    if _today_count(st, "fixes") >= int(config.get("selfheal_max_fixes") or 0):
        _act(inc, "fix_skipped", why="đã đủ số lần sửa code hôm nay")
        return
    repo = Path(config.get("selfheal_repo"))
    git = lambda *a, t=120: _run(["git", *a], repo, t)  # noqa: E731
    if git("status", "--porcelain").stdout.strip():
        _act(inc, "fix_skipped", why="thư mục mã nguồn đang có thay đổi chưa commit")
        return
    start_branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip() or "main"
    branch = f"autofix/{inc['id']}-{time.strftime('%Y%m%d%H%M')}"
    _update(inc["id"], status="working")
    _bump(st, "fixes")
    _save_state(st)
    try:
        if git("fetch", "origin").returncode or git("checkout", "-B", branch, "origin/main").returncode:
            _act(inc, "fix_error", error="không lấy được origin/main")
            return
        prov, model = _ai_target()
        model = model if prov in ("claude_code", "anthropic") and model else "claude-sonnet-5-5"
        cmd = [llm._exe("claude"), "-p", "--output-format", "json", "--model", model, "--permission-mode", "acceptEdits",
               "--allowedTools", "Read,Edit,Write,Glob,Grep", "--strict-mcp-config", "--no-session-persistence"]
        prompt = FIX_PROMPT.format(version=updater.version(), message=inc["message"][:3000], detail=inc.get("detail", "")[-6000:])
        _act(inc, "fix_started", branch=branch, model=model)
        p = _run(cmd, repo, CLAUDE_TIMEOUT, stdin=prompt)
        try:
            out = json.loads(p.stdout)
            summary = str(out.get("result") or "")[:3000]
        except json.JSONDecodeError:
            summary = (p.stderr or p.stdout or "")[-1500:]
            out = {"is_error": True}
        if out.get("is_error"):
            _act(inc, "fix_error", error=summary[:500])
            return
        # Changed and new files, one path per line (no status columns to parse).
        changed = [p for p in (git("diff", "--name-only", "HEAD").stdout + git("ls-files", "--others", "--exclude-standard").stdout).splitlines() if p.strip()]
        if not changed:
            _act(inc, "no_code_change", summary=summary[:800])
            _update(inc["id"], status="not_code")
            return
        outside = [p for p in changed if not p.strip('"').startswith("video_factory/")]
        if outside:
            _act(inc, "fix_rejected", why="sửa ngoài thư mục video_factory/: " + ", ".join(outside)[:300])
            return
        py = _python()
        if py:
            chk = _run([py, "-m", "compileall", "-q", "video_factory/app"], repo, 300)
            if chk.returncode:
                _act(inc, "fix_rejected", why="code sửa xong không biên dịch được", error=(chk.stdout + chk.stderr)[-500:])
                return
        tested = bool(py)
        git("add", "-A", "video_factory")
        title = f"Autofix: {inc['sig'][:70]}"
        msg = f"{title}\n\n{summary}\n\nIncident #{inc['id']} from Video Factory {updater.version()}.\n\nCo-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
        if git("commit", "-m", msg).returncode or git("push", "-u", "origin", branch, t=300).returncode:
            _act(inc, "fix_error", error="không commit/push được")
            return
        body = (f"Tự sửa lỗi từ Video Factory **{updater.version()}** (incident #{inc['id']}).\n\n**Lỗi**\n```\n{redact(inc['message'][:1500])}\n```\n\n"
                f"**Claude ({model}) giải thích**\n{summary}\n\n**Kiểm tra**: {'compileall OK' if tested else 'chưa chạy được compileall (máy không có python)'}\n\n"
                "Merge PR này thì app sẽ tự build, cập nhật khi rảnh, rồi chạy lại video bị lỗi.\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)")
        pr = _run(["gh", "pr", "create", "--repo", updater.REPO, "--base", "main", "--head", branch, "--title", title, "--body", body], repo, 120)
        url = (pr.stdout or "").strip().splitlines()[-1] if pr.returncode == 0 and pr.stdout.strip() else ""
        if not url:
            _act(inc, "fix_error", error=("gh pr create: " + (pr.stderr or ""))[:300])
            return
        _update(inc["id"], status="pr_open", pr_url=url)
        _act(inc, "pr_opened", url=url)
        db.notify(inc.get("video_id"), "error", f"Tự sửa lỗi: đã mở Pull Request sửa \"{inc['sig'][:60]}\" — duyệt và merge để cập nhật: {url}")
    except subprocess.TimeoutExpired:
        _act(inc, "fix_error", error="Claude chạy quá thời gian")
    except Exception as e:  # noqa: BLE001
        _act(inc, "fix_error", error=f"{e}"[:300], tb=traceback.format_exc()[-800:])
    finally:
        try:
            if git("status", "--porcelain").stdout.strip():  # a rejected or failed fix: drop its edits
                git("checkout", "--", ".")
                git("clean", "-fd")  # safe: the fix only starts on a clone with no changes or untracked files
            git("checkout", start_branch)
        except Exception:  # noqa: BLE001
            pass
        cur = _get(inc["id"])
        if cur and cur["status"] == "working":
            _update(inc["id"], status="new")


def _watch_prs() -> None:
    """Merged PR -> run the build; built release -> update when idle (videos retried after the restart)."""
    global _last_pr_poll
    if time.time() - _last_pr_poll < PR_POLL_SEC or not dev_status()["ready"]:
        return
    _last_pr_poll = time.time()
    repo = Path(config.get("selfheal_repo"))
    for inc in list_incidents(100):
        if inc["status"] == "pr_open" and inc["pr_url"]:
            r = _run(["gh", "pr", "view", inc["pr_url"], "--json", "state"], repo, 60)
            state = (json.loads(r.stdout or "{}").get("state") or "") if r.returncode == 0 else ""
            if state == "MERGED":
                b = _run(["gh", "workflow", "run", "build-exe.yml", "--repo", updater.REPO, "--ref", "main"], repo, 60)
                _update(inc["id"], status="building")
                _act(inc, "build_started", ok=b.returncode == 0)
            elif state == "CLOSED":
                _update(inc["id"], status="rejected")
                _act(inc, "pr_closed")
    building = [i for i in list_incidents(100) if i["status"] == "building"]
    if not building:
        return
    chk = updater.check()
    busy = any(v["status"] in ("running", "uploading") for v in db.list_videos())
    if not chk.get("available") or busy:
        return
    st = _state()
    st["retry_after_update"] = sorted({a["video"] for i in building for a in i["actions"] if a.get("what") == "seen" and a.get("video")})
    st["updating_from"] = updater.version()
    _save_state(st)
    for i in building:
        _update(i["id"], status="updating")
        _act(i, "updating", to=chk.get("latest"))
    updater.apply_async(chk["url"])


def _after_update() -> None:
    """First start after a self-update: retry the videos that failed on the fixed bugs (once)."""
    from . import jobs

    st = _state()
    if not st.get("updating_from") or st["updating_from"] == updater.version():
        return
    for vid in st.get("retry_after_update", []):
        v = db.get_video(vid)
        if v and v["status"] == "error":
            db.log(vid, f"Tự sửa lỗi: đã cập nhật lên {updater.version()}, chạy lại video.")
            jobs.enqueue(vid)
    for i in list_incidents(100):
        if i["status"] == "updating":
            _update(i["id"], status="fixed")
            _act(i, "fixed", version=updater.version())
    st.pop("updating_from", None)
    st.pop("retry_after_update", None)
    _save_state(st)


# --- the loop -------------------------------------------------------------------
def handle(inc: dict, vid: int | None) -> None:
    """Work around one incident: tools first, then a setting fallback chosen by the AI (or by rule when no
    AI can be used); a bug in the code goes to the developer (pull request or e-mail report)."""
    text = inc["message"]
    failed = inc["kind"] == "error"
    if inc.get("_repeat"):
        # The same bug again on another video: if a fallback is already in place (or it was a network hiccup),
        # run this video again too; otherwise the incident is already being handled.
        if inc["status"] in ("fixed", "updating", "building", "pr_open", "ignored"):
            return
        changed = any(a.get("what") == "setting_changed" and not a.get("reverted") for a in inc["actions"])
        if failed and (changed or TRANSIENT.search(text)):
            _retry(inc, vid, "đã có cách khắc phục cho lỗi này")
        elif failed and _retries(inc["id"], vid):   # run again once already, and the same fault: now it is told
            _update(inc["id"], status="open")
            db.notify(vid, "error", f"Tự sửa lỗi chưa xử lý được: {text[:120]}. Xem trang Tự sửa lỗi.")
        return
    account = bool(ACCOUNT.search(text))
    if failed and not account and TRANSIENT.search(text):
        _update(inc["id"], status="transient")
        time.sleep(60)
        _retry(inc, vid, "lỗi mạng/nhà cung cấp tạm thời")
        return
    if not account and TOOLISH.search(text) and not config.ffmpeg_ready() and _install("ffmpeg", inc):
        if failed:
            _retry(inc, vid, "đã cài lại FFmpeg")
        _update(inc["id"], status="worked_around")
        return
    if not account and not failed and FONTISH.search(text) and _install("fonts", inc):
        _update(inc["id"], status="worked_around")
        return
    if account:  # no credit/quota: only moving to a provider on ANOTHER account (or local files) can help
        opts = [o for o in setting_options(vid, accounts_in(text))
                if o["id"].split(":")[0] in ("image", "music", "voice", "writer", "reviewer") and not o["id"].endswith((":none", ":off"))]
    else:
        opts = setting_options(vid)
    ans = _ai_workaround(inc, vid, opts, account)
    if ans is None:  # no AI available: choose the fallback from the kind of failure
        g = guess_option(text, opts)
        if g:
            ans = {"action": "change_setting", "option_id": g["id"], "reason": "chọn theo loại lỗi (không có AI để chẩn đoán)", "code_bug": False}
            _act(inc, "rule_decision", target=g["id"])
    tried = _retries(inc["id"], vid)
    done = bool(ans) and _apply(inc, vid, ans, opts)
    again = _retries(inc["id"], vid) > tried   # put back in the queue just now: not a failure to tell the owner of (yet)
    code_bug = bool(ans.get("code_bug")) if ans else not account
    if account and not done:
        _update(inc["id"], status="account")
        _act(inc, "account", why="tài khoản/khoá API cần nạp tiền hoặc kiểm tra, và không có nhà cung cấp nào khác để chuyển sang")
        return
    if not code_bug:
        _update(inc["id"], status="worked_around" if done or again else "open")
        if not done and not again:   # (it fails the same way again: no second retry, and then it is told)
            db.notify(vid, "error", f"Tự sửa lỗi chưa xử lý được: {text[:120]}. Xem trang Tự sửa lỗi.")
        return
    # A bug in the code: any setting change above is only a stopgap until the code is fixed.
    if dev_status()["ready"]:
        _fix(inc)
    else:
        _report(inc)
        if _get(inc["id"])["status"] in OPEN:
            reported = any(a.get("what") == "reported" for a in _get(inc["id"])["actions"])
            _update(inc["id"], status="reported" if reported else ("worked_around" if done else "open"))


def _loop() -> None:
    try:
        _after_update()
    except Exception:  # noqa: BLE001
        pass
    while True:
        try:
            if config.get("selfheal_enabled"):
                for inc, vid in _scan():
                    with _busy:
                        handle(inc, vid)
                _watch_prs()
        except Exception as e:  # noqa: BLE001  never let the watcher die
            db.log(None, f"Tự sửa lỗi gặp sự cố: {e}")
        time.sleep(POLL_SEC)


def start() -> None:
    threading.Thread(target=_loop, daemon=True, name="selfheal").start()


def overview() -> dict:
    return {
        "enabled": bool(config.get("selfheal_enabled")),
        "ai": config.get("selfheal_ai"),
        "ai_ready": _ai_target()[0] is not None,
        "report": bool(config.get("selfheal_report")),
        "report_available": bool(_report_key()),
        "dev": dev_status(),
        "max_fixes": config.get("selfheal_max_fixes"),
        "repo": config.get("selfheal_repo"),
        "fixes_today": _today_count(_state(), "fixes"),
        "incidents": list_incidents(50),
    }


def set_status(iid: int, status: str) -> None:
    if status not in ("ignored", "new"):
        raise ValueError("status")
    _update(iid, status=status)


def fix_now(iid: int) -> None:
    """Developer: run the code fixer on one incident now (in the background)."""
    inc = _get(iid)
    if not inc:
        raise KeyError(iid)
    if not dev_status()["ready"]:
        raise RuntimeError(dev_status()["detail"])

    def run():
        with _busy:
            _fix(_get(iid))

    threading.Thread(target=run, daemon=True).start()
