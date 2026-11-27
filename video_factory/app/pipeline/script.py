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

from .. import config

LANG = {
    "vi": {
        "name": "Vietnamese",
        "unit": "words",
        "per_sec": 2.9,
        "spoken_rule": (
            "`spoken` is the same sentence rewritten for a Vietnamese text-to-speech engine: write every number, "
            "date, unit, currency and symbol out in Vietnamese words, expand abbreviations, and respell foreign "
            "names and English words the way a Vietnamese narrator would pronounce them (e.g. 'iPhone' -> 'ai phôn'). "
            "Keep punctuation, since it drives pauses."
        ),
    },
    "ja": {
        "name": "Japanese",
        "unit": "characters",
        "per_sec": 6.0,
        "spoken_rule": (
            "`spoken` is the same sentence rewritten for a Japanese text-to-speech engine: write numbers, counters, "
            "dates and Latin-alphabet words in kana as they are read aloud, and write in hiragana any kanji word "
            "whose reading is ambiguous or commonly misread by TTS (proper names, 今日/明日, 方, 行った, 一日 ...). "
            "Keep ordinary unambiguous kanji and keep punctuation (、。) since it drives pauses."
        ),
    },
}

MOTIONS = ["zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down"]

SCENE_SCHEMA = {
    "type": "object",
    "properties": {
        "narration": {"type": "string"},
        "spoken": {"type": "string"},
        "image_prompt": {"type": "string"},
        "motion": {"type": "string", "enum": MOTIONS},
    },
    "required": ["narration", "spoken", "image_prompt", "motion"],
    "additionalProperties": False,
}

META_PROPS = {
    "title": {"type": "string"},
    "description": {"type": "string"},
    "tags": {"type": "array", "items": {"type": "string"}},
    "thumbnail_lines": {"type": "array", "items": {"type": "string"}},
    "thumbnail_highlight": {"type": "string"},
    "thumbnail_prompt": {"type": "string"},
    "music_mood": {"type": "string"},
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
    lang = LANG[cfg["language"]]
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
        "Thumbnail: `thumbnail_lines` is 1-3 very short punchy lines of on-image text (it must not repeat the title, "
        "and it must be honest about the video's content), `thumbnail_highlight` is the one word or phrase from those "
        "lines to colour, and `thumbnail_prompt` is an English prompt for a striking, simple, high-contrast "
        "background image with one clear subject and empty space on the left for the text. "
        "`music_mood` is one of: calm, dramatic, upbeat, mysterious, emotional, epic.",
    ]
    for label, key in (("Niche", "niche"), ("Audience", "audience"), ("Tone", "tone"), ("Recurring characters", "characters"), ("Channel rules", "script_rules")):
        if cfg.get(key):
            parts.append(f"{label}: {cfg[key]}")
    if cfg.get("pronunciations"):
        parts.append("In `spoken`, always use these readings (word=reading):\n" + cfg["pronunciations"])
    return "\n\n".join(parts)


def _budget(cfg: dict) -> tuple[int, float]:
    lang = LANG[cfg["language"]]
    seconds = cfg["duration_sec"] if cfg["format"] == "short" else cfg["duration_min"] * 60
    return int(seconds * lang["per_sec"]), float(seconds)


def generate(ch: dict, topic: str, notes: str, log=print) -> dict:
    """Return a storyboard dict: metadata + scenes."""
    if not has_key():
        log("Chưa có Claude API key: dùng kịch bản mẫu (chế độ chạy thử).")
        return demo_storyboard(ch, topic)
    cfg = ch["config"]
    lang = LANG[cfg["language"]]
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
    ja = ch["config"]["language"] == "ja"
    lines = (
        [
            ("今日は、このシステムの動作を確認するためのサンプル動画です。", "きょうは、このシステムのどうさをかくにんするためのサンプルどうがです。"),
            ("台本、画像、音声、字幕が順番に自動で作られます。", "だいほん、がぞう、おんせい、じまくがじゅんばんにじどうでつくられます。"),
            ("APIキーを設定すると、本物の台本が生成されます。", "エーピーアイキーをせっていすると、ほんもののだいほんがせいせいされます。"),
        ]
        if ja
        else [
            ("Đây là video mẫu để kiểm tra toàn bộ dây chuyền hoạt động.", "Đây là vi đi ô mẫu để kiểm tra toàn bộ dây chuyền hoạt động."),
            ("Kịch bản, hình ảnh, giọng đọc và phụ đề được tạo lần lượt, hoàn toàn tự động.", "Kịch bản, hình ảnh, giọng đọc và phụ đề được tạo lần lượt, hoàn toàn tự động."),
            ("Hãy thêm Claude API key ở trang Cài đặt để có kịch bản thật.", "Hãy thêm Cờ lốt ây pi ai ki ở trang Cài đặt để có kịch bản thật."),
        ]
    )
    prompts = ["a lighthouse on a cliff at sunrise", "a workshop full of small robots building a film set", "a glowing key floating above an open book"]
    return {
        "title": topic,
        "description": topic,
        "tags": ["demo"],
        "thumbnail_lines": ["テスト動画", "自動生成"] if ja else ["VIDEO MẪU", "TỰ ĐỘNG 100%"],
        "thumbnail_highlight": "自動生成" if ja else "TỰ ĐỘNG",
        "thumbnail_prompt": "a dramatic lighthouse in a storm, one clear subject on the right",
        "music_mood": "calm",
        "scenes": [{"narration": n, "spoken": s, "image_prompt": p, "motion": MOTIONS[i % len(MOTIONS)]} for i, ((n, s), p) in enumerate(zip(lines, prompts))],
    }
