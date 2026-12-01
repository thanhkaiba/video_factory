"""What each video costs, step by step, and what each provider has been paid in total.

Two records are kept:
- the running video's ledger: per pipeline step, the AI tokens / money and the API units / money
  (merged into the video's meta["cost"]["steps"] when the worker stops);
- data/spend.json: cumulative spend per provider since it was last reset, so the Connections page
  can show "spent" and, against a budget the owner enters, "remaining".

Money is an estimate from list prices (providers.json, AI_PRICES below) unless the tool reports the
real figure itself (Claude Code does). No provider used here exposes its account balance to an API
key, which is why "remaining" is budget minus tracked spend rather than a live balance.
"""
from __future__ import annotations

import json
import threading
import time

from . import config

# USD per million tokens (input, output) for the Claude API. Edit "ai_prices" in providers.json to override.
AI_PRICES = {
    "claude-fable-5-2": (8.0, 40.0),
    "claude-opus-5-5": (4.0, 20.0),
    "claude-opus-5": (5.0, 25.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-sonnet-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
}
AI_LABELS = {"anthropic": "Claude API", "claude_code": "Claude Code", "codex": "Codex"}
SPEND_FILE = config.DATA / "spend.json"

_lock = threading.Lock()
# {thread ident: {"stage": str, "since": float, "steps": {stage: entry}}}: one per video being worked on (a video in its
# GPU steps and the one before it finishing its render can run at the same time, each in its own thread)
_runs: dict[int, dict] = {}


def _entry() -> dict:
    return {"ai_calls": 0, "tokens_in": 0, "tokens_out": 0, "ai_usd": 0.0, "api_usd": 0.0, "api": {}, "sec": 0.0}


def begin() -> None:
    """Start recording for the video this thread is about to work on."""
    with _lock:
        _runs[threading.get_ident()] = {"stage": "", "steps": {}, "since": time.time()}


def _close_stage(r: dict | None) -> None:
    """Book the time spent in the stage that is ending (caller holds _lock)."""
    if r and r["stage"]:
        s = r["steps"].setdefault(r["stage"], _entry())
        s["sec"] = round(s.get("sec", 0.0) + time.time() - r["since"], 1)


def stage(name: str) -> None:
    with _lock:
        r = _runs.get(threading.get_ident())
        if r:
            _close_stage(r)
            r["stage"] = name
            r["since"] = time.time()


def current(ident: int | None = None) -> tuple[str, float]:
    """(stage that video's thread is in, seconds it has been there) - for the time-left estimate."""
    with _lock:
        r = _runs.get(ident or threading.get_ident())
        return (r["stage"], time.time() - r["since"]) if r else ("", 0.0)


def end() -> dict:
    """Stop recording and return {stage: entry} for the segment that just ran."""
    with _lock:
        r = _runs.pop(threading.get_ident(), None)
        _close_stage(r)
    return (r or {}).get("steps", {})


def _step() -> dict | None:
    # Only calls made by the pipeline's own thread belong to the video; a request handler asking
    # the AI for topic ideas meanwhile is counted for the provider but not for this video.
    r = _runs.get(threading.get_ident())
    return r["steps"].setdefault(r["stage"] or "other", _entry()) if r else None


def ai_price(model: str) -> tuple[float, float] | None:
    try:
        from . import providers

        custom = json.loads(providers._catalog_file().read_text(encoding="utf-8")).get("ai_prices") or {}
    except Exception:  # noqa: BLE001
        custom = {}
    p = custom.get(model) or AI_PRICES.get(model)
    return (float(p[0]), float(p[1])) if p else None


def add_ai(provider: str, model: str, inp: int, out: int, usd: float = 0.0) -> float:
    """One AI call. `usd` is what the tool reported; when it reports nothing and the model has a
    list price (Claude API), the cost is estimated from the token counts. Returns the cost used."""
    inp, out, usd = int(inp or 0), int(out or 0), float(usd or 0.0)
    if not usd and provider == "anthropic":
        price = ai_price(model)
        if price:
            usd = inp / 1e6 * price[0] + out / 1e6 * price[1]
    with _lock:
        s = _step()
        if s is not None:
            s["ai_calls"] += 1
            s["tokens_in"] += inp
            s["tokens_out"] += out
            s["ai_usd"] = round(s["ai_usd"] + usd, 5)
        _spend(provider, calls=1, tokens_in=inp, tokens_out=out, usd=usd)
    return usd


def add_api(pid: str, units: float) -> None:
    """One call to an image / voice / music API provider. `units` is in the provider's pricing unit
    (images, thousands of characters, tracks)."""
    from . import providers

    p = providers.get(pid) or {}
    usd = float(p.get("price") or 0.0) * float(units)
    with _lock:
        s = _step()
        if s is not None:
            a = s["api"].setdefault(pid, {"calls": 0, "units": 0.0, "usd": 0.0})
            a["calls"] += 1
            a["units"] = round(a["units"] + units, 3)
            a["usd"] = round(a["usd"] + usd, 5)
            s["api_usd"] = round(s["api_usd"] + usd, 5)
        _spend(pid, calls=1, units=units, usd=usd)


def merge(total: dict, steps: dict) -> dict:
    """Add one segment's steps into a video's stored {stage: entry} (a video passes through the worker several times)."""
    out = {k: json.loads(json.dumps(v)) for k, v in (total or {}).items()}
    for name, s in steps.items():
        t = out.setdefault(name, _entry())
        for k in ("ai_calls", "tokens_in", "tokens_out"):
            t[k] = t.get(k, 0) + s.get(k, 0)
        for k in ("ai_usd", "api_usd"):
            t[k] = round(t.get(k, 0.0) + s.get(k, 0.0), 5)
        t["sec"] = round(t.get("sec", 0.0) + s.get("sec", 0.0), 1)
        for pid, a in s.get("api", {}).items():
            ta = t.setdefault("api", {}).setdefault(pid, {"calls": 0, "units": 0.0, "usd": 0.0})
            ta["calls"] += a["calls"]
            ta["units"] = round(ta["units"] + a["units"], 3)
            ta["usd"] = round(ta["usd"] + a["usd"], 5)
    return out


# --- cumulative spend per provider ------------------------------------------------
def _load() -> dict:
    try:
        return json.loads(SPEND_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _spend(name: str, calls=0, units=0.0, tokens_in=0, tokens_out=0, usd=0.0) -> None:
    data = _load()  # caller holds _lock
    e = data.setdefault(name, {"calls": 0, "units": 0.0, "tokens_in": 0, "tokens_out": 0, "usd": 0.0, "since": time.time()})
    e["calls"] += calls
    e["units"] = round(e["units"] + units, 3)
    e["tokens_in"] += tokens_in
    e["tokens_out"] += tokens_out
    e["usd"] = round(e["usd"] + usd, 5)
    e["last"] = time.time()
    try:
        SPEND_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def spend() -> dict:
    with _lock:
        return _load()


def reset(names: list[str]) -> None:
    """Forget the tracked spend of these providers (after topping an account up, say)."""
    with _lock:
        data = _load()
        for n in names:
            data.pop(n, None)
        SPEND_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
