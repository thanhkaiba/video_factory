"""Find better voices for the channel in OPEN speech collections, and give them to Fish as reference voices.

Only collections whose licence allows reuse (checked on Hugging Face at the time of the search, gated ones left out)
are searched; a recording of anyone else - a famous reader, a YouTuber, an actor - is never fetched: copying a real
person's voice needs their consent. Each voice kept is written down with its source and licence (data/voice_library.json)
so the channel can credit it (CC BY asks for the source to be named).

The search: a few recordings from each collection (with their labels: sex, age, dialect, topic where the collection
has them), each heard here (pitch, pace, loudness, how much hiss in the pauses), then the AI picks, for the narrator and
for each character, the recording that fits best and sounds cleanest. Fish copies a voice from one clean clip.
"""
from __future__ import annotations

import json
import random
import re
import time
from pathlib import Path

from . import cast, config, db, http, jobs, languages, llm, proc, voicecast
from .pipeline import tts
from .proc import media_duration, run

LIBRARY = config.DATA / "voice_library.json"
ALLOWED = {"cc0-1.0", "cc-by-4.0", "cc-by-sa-4.0", "apache-2.0", "mit", "pddl", "odc-by"}
# Open collections of recorded speech, per language: (Hugging Face dataset, what it is). Their licence is checked again
# at search time; one that is no longer open, or that became gated, is skipped.
SOURCES = {
    "vi": [("doof-ferb/LSVSC", "giọng đọc có nhãn giới tính, tuổi, vùng miền"), ("doof-ferb/infore2_audiobooks", "sách nói"),
           ("doof-ferb/vais1000", "giọng đọc phát thanh"), ("doof-ferb/infore1_25hours", "giọng đọc một người")],
}
HF = "https://datasets-server.huggingface.co"


def _licence(dataset: str) -> str:
    """The dataset's licence when it is open and not gated, else ""."""
    try:
        d = json.loads(http.request(f"https://huggingface.co/api/datasets/{dataset}", timeout=20))
    except Exception:  # noqa: BLE001
        return ""
    lic = str((d.get("cardData") or {}).get("license") or "").lower()
    return lic if lic in ALLOWED and not d.get("gated") else ""


def _rows(dataset: str, n: int) -> list[dict]:
    """n recordings from random places in the collection: {audio url, text, labels}."""
    try:
        info = json.loads(http.request(f"{HF}/splits?dataset={dataset}", timeout=20))
        sp = next(x for x in info.get("splits") or [] if x.get("split") == "train")
        first = json.loads(http.request(f"{HF}/rows?dataset={dataset}&config={sp['config']}&split=train&offset=0&length=1", timeout=30))
        total = int(first.get("num_rows_total") or 0)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for off in random.sample(range(max(1, total - 10)), k=min(3, max(1, total // 10))):
        try:
            got = json.loads(http.request(f"{HF}/rows?dataset={dataset}&config={sp['config']}&split=train&offset={off}&length={max(1, n // 3)}", timeout=40))
        except Exception:  # noqa: BLE001
            continue
        for r in got.get("rows") or []:
            row = r.get("row") or {}
            audio = row.get("audio")
            src = audio[0].get("src") if isinstance(audio, list) and audio else audio.get("src") if isinstance(audio, dict) else ""
            if src:
                out.append({"url": src, "text": str(row.get("transcription") or row.get("text") or row.get("sentence") or ""),
                            "labels": {k: str(row[k]) for k in ("gender", "age", "dialect", "emotion", "topic", "speaker_id") if row.get(k)},
                            "dataset": dataset, "row": r.get("row_idx", off)})
    return out[:n]


def _hiss(ff: str, wav: Path) -> float:
    """Background noise in dB: the loudness of the quietest tenth of the clip's 50 ms frames (between words and breaths).
    Lower is cleaner: about -60 is a studio, -40 a room with a fan."""
    import math
    import struct
    import wave as _wave

    tmp = wav.with_suffix(".16k.wav")
    run([ff, "-y", "-v", "error", "-i", str(wav), "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(tmp)])
    with _wave.open(str(tmp), "rb") as w:
        raw = w.readframes(w.getnframes())
    tmp.unlink(missing_ok=True)
    x = struct.unpack(f"<{len(raw) // 2}h", raw)
    n = 800
    levels = sorted(20 * math.log10(max(1e-9, math.sqrt(sum(v * v for v in x[i:i + n]) / n) / 32768)) for i in range(0, len(x) - n, n))
    return round(levels[len(levels) // 10], 1) if levels else 0.0


def scout(cfg: dict, per_source: int = 12, log=print) -> list[dict]:
    """Recordings from the open collections for this language, each heard: [{id, url, text, labels, dataset, licence,
    pitch, rate, db, hiss, seconds, wav}]. Clips that are too short, too long or noisy are dropped."""
    lang = str(cfg.get("language") or "vi")
    sources = SOURCES.get(lang) or []
    if not sources:
        raise ValueError("Chưa có kho giọng mở nào cho ngôn ngữ này.")
    ff = config.find_tool("ffmpeg")
    folder = config.DATA / "voice_scout"
    folder.mkdir(parents=True, exist_ok=True)
    found = []
    for dataset, what in sources:
        lic = _licence(dataset)
        if not lic:
            log(f"Bỏ qua {dataset}: giấy phép không cho dùng lại hoặc phải xin quyền.")
            continue
        rows = _rows(dataset, per_source)
        log(f"Đang nghe {len(rows)} giọng từ kho {dataset} ({what}, {lic})...")
        for k, r in enumerate(rows):
            wav = folder / f"{dataset.replace('/', '_')}_{r['row']}.wav"
            try:
                raw = wav.with_suffix(".src")
                raw.write_bytes(http.request(r["url"], timeout=60))
                run([ff, "-y", "-v", "error", "-i", str(raw), "-ac", "1", "-ar", "44100", "-c:a", "pcm_s16le", str(wav)])
                raw.unlink(missing_ok=True)
                secs = media_duration(wav)
                if not 4 <= secs <= 20:
                    wav.unlink(missing_ok=True)
                    continue
                hiss = _hiss(ff, wav)
                if hiss > -38:
                    wav.unlink(missing_ok=True)
                    continue  # too much noise to copy cleanly
                found.append({**r, "id": f"{dataset.split('/')[-1]}-{r['row']}", "licence": lic, "pitch": voicecast._pitch(wav),
                              "rate": round(len(r["text"].split()) / secs, 2) if r["text"] else 0, "db": voicecast._mean_db(wav),
                              "hiss": round(hiss, 1), "seconds": round(secs, 1), "wav": str(wav)})
            except Exception:  # noqa: BLE001 - one bad file does not stop the search
                wav.unlink(missing_ok=True)
    return found


PICK_SCHEMA = {
    "type": "object",
    "properties": {"picks": {"type": "array", "items": {"type": "object", "properties": {
        "role": {"type": "string"}, "clip_id": {"type": "string"}, "voice_name": {"type": "string"}, "why": {"type": "string"},
    }, "required": ["role", "clip_id", "voice_name", "why"], "additionalProperties": False}}, "notes": {"type": "string"}},
    "required": ["picks", "notes"], "additionalProperties": False,
}


def find(cid: int, log=print) -> dict:
    """Search the open collections and add the best voices to Fish: {added: [{voice, role, why, source, licence}], notes}."""
    ch = db.get_channel(cid)
    if not ch:
        raise KeyError("Không có kênh này")
    cfg = ch["config"]
    if tts.engine_for(cfg) != "fish":
        raise ValueError("Tìm giọng trên kho mở chỉ dùng được với engine Fish (Fish chép giọng từ một đoạn ghi âm mẫu). Đổi engine của kênh sang Fish ở Thiết lập kênh.")
    clips = scout(cfg, log=log)
    if not clips:
        raise ValueError("Chưa tìm được đoạn ghi âm nào đủ sạch trong các kho mở. Thử lại sau ít phút.")
    people = cast.load(cid)
    roles = ["narrator"] + [c["name"] for c in people]
    who = "\n".join(f"- {c['name']}: {c.get('timbre') or 'unknown'}; {str(c.get('look') or '')[:120]}; talks: {str(c.get('voice') or '')[:120]}" for c in people)
    listing = "\n".join(f"- {c['id']}: {voicecast._heard(c)}, noise {c['hiss']} dB, {c['seconds']}s" + (f", labels {json.dumps(c['labels'], ensure_ascii=False)}" if c["labels"] else "")
                        + f", says: \"{c['text'][:80]}\"" for c in clips)
    lang = languages.get(cfg["language"])
    out = llm.ask_as("sound", 
        f"You are the voice director of a narrated {lang['name']} YouTube channel, choosing new voices from open speech recordings to "
        "be cloned. For the narrator and for each character pick the ONE recording that fits best: right sex (the measured pitch decides: "
        "men about 85-150 Hz, women 165-260 Hz) and age, then the cleanest (noise lowest, -55 dB or below is excellent), a steady and "
        "pleasant read, a pace close to an audiobook. The narrator needs the warmest, clearest voice of all. Prefer the standard accent "
        "the channel's audience expects unless a character needs another. Each recording at most once; skip a role when nothing fits "
        "(do not force a man's voice on a woman). `voice_name`: a short friendly name for the new voice in the channel's language "
        "(e.g. 'Giọng kể ấm nữ Bắc'). `why` and `notes` in the channel's language.",
        f"Channel '{ch['name']}', {cfg.get('content_type')}, niche {cfg.get('niche') or '-'}.\nROLES: {', '.join(roles)}\nCHARACTERS:\n{who or '- none'}\n\nRECORDINGS:\n{listing}",
        PICK_SCHEMA, role="writer", max_tokens=4000,
    )
    by = {c["id"]: c for c in clips}
    try:
        lib = json.loads(LIBRARY.read_text(encoding="utf-8")) if LIBRARY.exists() else {}
    except (OSError, ValueError):
        lib = {}
    from .setup import fish

    fish.ensure(log=log)
    added, used = [], set()
    for p in out.get("picks") or []:
        c = by.get(str(p.get("clip_id")))
        if not c or c["id"] in used:
            continue
        used.add(c["id"])
        vid = "lib-" + re.sub(r"[^\w-]", "-", str(p.get("voice_name") or c["id"]).strip().lower())[:40].strip("-") or f"lib-{c['id']}"
        try:
            tts.fish_add_voice(vid, Path(c["wav"]), c["text"])
        except Exception as e:  # noqa: BLE001
            log(f"Fish chưa nhận giọng {vid}: {e}")
            continue
        lib[vid] = {"source": f"https://huggingface.co/datasets/{c['dataset']}", "dataset": c["dataset"], "row": c["row"], "licence": c["licence"],
                    "labels": c["labels"], "pitch": c["pitch"], "added": int(time.time()), "role": p.get("role"), "channel": cid}
        added.append({"voice": vid, "role": p.get("role"), "why": str(p.get("why") or "")[:300], "heard": voicecast._heard(c),
                      "source": c["dataset"], "licence": c["licence"]})
    LIBRARY.write_text(json.dumps(lib, ensure_ascii=False, indent=1), encoding="utf-8")
    for c in clips:
        if c["id"] not in used:
            Path(c["wav"]).unlink(missing_ok=True)
    tts._catalog.clear()  # the engine's catalog is read again, with the new voices
    log(f"Đã thêm {len(added)} giọng mới vào Fish.")
    return {"added": added, "notes": str(out.get("notes") or "")[:600]}


def credits() -> list[dict]:
    """The voices taken from open collections, with their source and licence: for the channel to name them."""
    try:
        lib = json.loads(LIBRARY.read_text(encoding="utf-8")) if LIBRARY.exists() else {}
    except (OSError, ValueError):
        return []
    return [{"voice": k, **v} for k, v in lib.items()]
