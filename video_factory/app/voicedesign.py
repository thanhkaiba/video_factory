"""A new ElevenLabs voice for each character who speaks in a video, designed from the character (owner, 2026-12-09: "dùng
API tạo giọng đi, nhưng giọng không phải vx4" - Tập 5 was cast with Tập 4's and older voices that were not its people).

The voice step run on "ElevenLabs API" (steps: api:elevenlabs_v4) reads the whole video with ElevenLabs. Every speaking
character with no voice of their own gets one made for them: the AI writes how the character sounds (age, sex, region,
timbre, manner) and a sample from their own lines; ElevenLabs' voice design (POST /v1/text-to-voice/design, eleven_ttv_v3)
makes three previews, kept in the video's folder (voice_design/) for the owner to hear; the first becomes a voice of the
account (POST /v1/text-to-voice), labelled as the app's. The narrator gets one the same way once per channel
(data/voice_api_narrators.json; a channel setting voice_api_narrator overrides it).

The account holds few voices (Starter: 10). When it is full, the app's own voices (label vf=1) that this video does not use
are removed, oldest first - never a voice the owner made.
"""
from __future__ import annotations

import base64
import json
import re
import time
from pathlib import Path

from . import cast, config, costs, http, llm, providers

API = "https://api.elevenlabs.io/v1"
MODEL = "eleven_ttv_v3"
_ID = re.compile(r"^[A-Za-z0-9]{16,32}$")   # an ElevenLabs voice id (VoxCPM's are names like vx4_cuong)

SCHEMA = {"type": "object", "properties": {"voices": {"type": "array", "items": {"type": "object", "properties": {
    "name": {"type": "string"}, "description": {"type": "string"}, "sample": {"type": "string"}},
    "required": ["name", "description", "sample"], "additionalProperties": False}}},
    "required": ["voices"], "additionalProperties": False}


def is_el_voice(v: str) -> bool:
    return bool(_ID.match(str(v or "")))


def _key(engine: str) -> str:
    p = providers.get(engine) or providers.get("elevenlabs_v4") or {}
    return providers.key_for(p) if p else ""


def _lines_of(scenes: list[dict], name: str, roster: list[dict] | None = None) -> list[str]:
    """What the character says in this video, in order (their quoted lines) - under any of their names (a variant
    such as "Cường (áo trắng)" is the same man)."""
    from . import jobs

    me = (lambda w: cast.voice_of(w, roster) == name) if roster else (lambda w: w == name)  # noqa: E731
    out = []
    for sc in scenes:
        if not any(me(w) for w in sc.get("speakers") or []):
            continue
        for who, t, _d, quote in jobs.split_lines(sc.get("spoken") or sc.get("narration") or "", sc.get("speech") or []):
            if quote and who and me(who):
                out.append(t)
    return out


def write(ch: dict, people: list[dict], scenes: list[dict], narrator: bool = False) -> dict[str, dict]:
    """{name: {"description", "sample"}}: how each sounds (English, for the voice design) and 100-600 characters of
    Vietnamese for them to read in the previews - their own lines where they have enough."""
    from .pipeline import script

    lang = (ch.get("config") or {}).get("language") or "vi"
    rows = []
    roster = cast.load(ch.get("id"))
    for c in people:
        said = " ".join(_lines_of(scenes, c["name"], roster))[:500]
        base = cast.person(c["name"], roster)
        same = (f"; the same person as {base} at another age: keep {base}'s manner and accent, the voice of that age"
                if base != c["name"] else "")
        rows.append(f"- {c['name']}: timbre {c.get('timbre') or '?'}; looks: {str(c.get('look') or '')[:200]}; talks: "
                    f"{str(c.get('voice') or '')[:200]}; lines in this video: {said or '(none)'}{same}")
    out = script._ask(
        "You cast voices for a narrated story channel in language '" + lang + "' (Vietnamese: the north of Vietnam, a "
        "village). For each person write `description`: how their voice sounds, in English, 150-500 characters, for "
        "a voice designer - sex, age in years, where they are from and the accent (northern Vietnamese unless the "
        "story says else), pitch, texture (husky, thin, warm, gravelly...), pace and manner, the life it carries. "
        "Never a celebrity, never 'AI' or 'robotic'. `sample`: 150-500 characters in the channel's language for the "
        "voice to read - their own lines from the story joined naturally where they have enough, else lines in their "
        "manner that fit the story; plain words, no stage directions, no quotation marks.",
        ("THE NARRATOR of the channel (not a character): a storyteller of the countryside.\n" if narrator else "")
        + "PEOPLE:\n" + "\n".join(rows),
        SCHEMA, max_tokens=6000)
    got = {}
    for x in out.get("voices") or []:
        if isinstance(x, dict) and x.get("name"):
            d = str(x.get("description") or "").strip()[:1000]
            s = re.sub(r"[\"“”]", "", str(x.get("sample") or "")).strip()
            if len(s) < 100:
                s = (s + " " + s + " " + s)[:300]
            got[str(x["name"])] = {"description": d if len(d) >= 20 else d + " (a Vietnamese voice)", "sample": s[:1000]}
    return got


def _design(key: str, description: str, sample: str) -> list[dict]:
    raw = http.request(f"{API}/text-to-voice/design", method="POST",
                       body={"voice_description": description, "model_id": MODEL, "text": sample},
                       headers={"xi-api-key": key}, timeout=300)
    out = json.loads(raw)
    return [p for p in out.get("previews") or [] if p.get("generated_voice_id")]


def _create(key: str, name: str, description: str, gen_id: str, labels: dict) -> str:
    raw = http.request(f"{API}/text-to-voice", method="POST",
                       body={"voice_name": name, "voice_description": description, "generated_voice_id": gen_id, "labels": labels},
                       headers={"xi-api-key": key}, timeout=120)
    return str(json.loads(raw).get("voice_id") or "")


def _make_room(key: str, keep: set[str], log) -> bool:
    """The account is full: the oldest voice the app made (label vf=1) that is not in `keep` is removed. False when
    there is none to remove (the account is full of the owner's own voices)."""
    try:
        got = json.loads(http.request(f"{API}/voices", headers={"xi-api-key": key}, timeout=40)).get("voices") or []
    except Exception:  # noqa: BLE001
        return False
    mine = [v for v in got if (v.get("labels") or {}).get("vf") == "1" and v.get("voice_id") not in keep]
    if not mine:
        return False
    old = min(mine, key=lambda v: v.get("created_at_unix") or 0)
    try:
        http.request(f"{API}/voices/{old['voice_id']}", method="DELETE", headers={"xi-api-key": key}, timeout=40)
    except Exception:  # noqa: BLE001
        return False
    log(f"Tài khoản ElevenLabs đầy giọng: bỏ giọng cũ app đã tạo \"{old.get('name')}\" (không dùng trong video này).")
    return True


def make(ch: dict, vid: int, engine: str, people: list[dict], scenes: list[dict], folder: Path, log,
         keep: set[str] | None = None, narrator: bool = False) -> dict[str, dict]:
    """A designed voice for each of `people` -> {name: {"voice", "name", "description", "previews": [files]}}. A person
    whose voice could not be made is left out (read by the casting as before)."""
    key = _key(engine)
    if not key or not people:
        return {}
    try:
        words = write(ch, people, scenes, narrator)
    except llm.QuotaError:
        raise
    except Exception as e:  # noqa: BLE001
        log(f"Chưa viết được mô tả giọng ({e}).")
        return {}
    folder.mkdir(parents=True, exist_ok=True)
    keep = set(keep or ())
    made: dict[str, dict] = {}
    for c in people:
        w = words.get(c["name"])
        if not w:
            continue
        slug = cast.slug(c["name"]) or "narrator"
        try:
            previews = _design(key, w["description"], w["sample"])
        except Exception as e:  # noqa: BLE001
            log(f"Không tạo được giọng cho {c['name']} ({str(e)[:160]}).")
            continue
        costs.add_api(engine, len(w["sample"]) / 1000)
        files = []
        for k, p in enumerate(previews):
            f = folder / f"{slug}_{k + 1}.mp3"
            try:
                f.write_bytes(base64.b64decode(p.get("audio_base_64") or ""))
                files.append(f.name)
            except (OSError, ValueError):
                pass
        if not previews:
            log(f"ElevenLabs không trả giọng mẫu nào cho {c['name']}.")
            continue
        label = {"vf": "1", "video": str(vid), "who": slug[:40], "lang": str((ch.get("config") or {}).get("language") or "vi")}
        name = f"{c['name']} · video {vid}"[:60]
        vid_ = ""
        for _ in range(2):
            try:
                vid_ = _create(key, name, w["description"], previews[0]["generated_voice_id"], label)
                break
            except http.HttpError as e:
                if not any(x in str(e).lower() for x in ("limit", "maximum", "quota", "400", "403")) or not _make_room(key, keep | {m["voice"] for m in made.values()}, log):
                    log(f"Không lưu được giọng cho {c['name']} ({str(e)[:160]}).")
                    break
        if not vid_:
            continue
        made[c["name"]] = {"voice": vid_, "name": name, "description": w["description"], "previews": files,
                           "gen_ids": [p["generated_voice_id"] for p in previews], "at": time.time()}
        log(f"Tạo giọng mới cho {c['name']}: {w['description'][:140]}")
    return made


def narrator(ch: dict, vid: int, engine: str, scenes: list[dict], folder: Path, log) -> str:
    """The channel's ElevenLabs narrator, made once and kept in the channel's settings (voice_api_narrator)."""
    cfg = ch.get("config") or {}
    kept = _kept()
    have = str(cfg.get("voice_api_narrator") or kept.get(str(ch.get("id"))) or "")
    if is_el_voice(have):
        return have
    got = make(ch, vid, engine, [{"name": "Người kể chuyện", "timbre": "", "look": "", "voice": str(cfg.get("narrator_style") or "")}],
               scenes, folder, log, narrator=True)
    v = (got.get("Người kể chuyện") or {}).get("voice") or ""
    if v:
        kept[str(ch.get("id"))] = v
        try:
            NARRATORS.write_text(json.dumps(kept, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass
    return v


NARRATORS = config.DATA / "voice_api_narrators.json"   # {channel id: its ElevenLabs narrator}


def _kept() -> dict:
    try:
        return json.loads(NARRATORS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
