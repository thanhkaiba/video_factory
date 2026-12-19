"""One interface to three ways of calling a language model.

  anthropic    Claude API with an API key (Anthropic SDK, structured outputs)
  claude_code  the Claude Code CLI already signed in on this machine (`claude -p`)
  codex        the Codex CLI already signed in on this machine (`codex exec`)

Two roles are configured separately in Settings: the "writer" (script, metadata,
image check) and the "reviewer" (an independent second pass over the script).
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import re
import contextvars
import functools
import os
import shutil
import sys
import subprocess
import threading
import time
import uuid
from pathlib import Path

from . import config

# --- token/usage accounting --------------------------------------------------
# A running total per thread: two videos can be worked on at once (one in its GPU steps, the one before it finishing its
# render), each in its own thread. jobs.py resets it before a video's turn and reads it after, to store per-video token use.
_usage_lock = threading.Lock()
_usages: dict[int, dict] = {}


def _usage_here() -> dict:
    return _usages.setdefault(threading.get_ident(), {"input": 0, "output": 0, "calls": 0, "cost_usd": 0.0})


def reset_usage() -> None:
    with _usage_lock:
        _usage_here().update(input=0, output=0, calls=0, cost_usd=0.0)


def get_usage() -> dict:
    with _usage_lock:
        return dict(_usage_here())


def drop_usage() -> None:
    """The thread is done with its video: forget its total."""
    with _usage_lock:
        _usages.pop(threading.get_ident(), None)


def _count(inp=0, out=0, cost=0.0, provider="", model="") -> None:
    from . import costs

    cost = costs.add_ai(provider or "anthropic", model, inp, out, cost)  # per-step and per-provider ledgers
    with _usage_lock:
        u = _usage_here()
        u["input"] += int(inp or 0)
        u["output"] += int(out or 0)
        u["cost_usd"] += float(cost or 0.0)
        u["calls"] += 1


# Latest rate-limit snapshot from a Claude API response (per-window buckets the API returns in
# response headers). This is the current tốc-độ window, not a monthly plan balance — the API does
# not expose an account balance, so there is no reliable "% of your plan left".
_last_limits: dict = {}


def get_limits() -> dict:
    with _usage_lock:
        return dict(_last_limits)


def _snap_limits(stream) -> None:
    try:
        resp = getattr(stream, "response", None)
        headers = getattr(resp, "headers", None)
        if not headers:
            return
        def num(k):
            v = headers.get(k)
            return int(v) if v is not None and str(v).isdigit() else None
        snap = {
            "input_remaining": num("anthropic-ratelimit-input-tokens-remaining"),
            "input_limit": num("anthropic-ratelimit-input-tokens-limit"),
            "output_remaining": num("anthropic-ratelimit-output-tokens-remaining"),
            "output_limit": num("anthropic-ratelimit-output-tokens-limit"),
            "tokens_remaining": num("anthropic-ratelimit-tokens-remaining"),
            "tokens_limit": num("anthropic-ratelimit-tokens-limit"),
            "requests_remaining": num("anthropic-ratelimit-requests-remaining"),
            "requests_limit": num("anthropic-ratelimit-requests-limit"),
            "reset": headers.get("anthropic-ratelimit-tokens-reset") or headers.get("anthropic-ratelimit-input-tokens-reset"),
            "at": time.time(),
        }
        if any(v is not None for k, v in snap.items() if k not in ("at",)):
            with _usage_lock:
                _last_limits.clear()
                _last_limits.update(snap)
    except Exception:
        pass  # headers are best-effort; never let this break a generation


def _count_msg(msg) -> None:
    """Add one Anthropic SDK message's token use (including cache tokens) to the running total."""
    u = getattr(msg, "usage", None)
    if not u:
        _count(provider="anthropic", model=getattr(msg, "model", "") or "")
        return
    inp = (getattr(u, "input_tokens", 0) or 0) + (getattr(u, "cache_read_input_tokens", 0) or 0) + (getattr(u, "cache_creation_input_tokens", 0) or 0)
    _count(inp, getattr(u, "output_tokens", 0) or 0, provider="anthropic", model=getattr(msg, "model", "") or "")


PROVIDERS = {
    "anthropic": "Claude API (nhập API key)",
    "claude_code": "Claude Code (dùng đăng nhập sẵn trên máy)",
    "codex": "Codex CLI (dùng đăng nhập sẵn trên máy)",
}
_FALLBACK_MODELS = ("claude-opus-5", "claude-fable-5", "claude-sonnet-5-5")
_TMP = config.DATA / "tmp"
# Claude Code updates itself in the background after a run; with npm 11 that update skips the package's install script
# and leaves a stub claude.exe ("not compatible with the version of Windows"). The app keeps the version it installed:
# no self-update for the CLIs it starts (an update goes through "Cài lại", which allows the script).
os.environ.setdefault("DISABLE_AUTOUPDATER", "1")
_MEDIA = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}
CLI_TIMEOUT = 1800


class LLMError(RuntimeError):
    pass


class QuotaError(LLMError):
    """The AI account has run out of quota for now (usage limit, rate limit, no credit). `retry_at` is
    when it should work again (epoch seconds) when the tool said so, else None."""

    def __init__(self, msg: str, retry_at: float | None = None):
        super().__init__(msg)
        self.retry_at = retry_at


# Phrases a provider uses when the account is out of quota. Matched only against the END of the tool's
# output (see _quota), because the start can be an echo of the prompt, and prompts contain anything.
_QUOTA = re.compile(r"usage limit|rate[ _]limit|hit your (?:[\w-]+ ){0,3}limit|(?:\d+-hour|weekly|daily|session) limit|limit reached|quota exceeded|exceeded your (?:current )?quota|insufficient_quota|credit balance is too low|insufficient credit|too many requests|(?:status|error|http)(?: code)?[ :]*429", re.I)


def _quota(text: str) -> bool:
    return bool(_QUOTA.search((text or "")[-700:]))
_RESET = re.compile(r"(?:try again at|resets?(?: at)?|reset at)\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?(?![\d\-/]| times)", re.I)


def _reset_time(text: str) -> float | None:
    """'try again at 10:27 PM' / 'resets 3pm' -> the next time the clock shows that, as epoch seconds."""
    m = _RESET.search(text or "")
    if not m:
        return None
    hour, minute, ampm = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").lower()
    if ampm == "pm" and hour < 12:
        hour += 12
    if ampm == "am" and hour == 12:
        hour = 0
    if hour > 23 or minute > 59:
        return None
    now = time.localtime()
    at = time.mktime((now.tm_year, now.tm_mon, now.tm_mday, hour, minute, 0, 0, 0, -1))
    return at + 60 if at > time.time() else at + 86400 + 60  # already past today: it means tomorrow


def _cli_error(who: str, text: str, hint: str = "") -> LLMError:
    """Turn a CLI's raw failure text into a clear error; an exhausted quota becomes a QuotaError."""
    if _quota(text):
        at = _reset_time((text or "")[-700:])
        when = time.strftime("%H:%M", time.localtime(at)) if at else ""
        return QuotaError(f"{who} đã hết hạn mức sử dụng" + (f", dùng lại được lúc {when}." if when else "."), at)
    return LLMError(f"{who} lỗi: " + ((text or "").strip()[-400:] or "không rõ") + hint)


# The channel currently being worked on (per thread). provider_for/model_for honour this channel's
# per-channel provider choice, falling back to the global default. The worker thread sets it with
# use_channel(); request threads use `with llm.channel(cfg):`. threading.local keeps the two apart.
_ctx = threading.local()


def use_channel(cfg: dict | None) -> None:
    _ctx.cfg = cfg or {}


def _chan() -> dict:
    return getattr(_ctx, "cfg", {}) or {}


@contextlib.contextmanager
def channel(cfg: dict | None):
    prev = getattr(_ctx, "cfg", None)
    _ctx.cfg = cfg or {}
    try:
        yield
    finally:
        _ctx.cfg = prev or {}


# The AI for each role is stored as one value "provider/model" (e.g. "claude_code/claude-sonnet-5-5"),
# so picking the AI picks the model too. "codex" has no model here (it uses the codex_model field).
# Old settings (separate llm_provider/claude_model/reviewer_provider) are still read as a fallback.
# The staff (Nhân sự): who writes, who reviews the script, the sound director, the picture director, the overall
# director. Each is an AI picked among those this machine can use; one left empty does what the writer does.
ROLES = {"writer": "Người viết kịch bản", "reviewer": "Người review kịch bản", "sound": "Đạo diễn âm thanh", "visual": "Đạo diễn hình ảnh", "director": "Đạo diễn tổng"}
_acting: contextvars.ContextVar[str] = contextvars.ContextVar("vf_acting", default="")


def acting(role: str):
    """@llm.acting("visual"): every ask() inside the function that names no role of its own is that role's."""
    def wrap(fn):
        @functools.wraps(fn)
        def run(*a, **k):
            tok = _acting.set(role)
            try:
                return fn(*a, **k)
            finally:
                _acting.reset(tok)
        return run
    return wrap


def _ai_value(role: str) -> str:
    c = _chan()
    key = f"{role}_ai" if role in ROLES else "writer_ai"
    return c.get(key) or config.get(key) or ""


def provider_for(role: str = "writer") -> str:
    c = _chan()
    if role == "reviewer":
        v = _ai_value("reviewer")
        if not v or v == "same":
            rp = c.get("reviewer_provider") or config.get("reviewer_provider")  # legacy
            return rp if rp in PROVIDERS and rp != "same" else provider_for("writer")
        p = v.split("/", 1)[0]   # ("human": the owner reviews; the AI checks of facts still go to the writer's AI)
        return p if p in PROVIDERS else provider_for("writer")
    if role in ("sound", "visual", "director"):
        v = _ai_value(role)
        p = v.split("/", 1)[0] if v and v != "same" else ""
        return _usable(p) if p in PROVIDERS else provider_for("writer")
    v = _ai_value("writer")
    if v and v.split("/", 1)[0] in PROVIDERS:
        return _usable(v.split("/", 1)[0])
    p = c.get("writer_provider") or config.get("llm_provider")  # legacy
    return _usable(p if p in PROVIDERS else "anthropic")


def _usable(p: str) -> str:
    """The Anthropic API without a key cannot write anything: a machine where Claude Code (or Codex) is installed and
    signed in uses that instead, without being told (the owner signs in to Claude Code once, nothing to choose)."""
    if p != "anthropic" or config.get("anthropic_api_key") or os.environ.get("ANTHROPIC_API_KEY"):
        return p
    if _exe("claude") and claude_signed_in():
        return "claude_code"
    if _exe("codex"):
        return "codex"
    return p


def claude_signed_in() -> bool:
    """Claude Code is signed in on this machine (its login file, ~/.claude/.credentials.json; or a token given in the
    settings / the environment). Only whether it is there: it is never read."""
    if config.get("claude_code_token") or os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") or os.environ.get("ANTHROPIC_API_KEY"):
        return True
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    return (home / ".credentials.json").is_file() or sys.platform == "darwin"   # (macOS keeps it in the keychain)


def model_for(role: str, provider: str) -> str:
    c = _chan()
    if provider == "codex":
        v = _ai_value(role)
        if role != "writer" and (not v or v == "same" or not v.startswith("codex")):
            v = _ai_value("writer")
        if v.startswith("codex/"):  # "codex/<model>" or "codex/<model>@<effort>", picked from the list
            return v.split("/", 1)[1]
        return c.get("codex_model") or config.get("codex_model") or ""  # empty = the CLI's own default
    v = _ai_value(role)
    if v and v != "same" and "/" in v and v.split("/", 1)[0] == provider:  # a model belongs to the provider it was picked with
        return v.split("/", 1)[1]
    if role != "writer" and provider == provider_for("writer"):
        w = _ai_value("writer")
        if "/" in w and w.split("/", 1)[0] == provider:
            return w.split("/", 1)[1]
    if role != "writer":
        rm = (c.get("reviewer_model") or config.get("reviewer_model")) if role == "reviewer" else ""  # legacy
        return rm if rm else model_for("writer", provider)
    return c.get("claude_model") or config.get("claude_model") or "claude-opus-5-5"


def _exe(name: str) -> str | None:
    """Find a CLI. Besides PATH, look where npm and the native installers put it, because a tool
    installed while the app is running is not on this process's PATH yet."""
    found = shutil.which(name)
    if found:
        return found
    home = Path.home()
    cands = [home / ".local" / "bin" / name]
    if config.IS_WINDOWS:
        appdata = Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
        cands = [appdata / "npm" / f"{name}.cmd", home / ".local" / "bin" / f"{name}.exe", home / ".claude" / "local" / f"{name}.exe"]
    return next((str(c) for c in cands if c.exists()), None)


def _shim_ok(exe: str) -> bool:
    """An npm launcher (.cmd) on Windows names the program it starts: that program must be there."""
    if not exe.lower().endswith(".cmd"):
        return True
    try:
        text = Path(exe).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return True
    targets = re.findall(r'"%~?dp0%?\\([^"%]+\.(?:exe|js|cjs|mjs))"', text, re.I)
    return not targets or (Path(exe).parent / targets[-1]).exists()


def available(provider: str) -> tuple[bool, str]:
    if provider == "anthropic":
        ok = bool(config.get("anthropic_api_key") or os.environ.get("ANTHROPIC_API_KEY"))
        return ok, "Đã có API key" if ok else "Chưa nhập API key"
    name = "claude" if provider == "claude_code" else "codex"
    exe = _exe(name)
    if exe and not _shim_ok(exe):
        # npm wrote its launcher but the install stopped half way (the program it points at is not there): a machine
        # that believed it had an AI took videos and failed each one at the first step
        return False, f"Lệnh {name} cài dở (thiếu file chương trình): bấm cài lại"
    if exe:
        given = bool(config.get("claude_code_token")) if name == "claude" else bool(config.get("codex_api_key") or config.get("codex_auth_json"))
        if name == "claude" and not claude_signed_in():
            return False, "Đã cài Claude Code nhưng chưa đăng nhập: mở cửa sổ lệnh, gõ `claude` và đăng nhập"
        return True, f"Đã cài lệnh {name}" + (" · đăng nhập lấy từ server/Cài đặt" if given else " · đã đăng nhập trên máy" if name == "claude" else "")
    hint = "npm install -g @anthropic-ai/claude-code rồi chạy `claude` để đăng nhập" if name == "claude" else "npm install -g @openai/codex rồi chạy `codex` để đăng nhập"
    return False, f"Chưa có lệnh {name} trên máy ({hint})"


def ready(role: str = "writer") -> bool:
    from . import cloud

    if cloud.delegates():  # no AI on this machine by design: ready when an AI machine is
        return bool(cloud.ai_machines())
    return available(provider_for(role))[0]


def describe(role: str = "writer") -> str:
    p = provider_for(role)
    m = model_for(role, p)
    return PROVIDERS[p].split(" (")[0] + (f" · {m}" if m else "")


CLAUDE_EFFORTS = ("low", "medium", "high", "xhigh", "max")


def _effort(model: str) -> tuple[str, str]:
    """A stored Claude choice "<model>@<effort>" (e.g. "claude-sonnet-5-5@high", the owner's pick for subtitle
    translation, 2026-12-14) -> (model, effort); effort is "" when none or not one Claude knows."""
    name, _, effort = (model or "").partition("@")
    return name, effort if effort in CLAUDE_EFFORTS else ""


# --- Claude API ---------------------------------------------------------------
def _ask_anthropic(system: str, prompt: str, schema: dict, model: str, images: list[Path], max_tokens: int) -> dict:
    import anthropic

    model, effort = _effort(model)
    content: list | str = prompt
    if images:
        content = [
            {"type": "image", "source": {"type": "base64", "media_type": _MEDIA.get(Path(p).suffix.lower(), "image/png"), "data": base64.standard_b64encode(Path(p).read_bytes()).decode()}}
            for p in images
        ] + [{"type": "text", "text": prompt}]
    kwargs = dict(
        model=model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": content}],
        thinking={"type": "adaptive"},
        output_config={"effort": effort or config.get("claude_effort") or "medium", "format": {"type": "json_schema", "schema": schema}},
    )
    key = config.get("anthropic_api_key")
    lim = {"timeout": _timeout()} if getattr(_limit, "s", None) else {}   # a review under time_limit (below)
    client = anthropic.Anthropic(api_key=key, **lim) if key else anthropic.Anthropic(**lim)
    try:
        # Streaming keeps long scripts clear of HTTP timeouts.
        if model.startswith(_FALLBACK_MODELS):
            # A safety decline on these models is re-run on a fallback model inside the same call.
            with client.beta.messages.stream(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs) as stream:
                msg = stream.get_final_message()
                _snap_limits(stream)
        else:
            with client.messages.stream(**kwargs) as stream:
                msg = stream.get_final_message()
                _snap_limits(stream)
    except anthropic.AuthenticationError as e:
        raise LLMError("Claude API key không hợp lệ. Kiểm tra lại ở trang Cài đặt.") from e
    except anthropic.RateLimitError as e:
        raise QuotaError("Claude API đang bị giới hạn tốc độ.", time.time() + 300) from e
    except anthropic.APIStatusError as e:
        raise (QuotaError("Tài khoản Claude API đã hết tiền (credit). Nạp thêm rồi bấm Chạy tiếp.") if _quota(str(e.message)) else LLMError(f"Claude API lỗi {e.status_code}: {e.message}")) from e
    except anthropic.APITimeoutError as e:
        if lim:
            raise ReviewTimeout(f"Claude API soát quá {int(lim['timeout'])} giây chưa xong.") from e
        raise LLMError("Claude API trả lời quá lâu.") from e
    except anthropic.APIConnectionError as e:
        raise LLMError("Không kết nối được tới Claude API (kiểm tra mạng).") from e
    _count_msg(msg)
    if msg.stop_reason == "refusal":
        raise LLMError("Claude từ chối yêu cầu này. Hãy đổi chủ đề hoặc cách diễn đạt.")
    if msg.stop_reason == "max_tokens":
        raise LLMError("Kết quả bị cắt cụt (vượt max_tokens). Hãy giảm thời lượng video.")
    text = next((b.text for b in msg.content if b.type == "text"), "")
    return _parse(text, schema, "Claude API")


# --- shared CLI helpers -------------------------------------------------------
def _mend(raw: str) -> str:
    """JSON a model wrote by hand (the schema only in its prompt) mended where it most often breaks: a quotation mark
    inside a text left unescaped (#134, 2026-12-19: a Polish review quoting „Pociąg o 2:17" closed the summary early
    and the whole review was thrown away) and a raw line break inside a text. A quote is taken as the end of a text
    only when what follows it can follow a text in JSON (a comma, a colon, a closing bracket or the end)."""
    out: list[str] = []
    inside = False
    i, n = 0, len(raw)
    while i < n:
        ch = raw[i]
        if not inside:
            out.append(ch)
            if ch == '"':
                inside = True
        elif ch == "\\":
            out.append(raw[i:i + 2])
            i += 2
            continue
        elif ch == '"':
            k = i + 1
            while k < n and raw[k] in " \t\r\n":
                k += 1
            if k >= n or raw[k] in ",:}]":
                out.append(ch)
                inside = False
            else:
                out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            pass
        elif ch == "\t":
            out.append("\\t")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _parse(text: str, schema: dict, who: str) -> dict:
    """Parse a JSON object out of model text and check its required top-level keys."""
    text = (text or "").strip()
    start, end = text.find("{"), text.rfind("}")
    try:
        data = json.loads(text[start : end + 1]) if start >= 0 and end > start else None
    except json.JSONDecodeError:
        try:
            data = json.loads(_mend(text[start : end + 1]))
        except json.JSONDecodeError:
            data = None
    if not isinstance(data, dict):
        raise LLMError(f"{who} không trả về JSON hợp lệ: {text[:200] or '(trống)'}")
    # A verdict's explanation the model left out because it had nothing to say there (the 'advice' of a check that found
    # nothing): empty, not a failed step. Only in a verdict (its yes/no answered) and only a text: a missing list or the
    # text of a script, an outline or a title is a broken answer, to be asked again rather than taken as empty.
    props = schema.get("properties") or {}
    req = schema.get("required", [])
    flags = [k for k in req if (props.get(k) or {}).get("type") == "boolean"]
    if flags and all(k in data for k in flags):
        for k in req:
            if k not in data and (props.get(k) or {}).get("type") == "string":
                data[k] = ""
    missing = [k for k in schema.get("required", []) if k not in data]
    if missing:
        raise LLMError(f"{who} trả về thiếu trường: {', '.join(missing)}")
    return data


def _cli_env(who: str):
    """(environment, cleanup) for an AI command-line tool, so it runs signed in without anyone logging in on
    this machine: the sign-in the owner keeps on the server (or typed into Settings) is handed to the tool
    for this one run. (None, no-op) when there is none - then the tool uses whatever login the machine has."""
    env = dict(os.environ)
    if who == "Claude Code":
        token = str(config.get("claude_code_token") or "").strip()
        if not token:
            return None, lambda: None
        for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):  # either would be used instead of the subscription
            env.pop(k, None)
        env["CLAUDE_CODE_OAUTH_TOKEN"] = token
        return env, lambda: None
    key = str(config.get("codex_api_key") or "").strip()
    if key:
        env["CODEX_API_KEY"] = key
        return env, lambda: None
    auth = str(config.get("codex_auth_json") or "").strip()
    if not auth:
        return None, lambda: None
    home = config.DATA / "codex_home"
    home.mkdir(parents=True, exist_ok=True)
    (home / "auth.json").write_text(auth, encoding="utf-8")
    (home / "config.toml").write_text('cli_auth_credentials_store = "file"\n', encoding="utf-8")
    env["CODEX_HOME"] = str(home)

    def after() -> None:
        # Codex renews its sign-in while it works: the renewed file replaces the stored one, so the next run
        # (here or on another machine) does not start from a stale copy. Nothing is left on this disk.
        try:
            now = (home / "auth.json").read_text(encoding="utf-8").strip()
            if now and now != auth:
                _store_secret("codex_auth_json", now)
        except OSError:
            pass
        shutil.rmtree(home, ignore_errors=True)

    return env, after


def _store_secret(name: str, value: str) -> None:
    """Keep a renewed sign-in where it came from: the server's vault when this machine reads it from there, else Settings."""
    if name in config.OVERLAY:
        try:
            from . import handover

            handover.save_key(name, value)
            config.OVERLAY[name] = value
            return
        except Exception:  # noqa: BLE001 - fall through: better kept locally than lost
            pass
    config.save_settings({name: value})


# A sign-in that was refused (expired, revoked, logged out), matched on the end of the tool's output only.
_AUTH = re.compile(r"\b401\b|unauthori[sz]ed|invalid (?:api[ _]key|bearer|token|authentication|x-api-key)|oauth token|authentication[ _](?:error|failed)|"
                   r"not logged in|please run /login|log ?in again|login required|token (?:has )?expired|refresh[ _]token|invalid_grant", re.I)
_refused_given: dict[str, tuple[str, float]] = {}  # tool -> (which sign-in, until when it is skipped)
SKIP_REFUSED = 1800


def _given(who: str) -> str:
    """Which sign-in the server (or Settings) hands the tool now: a fingerprint, "" when none."""
    raw = str(config.get("claude_code_token") or "") if who == "Claude Code" else str(config.get("codex_api_key") or "") + "|" + str(config.get("codex_auth_json") or "")
    return hashlib.sha1(raw.encode()).hexdigest() if raw.strip("| ") else ""


def _refused(p: subprocess.CompletedProcess) -> bool:
    tail = ((p.stdout or "") + "\n" + (p.stderr or ""))[-700:]
    failed = p.returncode != 0 or re.search(r'"is_error"\s*:\s*true', p.stdout or "")
    return bool(failed and _AUTH.search(tail) and not _quota(tail))


# A CLI whose program file is broken (an update of it cut short leaves a half-written claude.exe, and Windows then says
# "is not compatible with the version of Windows" or "not a valid Win32 application"): it is installed again (at most every five minutes), and the call is tried again.
_BROKEN = re.compile(r"not compatible with the version of Windows|not a valid Win32 application|WinError 216|WinError 193|Exec format error", re.I)
_PKG = {"Claude Code": "@anthropic-ai/claude-code", "Codex": "@openai/codex"}
_repaired: dict = {}


def _repair(who: str) -> bool:
    pkg = _PKG.get(who)
    if not pkg or time.time() - _repaired.get(who, 0) < 300:
        return False
    _repaired[who] = time.time()
    try:
        from . import remote
        from .setup import system

        npm = system._npm()
        if not npm:
            return False
        remote.audit("task", f"{who} trên máy bị hỏng file chương trình: đang cài lại ({pkg})", "running")
        system._unlock_npm_package(pkg, lambda _m: None)   # a copy still running would lock the old file (EBUSY)
        subprocess.run([npm, "config", "set", f"allow-scripts={pkg}", "--location=user"], capture_output=True, timeout=60, stdin=subprocess.DEVNULL,
                       creationflags=0x08000000 if config.IS_WINDOWS else 0)   # remembered: an update elsewhere keeps it whole
        r = subprocess.run([npm, "install", "-g", f"--allow-scripts={pkg}", pkg], capture_output=True, text=True, timeout=900, stdin=subprocess.DEVNULL,   # npm 11 runs the install script (the real program file) only when allowed
                           creationflags=0x08000000 if config.IS_WINDOWS else 0)
        ok = r.returncode == 0
        remote.audit("task", f"Cài lại {who}: {'xong' if ok else 'lỗi ' + (r.stderr or '')[-200:]}", "done" if ok else "lỗi")
        return ok
    except Exception:  # noqa: BLE001
        return False


# The CLI being installed again by its own updater (npm moves the package aside, then writes it back: a few seconds to a
# minute with no claude.exe, or an old copy that refuses the model). 2026-12-08: at 08:47 and 10:47 every call of that
# moment failed - nine batches of the brief review at once, and picture checks, three of which turn the checks off.
_UPDATING = re.compile(r"is not recognized as an internal or external command|The system cannot find the (?:path|file) specified|"
                       r"ENOENT|No such file or directory|does not support this model; version [\d.]+ or newer is required", re.I)
UPDATE_WAIT = (15, 30, 45, 60)   # s between tries while the CLI is being written back


def _run_cli(cmd: list[str], stdin: str, cwd: Path, who: str) -> subprocess.CompletedProcess:
    first = True
    for wait in (*UPDATE_WAIT, None):
        if not first:
            # the program looked for again on each try: while npm wrote the new claude back, the lookup fell to an old
            # copy from July (2.1.204, in AppData/npm) that refuses the model, and every retry ran that same old copy
            # (Tập 5 trial, 2026-12-10 17:31)
            again = _exe(Path(cmd[0]).stem)
            if again:
                cmd = [again, *cmd[1:]]
        first = False
        try:
            p = _run_cli_once(cmd, stdin, cwd, who)
        except OSError as e:   # the program file itself would not start
            if _BROKEN.search(str(e)) and _repair(who):
                return _run_cli_once(cmd, stdin, cwd, who)
            if wait is not None and (isinstance(e, FileNotFoundError) or _UPDATING.search(str(e))):
                time.sleep(wait)
                continue
            raise
        if p.returncode != 0 and _BROKEN.search((p.stderr or "") + (p.stdout or "")) and _repair(who):
            return _run_cli_once(cmd, stdin, cwd, who)
        if wait is not None and p.returncode != 0 and _UPDATING.search(((p.stderr or "") + (p.stdout or ""))[-2000:]):
            time.sleep(wait)
            continue
        return p
    return p


# A time limit on the calls made under it (owner, 2026-12-09: "Để tránh agent review ảnh lan man hoặc quá tiểu tiết thì
# nên có cơ chế timeout review"): a review that runs on past it is stopped and raises ReviewTimeout; the checks then
# keep what they were checking, as when a check cannot be made.
_limit = threading.local()


class ReviewTimeout(LLMError):
    pass


@contextlib.contextmanager
def time_limit(seconds: float | None):
    old = getattr(_limit, "s", None)
    _limit.s = float(seconds) if seconds else None
    try:
        yield
    finally:
        _limit.s = old


def _timeout() -> float:
    s = getattr(_limit, "s", None)
    return min(float(CLI_TIMEOUT), s) if s else float(CLI_TIMEOUT)


def _run_cli_once(cmd: list[str], stdin: str, cwd: Path, who: str) -> subprocess.CompletedProcess:
    """Run the tool with the sign-in the server hands out; if that sign-in is missing or refused, with the
    machine's own login instead (whatever `claude` / `codex` was logged in with on this machine)."""
    from . import proc as procs

    given = _given(who)
    skip = _refused_given.get(who)
    if given and skip and skip[0] == given and time.time() < skip[1]:
        env, after = None, (lambda: None)  # that sign-in was refused a moment ago: straight to this machine's own
    else:
        env, after = _cli_env(who)
    try:  # stops at once when the video is cancelled or the queue is put on hold
        p = procs.call(cmd, cwd=cwd, timeout=_timeout(), stdin=stdin, env=env)
        if env is not None and _refused(p):
            _refused_given[who] = (given, time.time() + SKIP_REFUSED)  # a new sign-in on the server is tried at once
            after()
            after = lambda: None  # noqa: E731
            p = procs.call(cmd, cwd=cwd, timeout=_timeout(), stdin=stdin, env=None)
        if who == "Claude Code" and _refused(p):  # no sign-in at all, the machine's own included: said out loud here
            from . import loginalarm
            loginalarm.refused()
        return p
    except FileNotFoundError as e:
        raise LLMError(f"Không chạy được {who}: không tìm thấy lệnh.") from e
    except subprocess.TimeoutExpired as e:
        if getattr(_limit, "s", None):
            raise ReviewTimeout(f"{who} soát quá {int(_timeout())} giây chưa xong.") from e
        raise LLMError(f"{who} chạy quá {CLI_TIMEOUT // 60} phút chưa xong.") from e
    finally:
        after()


def _count_cli(out: dict) -> None:
    """Add a Claude Code CLI json result's token use to the running total (shape: {"usage":{...},"total_cost_usd":..})."""
    u = out.get("usage") or {}
    inp = (u.get("input_tokens", 0) or 0) + (u.get("cache_read_input_tokens", 0) or 0) + (u.get("cache_creation_input_tokens", 0) or 0)
    _count(inp, u.get("output_tokens", 0) or 0, out.get("total_cost_usd", 0.0) or 0.0, provider="claude_code")


def _schema_note(schema: dict) -> str:
    return "\n\nReturn ONLY one JSON object, with no code fences and no commentary, that validates against this JSON Schema:\n" + json.dumps(schema, ensure_ascii=False)


def _work_dir(images: list[Path]) -> Path:
    """A private folder for one call. Images are copied in so the CLI only ever sees this folder."""
    d = _TMP / uuid.uuid4().hex[:12]
    d.mkdir(parents=True, exist_ok=True)
    for i, p in enumerate(images):
        shutil.copyfile(p, d / f"image_{i + 1}{Path(p).suffix or '.png'}")
    return d


# --- Claude Code CLI ----------------------------------------------------------
CLI_MIN_OUT = 32000   # the Claude Code CLI's answer cap is a ceiling for the whole run, not a length to aim at


def _ask_claude_code(system: str, prompt: str, schema: dict, model: str, images: list[Path], max_tokens: int = 32000) -> dict:
    exe = _exe("claude")
    # the CLI keeps its own cap on an answer's length, not the call's max_tokens: raised to the largest asked for (a
    # cap only - an answer ends when it is done). The director's plan of an episode part asks for 50000 (owner, 2026-12-07)
    # Never below CLI_MIN_OUT: a call asking for 4000 in a freshly started app set the cap to 4000, and an outline a
    # little longer failed outright ("response exceeded the 4000 output token maximum", Tập 6, 2026-12-13) where the
    # API would only have trimmed it
    want = max(CLI_MIN_OUT, int(max_tokens or 0), int(os.environ.get("CLAUDE_CODE_MAX_OUTPUT_TOKENS") or 0))
    os.environ["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] = str(want)
    if not exe:
        raise LLMError(available("claude_code")[1])
    work = _work_dir(images)
    try:
        (work / "system.txt").write_text(system, encoding="utf-8")
        if images:
            names = ", ".join(f"image_{i + 1}{Path(p).suffix or '.png'}" for i, p in enumerate(images))
            prompt = f"First look at the image file(s) in the current folder with the Read tool: {names}.\n\n{prompt}"
        cmd = [exe, "-p", "--output-format", "json", "--system-prompt-file", "system.txt", "--tools", "Read" if images else "", "--strict-mcp-config", "--no-session-persistence"]
        if images:
            cmd += ["--allowedTools", "Read"]
        name, effort = _effort(model)
        if name:
            cmd += ["--model", name]
        if effort:
            cmd += ["--effort", effort]
        # A JSON schema on the command line survives a direct exe call, but not the cmd.exe quoting
        # used for the npm .cmd shim on Windows; there the schema travels inside the prompt instead.
        native = not exe.lower().endswith((".cmd", ".bat"))
        if native:
            cmd += ["--json-schema", json.dumps(schema, ensure_ascii=False)]
        else:
            prompt += _schema_note(schema)
        p = _run_cli(cmd, prompt, work, "Claude Code")
        try:
            out = json.loads(p.stdout)
        except json.JSONDecodeError:
            raise _cli_error("Claude Code", (p.stderr or p.stdout) or f"mã thoát {p.returncode}") from None
        _count_cli(out)
        if out.get("is_error"):
            raise _cli_error("Claude Code", str(out.get("result") or out.get("subtype")), " (đã đăng nhập bằng lệnh `claude` chưa?)")
        if isinstance(out.get("structured_output"), dict):
            return out["structured_output"]
        return _parse(str(out.get("result", "")), schema, "Claude Code")
    finally:
        shutil.rmtree(work, ignore_errors=True)


# --- Codex CLI ----------------------------------------------------------------
def _codex_args(model: str) -> list[str]:
    """CLI flags for a stored Codex choice "<model>" or "<model>@<effort>" (either part may be empty)."""
    name, _, effort = (model or "").partition("@")
    args = ["-m", name] if name else []
    if effort in ("minimal", "low", "medium", "high", "xhigh"):
        args += ["-c", f'model_reasoning_effort="{effort}"']
    return args


def codex_models() -> list[dict]:
    """Models the Codex CLI on this machine knows, read from its own files (so the list follows
    whatever Codex currently offers): [{"model": slug, "efforts": [...]}]. Empty when unknown."""
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    found: dict[str, list[str]] = {}

    def walk(node) -> None:
        if isinstance(node, dict):
            slug = node.get("slug")
            if isinstance(slug, str) and slug and node.get("visibility", "list") != "hide":
                levels = node.get("supported_reasoning_levels") or []
                found.setdefault(slug, [str(x.get("effort")) for x in levels if isinstance(x, dict) and x.get("effort")])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    try:
        walk(json.loads((home / "models_cache.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    try:  # the model the owner already uses in Codex itself
        for line in (home / "config.toml").read_text(encoding="utf-8").splitlines():
            if line.startswith("["):
                break
            key, _, val = line.partition("=")
            if key.strip() == "model" and val.strip().strip('"\''):
                found.setdefault(val.strip().strip('"\''), [])
    except OSError:
        pass
    return [{"model": m, "efforts": e} for m, e in found.items()]


def _strict(schema):
    """OpenAI's structured output (Codex) takes only "strict" schemas: every object lists all its properties in
    `required` and forbids others. An optional property becomes a required one that may be null (_unnull takes the
    nulls out again). Without this Codex refused the director's schema outright and the step was skipped (#91 on the
    4090, 2026-12-15)."""
    if isinstance(schema, list):
        return [_strict(x) for x in schema]
    if not isinstance(schema, dict):
        return schema
    out = {k: _strict(v) for k, v in schema.items()}
    props = out.get("properties")
    if isinstance(props, dict):
        need = set(schema.get("required") or [])
        for k, v in list(props.items()):
            if k not in need:
                props[k] = _nullable(v)
        out["required"] = list(props)
        out["additionalProperties"] = False
    return out


def _nullable(v: dict) -> dict:
    if not isinstance(v, dict):
        return v
    if "anyOf" in v:
        return {**v, "anyOf": [*v["anyOf"], {"type": "null"}]}
    t = v.get("type")
    if t is None:
        return {"anyOf": [v, {"type": "null"}]}
    v = {**v, "type": sorted({*(t if isinstance(t, list) else [t]), "null"})}
    if "enum" in v:
        v["enum"] = [*v["enum"], None]
    return v


def _unnull(data, schema):
    """An optional property Codex answered with null is left out, as the other AIs leave it out."""
    if isinstance(data, list) and isinstance(schema, dict):
        return [_unnull(x, schema.get("items") or {}) for x in data]
    if not isinstance(data, dict) or not isinstance(schema, dict):
        return data
    props, need = schema.get("properties") or {}, set(schema.get("required") or [])
    return {k: _unnull(v, props.get(k) or {}) for k, v in data.items() if not (v is None and k in props and k not in need)}


def _ask_codex(system: str, prompt: str, schema: dict, model: str, images: list[Path]) -> dict:
    exe = _exe("codex")
    if not exe:
        raise LLMError(available("codex")[1])
    work = _work_dir(images)
    try:
        (work / "schema.json").write_text(json.dumps(_strict(schema), ensure_ascii=False), encoding="utf-8")
        cmd = [exe, "exec", "--skip-git-repo-check", "--sandbox", "read-only", "--ephemeral", "--output-schema", "schema.json", "-o", "answer.txt"]
        cmd += _codex_args(model)
        for i, p in enumerate(images):
            cmd += ["-i", f"image_{i + 1}{Path(p).suffix or '.png'}"]
        cmd.append("-")  # prompt on stdin
        p = _run_cli(cmd, f"{system}\n\n---\n\n{prompt}{_schema_note(schema)}", work, "Codex")
        answer = work / "answer.txt"
        if p.returncode != 0 or not answer.exists():
            raise _cli_error("Codex", (p.stderr or p.stdout) or f"mã thoát {p.returncode}", " (đã đăng nhập bằng lệnh `codex` chưa?)")
        _count(provider="codex")  # Codex CLI does not report token counts; the call is still counted
        return _unnull(_parse(answer.read_text(encoding="utf-8", errors="replace"), schema, "Codex"), schema)
    finally:
        shutil.rmtree(work, ignore_errors=True)


# --- public -------------------------------------------------------------------
# --- fallback when the chosen AI runs out of quota ------------------------------
_out: dict[str, float] = {}  # provider -> epoch until which it is known to be out of quota
fallback_note = ""  # last switch, shown in the app ("Codex hết hạn mức -> đang dùng Claude Code · claude-opus-5-5")


_out_sig: dict[str, str] = {}  # provider -> the sign-in it ran on when it was found out of quota


def _sig(provider: str) -> str:
    if provider == "anthropic":
        return hashlib.sha1(str(config.get("anthropic_api_key") or "").encode()).hexdigest()
    return _given("Claude Code" if provider == "claude_code" else "Codex")


def _mark_out(provider: str, until: float) -> None:
    _out[provider], _out_sig[provider] = until, _sig(provider)


def signin_changed() -> bool:
    """An AI found out of quota has been given another sign-in since (a new token or key on the portal or in
    Settings): it is another account's allowance now, so the wait is over. True when that happened."""
    changed = False
    for p in [p for p, t in _out.items() if t > time.time()]:
        if _out_sig.get(p) is not None and _out_sig[p] != _sig(p):
            _out.pop(p, None)
            _out_sig.pop(p, None)
            changed = True
    return changed


def fallback_target() -> tuple[str, str] | None:
    """(provider, model) from the "fallback_ai" setting, if that AI can be used right now."""
    v = config.get("fallback_ai") or ""
    if "/" not in v and v not in PROVIDERS:
        return None
    provider, _, model = v.partition("/")
    if provider in ("anthropic", "claude_code") and not model:
        model = "claude-opus-5-5"
    if provider == "claude_code" and not available("claude_code")[0] and available("anthropic")[0]:
        provider = "anthropic"  # same model through the API key when Claude Code is not installed
    if provider not in PROVIDERS or not available(provider)[0] or _out.get(provider, 0) > time.time():
        return None
    return provider, model


def _with_fallback(provider: str, model: str, call):
    """Run call(provider, model); when that AI is out of quota, run it on the fallback AI instead and
    keep using the fallback until the quota is back. Raises QuotaError only when no fallback can take over."""
    global fallback_note
    signin_changed()
    if _out.get(provider, 0) > time.time():
        fb = fallback_target()
        if fb and fb[0] != provider:
            return _on_fallback(fb, call, provider)
    try:
        return call(provider, model)
    except QuotaError as e:
        _mark_out(provider, e.retry_at or time.time() + 30 * 60)
        fb = fallback_target()
        if not fb or fb[0] == provider:
            raise
        fallback_note = f"{e} Đang dùng tạm {PROVIDERS[fb[0]].split(' (')[0]}" + (f" · {fb[1]}" if fb[1] else "") + "."
        return _on_fallback(fb, call, provider)


def _on_fallback(fb: tuple[str, str], call, primary: str = ""):
    try:
        return call(*fb)
    except QuotaError as e:  # the fallback is out too: remember it, so the queue pauses instead of hammering it
        _mark_out(fb[0], e.retry_at or time.time() + 30 * 60)
        if not primary or primary == fb[0]:
            raise
        # both are out: say so (4090, 2026-12-15: only "Claude Code is out" was said while the channel's Codex was out
        # first), and wake at whichever comes back first - the channel's own AI may well be back before the fallback
        name = lambda p: PROVIDERS[p].split(" (")[0]  # noqa: E731
        hm = lambda t: time.strftime("%H:%M", time.localtime(t))  # noqa: E731
        back = min(_out.get(primary, 0) or float("inf"), _out.get(fb[0], 0) or float("inf"))
        msg = (f"{name(primary)} (AI của kênh) đã hết hạn mức tới {hm(_out[primary])}; {name(fb[0])} (AI dự phòng) cũng hết, "
               f"tới {hm(_out[fb[0]])}.") if _out.get(primary) else str(e)
        raise QuotaError(msg + (f" Chạy lại lúc {hm(back)}." if back != float("inf") else ""), back if back != float("inf") else e.retry_at) from e


def fallback_state() -> dict:
    active = {p: t for p, t in _out.items() if t > time.time()}
    return {"active": bool(active) and bool(fallback_note), "note": fallback_note if active else "", "until": max(active.values(), default=0)}


def _account(provider: str) -> dict:
    """Whose sign-in an AI runs on, as far as this machine can tell without asking the AI:
    {"via": "token" | "login" | "key" | "", "name": the account's e-mail when a file on this machine says it}."""
    import base64

    try:
        if provider == "anthropic":
            return {"via": "key" if available("anthropic")[0] else "", "name": ""}
        if provider == "claude_code":
            given = _given("Claude Code")
            skip = _refused_given.get("Claude Code")
            refused = bool(given and skip and skip[0] == given and time.time() < skip[1])
            name = ""
            home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home())
            for f in (home / ".claude.json", Path.home() / ".claude.json"):
                if f.exists():
                    acc = (json.loads(f.read_text(encoding="utf-8")) or {}).get("oauthAccount") or {}
                    name = str(acc.get("emailAddress") or "")
                    break
            if given and not refused:   # the token's own account is not written anywhere: only that it is in use
                return {"via": "token", "name": "", "login": name}
            return {"via": "login" if name or _exe("claude") else "", "name": name, **({"refused": True} if refused else {})}
        if provider == "codex":
            if str(config.get("codex_api_key") or "").strip():
                return {"via": "key", "name": ""}
            given = bool(str(config.get("codex_auth_json") or "").strip())
            f = (config.DATA / "codex_home" if given else Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")) / "auth.json"
            name = ""
            if f.exists():
                tok = ((json.loads(f.read_text(encoding="utf-8")) or {}).get("tokens") or {}).get("id_token") or ""
                part = tok.split(".")[1] if tok.count(".") == 2 else ""
                if part:
                    name = str(json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))).get("email") or "")
            return {"via": "token" if given else ("login" if f.exists() else ""), "name": name}
    except Exception:  # noqa: BLE001 - an unreadable file: the account is simply not named
        pass
    return {"via": "", "name": ""}


def status() -> dict:
    """What the portal shows about this machine's AI: which AI writes, which reviews, which takes over when one runs
    out; whose account each runs on; which are out of quota now and until when; whether the fallback is in use."""
    now = time.time()
    used = {provider_for("writer"), provider_for("reviewer")}
    fb = str(config.get("fallback_ai") or "")
    fbp = fb.partition("/")[0]
    if fbp in PROVIDERS:
        used.add(fbp)
    short = lambda p: PROVIDERS[p].split(" (")[0]  # noqa: E731
    return {
        "writer": describe("writer"), "reviewer": describe("reviewer"),
        "fallback": (short(fbp) + (f" · {fb.partition('/')[2]}" if "/" in fb else "")) if fbp in PROVIDERS else "",
        "fallback_same": fbp in PROVIDERS and fbp == provider_for("writer"),   # the same AI cannot take over from itself
        "ais": {p: {"label": short(p), "ok": bool(available(p)[0]), **_account(p), "out_until": int(_out[p] * 1000) if _out.get(p, 0) > now else 0} for p in sorted(used)},
        "on_fallback": bool(fallback_state()["active"]), "note": fallback_state()["note"],
    }


def ask_as(role: str, *a, **k) -> dict:
    """ask() for one member of the staff (Nhân sự): the sound director, the picture director..."""
    k.setdefault("role", role)
    return ask(*a, **k)


def ask(system: str, prompt: str, schema: dict, role: str = "writer", images: list[Path] | None = None, max_tokens: int = 32000, provider: str | None = None, model: str | None = None) -> dict:
    """One structured answer from the provider configured for `role` (or from `provider`/`model` when given)."""
    from . import cloud

    if role == "writer" and _acting.get():   # inside a step done by another member of the staff
        role = _acting.get()
    if cloud.delegates():  # a GPU-only worker: an AI machine writes for it
        return cloud.remote_llm("ask", system, prompt, schema, role, images, max_tokens)
    provider = provider if provider in PROVIDERS else provider_for(role)
    model = model or model_for(role, provider)
    imgs = list(images or [])

    def call(provider: str, model: str) -> dict:
        if provider == "claude_code":
            return _ask_claude_code(system, prompt, schema, model, imgs, max_tokens)
        if provider == "codex":
            return _ask_codex(system, prompt, schema, _codex_model(model), imgs)
        return _ask_anthropic(system, prompt, schema, model, imgs, max_tokens)

    return _with_fallback(provider, model, call)


def _codex_model(model: str) -> str:
    return "" if model.startswith("claude") else model  # a Claude model name means nothing to Codex


def research(system: str, prompt: str, role: str = "writer") -> tuple[str, bool]:
    from . import cloud

    if cloud.delegates():
        return cloud.remote_llm("research", system, prompt, None, role)
    provider = provider_for(role)
    return _with_fallback(provider, model_for(role, provider), lambda p, m: _research(system, prompt, p, m))


RESEARCH_MAX_OUT = 32000   # Claude Code's cap on the length of a research brief's answer


def _research(system: str, prompt: str, provider: str, model: str) -> tuple[str, bool]:
    """A free-text answer written after searching the web. Returns (text, used_web_search).

    Claude API uses the hosted web search tool, Claude Code its WebSearch/WebFetch tools.
    Codex is asked plainly and answers from what its own setup allows.
    """
    if provider == "claude_code":
        exe = _exe("claude")
        if not exe:
            raise LLMError(available("claude_code")[1])
        # the CLI's own cap on an answer is 4000 tokens unless raised; a research brief (an episode's outline) is longer,
        # and the first call of a fresh app is often this one (2026-12-09: Tập 5's outline was cut and skipped)
        os.environ["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] = str(max(RESEARCH_MAX_OUT, int(os.environ.get("CLAUDE_CODE_MAX_OUTPUT_TOKENS") or 0)))
        work = _work_dir([])
        try:
            (work / "system.txt").write_text(system, encoding="utf-8")
            cmd = [exe, "-p", "--output-format", "json", "--system-prompt-file", "system.txt", "--tools", "WebSearch", "WebFetch", "--allowedTools", "WebSearch", "WebFetch", "--strict-mcp-config", "--no-session-persistence"]
            name, effort = _effort(model)
            cmd += (["--model", name] if name else []) + (["--effort", effort] if effort else [])
            p = _run_cli(cmd, prompt, work, "Claude Code")
            try:
                out = json.loads(p.stdout)
            except json.JSONDecodeError:
                raise _cli_error("Claude Code", (p.stderr or p.stdout) or f"mã thoát {p.returncode}") from None
            _count_cli(out)
            if out.get("is_error") or not str(out.get("result") or "").strip():
                raise _cli_error("Claude Code", str(out.get("result") or out.get("subtype")))
            return str(out["result"]).strip(), True
        finally:
            shutil.rmtree(work, ignore_errors=True)
    if provider == "codex":
        exe = _exe("codex")
        if not exe:
            raise LLMError(available("codex")[1])
        work = _work_dir([])
        try:
            cmd = [exe, "exec", "--skip-git-repo-check", "--sandbox", "read-only", "--ephemeral", "-o", "answer.txt"] + _codex_args(model) + ["-"]
            p = _run_cli(cmd, f"{system}\n\n---\n\n{prompt}", work, "Codex")
            answer = work / "answer.txt"
            if p.returncode != 0 or not answer.exists():
                raise _cli_error("Codex", (p.stderr or p.stdout) or f"mã thoát {p.returncode}")
            _count(provider="codex")
            return answer.read_text(encoding="utf-8", errors="replace").strip(), False
        finally:
            shutil.rmtree(work, ignore_errors=True)

    import anthropic

    key = config.get("anthropic_api_key")
    client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()
    user = {"role": "user", "content": prompt}
    last_error: Exception | None = None
    # Newest search tool first; older models only accept the basic one; no tool at all as a last resort.
    for tool in ({"type": "web_search_20260209", "name": "web_search", "max_uses": 8}, {"type": "web_search_20250305", "name": "web_search", "max_uses": 8}, None):
        messages = [user]
        try:
            for _ in range(6):  # a long search can pause the turn; resend to let the server resume it
                name, effort = _effort(model)
                kwargs = dict(model=name, max_tokens=16000, system=system, messages=messages, thinking={"type": "adaptive"})
                if effort:
                    kwargs["output_config"] = {"effort": effort}
                if tool:
                    kwargs["tools"] = [tool]
                with client.messages.stream(**kwargs) as stream:
                    msg = stream.get_final_message()
                    _snap_limits(stream)
                if msg.stop_reason != "pause_turn":
                    break
                messages = [user, {"role": "assistant", "content": msg.content}]
        except anthropic.BadRequestError as e:
            last_error = e
            continue
        except anthropic.AuthenticationError as e:
            raise LLMError("Claude API key không hợp lệ. Kiểm tra lại ở trang Cài đặt.") from e
        except anthropic.RateLimitError as e:
            raise QuotaError("Claude API đang bị giới hạn tốc độ.", time.time() + 300) from e
        except anthropic.APIStatusError as e:
            raise (QuotaError("Tài khoản Claude API đã hết tiền (credit). Nạp thêm rồi bấm Chạy tiếp.") if _quota(str(e.message)) else LLMError(f"Claude API lỗi {e.status_code}: {e.message}")) from e
        except anthropic.APIConnectionError as e:
            raise LLMError("Không kết nối được tới Claude API (kiểm tra mạng).") from e
        _count_msg(msg)
        if msg.stop_reason == "refusal":
            raise LLMError("Claude từ chối yêu cầu này. Hãy đổi chủ đề hoặc cách diễn đạt.")
        text = "".join(b.text for b in msg.content if b.type == "text").strip()
        if text:
            return text, tool is not None
    raise LLMError(f"Claude API không tìm hiểu được chủ đề: {last_error}")
