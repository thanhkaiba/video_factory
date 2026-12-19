"""Model Context Protocol (MCP) server for Video Factory.

Zero extra pip dependencies: speaks standard MCP JSON-RPC 2.0 over:
  1. Streamable HTTP: mounted on FastAPI at `/mcp` via `app/mcp_api.py` (when Video Factory is running).
  2. stdio: `python -m app.mcp_server` (or `python -m app --mcp` / `VideoFactory.exe --mcp`).

In stdio mode, by default the server auto-detects a live Video Factory HTTP server on
`http://127.0.0.1:<port>/mcp` (or `VF_MCP_URL` / `--url`) and proxies calls to it so external
agents always operate on the running instance's database and job queue. Pass `--direct` (and
optionally `--data-dir <path>`) to run directly against local SQLite/files without a live server.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

PROTOCOL_VERSIONS = ("2025-03-26", "2024-11-05")
DEFAULT_PROTOCOL = "2025-03-26"
SERVER_INFO = {"name": "video-factory", "version": "1.0.0"}

SERVER_INSTRUCTIONS = (
    "Video Factory MCP Server. Manages YouTube/Facebook video channels, cast sheets, "
    "videos, storyboards, timelines, logs, and queue status.\n"
    "Safety rules:\n"
    "- Never assume API keys or secrets are accessible; secrets are strictly redacted.\n"
    "- `create_video` defaults to `enqueue=false` (stops at 'gate' for review) so agents do not "
    "accidentally burn AI/GPU credits. Pass `enqueue=true` only when the owner explicitly asks to run it.\n"
    "- Channel deletion, YouTube deletion, public publishing, and GPU rental are intentionally not "
    "exposed to unattended MCP calls; guide the owner to perform those in the Web UI.\n"
    "- Updating storyboard scenes always backs up the previous file into `_orig/`."
)

# Keys stripped from any returned settings/channel dict to guarantee zero secret leakage.
_SECRET_KEYS = {
    "yt_token", "google_login_client", "anthropic_api_key", "hf_token", "hf_trial_tokens",
    "openai_tts_key", "acr_key", "acr_secret", "audd_token", "youtube_client_secret",
    "fb_app_secret", "cloud_service_account", "cloud_pairing", "borrow_pairing",
    "claude_code_token", "codex_api_key", "codex_auth_json", "gpu_runpod_key",
    "gpu_vast_key", "gpu_r2_key_id", "gpu_r2_secret", "gpu_r2_work_key_id",
    "gpu_r2_work_secret", "gpu_cf_api_token", "gpu_destroy_key", "provider_keys",
    "pin_secret", "fb_access_token", "fb_page_token",
}


def _scrub(obj: Any) -> Any:
    """Recursively redact secret keys before returning data over MCP."""
    if isinstance(obj, dict):
        return {k: ("[redacted]" if k in _SECRET_KEYS else _scrub(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_scrub(x) for x in obj]
    return obj


def _json_text(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


def _ok_result(data: Any) -> dict:
    return {
        "content": [{"type": "text", "text": _json_text(data)}],
        "structuredContent": data if isinstance(data, dict) else {"result": data},
        "isError": False,
    }


def _err_result(msg: str) -> dict:
    return {
        "content": [{"type": "text", "text": str(msg)}],
        "isError": True,
    }


def _project_dir(vid: int) -> Path:
    from . import config

    return config.PROJECTS / str(int(vid))


def _storyboard_path(vid: int) -> Path:
    return _project_dir(vid) / "storyboard.json"


# ----------------------------------------------------------------------------
# Tool definitions (JSON Schema + MCP annotations)
# ----------------------------------------------------------------------------
def _ann(read_only: bool = False, destructive: bool = False, idempotent: bool = False) -> dict:
    return {
        "readOnlyHint": read_only,
        "destructiveHint": destructive,
        "idempotentHint": idempotent,
        "openWorldHint": False,
    }


TOOLS: list[dict] = [
    {
        "name": "get_status",
        "description": "Get live Video Factory server status: data_dir, db_path, port, queue pause state, channel count, active/queued/review/error video summary, and recent unread notifications.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": _ann(read_only=True, idempotent=True),
    },
    {
        "name": "list_languages",
        "description": "List all configured languages from languages.json with label, market, default TTS engine, pace, and available local Kokoro voices.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": _ann(read_only=True, idempotent=True),
    },
    {
        "name": "list_providers",
        "description": "List configured AI providers (image, voice, music, sfx) from providers.json and local TTS engines. Never exposes API keys.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {
                    "type": "string",
                    "description": "Optional filter: 'image', 'voice', 'music', or 'sfx'.",
                    "enum": ["image", "voice", "music", "sfx"],
                },
            },
            "additionalProperties": False,
        },
        "annotations": _ann(read_only=True, idempotent=True),
    },
    {
        "name": "get_channel_defaults",
        "description": "Return all valid channel configuration keys and their default values (db.CHANNEL_DEFAULTS) so agents can build valid channel configs.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": _ann(read_only=True, idempotent=True),
    },
    {
        "name": "list_channels",
        "description": "List all channels in Video Factory with language, content_type, niche summary, YouTube connection status, and video counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_handed_over": {
                    "type": "boolean",
                    "description": "Include channels handed over to another machine (default false).",
                    "default": False,
                },
            },
            "additionalProperties": False,
        },
        "annotations": _ann(read_only=True, idempotent=True),
    },
    {
        "name": "get_channel",
        "description": "Get full configuration and recent video summary for a specific channel by channel_id (secrets redacted).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "channel_id": {"type": "integer", "description": "Numeric ID of the channel."},
            },
            "required": ["channel_id"],
            "additionalProperties": False,
        },
        "annotations": _ann(read_only=True, idempotent=True),
    },
    {
        "name": "create_channel",
        "description": "Create a new channel in Video Factory. Validates language against languages.json and defaults safely to privacy='private', auto_publish=false, hold_for_review=true unless explicitly overridden.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Display name of the new channel."},
                "config": {
                    "type": "object",
                    "description": "Channel configuration fields (language, content_type, niche, topics, audience, tone, style_prompt (look only: never places or objects), duration_min, duration_max, etc.). Unknown keys are ignored.",
                },
            },
            "required": ["name", "config"],
            "additionalProperties": False,
        },
        "annotations": _ann(read_only=False, destructive=False, idempotent=False),
    },
    {
        "name": "update_channel",
        "description": "Partially update an existing channel's name and/or config fields (merges config keys into the existing channel config without wiping unspecified keys).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "channel_id": {"type": "integer", "description": "Numeric ID of the channel to update."},
                "name": {"type": "string", "description": "Optional new channel name."},
                "config_patch": {
                    "type": "object",
                    "description": "Partial dict of config keys to update (merged into existing config).",
                },
            },
            "required": ["channel_id"],
            "additionalProperties": False,
        },
        "annotations": _ann(read_only=False, destructive=False, idempotent=True),
    },
    {
        "name": "list_cast",
        "description": "List recurring characters (cast.json) configured for a story channel.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "channel_id": {"type": "integer", "description": "Numeric ID of the channel."},
            },
            "required": ["channel_id"],
            "additionalProperties": False,
        },
        "annotations": _ann(read_only=True, idempotent=True),
    },
    {
        "name": "save_cast",
        "description": "Add or update recurring characters (cast.json) for a channel. Mode 'merge' (default) appends new characters without overwriting existing looks; 'replace' saves the provided list.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "channel_id": {"type": "integer", "description": "Numeric ID of the channel."},
                "characters": {
                    "type": "array",
                    "description": "List of character objects: {name, look, voice?, timbre?, variant_of?}.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "look": {"type": "string"},
                            "voice": {"type": "string"},
                            "timbre": {"type": "string"},
                            "variant_of": {"type": "string"},
                        },
                        "required": ["name", "look"],
                    },
                },
                "mode": {
                    "type": "string",
                    "enum": ["merge", "replace"],
                    "default": "merge",
                },
            },
            "required": ["channel_id", "characters"],
            "additionalProperties": False,
        },
        "annotations": _ann(read_only=False, destructive=False, idempotent=True),
    },
    {
        "name": "list_videos",
        "description": "List videos in Video Factory, optionally filtered by channel_id and/or status (queued, running, gate, script_review, review, done, published, error, cancelled).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "channel_id": {"type": "integer", "description": "Optional channel ID filter."},
                "status": {"type": "string", "description": "Optional status filter."},
                "limit": {"type": "integer", "description": "Max videos to return (1-200, default 30).", "default": 30},
            },
            "additionalProperties": False,
        },
        "annotations": _ann(read_only=True, idempotent=True),
    },
    {
        "name": "get_video",
        "description": "Get detailed metadata, current stage/progress, recent logs, storyboard summary, and output file status for a single video.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "video_id": {"type": "integer", "description": "Numeric ID of the video."},
                "log_limit": {"type": "integer", "description": "Number of latest log lines to include (default 30).", "default": 30},
            },
            "required": ["video_id"],
            "additionalProperties": False,
        },
        "annotations": _ann(read_only=True, idempotent=True),
    },
    {
        "name": "create_video",
        "description": "Create a new video in a channel. Defaults safely to enqueue=false (stops at 'gate' waiting for approval) so GPU/AI credits are not spent unintentionally; set enqueue=true only when explicitly requested.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "channel_id": {"type": "integer", "description": "Target channel ID."},
                "topic": {"type": "string", "description": "Story premise or video topic."},
                "title": {"type": "string", "description": "Optional fixed title."},
                "notes": {"type": "string", "description": "Optional production notes or instructions for the writer."},
                "enqueue": {
                    "type": "boolean",
                    "description": "If true, immediately enqueue the video into the worker queue. Default false (holds at gate).",
                    "default": False,
                },
                "step_auto": {
                    "type": "boolean",
                    "description": "If enqueue=true, whether to run steps automatically without pausing between steps (default false).",
                    "default": False,
                },
            },
            "required": ["channel_id", "topic"],
            "additionalProperties": False,
        },
        "annotations": _ann(read_only=False, destructive=False, idempotent=False),
    },
    {
        "name": "get_storyboard",
        "description": "Read a video's storyboard.json (title, description, tags, chapters, and paginated scenes).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "video_id": {"type": "integer", "description": "Numeric ID of the video."},
                "scene_start": {"type": "integer", "description": "0-based start index of scenes to return (default 0).", "default": 0},
                "scene_limit": {"type": "integer", "description": "Max scenes to return (default 25, max 100).", "default": 25},
            },
            "required": ["video_id"],
            "additionalProperties": False,
        },
        "annotations": _ann(read_only=True, idempotent=True),
    },
    {
        "name": "update_storyboard_scene",
        "description": "Update a single scene in a video's storyboard.json (narration, spoken, image_prompt, video_prompt, motion). Automatically backs up the previous storyboard.json to `_orig/`.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "video_id": {"type": "integer", "description": "Numeric ID of the video."},
                "scene_index": {"type": "integer", "description": "0-based index of the scene to edit."},
                "narration": {"type": "string"},
                "spoken": {"type": "string"},
                "image_prompt": {"type": "string"},
                "video_prompt": {"type": "string"},
                "motion": {"type": "string"},
            },
            "required": ["video_id", "scene_index"],
            "additionalProperties": False,
        },
        "annotations": _ann(read_only=False, destructive=False, idempotent=True),
    },
    {
        "name": "get_timeline",
        "description": "Read a video's timeline.json summary (total duration, shot counts, approved/error/stale counts, audio/overlay counts, finish settings, and optional paginated shots).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "video_id": {"type": "integer", "description": "Numeric ID of the video."},
                "include_shots": {"type": "boolean", "description": "Include shot details (default false).", "default": False},
                "shot_start": {"type": "integer", "default": 0},
                "shot_limit": {"type": "integer", "default": 30},
            },
            "required": ["video_id"],
            "additionalProperties": False,
        },
        "annotations": _ann(read_only=True, idempotent=True),
    },
    {
        "name": "get_logs",
        "description": "Get recent log lines for a video and/or recent system notifications.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "video_id": {"type": "integer", "description": "Optional video ID to read logs for."},
                "after_id": {"type": "integer", "description": "Return logs with id > after_id (default 0).", "default": 0},
                "limit": {"type": "integer", "description": "Max entries to return (default 50).", "default": 50},
                "include_notifications": {"type": "boolean", "description": "Also include recent bell notifications (default true).", "default": True},
            },
            "additionalProperties": False,
        },
        "annotations": _ann(read_only=True, idempotent=True),
    },
    {
        "name": "control_video",
        "description": "Control video or queue state safely: enqueue a waiting/draft video, cancel a video, pause/resume the worker queue, or mark notifications read.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["enqueue", "cancel", "pause_queue", "resume_queue", "mark_notifications_read"],
                    "description": "Action to perform.",
                },
                "video_id": {
                    "type": "integer",
                    "description": "Required when action is 'enqueue' or 'cancel'.",
                },
            },
            "required": ["action"],
            "additionalProperties": False,
        },
        "annotations": _ann(read_only=False, destructive=False, idempotent=True),
    },
]


# ----------------------------------------------------------------------------
# Resources & Prompts
# ----------------------------------------------------------------------------
RESOURCES: list[dict] = [
    {
        "uri": "vf://overview",
        "name": "Video Factory Overview",
        "description": "Live system overview: paths, queue state, channels summary, and active videos.",
        "mimeType": "application/json",
    },
    {
        "uri": "vf://channels",
        "name": "Channels List",
        "description": "All channels configured in Video Factory.",
        "mimeType": "application/json",
    },
    {
        "uri": "vf://languages",
        "name": "Supported Languages",
        "description": "Contents of languages.json.",
        "mimeType": "application/json",
    },
    {
        "uri": "vf://providers",
        "name": "AI Providers Catalog",
        "description": "Contents of providers.json (public catalog, no secrets).",
        "mimeType": "application/json",
    },
    {
        "uri": "vf://defaults",
        "name": "Channel Config Defaults",
        "description": "Valid channel config schema and defaults from app/db.py.",
        "mimeType": "application/json",
    },
]

PROMPTS: list[dict] = [
    {
        "name": "setup_new_channel",
        "description": "Guide an agent to inspect existing channels, pick a non-overlapping niche/style, and create a new Video Factory channel safely.",
        "arguments": [
            {"name": "language", "description": "Target language code (e.g. de, pl, ro, it, ja, en, vi).", "required": True},
            {"name": "content_type", "description": "story, facts, news, book, audiostory, or vietsub.", "required": False},
        ],
    },
    {
        "name": "diagnose_video",
        "description": "Inspect a video's current status, logs, storyboard, and timeline to diagnose issues or review quality.",
        "arguments": [
            {"name": "video_id", "description": "Numeric ID of the video to inspect.", "required": True},
        ],
    },
]


# ----------------------------------------------------------------------------
# Tool Implementations
# ----------------------------------------------------------------------------
def _ensure_db() -> None:
    from . import db

    db.init()


def _tool_get_status(_args: dict) -> dict:
    from . import config, db, jobs, languages

    _ensure_db()
    chans = db.list_channels()
    vids = db.list_videos()
    counts: dict[str, int] = {}
    active = []
    for v in vids:
        st = v.get("status") or "unknown"
        counts[st] = counts.get(st, 0) + 1
        if st in ("running", "queued", "gate", "script_review", "review", "error"):
            active.append({
                "id": v["id"],
                "channel_id": v["channel_id"],
                "status": st,
                "stage": v.get("stage") or "",
                "step": v.get("step") or "",
                "progress": round(float(v.get("progress") or 0), 3),
                "title": v.get("title") or "",
                "topic": (v.get("topic") or "")[:120],
                "error": (v.get("error") or "")[:200],
            })
    try:
        pause = jobs.pause_state()
    except Exception:  # noqa: BLE001
        pause = {"until": 0.0, "reason": ""}
    notifs = db.list_notifications(limit=10)
    return {
        "server": SERVER_INFO,
        "data_dir": str(config.DATA),
        "db_path": str(db.DB_FILE),
        "port": int(getattr(config, "RUN_PORT", 0) or config.get("port") or 8765),
        "languages": list(languages.all().keys()),
        "channel_count": len(chans),
        "video_counts": counts,
        "queue_paused": bool(pause.get("until", 0) > time.time()),
        "pause_reason": pause.get("reason") or "",
        "active_videos": active[:25],
        "unread_notifications": db.unread_notifications(),
        "recent_notifications": notifs[:10],
    }


def _tool_list_languages(_args: dict) -> dict:
    from . import languages
    from .pipeline import tts

    out = {}
    for code, spec in languages.all().items():
        out[code] = {
            "label": spec.get("label"),
            "name": spec.get("name"),
            "market": spec.get("market", ""),
            "unit": spec.get("unit"),
            "units_per_sec": spec.get("units_per_sec"),
            "pace_ceiling": spec.get("pace_ceiling"),
            "default_engine": spec.get("default_engine"),
            "engines": spec.get("engines", []),
            "kokoro_voices": tts.kokoro_voices(code) if "kokoro" in (spec.get("engines") or []) else [],
            "latin": spec.get("latin", True),
        }
    return {"count": len(out), "languages": out}


def _tool_list_providers(args: dict) -> dict:
    from . import providers
    from .pipeline import tts

    kind = args.get("kind")
    rows = providers.all_providers()
    if kind:
        rows = [p for p in rows if p.get("kind") == kind]
    clean = []
    for p in rows:
        item = {k: v for k, v in p.items() if k not in _SECRET_KEYS}
        item["configured"] = bool(providers.key_for(p)) if p.get("key") else True
        clean.append(item)
    return {
        "api_providers": clean,
        "local_tts_engines": tts.ENGINES if not kind or kind == "voice" else {},
    }


def _tool_get_channel_defaults(_args: dict) -> dict:
    from . import db

    return {"defaults": _scrub(dict(db.CHANNEL_DEFAULTS))}


def _tool_list_channels(args: dict) -> dict:
    from . import db

    _ensure_db()
    inc_ho = bool(args.get("include_handed_over", False))
    chans = db.list_channels()
    vids = db.list_videos()
    by_ch: dict[int, list[dict]] = {}
    for v in vids:
        by_ch.setdefault(v["channel_id"], []).append(v)

    out = []
    for c in chans:
        cfg = c.get("config") or {}
        if not inc_ho and cfg.get("handed_over"):
            continue
        cv = by_ch.get(c["id"], [])
        out.append({
            "id": c["id"],
            "name": c["name"],
            "language": cfg.get("language"),
            "content_type": cfg.get("content_type"),
            "format": cfg.get("format"),
            "duration_min": cfg.get("duration_min"),
            "duration_max": cfg.get("duration_max"),
            "tts_engine": cfg.get("tts_engine") or "(default)",
            "dialogue_drama": bool(cfg.get("dialogue_drama")),
            "niche": (cfg.get("niche") or "")[:240],
            "yt_connected": bool(c.get("yt_connected")),
            "yt_title": c.get("yt_title") or "",
            "handed_over": bool(cfg.get("handed_over")),
            "video_count": len(cv),
            "running_or_queued": sum(1 for v in cv if v.get("status") in ("running", "queued")),
        })
    return {"count": len(out), "channels": out}


def _tool_get_channel(args: dict) -> dict:
    from . import cast, db

    _ensure_db()
    cid = int(args["channel_id"])
    ch = db.get_channel(cid)
    if not ch:
        raise ValueError(f"Channel {cid} not found.")
    vids = db.list_videos(cid)
    return {
        "channel": _scrub(ch),
        "cast_count": len(cast.load(cid)),
        "recent_videos": [
            {
                "id": v["id"],
                "title": v.get("title") or "",
                "topic": (v.get("topic") or "")[:160],
                "status": v.get("status"),
                "stage": v.get("stage") or "",
                "progress": round(float(v.get("progress") or 0), 3),
                "youtube_id": v.get("youtube_id") or "",
            }
            for v in vids[:20]
        ],
    }


def _validate_channel_cfg(cfg: dict) -> dict:
    from . import db, languages

    lang = cfg.get("language")
    if lang:
        avail = languages.all()
        if lang not in avail:
            raise ValueError(f"Unknown language '{lang}'. Supported: {', '.join(avail.keys())}")
    slot = str(cfg.get("publish_time") or "").strip()
    if slot:
        import re

        if not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", slot):
            raise ValueError("publish_time must be in HH:MM format (e.g. '19:30').")
        cfg["publish_time"] = slot
    return {k: v for k, v in cfg.items() if k in db.CHANNEL_DEFAULTS}


def _tool_create_channel(args: dict) -> dict:
    from . import db

    _ensure_db()
    name = str(args.get("name") or "").strip()
    if not name:
        raise ValueError("Channel name cannot be empty.")
    raw_cfg = args.get("config") or {}
    if not isinstance(raw_cfg, dict):
        raise ValueError("config must be an object.")
    merged = {
        **db.CHANNEL_DEFAULTS,
        "privacy": "private",
        "auto_publish": False,
        "hold_for_review": True,
        "script_review": True,
        "made_for_kids": False,
        **raw_cfg,
    }
    clean = _validate_channel_cfg(merged)
    cid = db.save_channel(None, name, clean)
    return {"created": True, "channel_id": cid, "channel": _scrub(db.get_channel(cid))}


def _tool_update_channel(args: dict) -> dict:
    from . import db

    _ensure_db()
    cid = int(args["channel_id"])
    cur = db.get_channel(cid)
    if not cur:
        raise ValueError(f"Channel {cid} not found.")
    name = str(args["name"]).strip() if args.get("name") is not None else cur["name"]
    if not name:
        raise ValueError("Channel name cannot be empty.")
    patch = args.get("config_patch") or {}
    if not isinstance(patch, dict):
        raise ValueError("config_patch must be an object.")
    merged = {**cur["config"], **patch}
    # Never accidentally clear handed_over unless explicitly provided in patch
    if "handed_over" not in patch:
        merged["handed_over"] = bool(cur["config"].get("handed_over"))
    clean = _validate_channel_cfg(merged)
    db.save_channel(cid, name, clean)
    return {"updated": True, "channel_id": cid, "channel": _scrub(db.get_channel(cid))}


def _tool_list_cast(args: dict) -> dict:
    from . import cast, db

    _ensure_db()
    cid = int(args["channel_id"])
    if not db.get_channel(cid):
        raise ValueError(f"Channel {cid} not found.")
    people = cast.load(cid)
    return {"channel_id": cid, "count": len(people), "characters": people}


def _tool_save_cast(args: dict) -> dict:
    from . import cast, db

    _ensure_db()
    cid = int(args["channel_id"])
    if not db.get_channel(cid):
        raise ValueError(f"Channel {cid} not found.")
    chars = args.get("characters") or []
    if not isinstance(chars, list):
        raise ValueError("characters must be an array.")
    cleaned = []
    for c in chars:
        if not isinstance(c, dict) or not str(c.get("name") or "").strip() or not str(c.get("look") or "").strip():
            raise ValueError("Each character requires non-empty 'name' and 'look'.")
        entry = {
            "name": str(c["name"]).strip(),
            "look": str(c["look"]).strip(),
            "voice": str(c.get("voice") or "").strip(),
            "timbre": str(c.get("timbre") or "").strip(),
        }
        if c.get("variant_of"):
            entry["variant_of"] = str(c["variant_of"]).strip()
        cleaned.append(entry)
    mode = args.get("mode") or "merge"
    if mode == "replace":
        cast.save(cid, cleaned)
        final = cleaned
    else:
        final = cast.merge(cid, cleaned)
        cast.save(cid, final)
    return {"channel_id": cid, "mode": mode, "count": len(final), "characters": final}


def _tool_list_videos(args: dict) -> dict:
    from . import db

    _ensure_db()
    cid = int(args["channel_id"]) if args.get("channel_id") is not None else None
    status = str(args.get("status") or "").strip()
    limit = max(1, min(200, int(args.get("limit") or 30)))
    vids = db.list_videos(cid)
    if status:
        vids = [v for v in vids if v.get("status") == status]
    rows = []
    for v in vids[:limit]:
        rows.append({
            "id": v["id"],
            "channel_id": v["channel_id"],
            "title": v.get("title") or "",
            "topic": (v.get("topic") or "")[:180],
            "status": v.get("status"),
            "stage": v.get("stage") or "",
            "step": v.get("step") or "",
            "progress": round(float(v.get("progress") or 0), 3),
            "error": (v.get("error") or "")[:200],
            "youtube_id": v.get("youtube_id") or "",
            "updated_at": v.get("updated_at"),
        })
    return {"total_matching": len(vids), "returned": len(rows), "videos": rows}


def _tool_get_video(args: dict) -> dict:
    from . import db

    _ensure_db()
    vid = int(args["video_id"])
    v = db.get_video(vid)
    if not v:
        raise ValueError(f"Video {vid} not found.")
    log_limit = max(0, min(200, int(args.get("log_limit") or 30)))
    logs = db.get_logs(vid)[-log_limit:] if log_limit else []
    pdir = _project_dir(vid)
    sb_path = _storyboard_path(vid)
    scene_count = 0
    if sb_path.exists():
        try:
            sb = json.loads(sb_path.read_text(encoding="utf-8"))
            scene_count = len(sb.get("scenes") or [])
        except (OSError, ValueError):
            pass
    files = {
        "project_dir": str(pdir),
        "has_storyboard": sb_path.exists(),
        "scene_count": scene_count,
        "has_timeline": (pdir / "timeline.json").exists(),
        "has_final_mp4": (pdir / "final.mp4").exists() or (pdir / "out" / "video.mp4").exists(),
        "has_thumbnail": (pdir / "thumbnail.jpg").exists() or (pdir / "thumbnail.png").exists(),
    }
    return {
        "video": _scrub(v),
        "files": files,
        "logs": logs,
    }


def _tool_create_video(args: dict) -> dict:
    from . import db, jobs, steps

    _ensure_db()
    cid = int(args["channel_id"])
    ch = db.get_channel(cid)
    if not ch:
        raise ValueError(f"Channel {cid} not found.")
    if (ch.get("config") or {}).get("handed_over"):
        raise ValueError(f"Channel {cid} is handed over to another machine.")
    topic = str(args.get("topic") or "").strip()
    if not topic:
        raise ValueError("topic cannot be empty.")
    title = str(args.get("title") or "").strip()
    notes = str(args.get("notes") or "").strip()
    if title:
        notes = (f"Tiêu đề do chủ kênh đặt, giữ nguyên: {title}\n" + notes).strip()
    enqueue = bool(args.get("enqueue", False))
    step_auto = bool(args.get("step_auto", False))

    vid = db.create_video(cid, topic, notes)
    if title:
        db.update_video(vid, title=title)
    steps.begin(vid, auto=step_auto if enqueue else False)
    if enqueue:
        jobs.enqueue(vid)
    else:
        cur = db.get_video(vid)
        meta = dict((cur or {}).get("meta") or {})
        meta["step_wait"] = {"step": "script", "at": time.time(), "why": "Tạo qua MCP — chờ xác nhận chạy"}
        db.update_video(vid, status="gate", meta=meta)
    v = db.get_video(vid)
    return {
        "created": True,
        "video_id": vid,
        "enqueued": enqueue,
        "status": v["status"] if v else "",
        "video": _scrub(v),
    }


def _tool_get_storyboard(args: dict) -> dict:
    vid = int(args["video_id"])
    p = _storyboard_path(vid)
    if not p.exists():
        raise ValueError(f"Video {vid} has no storyboard.json yet.")
    sb = json.loads(p.read_text(encoding="utf-8"))
    scenes = sb.get("scenes") or []
    start = max(0, int(args.get("scene_start") or 0))
    limit = max(1, min(100, int(args.get("scene_limit") or 25)))
    sliced = [{"index": start + i, **sc} for i, sc in enumerate(scenes[start:start + limit])]
    meta = {k: v for k, v in sb.items() if k != "scenes"}
    return {
        "video_id": vid,
        "total_scenes": len(scenes),
        "scene_start": start,
        "returned_scenes": len(sliced),
        "meta": meta,
        "scenes": sliced,
    }


def _tool_update_storyboard_scene(args: dict) -> dict:
    vid = int(args["video_id"])
    idx = int(args["scene_index"])
    p = _storyboard_path(vid)
    if not p.exists():
        raise ValueError(f"Video {vid} has no storyboard.json.")
    sb = json.loads(p.read_text(encoding="utf-8"))
    scenes = sb.get("scenes") or []
    if idx < 0 or idx >= len(scenes):
        raise ValueError(f"scene_index {idx} out of range (0..{len(scenes) - 1}).")

    editable = ("narration", "spoken", "image_prompt", "video_prompt", "motion")
    changes = {k: str(args[k]) for k in editable if args.get(k) is not None}
    if not changes:
        raise ValueError("Provide at least one editable field: narration, spoken, image_prompt, video_prompt, or motion.")

    # Backup previous storyboard into _orig/ (follows LUONG.md rule #5: never delete/overwrite without backup)
    orig_dir = p.parent / "_orig"
    orig_dir.mkdir(parents=True, exist_ok=True)
    bak = orig_dir / f"storyboard.{time.strftime('%Y%m%d_%H%M%S')}.json"
    shutil.copy2(p, bak)

    scenes[idx].update(changes)
    sb["scenes"] = scenes
    p.write_text(json.dumps(sb, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "updated": True,
        "video_id": vid,
        "scene_index": idx,
        "backup": str(bak),
        "scene": scenes[idx],
    }


def _tool_get_timeline(args: dict) -> dict:
    vid = int(args["video_id"])
    p = _project_dir(vid) / "timeline.json"
    if not p.exists():
        raise ValueError(f"Video {vid} has no timeline.json yet.")
    doc = json.loads(p.read_text(encoding="utf-8"))
    shots = doc.get("shots") or []
    total_dur = round(sum(float(s.get("dur") or 0) for s in shots), 2)
    ok_cnt = sum(1 for s in shots if s.get("ok") is True)
    bad_cnt = sum(1 for s in shots if s.get("ok") is False)
    clip_cnt = sum(1 for s in shots if (s.get("clip") or {}).get("versions"))
    out: dict[str, Any] = {
        "video_id": vid,
        "shot_count": len(shots),
        "total_duration_sec": total_dur,
        "approved_shots": ok_cnt,
        "flagged_shots": bad_cnt,
        "shots_with_clip": clip_cnt,
        "audio_blocks": len(doc.get("audio") or []),
        "overlays": len(doc.get("overlays") or []),
        "fx_count": len(doc.get("fx") or []),
        "finish": doc.get("finish") or {},
        "publish": doc.get("publish") or {},
    }
    if args.get("include_shots"):
        start = max(0, int(args.get("shot_start") or 0))
        limit = max(1, min(100, int(args.get("shot_limit") or 30)))
        out["shots"] = [
            {
                "id": s.get("id"),
                "dur": s.get("dur"),
                "ok": s.get("ok"),
                "note": s.get("note") or "",
                "motion": s.get("motion") or "",
                "line_count": len(s.get("lines") or []),
                "picture_versions": len((s.get("picture") or {}).get("versions") or []),
                "clip_versions": len((s.get("clip") or {}).get("versions") or []),
            }
            for s in shots[start:start + limit]
        ]
    return out


def _tool_get_logs(args: dict) -> dict:
    from . import db

    _ensure_db()
    limit = max(1, min(300, int(args.get("limit") or 50)))
    out: dict[str, Any] = {}
    if args.get("video_id") is not None:
        vid = int(args["video_id"])
        after = int(args.get("after_id") or 0)
        logs = db.get_logs(vid, after=after)
        out["video_id"] = vid
        out["total"] = len(logs)
        out["logs"] = logs[-limit:]
    if args.get("include_notifications", True):
        out["unread_notifications"] = db.unread_notifications()
        out["notifications"] = db.list_notifications(limit=min(50, limit))
    return out


def _tool_control_video(args: dict) -> dict:
    from . import db, jobs

    _ensure_db()
    action = str(args.get("action") or "").strip()
    if action == "enqueue":
        if args.get("video_id") is None:
            raise ValueError("video_id is required for action='enqueue'.")
        vid = int(args["video_id"])
        if not db.get_video(vid):
            raise ValueError(f"Video {vid} not found.")
        jobs.enqueue(vid)
        return {"ok": True, "action": action, "video_id": vid, "status": "queued"}
    if action == "cancel":
        if args.get("video_id") is None:
            raise ValueError("video_id is required for action='cancel'.")
        vid = int(args["video_id"])
        if not db.get_video(vid):
            raise ValueError(f"Video {vid} not found.")
        jobs.cancel(vid)
        v = db.get_video(vid)
        return {"ok": True, "action": action, "video_id": vid, "status": v["status"] if v else "cancelled"}
    if action == "pause_queue":
        jobs.hold("Tạm dừng hàng đợi qua MCP.")
        return {"ok": True, "action": action, "queue_paused": True}
    if action == "resume_queue":
        jobs.resume_now()
        return {"ok": True, "action": action, "queue_paused": False}
    if action == "mark_notifications_read":
        db.mark_notifications_read(None, True)
        return {"ok": True, "action": action, "unread_notifications": 0}
    raise ValueError(f"Unsupported action: {action}")


_TOOL_HANDLERS = {
    "get_status": _tool_get_status,
    "list_languages": _tool_list_languages,
    "list_providers": _tool_list_providers,
    "get_channel_defaults": _tool_get_channel_defaults,
    "list_channels": _tool_list_channels,
    "get_channel": _tool_get_channel,
    "create_channel": _tool_create_channel,
    "update_channel": _tool_update_channel,
    "list_cast": _tool_list_cast,
    "save_cast": _tool_save_cast,
    "list_videos": _tool_list_videos,
    "get_video": _tool_get_video,
    "create_video": _tool_create_video,
    "get_storyboard": _tool_get_storyboard,
    "update_storyboard_scene": _tool_update_storyboard_scene,
    "get_timeline": _tool_get_timeline,
    "get_logs": _tool_get_logs,
    "control_video": _tool_control_video,
}


def _read_resource(uri: str) -> dict:
    if uri == "vf://overview":
        data = _tool_get_status({})
    elif uri == "vf://channels":
        data = _tool_list_channels({"include_handed_over": True})
    elif uri == "vf://languages":
        data = _tool_list_languages({})
    elif uri == "vf://providers":
        data = _tool_list_providers({})
    elif uri == "vf://defaults":
        data = _tool_get_channel_defaults({})
    else:
        raise KeyError(f"Unknown resource URI: {uri}")
    return {
        "contents": [{
            "uri": uri,
            "mimeType": "application/json",
            "text": _json_text(data),
        }]
    }


def _get_prompt(name: str, arguments: dict) -> dict:
    if name == "setup_new_channel":
        lang = str(arguments.get("language") or "de")
        ctype = str(arguments.get("content_type") or "story")
        text = (
            f"Create a new Video Factory channel for language '{lang}' (content_type='{ctype}').\n"
            "1. Call `list_channels` and `list_languages` first to inspect existing channels and avoid niche/style overlap.\n"
            "2. Call `get_channel_defaults` to verify valid config keys.\n"
            "3. Design a distinct niche, tone, subtitle color/font, and thumbnail template. style_prompt: only the photographic look "
            "(medium, lens, light, colour, grain) or empty, never places, objects, landscapes or an era: it is added to every picture "
            "of every video, and each video brings its own setting from its script.\n"
            "4. Call `create_channel` with privacy='private', auto_publish=false, hold_for_review=true."
        )
        return {
            "description": f"Setup guide for a new '{lang}' channel",
            "messages": [{"role": "user", "content": {"type": "text", "text": text}}],
        }
    if name == "diagnose_video":
        vid = arguments.get("video_id", "")
        text = (
            f"Diagnose Video Factory video #{vid}:\n"
            "1. Call `get_video` and `get_logs` for this video.\n"
            "2. If storyboard exists, call `get_storyboard`; if timeline exists, call `get_timeline`.\n"
            "3. Summarize current stage, errors or flagged shots, and propose concrete next steps without changing state unless confirmed."
        )
        return {
            "description": f"Diagnostic workflow for video #{vid}",
            "messages": [{"role": "user", "content": {"type": "text", "text": text}}],
        }
    raise KeyError(f"Unknown prompt: {name}")


# ----------------------------------------------------------------------------
# JSON-RPC 2.0 Dispatcher
# ----------------------------------------------------------------------------
def _rpc_ok(req_id: Any, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _rpc_err(req_id: Any, code: int, message: str, data: Any = None) -> dict:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def handle_message(msg: Any) -> dict | None:
    """Process one JSON-RPC 2.0 request or notification. Returns None for notifications."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return _rpc_err(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid Request")

    req_id = msg.get("id")
    is_notif = "id" not in msg
    method = msg["method"]
    params = msg.get("params") or {}
    if not isinstance(params, dict):
        return None if is_notif else _rpc_err(req_id, -32602, "params must be an object")

    if method in ("notifications/initialized", "notifications/cancelled", "initialized"):
        return None

    if method == "ping":
        return None if is_notif else _rpc_ok(req_id, {})

    if method == "initialize":
        req_ver = str(params.get("protocolVersion") or DEFAULT_PROTOCOL)
        ver = req_ver if req_ver in PROTOCOL_VERSIONS else DEFAULT_PROTOCOL
        return None if is_notif else _rpc_ok(req_id, {
            "protocolVersion": ver,
            "capabilities": {
                "tools": {"listChanged": False},
                "resources": {"subscribe": False, "listChanged": False},
                "prompts": {"listChanged": False},
            },
            "serverInfo": SERVER_INFO,
            "instructions": SERVER_INSTRUCTIONS,
        })

    if method == "tools/list":
        return None if is_notif else _rpc_ok(req_id, {"tools": TOOLS})

    if method == "tools/call":
        name = str(params.get("name") or "")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return None if is_notif else _rpc_err(req_id, -32602, "Tool arguments must be an object")
        fn = _TOOL_HANDLERS.get(name)
        if not fn:
            return None if is_notif else _rpc_err(req_id, -32601, f"Unknown tool: {name}")
        try:
            res = fn(arguments)
            return None if is_notif else _rpc_ok(req_id, _ok_result(res))
        except Exception as e:  # noqa: BLE001
            return None if is_notif else _rpc_ok(req_id, _err_result(f"{type(e).__name__}: {e}"))

    if method == "resources/list":
        return None if is_notif else _rpc_ok(req_id, {"resources": RESOURCES})

    if method == "resources/read":
        uri = str(params.get("uri") or "")
        try:
            return None if is_notif else _rpc_ok(req_id, _read_resource(uri))
        except KeyError as e:
            return None if is_notif else _rpc_err(req_id, -32002, str(e))
        except Exception as e:  # noqa: BLE001
            return None if is_notif else _rpc_err(req_id, -32603, str(e))

    if method == "prompts/list":
        return None if is_notif else _rpc_ok(req_id, {"prompts": PROMPTS})

    if method == "prompts/get":
        name = str(params.get("name") or "")
        arguments = params.get("arguments") or {}
        try:
            return None if is_notif else _rpc_ok(req_id, _get_prompt(name, arguments))
        except KeyError as e:
            return None if is_notif else _rpc_err(req_id, -32602, str(e))

    return None if is_notif else _rpc_err(req_id, -32601, f"Method not found: {method}")


def handle_payload(payload: Any) -> Any:
    """Process a single JSON-RPC message or a JSON-RPC batch array. Returns None if all are notifications."""
    if isinstance(payload, list):
        if not payload:
            return _rpc_err(None, -32600, "Invalid Request: empty batch")
        replies = [r for item in payload if (r := handle_message(item)) is not None]
        return replies or None
    return handle_message(payload)


# ----------------------------------------------------------------------------
# stdio transport (+ optional live HTTP proxy so agents always hit the live app)
# ----------------------------------------------------------------------------
def _probe_live_mcp(url: str) -> bool:
    """Return True if a live Video Factory MCP endpoint responds on `url`."""
    body = json.dumps({"jsonrpc": "2.0", "id": 0, "method": "ping", "params": {}}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            if resp.status != 200:
                return False
            data = json.loads(resp.read().decode("utf-8", "replace"))
            return isinstance(data, dict) and data.get("jsonrpc") == "2.0" and "result" in data
    except Exception:  # noqa: BLE001
        return False


def _proxy_http(url: str, payload: Any, session_state: dict) -> Any:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if session_state.get("id"):
        headers["Mcp-Session-Id"] = session_state["id"]
    req = urllib.request.Request(url, data=body, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            sid = resp.headers.get("Mcp-Session-Id")
            if sid:
                session_state["id"] = sid
            raw = resp.read().decode("utf-8", "replace").strip()
            if resp.status == 202 or not raw:
                return None
            return json.loads(raw)
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", "replace")[:400]
        req_id = payload.get("id") if isinstance(payload, dict) else None
        return _rpc_err(req_id, -32000, f"Upstream MCP HTTP {e.code}: {err_body}")
    except Exception as e:  # noqa: BLE001
        req_id = payload.get("id") if isinstance(payload, dict) else None
        return _rpc_err(req_id, -32000, f"Upstream MCP connection error: {e}")


def serve_stdio(stdin=None, stdout=None, proxy_url: str = "") -> None:
    """Serve newline-delimited MCP JSON-RPC 2.0 over stdio."""
    inp = stdin or sys.stdin
    out = stdout or sys.stdout
    session_state: dict[str, str] = {}
    for line in inp:
        raw = line.strip()
        if not raw:
            continue
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as e:
            reply = _rpc_err(None, -32700, f"Parse error: {e}")
        else:
            reply = _proxy_http(proxy_url, payload, session_state) if proxy_url else handle_payload(payload)
        if reply is not None:
            out.write(json.dumps(reply, ensure_ascii=False) + "\n")
            out.flush()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Video Factory MCP Server (stdio or HTTP proxy)")
    parser.add_argument("--url", default=os.environ.get("VF_MCP_URL", ""), help="Proxy to a running Video Factory MCP URL (e.g. http://127.0.0.1:8765/mcp)")
    parser.add_argument("--direct", action="store_true", help="Run directly against local SQLite/files instead of proxying to a running HTTP server")
    parser.add_argument("--data-dir", default="", help="Override VF_DATA_DIR when running in --direct mode (e.g. D:\\VideoFactory\\data)")
    args = parser.parse_args(argv)

    if args.data_dir:
        os.environ["VF_DATA_DIR"] = args.data_dir

    # Ensure UTF-8 on stdio so Vietnamese/Japanese/Polish/Romanian text never breaks on Windows
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except Exception:  # noqa: BLE001
                pass

    proxy_url = ""
    if not args.direct:
        if args.url:
            proxy_url = args.url.rstrip("/")
        else:
            port = 8765
            try:
                from . import config

                port = int(config.get("port") or 8765)
            except Exception:  # noqa: BLE001
                pass
            candidate = f"http://127.0.0.1:{port}/mcp"
            if _probe_live_mcp(candidate):
                proxy_url = candidate

    mode_desc = f"proxy -> {proxy_url}" if proxy_url else f"direct (VF_DATA_DIR={os.environ.get('VF_DATA_DIR') or 'default'})"
    print(f"[video-factory-mcp] started in {mode_desc}", file=sys.stderr, flush=True)
    serve_stdio(proxy_url=proxy_url)


if __name__ == "__main__":
    main()
