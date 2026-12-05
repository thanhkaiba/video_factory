"""The channel's voice director: listens to every voice the channel's engine has, then has the AI cast the narrator
and each character, with reasons, for the owner to hear and accept.

Labels alone are not enough to cast (many engines give a voice only a name), so each voice is first heard: it reads
one sentence, and its pitch (how high the voice sits), pace and loudness are measured. Those numbers are kept per
engine and voice in data/voice_profiles.json, so a voice is heard once.
"""
from __future__ import annotations

import json
import math
import re
import struct
import time
import wave
from pathlib import Path

from . import cast, config, db, jobs, languages, llm
from .pipeline import tts
from .proc import media_duration, run

PROFILES = config.DATA / "voice_profiles.json"
MAX_VOICES = 24  # heard per run; the catalog of a cloud engine can be long


def _pitch(wav: Path) -> float:
    """The median pitch of a voice in Hz (0 when none is found): autocorrelation on 8 kHz mono, voiced frames only."""
    tmp = wav.with_suffix(".8k.wav")
    run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(wav), "-ac", "1", "-ar", "8000", "-c:a", "pcm_s16le", str(tmp)])
    with wave.open(str(tmp), "rb") as w:
        raw = w.readframes(w.getnframes())
    tmp.unlink(missing_ok=True)
    x = struct.unpack(f"<{len(raw) // 2}h", raw)
    sr, n, hop = 8000, 320, 160  # 40 ms frames, 20 ms apart
    lo, hi = sr // 420, sr // 65  # 65..420 Hz: every speaking voice, child to deep bass
    peak = max((abs(v) for v in x), default=0) or 1
    found = []
    for s in range(0, len(x) - n - hi, hop):
        fr = x[s:s + n + hi]
        energy = sum(v * v for v in fr[:n]) / n
        if energy < (peak * 0.06) ** 2:
            continue  # silence or breath
        e0 = sum(v * v for v in fr[:n]) or 1
        cs = [sum(fr[i] * fr[i + L] for i in range(0, n, 2)) * 2 / e0 for L in range(lo, hi)]
        best = max(cs)
        # the shortest period that repeats nearly as well as the best: twice the period repeats too (an octave too low)
        lag = next((lo + k for k, c in enumerate(cs) if c >= best * 0.88 and (k == 0 or c >= cs[k - 1]) and (k + 1 >= len(cs) or c >= cs[k + 1])), 0)
        if best > 0.45 and lag:
            found.append(sr / lag)
    if not found:
        return 0.0
    found.sort()
    return round(found[len(found) // 2], 1)


def _safe(text) -> str:
    return re.sub(r"[^\w.-]", "_", str(text))


def _mean_db(wav: Path) -> float | None:
    return jobs._mean_db(config.find_tool("ffmpeg"), wav)


def profiles(cfg: dict, voices: list[dict], log=print) -> dict[str, dict]:
    """{voice id: {pitch, rate, db}} for each voice, heard now if not heard before (with the same engine)."""
    engine = tts.engine_for(cfg)
    try:
        store = json.loads(PROFILES.read_text(encoding="utf-8")) if PROFILES.exists() else {}
    except (OSError, ValueError):
        store = {}
    lang = languages.get(cfg["language"])
    sample = lang.get("preview_text") or {"vi": "Ngày xưa, ở một làng quê nghèo ven sông, có hai bà cháu sống nương tựa vào nhau qua bao mùa lũ.",
                                          "ja": "昔々、川のほとりの小さな村に、おばあさんと孫が二人で暮らしていました。"}.get(cfg["language"], "Once upon a time, in a small village by the river, a grandmother and her grandson lived together.")
    want = [v for v in voices[:MAX_VOICES] if f"{engine}|{v['id']}" not in store]
    if want:
        folder = config.DATA / "voice_samples"
        folder.mkdir(parents=True, exist_ok=True)
        log(f"Đang nghe thử {len(want)} giọng để đo cao độ và nhịp đọc...")
        for v in want:
            out = folder / f"{_safe(engine)}_{_safe(v['id'])[:60]}.wav"
            try:
                tts.synthesize([(sample, out)], {**cfg, "tts_voice": str(v["id"])})
                secs = media_duration(out)
                store[f"{engine}|{v['id']}"] = {"pitch": _pitch(out), "rate": round(len(tts._plain(sample).split()) / secs, 2) if secs else 0,
                                               "db": _mean_db(out), "at": int(time.time())}
            except Exception as e:  # noqa: BLE001 - a voice that cannot be read is left out of the casting
                store[f"{engine}|{v['id']}"] = {"error": str(e)[:200], "at": int(time.time())}
            out.unlink(missing_ok=True)
        PROFILES.parent.mkdir(parents=True, exist_ok=True)
        PROFILES.write_text(json.dumps(store, ensure_ascii=False, indent=1), encoding="utf-8")
    return {str(v["id"]): store.get(f"{engine}|{v['id']}", {}) for v in voices}


def _heard(p: dict) -> str:
    """How a voice sounded, in words the casting can use."""
    if not p or p.get("error") or not p.get("pitch"):
        return "not heard"
    f = p["pitch"]
    sex = "low male" if f < 110 else "male" if f < 150 else "ambiguous" if f < 165 else "female" if f < 260 else "high (young woman or child)"
    pace = "" if not p.get("rate") else f", reads {p['rate']} words/s"
    return f"pitch {f} Hz ({sex}){pace}"


def _lines(cid: int, limit: int = 4) -> dict[str, list[str]]:
    """A few lines each character really said in the channel's recent videos: how they talk, for the casting."""
    out: dict[str, list[str]] = {}
    for v in sorted(db.list_videos(cid), key=lambda x: x.get("id") or 0, reverse=True)[:8]:
        for sc in (jobs.load_storyboard(v["id"]) or {}).get("scenes") or []:
            for who, text in jobs.split_speech(str(sc.get("narration") or ""), [str(n) for n in sc.get("speakers") or []]):
                if who and len(out.setdefault(cast.slug(who), [])) < limit:
                    out[cast.slug(who)].append(text[:160])
    return out


DIRECT_SCHEMA = {
    "type": "object",
    "properties": {
        "narrator": {"type": "object", "properties": {"voice_id": {"type": "string"}, "pace": {"type": "string", "enum": ["calm", "natural", "brisk"]}, "why": {"type": "string"}},
                     "required": ["voice_id", "pace", "why"], "additionalProperties": False},
        "characters": {"type": "array", "items": {"type": "object", "properties": {
            "name": {"type": "string"}, "voice_id": {"type": "string"},
            "timbre": {"type": "string", "enum": list(jobs.script.TIMBRES)},
            "why": {"type": "string"},
        }, "required": ["name", "voice_id", "timbre", "why"], "additionalProperties": False}},
        "notes": {"type": "string"},
    },
    "required": ["narrator", "characters", "notes"],
    "additionalProperties": False,
}


def direct(cid: int, log=print) -> dict:
    """The voice director's proposal for the channel: {narrator: {voice, name, pace, why}, characters: [{name, slug,
    voice, voice_name, timbre, why}], notes}. Nothing is changed until the owner applies it."""
    ch = db.get_channel(cid)
    if not ch:
        raise KeyError("Không có kênh này")
    cfg = ch["config"]
    people = cast.load(cid)
    if not people:
        raise ValueError("Kênh chưa có nhân vật nào. Nhân vật tự có sau video đầu tiên, hoặc thêm tay ở thẻ Nhân vật của kênh.")
    voices = tts.voice_catalog(cfg)
    if len(voices) < 2:
        raise ValueError("Engine giọng đọc của kênh chỉ có một giọng: không có gì để phân vai. Chọn engine nhiều giọng (Fish, ElevenLabs...) ở Thiết lập kênh.")
    heard = profiles(cfg, voices, log)
    voices = [v for v in voices if not heard.get(str(v["id"]), {}).get("error")] or voices
    narrator = str(cfg.get("tts_voice") or "")
    lines = _lines(cid)
    lang = languages.get(cfg["language"])
    listing = "\n".join(f"- id {v['id']}: {v['name']}" + (f" | label {v['gender']}" if v.get("gender") else "") + (f" {v['age']}" if v.get("age") else "")
                        + (f" | {v['note']}" if v.get("note") else "") + f" | heard: {_heard(heard.get(str(v['id'])))}" for v in voices[:MAX_VOICES])
    who = "\n".join(f"- {c['name']}: tone now {c.get('timbre') or 'unknown'}; looks: {str(c.get('look') or '')[:140]}; how they talk: {str(c.get('voice') or '')[:140]}"
                    + (f"; says lines like: {' / '.join(lines[cast.slug(c['name'])])}" if lines.get(cast.slug(c["name"])) else "") for c in people)
    about = f"Channel '{ch['name']}', {cfg.get('content_type')}, niche: {cfg.get('niche') or '-'}, audience: {cfg.get('audience') or '-'}, tone: {cfg.get('tone') or '-'}"
    out = llm.ask_as("sound", 
        f"You are the voice director (đạo diễn lồng tiếng) of a narrated {lang['name']} YouTube channel. Viewers have complained that the "
        "characters' voices do not sit with the narrator: they sound like different recordings, the wrong age or sex, or too similar to each "
        "other. Cast the whole channel again, carefully. Every voice was HEARD: its measured pitch tells its real sex and age better than its "
        "name (an adult man speaks around 85-150 Hz, an adult woman 165-260 Hz, a child higher; 150-165 Hz is soft or ambiguous).\n"
        "1) Narrator: a warm, clear, steady voice that suits the channel and can carry long stretches; keep the current one unless another "
        "one is clearly better. Its pace: calm for stories read to relax, natural otherwise, brisk only for fast news.\n"
        "2) Each character: a voice of the right sex first (from the pitch), then age (an old person the lowest of that sex, a child the "
        "highest, pitched up a little later by `timbre`), then personality from how they talk. Characters who speak to each other must "
        "sound clearly different (at least 25 Hz apart, or a different sex); none may use the narrator's voice; prefer voices whose pace "
        "is close to the narrator's so the dialogue flows. `timbre` is the character's age and sex as one word.\n"
        "Only ids from the list. `why` and `notes` in the channel's language, short and concrete (what you heard and why it fits); "
        "`notes` may say what is missing from the list (for example: no real old male voice).",
        f"{about}\nCURRENT NARRATOR VOICE: {narrator or 'the engine default'} ({_heard(heard.get(narrator)) if narrator else 'not heard'})\n\nVOICES:\n{listing}\n\nCHARACTERS:\n{who}",
        DIRECT_SCHEMA, role="writer", max_tokens=6000,
    )
    ids = {str(v["id"]): v for v in voices}
    nar = out.get("narrator") or {}
    nv = str(nar.get("voice_id") or "") if str(nar.get("voice_id") or "") in ids else narrator
    names = {c["name"]: c for c in people}
    chars = []
    for x in out.get("characters") or []:
        if not isinstance(x, dict) or x.get("name") not in names or str(x.get("voice_id")) not in ids or str(x.get("voice_id")) == nv:
            continue
        vid = str(x["voice_id"])
        f = (heard.get(vid) or {}).get("pitch") or 0
        tone = x.get("timbre") or names[x["name"]].get("timbre") or ""
        if f and (("woman" in tone and f < 150) or (tone.endswith("man") and "woman" not in tone and f > 175)):
            log(f"Bỏ đề xuất cho {x['name']}: giọng {ids[vid]['name']} nghe ra {f} Hz, không hợp giới tính.")
            continue  # the AI picked against what was heard: a woman's part in a man's voice, or the other way round
        chars.append({"name": x["name"], "slug": cast.slug(x["name"]), "voice": vid, "voice_name": ids[vid]["name"], "heard": _heard(heard.get(vid)),
                      "timbre": x.get("timbre") or "", "why": str(x.get("why") or "")[:300],
                      "now": str(names[x["name"]].get("tts_voice") or "") if not names[x["name"]].get("voice_auto") else ""})
    return {"narrator": {"voice": nv, "name": ids.get(nv, {}).get("name", nv), "heard": _heard(heard.get(nv)), "pace": nar.get("pace") or tts.pace_name(cfg),
                         "why": str(nar.get("why") or "")[:300], "now": narrator, "now_pace": tts.pace_name(cfg)},
            "characters": chars, "notes": str(out.get("notes") or "")[:600]}


def apply(cid: int, body: dict) -> None:
    """Keep what the owner accepted: the characters' voices and tones, and the narrator's voice and pace."""
    ch = db.get_channel(cid)
    if not ch:
        raise KeyError("Không có kênh này")
    items = cast.load(cid)
    by = {cast.slug(c["name"]): c for c in items}
    for x in body.get("characters") or []:
        c = by.get(cast.slug(str(x.get("name") or "")))
        if not c:
            continue
        c.update(tts_voice=str(x.get("voice") or ""), voice_auto=False, voice_shift=[], voice_name=str(x.get("voice_name") or ""))
        if x.get("timbre") in jobs.script.TIMBRES:
            c["timbre"] = x["timbre"]
    cast.save(cid, items)
    nar = body.get("narrator") or {}
    if nar:
        cfg = dict(ch["config"])
        if nar.get("voice"):
            cfg["tts_voice"] = str(nar["voice"])
        if nar.get("pace") in tts.PACES:
            cfg["voice_pace"] = nar["pace"]
        db.save_channel(cid, ch["name"], cfg)
