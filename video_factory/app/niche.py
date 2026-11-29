"""Finding a channel worth starting: Claude (Opus 5.5, high effort) searches the web for niches in one market
that people watch but few channels serve well, and answers with ideas ready to fill a new channel's settings.

One research runs at a time on a machine; the portal starts it and asks for its state until it is done.
"""
from __future__ import annotations

import json
import shutil
import threading
import time
import uuid

from . import config, languages, llm

MODEL = "claude-opus-5-5"
EFFORT = "high"
_tasks: dict[str, dict] = {}
_lock = threading.Lock()

SYSTEM = """You are a YouTube market researcher. You find channel niches that can realistically succeed for a small,
new, AI-produced channel (AI-written script, AI voice-over, AI still images with motion, background music; no
on-camera person, no real footage). You search the web before you conclude anything, and you are honest about
competition: a niche that big channels already serve well is not an opportunity."""

PROMPT = """Research YouTube niches for a new channel.

Market: {market} (audience speaks {lang}; videos are in {lang})
Format: {fmt}
{hint}
How to work:
1. Search the web and YouTube itself (search results, channel pages, trend and keyword articles, Reddit/forums,
   local news about what is popular) for what this audience watches now and what is rising.
2. For each promising niche, check the supply side: how many channels make it, how big they are, how often they
   post, how good the videos are, and whether recent small channels in it grew. Prefer niches with clear demand
   (views on recent videos, searches, comments asking for more) and thin or low-quality supply.
3. Drop niches that need a real person on camera, real footage, copyrighted material, news that goes stale in a
   day, or that YouTube limits (medical claims, finance advice, kids' content "made for kids", shock content).
4. Keep 5 to 7 ideas, best first. Be concrete: a precise angle, not a broad category.

Write every text field in Vietnamese (the person reading is Vietnamese), except `name` and the video titles in
`first_videos`, which are in {lang} for the audience.

End your answer with ONE JSON object (no code fence) in exactly this shape:
{{"market": "...", "summary": "2-3 sentences: what this market wants that it does not get",
 "ideas": [{{
   "name": "suggested channel name",
   "niche": "the main topic, one sentence (what the channel is about)",
   "angle": "what makes it different from what exists",
   "audience": "who watches (age, interests)",
   "tone": "voice and storytelling style",
   "pillars": ["5-8 sub-topics, each a short phrase"],
   "format": "long" or "short",
   "duration_min": number (for long) ,
   "demand": "evidence of demand, with numbers when found",
   "competition": "thấp" | "vừa" | "cao",
   "competition_note": "who already makes it and how well",
   "why_win": "why a new AI-made channel can win here",
   "risks": "what could go wrong",
   "first_videos": ["5 strong first video titles"],
   "score": 0-100 (chance of success),
   "sources": [{{"title": "...", "url": "https://..."}}]
 }}]}}"""


def _market(language: str, market: str) -> tuple[str, str]:
    try:
        lang = languages.get(language)
        name = lang.get("name") or lang.get("label") or language
    except Exception:
        name = language or "Vietnamese"
    default = {"vi": "Việt Nam", "ja": "Nhật Bản", "en": "Hoa Kỳ", "ko": "Hàn Quốc"}.get(language, name)
    return (market or default).strip()[:80], str(name)


def _prompt(p: dict) -> str:
    market, lang = _market(p.get("language", "vi"), p.get("market", ""))
    fmt = {"long": "long videos (8-20 minutes, 16:9)", "short": "Shorts (under 60 seconds, 9:16)"}.get(p.get("format"), "either long videos or Shorts, whichever fits the niche")
    hint = str(p.get("hint") or "").strip()[:800]
    return PROMPT.format(market=market, lang=lang, fmt=fmt, hint=f"The owner's own leaning (use it as a direction, not a limit): {hint}\n" if hint else "")


def _parse(text: str) -> dict:
    start, end = text.find("{\"market\""), text.rfind("}")
    if start < 0:
        start = text.find("{")
    try:
        data = json.loads(text[start : end + 1])
    except (ValueError, json.JSONDecodeError):
        raise llm.LLMError("AI không trả về kết quả đúng dạng. Thử lại.") from None
    if not isinstance(data, dict) or not isinstance(data.get("ideas"), list) or not data["ideas"]:
        raise llm.LLMError("AI không tìm ra ý tưởng nào. Thử lại hoặc đổi gợi ý.")
    return data


def _claude_code(prompt: str) -> str:
    exe = llm._exe("claude")
    if not exe:
        raise llm.LLMError(llm.available("claude_code")[1])
    work = llm._work_dir([])
    try:
        (work / "system.txt").write_text(SYSTEM, encoding="utf-8")
        base = [exe, "-p", "--output-format", "json", "--system-prompt-file", "system.txt", "--tools", "WebSearch", "WebFetch",
                "--allowedTools", "WebSearch", "WebFetch", "--strict-mcp-config", "--no-session-persistence", "--model", MODEL]
        p = llm._run_cli(base + ["--effort", EFFORT], prompt, work, "Claude Code")
        if p.returncode != 0 and "effort" in (p.stderr or p.stdout or "").lower():  # an older Claude Code without --effort
            p = llm._run_cli(base, prompt, work, "Claude Code")
        try:
            out = json.loads(p.stdout)
        except json.JSONDecodeError:
            raise llm._cli_error("Claude Code", (p.stderr or p.stdout) or f"mã thoát {p.returncode}") from None
        llm._count_cli(out)
        if out.get("is_error") or not str(out.get("result") or "").strip():
            raise llm._cli_error("Claude Code", str(out.get("result") or out.get("subtype")))
        return str(out["result"])
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _run(tid: str, params: dict) -> None:
    t = _tasks[tid]
    try:
        prompt = _prompt(params)
        if llm.available("claude_code")[0]:
            text, t["by"] = _claude_code(prompt), f"Claude Code · {MODEL} · effort {EFFORT}"
        elif config.get("anthropic_api_key"):
            text, _ = llm._research(SYSTEM, prompt, "anthropic", MODEL)
            t["by"] = f"Claude API · {MODEL}"
        else:
            raise llm.LLMError("Máy này chưa dùng được Claude Code hay Claude API: không nghiên cứu được.")
        t["result"] = _parse(text)
        t["status"] = "done"
    except Exception as e:  # noqa: BLE001 - shown to the person who started it
        t["status"], t["error"] = "error", str(e)[:600]
    finally:
        t["ended"] = time.time()


def start(params: dict) -> dict:
    with _lock:
        running = [k for k, v in _tasks.items() if v["status"] == "running"]
        if running:
            return {"id": running[0], "already": True}
        for k in [k for k, v in _tasks.items() if time.time() - v.get("ended", time.time()) > 6 * 3600]:
            _tasks.pop(k, None)
        tid = uuid.uuid4().hex[:10]
        _tasks[tid] = {"status": "running", "started": time.time(), "params": {k: params.get(k) for k in ("language", "market", "format", "hint")}}
    threading.Thread(target=_run, args=(tid, params), daemon=True, name="niche-research").start()
    return {"id": tid}


def state(tid: str) -> dict:
    t = _tasks.get(tid)
    if not t:
        return {"status": "missing"}
    return {**t, "elapsed": int((t.get("ended") or time.time()) - t["started"])}
