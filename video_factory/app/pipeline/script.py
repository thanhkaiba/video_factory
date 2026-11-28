"""Script + storyboard generation with Claude.

Long videos are written outline-first, then chapter by chapter, because a
single long call drifts and repeats. Every scene carries two texts:
`narration` (shown as subtitle) and `spoken` (what the voice engine reads:
numbers spelled out, abbreviations expanded, risky kanji written in kana).
"""
from __future__ import annotations

import base64
import json
import math
from pathlib import Path

import anthropic

from .. import config, languages

MOTIONS = ["zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down"]

SCENE_SCHEMA = {
    "type": "object",
    "properties": {
        "narration": {"type": "string"},
        "spoken": {"type": "string"},
        "image_prompt": {"type": "string"},
        "motion": {"type": "string", "enum": MOTIONS},
        "video_prompt": {"type": "string"},
    },
    "required": ["narration", "spoken", "image_prompt", "motion", "video_prompt"],
    "additionalProperties": False,
}

META_PROPS = {
    "title": {"type": "string"},
    "title_options": {"type": "array", "items": {"type": "string"}},
    "description": {"type": "string"},
    "tags": {"type": "array", "items": {"type": "string"}},
    "hashtags": {"type": "array", "items": {"type": "string"}},
    "thumbnail_lines": {"type": "array", "items": {"type": "string"}},
    "thumbnail_highlight": {"type": "string"},
    "thumbnail_prompt": {"type": "string"},
    "music_mood": {"type": "string"},
    "music_prompt": {"type": "string"},
}

OUTLINE_SCHEMA = {
    "type": "object",
    "properties": {
        **META_PROPS,
        "chapters": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"heading": {"type": "string"}, "summary": {"type": "string"}},
                "required": ["heading", "summary"],
                "additionalProperties": False,
            },
        },
    },
    "required": [*META_PROPS, "chapters"],
    "additionalProperties": False,
}

SHORT_SCHEMA = {
    "type": "object",
    "properties": {**META_PROPS, "scenes": {"type": "array", "items": SCENE_SCHEMA}},
    "required": [*META_PROPS, "scenes"],
    "additionalProperties": False,
}

CHAPTER_SCHEMA = {
    "type": "object",
    "properties": {"scenes": {"type": "array", "items": SCENE_SCHEMA}},
    "required": ["scenes"],
    "additionalProperties": False,
}

TOPICS_SCHEMA = {
    "type": "object",
    "properties": {
        "topics": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"topic": {"type": "string"}, "angle": {"type": "string"}},
                "required": ["topic", "angle"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["topics"],
    "additionalProperties": False,
}

QA_SCHEMA = {
    "type": "object",
    "properties": {"ok": {"type": "boolean"}, "problem": {"type": "string"}},
    "required": ["ok", "problem"],
    "additionalProperties": False,
}

_FALLBACK_MODELS = ("claude-opus-5", "claude-fable-5", "claude-sonnet-5-5")


class ScriptError(RuntimeError):
    pass


def has_key() -> bool:
    import os

    return bool(config.get("anthropic_api_key") or os.environ.get("ANTHROPIC_API_KEY"))


def _client() -> anthropic.Anthropic:
    key = config.get("anthropic_api_key")
    return anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()


def _ask(system: str, content, schema: dict, max_tokens: int = 32000) -> dict:
    """One structured-output call. Streams so long scripts do not hit HTTP timeouts."""
    model = config.get("claude_model") or "claude-opus-5-5"
    kwargs = dict(
        model=model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": content}],
        thinking={"type": "adaptive"},
        output_config={"effort": config.get("claude_effort") or "medium", "format": {"type": "json_schema", "schema": schema}},
    )
    client = _client()
    try:
        if model.startswith(_FALLBACK_MODELS):
            # A safety decline on these models is re-run on a fallback model inside the same call.
            with client.beta.messages.stream(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs) as stream:
                msg = stream.get_final_message()
        else:
            with client.messages.stream(**kwargs) as stream:
                msg = stream.get_final_message()
    except anthropic.AuthenticationError as e:
        raise ScriptError("Claude API key không hợp lệ. Kiểm tra lại ở trang Cài đặt.") from e
    except anthropic.RateLimitError as e:
        raise ScriptError("Claude API đang bị giới hạn tốc độ, thử lại sau ít phút.") from e
    except anthropic.APIStatusError as e:
        raise ScriptError(f"Claude API lỗi {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise ScriptError("Không kết nối được tới Claude API (kiểm tra mạng).") from e

    if msg.stop_reason == "refusal":
        raise ScriptError("Claude từ chối chủ đề này. Hãy đổi chủ đề hoặc cách diễn đạt.")
    if msg.stop_reason == "max_tokens":
        raise ScriptError("Kịch bản bị cắt cụt (vượt max_tokens). Hãy giảm thời lượng video.")
    text = next((b.text for b in msg.content if b.type == "text"), "")
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise ScriptError("Claude trả về JSON không hợp lệ.") from e


def _system(ch: dict) -> str:
    cfg = ch["config"]
    lang = languages.get(cfg["language"])
    parts = [
        f"You write scripts and storyboards for the YouTube channel \"{ch['name']}\". "
        f"All viewer-facing text (title, description, tags, narration, thumbnail text) is in natural, native {lang['name']}. "
        "Image prompts are always in English.",
        "The narration is read aloud by a voice engine over still images with slow camera motion, so it must work as "
        "audio alone: concrete, conversational, with a strong hook in the first two sentences and no filler. "
        "Each video needs its own angle and real substance; do not reuse a fixed template across videos.",
        "Each scene is 1-2 sentences of narration (roughly 6-12 seconds) with exactly one image. "
        + lang["spoken_rule"]
        + " `narration` and `spoken` must say exactly the same thing.",
        "`image_prompt` describes one concrete picture that illustrates the scene: subject, action, setting, "
        "composition, lighting. Do not mention art style (it is appended automatically) and never ask for text, "
        "captions or logos inside the image. When a recurring character appears, repeat their full visual "
        "description every time so they look the same across scenes. Vary `motion` between scenes.",
        "YouTube metadata, written for search and click-through but always honest about the content: "
        "`title` is the best title (under 70 characters, main keyword near the front, a concrete promise or question "
        "rather than vague hype); `title_options` are 3 alternative titles with clearly different angles; "
        "`description` opens with two sentences that contain the main search keywords (these show in search "
        "results), then a short paragraph on what the viewer will learn, then one line inviting comments. Do not put "
        "timestamps, links or hashtags in the description: chapters and hashtags are appended automatically. "
        "`tags` are 12-18 search phrases a viewer would type, mixing broad and specific ones; `hashtags` are 3 "
        "single-word hashtags without the # sign.",
        _clip_rule(cfg),
        "Thumbnail: `thumbnail_lines` is 1-3 very short punchy lines of on-image text (it must not repeat the title, "
        "and it must be honest about the video's content), `thumbnail_highlight` is the one word or phrase from those "
        "lines to colour, and `thumbnail_prompt` is an English prompt for a striking, simple, high-contrast "
        "background image with one clear subject and empty space on the left for the text. "
        "`music_mood` is one of: calm, dramatic, upbeat, mysterious, emotional, epic. `music_prompt` is an English "
        "description for an AI music generator of instrumental background music that fits under narration: genre, "
        "instruments, mood, tempo. No vocals, nothing busy.",
    ]
    for label, key in (("Niche", "niche"), ("Audience", "audience"), ("Tone", "tone"), ("Recurring characters", "characters"), ("Channel rules", "script_rules")):
        if cfg.get(key):
            parts.append(f"{label}: {cfg[key]}")
    if cfg.get("pronunciations"):
        parts.append("In `spoken`, always use these readings (word=reading):\n" + cfg["pronunciations"])
    return "\n\n".join(parts)


def _clip_rule(cfg: dict) -> str:
    n = int(cfg.get("ai_clips") or 0)
    if n <= 0:
        return "`video_prompt` is always an empty string."
    return (
        f"`video_prompt`: up to {n} scenes in the whole video (the opening scene first, then the moments with the "
        "strongest visual payoff) are animated by an image-to-video model. For those scenes write one English "
        "sentence describing gentle motion inside the picture and the camera move (e.g. 'snow drifts down, the fox "
        "turns its head, slow push in'). For every other scene it is an empty string."
    )


def _budget(cfg: dict) -> tuple[int, float]:
    lang = languages.get(cfg["language"])
    seconds = cfg["duration_sec"] if cfg["format"] == "short" else cfg["duration_min"] * 60
    return int(seconds * lang["units_per_sec"]), float(seconds)


def generate(ch: dict, topic: str, notes: str, log=print) -> dict:
    """Return a storyboard dict: metadata + scenes."""
    if not has_key():
        log("Chưa có Claude API key: dùng kịch bản mẫu (chế độ chạy thử).")
        return demo_storyboard(ch, topic)
    cfg = ch["config"]
    lang = languages.get(cfg["language"])
    units, seconds = _budget(cfg)
    system = _system(ch)
    brief = f"Topic: {topic}\n" + (f"Notes from the channel owner: {notes}\n" if notes else "")

    if cfg["format"] == "short" or seconds <= 180:
        kind = "vertical YouTube Short" if cfg["format"] == "short" else "short video"
        log("Claude đang viết kịch bản...")
        sb = _ask(system, f"{brief}\nWrite a complete {kind} of about {int(seconds)} seconds: roughly {units} {lang['unit']} of narration in total.", SHORT_SCHEMA)
    else:
        n_chapters = max(3, round(seconds / 100))
        log("Claude đang lập dàn ý...")
        sb = _ask(
            system,
            f"{brief}\nPlan a {cfg['duration_min']}-minute video. Give the metadata and an outline of {n_chapters} chapters. "
            "The first chapter opens with the hook; the last one closes with a payoff and a natural call to action.",
            OUTLINE_SCHEMA,
            max_tokens=8000,
        )
        chapters = sb.pop("chapters")
        per = math.ceil(units / len(chapters))
        outline = "\n".join(f"{i + 1}. {c['heading']}: {c['summary']}" for i, c in enumerate(chapters))
        sb["scenes"] = []
        for i, c in enumerate(chapters):
            log(f"Claude đang viết chương {i + 1}/{len(chapters)}: {c['heading']}")
            tail = " ".join(s["narration"] for s in sb["scenes"][-2:])
            part = _ask(
                system,
                f"{brief}\nVideo title: {sb['title']}\nFull outline:\n{outline}\n\n"
                f"Write the scenes for chapter {i + 1} (\"{c['heading']}\") only: about {per} {lang['unit']} of narration. "
                + (f"The previous chapter ended with: \"{tail}\" Continue smoothly without repeating it." if tail else "This is the opening of the video."),
                CHAPTER_SCHEMA,
            )
            for s in part["scenes"]:
                s["chapter"] = c["heading"]
            sb["scenes"].extend(part["scenes"])
    if not sb.get("scenes"):
        raise ScriptError("Kịch bản không có cảnh nào.")
    budget = int(cfg.get("ai_clips") or 0)  # chapters are written separately, so enforce the total here
    for sc in sb["scenes"]:
        if sc.get("video_prompt") and budget > 0:
            budget -= 1
        else:
            sc["video_prompt"] = ""
    return sb


def suggest_topics(ch: dict, count: int, existing: list[str]) -> list[dict]:
    if not has_key():
        return [{"topic": f"Chủ đề mẫu {i + 1}", "angle": "Thêm Claude API key để nhận gợi ý thật."} for i in range(count)]
    done = "\n".join(f"- {t}" for t in existing[-60:]) or "(none yet)"
    out = _ask(
        _system(ch),
        f"Suggest {count} new video topics for this channel. Each needs a specific angle that makes it worth watching, "
        f"not a generic subject. Avoid overlap with what the channel already made:\n{done}",
        TOPICS_SCHEMA,
        max_tokens=4000,
    )
    return out["topics"]


def check_image(image_path: Path, scene: dict) -> tuple[bool, str]:
    """Ask Claude whether a generated image is usable for its scene."""
    data = base64.standard_b64encode(image_path.read_bytes()).decode()
    out = _ask(
        "You review AI-generated illustrations for a narrated video. Reject an image only for real problems: it does "
        "not show the described subject, it has obviously broken anatomy (extra limbs, mangled hands or faces), or it "
        "contains garbled text or watermarks. Minor stylistic differences are fine.",
        [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": data}},
            {"type": "text", "text": f"Intended image: {scene['image_prompt']}\nNarration it illustrates: {scene['narration']}\nIs this image usable? If not, say what is wrong in one sentence."},
        ],
        QA_SCHEMA,
        max_tokens=2000,
    )
    return bool(out["ok"]), out.get("problem", "")


def demo_storyboard(ch: dict, topic: str) -> dict:
    """Offline sample so the whole pipeline can be tried without an API key."""
    lang = languages.get(ch["config"]["language"])
    lines = lang["demo"] or [[topic, topic]]
    thumb = lang["demo_thumbnail"]
    prompts = ["a lighthouse on a cliff at sunrise", "a workshop full of small robots building a film set", "a glowing key floating above an open book"]
    return {
        "title": topic,
        "description": topic,
        "title_options": [],
        "tags": ["demo"],
        "hashtags": ["demo"],
        "thumbnail_lines": thumb[:2] or [topic[:20]],
        "thumbnail_highlight": thumb[2] if len(thumb) > 2 else "",
        "thumbnail_prompt": "a dramatic lighthouse in a storm, one clear subject on the right",
        "music_mood": "calm",
        "music_prompt": "calm ambient background music, soft piano and warm pads, slow tempo, instrumental",
        "scenes": [{"narration": n, "spoken": sp, "image_prompt": prompts[i % len(prompts)], "motion": MOTIONS[i % len(MOTIONS)], "video_prompt": "slow push in, light flickers" if i == 0 and int(ch["config"].get("ai_clips") or 0) else ""} for i, (n, sp) in enumerate(lines)],
    }
