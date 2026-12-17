"""Audio-story channels (Đèn Dầu Kể Chuyện, 2026-12-13): a story someone reads in another language (an mp3, with the
link of the original post) told again in the channel's language over a calm picture.

The owner gives the mp3 and the link; everything else is the app's (owner: "tôi import mp3 và link video douyin gốc là
được, hệ thống có AI tự sinh nền và dịch truyện, whisper dịch audio"):

    source.mp3 -> speech recognition (faster-whisper, the vietsub engine) -> the AI translates the WHOLE story as
    prose to be read aloud (mishearings mended from the context, names kept), with its title, description and the
    words for a picture -> a background for this story (the channel's picture repainted on Flow, free) -> the voice
    (ElevenLabs, with the time of every character) -> a 20 s seamless loop (snow behind the window, the lamp's glow
    breathing) under the narration, each sentence written on the dark half -> final.mp4 (+ teaser_src.mp4, the same
    without words, for the Short), subs.json, thumbnail.jpg.

Publishing and the Short are the app's own steps (jobs.publish, short_step): the channel sets auto_publish.
"""
from __future__ import annotations

import base64
import json
import zlib
import math
import random
import re
import shutil
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

from .. import config, llm

W, H, FPS, LOOP = 1920, 1080, 25, 20
GAP = 0.7                      # seconds between two paragraphs of the reading
BREATH = 0.3                   # and between two parts of one paragraph
# characters read in one ElevenLabs request: short, whole sentences (the owner, 2026-12-13: long requests made Flash
# slip on the tones - "tuyết" read "tuyệt", "mất" read "mật" - while a sentence on its own came out right)
PART_CHARS = 250
DEFAULT_VOICE = "650OdfTU3yEYxJJsEO0f"   # "Minh An - Warm & Soothing Storyteller" (Voice Library), close to the source's voice
DEFAULT_MODEL = "eleven_flash_v2_5"
MUSIC_LUFS = -35.0             # the channel's lullaby under the voice (read at -20): soft, there all along
# the light and framing of each story's picture, one picked at random per video (owner 2026-12-14: "random ảnh nền cho
# video các tập" - every story its own picture, not the same window again)
LOOKS = (
    "seen from inside a dark room through an open wooden window, an oil lamp glowing on the sill at the lower left",
    "a wide quiet landscape under a deep night sky full of stars, one small warm light far away",
    "a cosy corner of an old room at night, a candle on a small table at the lower left",
    "under a full moon behind thin clouds, its silver light on everything",
    "in gentle rain at night, a paper lantern glowing at the lower left",
    "in softly falling snow at night, a lantern glowing at the lower left",
    "at the blue hour just after dusk, the first stars coming out",
    "by a still lake at night, the moon and a few stars reflected in the water",
)
# where things are on the channel's picture, as fractions of it (its window panes, the lamp's flame): the repainted
# background keeps the same layout, so the snow and the glow fall in the same places
PANES = [(0.066, 0.0, 0.190, 0.296), (0.206, 0.0, 0.310, 0.318), (0.068, 0.348, 0.194, 0.783), (0.211, 0.362, 0.322, 0.766)]
FLAME = (0.136, 0.701)
TEXT_BOX = (1000, 150)          # the subtitles' left and right margins: they sit on the dark right half


class AudioStoryError(RuntimeError):
    pass


def brand_dir(cid: int) -> Path:
    return config.DATA / "channels" / str(cid)


def base_picture(cid: int) -> Path | None:
    """The channel's own picture every story's background is repainted from."""
    for name in ("background.png", "background.jpg", "banner_clean.png", "banner.jpg"):
        p = brand_dir(cid) / name
        if p.exists():
            return p
    return None


# ------------------------------------------------------------------------------------------------ 1. speech -> text
def transcribe(audio: Path, lang: str, work: Path, model: str, tick=lambda n: None) -> list[dict]:
    """[{start, end, text}] of the story in its own language (the vietsub engine; it falls back to the CPU itself)."""
    from . import vietsub
    from ..proc import run

    wav = work / "speech.wav"
    run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(audio), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)])
    try:
        got = vietsub._worker({"mode": "transcribe", "audio": str(wav), "lang": lang or "", "model": model, "models": ""}, work, tick)
    finally:
        wav.unlink(missing_ok=True)
    segs = [s for s in got.get("segments") or [] if str(s.get("text") or "").strip()]
    if not segs:
        raise AudioStoryError("Không nghe được lời nào trong file âm thanh.")
    return segs


# ------------------------------------------------------------------------------------------------ 2. the translation
STORY_SCHEMA = {
    "type": "object",
    "properties": {"paragraphs": {"type": "array", "items": {"type": "string"}}},
    "required": ["paragraphs"], "additionalProperties": False,
}
META_SCHEMA = {
    "type": "object",
    "properties": {
        "story_title": {"type": "string"}, "title": {"type": "string"}, "description": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}}, "hashtags": {"type": "array", "items": {"type": "string"}},
        "thumbnail_lines": {"type": "array", "items": {"type": "string"}}, "scene": {"type": "string"},
    },
    "required": ["story_title", "title", "description", "tags", "hashtags", "thumbnail_lines", "scene"], "additionalProperties": False,
}


def _grams(segments: list[dict], k: int = 6) -> set[str]:
    """The story's words as overlapping k-character pieces, letters only (Whisper puts commas and spaces differently
    each time it hears the same story)."""
    t = re.sub(r"[\W_]+", "", "".join(str(s.get("text") or "") for s in segments)).lower()
    return {t[i:i + k] for i in range(max(0, len(t) - k + 1))}


def same_story(segments: list[dict], others: dict[int, list[dict]], share: float = 0.35) -> tuple[int, float] | None:
    """The video an earlier one already told this story in (owner 2026-12-16: "không được trùng với truyện đã đăng"):
    the same story under another Douyin link, a story inside an earlier compilation, or a compilation holding an earlier
    story. (video id, how much of the shorter one is shared) or None."""
    mine = _grams(segments)
    if len(mine) < 50:
        return None
    best = None
    for vid, segs in others.items():
        theirs = _grams(segs)
        if len(theirs) < 50:
            continue
        got = len(mine & theirs) / min(len(mine), len(theirs))
        if got >= share and (best is None or got > best[1]):
            best = (vid, got)
    return best


def _blocks(segments: list[dict], size: int = 2600) -> list[str]:
    out, cur = [], ""
    for s in segments:
        t = str(s["text"]).strip()
        if cur and len(cur) + len(t) > size:
            out.append(cur)
            cur = ""
        cur += t + " "
    return out + ([cur] if cur.strip() else [])


def translate(segments: list[dict], ch: dict, lang_name: str, log=print) -> list[str]:
    """The whole story in the channel's language, as paragraphs to be read aloud."""
    name = ch["name"]
    system = (
        f"You translate a bedtime story, read aloud in another language, into natural, warm, native {lang_name} for the "
        f"channel \"{name}\", whose narrator will READ your text aloud to listeners falling asleep. The text comes from "
        "speech recognition: words are often misheard (a name heard as a common word, sound-alike characters, broken "
        "punctuation) - use the story around them to give what was really said; never add events, never drop any. "
        f"Write people's names the way {lang_name} readers know them (Chinese names in Sino-Vietnamese, e.g. 陈墨 -> "
        "Trần Mặc), and keep each name the same all through. Book, film and song titles in their known translation, or "
        "translated plainly. Spoken prose: short, calm sentences; dialogue in quotation marks, its speaker clear. Numbers "
        "as words. Paragraphs of 2-6 sentences, a new one at each change of scene or speaker. "
        "Keep the reader's own opening and closing words (\"tonight's bedtime story is...\", \"good night\") in the "
        f"translation, and end the very LAST part with the channel's few words: thanks for listening to {name}, "
        "subscribe for a story every night, sleep well."
    )
    blocks = _blocks(segments)
    paras: list[str] = []
    with llm.channel(ch["config"]):
        for k, block in enumerate(blocks):
            before = "\n\n".join(paras[-3:])
            where = "the WHOLE story" if len(blocks) == 1 else f"part {k + 1} of {len(blocks)}" + (" (the LAST part)" if k == len(blocks) - 1 else "")
            got = llm.ask(system, (f"Already translated, just before this part (for the names and the flow; do not repeat it):\n{before}\n\n" if before else "")
                          + f"TRANSLATE {where}:\n{block}", STORY_SCHEMA, max_tokens=24000)
            new = [re.sub(r"\s+", " ", str(p)).strip() for p in got.get("paragraphs") or [] if str(p).strip()]
            if not new:
                raise AudioStoryError(f"AI chưa dịch được phần {k + 1}/{len(blocks)} của truyện.")
            paras += new
            log(f"Dịch xong phần {k + 1}/{len(blocks)} ({sum(len(p) for p in new)} ký tự).")
    return paras


def write_meta(paras: list[str], source: dict, ch: dict, lang_name: str) -> dict:
    """Title, description, tags, the thumbnail's words and the picture for this story."""
    cfg = ch["config"]
    system = (
        f"You package a bedtime-story video for the YouTube channel \"{ch['name']}\" ({cfg.get('niche') or ''}). All text in "
        f"{lang_name}, except `scene`. The channel's titles follow the original account's style: a soft, personal "
        "bedtime line first, then the story's name, e.g. \"Câu chuyện trước giờ ngủ hôm nay hơi dài 🌙 Trận tuyết đầu mùa "
        "ở quán cà phê Đèn Đêm\" (one moon or star emoji at most, under 95 characters, no clickbait, no capitals for "
        "emphasis). `story_title`: the story's own name. `description`: 2-3 short paragraphs - a warm line to the "
        "listener, what the story is about without its ending, the channel in one line, and that the story is "
        "translated and retold from Chinese. `tags`: 10-15 search phrases. `hashtags`: 4-6. `thumbnail_lines`: the story's "
        "name in 2-3 short lines for the thumbnail. `scene`: in ENGLISH, one or two sentences for a calm place at night "
        "that belongs to THIS story (its setting, season, weather, one or two of its objects) - sleepy, no people, no "
        "text."
    )
    text = "\n\n".join(paras)
    with llm.channel(cfg):
        got = llm.ask(system, (f"The original post's caption: {source.get('caption')}\n\n" if source.get("caption") else "")
                      + f"THE STORY:\n{text[:24000]}", META_SCHEMA, max_tokens=4000)
    got["title"] = str(got.get("title") or got.get("story_title") or "")[:100]
    return got


# ------------------------------------------------------------------------------------------------ 3. the background
def background(cid: int, cfg: dict, scene: str, out: Path, log=print, seed: int = 0) -> Path:
    """This story's own picture (background.png), drawn on Flow (free Edit) in the channel picture's style with a light
    and framing picked at random (LOOKS); the channel's picture as it is when Flow cannot draw it. background.json
    says which: "free" (any composition) or "window" (the channel's window, whose panes and lamp make_loop knows)."""
    from PIL import Image

    base = base_picture(cid)
    if base is None:
        raise AudioStoryError("Kênh chưa có ảnh nền (data/channels/<id>/background.png).")
    mode = "window"
    if scene.strip() and cfg.get("flow_url"):
        from .. import flowdraw, picfix

        look = random.Random(seed).choice(LOOKS)
        words = ("Paint a NEW picture in exactly the soft watercolour style, brushwork, colours and darkness of this "
                 "reference - but a different place and composition: do not copy its window, sill or lamp. "
                 f"The place: {scene.strip()} Framing and light: {look}. Calm, dim and sleepy, a few small warm lights "
                 "against deep blue night. Keep the WHOLE right half of the picture dark, plain and empty (night sky, "
                 "a dark wall or deep shadow, nothing in it); every detail in the left half. No people, no text, no "
                 "letters, no frame.")
        try:
            raw = out.with_name("background_flow.png")
            flowdraw.draw(cid, cfg, words, 2720, 1530, raw, refs=[base], log=log)
            picfix.unmark(raw, out, (2720, 1530))
            mode = "free"
        except Exception as e:  # noqa: BLE001 - the channel's own picture is always there
            log(f"Flow chưa vẽ được nền cho truyện này ({str(e)[:160]}); dùng ảnh nền của kênh.")
    if mode == "window":
        Image.open(base).convert("RGB").save(out)
    out.with_suffix(".json").write_text(json.dumps({"mode": mode}), encoding="utf-8")
    return out


def music_file(cid: int) -> Path | None:
    """The channel's lullaby (data/channels/<id>/music.mp3|wav|m4a), played softly under every story; None: no music."""
    folder = config.DATA / "channels" / str(cid)
    return next((folder / f"music{x}" for x in (".mp3", ".wav", ".m4a") if (folder / f"music{x}").exists()), None)


# ------------------------------------------------------------------------------------------------ 4. the voice
def _eleven_key() -> str:
    from .. import providers
    from . import tts

    p = tts._provider("elevenlabs_v4") or tts._provider("elevenlabs_v3") or tts._provider("elevenlabs_flash")
    key = providers.key_for(p) if p else ""
    if not key:
        raise AudioStoryError("Chưa có khoá ElevenLabs (Hệ thống > Nhà cung cấp).")
    return key


def credits_left(key: str) -> int:
    r = urllib.request.urlopen(urllib.request.Request("https://api.elevenlabs.io/v1/user/subscription", headers={"xi-api-key": key}), timeout=40)
    s = json.loads(r.read())
    return int(s.get("character_limit") or 0) - int(s.get("character_count") or 0)


# Eleven v3/v4 read the tones right in long requests, and each new request may sound like another reader: the whole
# story goes in as few requests as the model takes (v3 5,000 characters a request, v4 100,000)
V3_PART_CHARS = 4500
V4_PART_CHARS = 60000


def parts_of(paras: list[str], v3: bool | int = False) -> list[tuple[str, float]]:
    """(text, pause after it) of each request: whole sentences of one paragraph, at most PART_CHARS together (a longer
    sentence alone), the paragraph's last part followed by the longer pause.
    v3: whole paragraphs, joined up to V3_PART_CHARS (a blank line between them, where v3 pauses by itself): the owner
    heard "two readers" when every short request was read anew (Đèn Dầu #111, 2026-12-16). Flash keeps short requests:
    it slipped on tones in long ones (2026-12-13)."""
    if v3:
        limit = v3 if isinstance(v3, int) and not isinstance(v3, bool) else V3_PART_CHARS
        out, cur = [], ""
        for p in (x.strip() for x in paras if x and x.strip()):
            if cur and len(cur) + 2 + len(p) > limit:
                out.append((cur, GAP))
                cur = ""
            cur = f"{cur}\n\n{p}" if cur else p
        if cur:
            out.append((cur, GAP))
        return out
    out: list[tuple[str, float]] = []
    for p in paras:
        cur = ""
        for m in SENTENCE.finditer(p):
            sent = m.group().strip()
            if not sent:
                continue
            if cur and len(cur) + 1 + len(sent) > PART_CHARS:
                out.append((cur, BREATH))
                cur = ""
            cur = f"{cur} {sent}".strip()
        if cur:
            out.append((cur, GAP))
    return out


def voice(paras: list[str], cfg: dict, folder: Path, log=print, tick=lambda f: None) -> list[Path]:
    """Every part read (NN.wav, 24 kHz mono) with the time of each character (NN.json). Parts already read are kept."""
    key = _eleven_key()
    model = str(cfg.get("audiostory_model") or DEFAULT_MODEL)
    vid = str(cfg.get("tts_voice") or DEFAULT_VOICE)
    v3 = model.startswith("eleven_v3")
    long = V4_PART_CHARS if model.startswith("eleven_v4") else V3_PART_CHARS if v3 else False
    parts = parts_of(paras, long)
    seed = zlib.crc32(str(folder.parent.name).encode()) % 4294967295   # one seed for the whole story: the same reading voice
    folder.mkdir(parents=True, exist_ok=True)
    todo = [k for k in range(len(parts)) if not (folder / f"{k:03d}.json").exists()]
    if todo:
        need = sum(len(parts[k][0]) for k in todo)
        # measured on the owner's plan (2026-12-13, from the balance before and after): Flash about 0.17 credit a
        # character, v4 more; a margin over that, so a story is never refused while the credits would do
        need = int(need * (0.25 if "flash" in model or "turbo" in model else 1.0))
        left = credits_left(key)
        if left < need:
            raise AudioStoryError(f"ElevenLabs còn {left} credit, cần khoảng {need} để đọc truyện này.")
        log(f"Đọc {len(todo)} phần bằng ElevenLabs ({model}), còn {left} credit, cần khoảng {need}.")
    for n, k in enumerate(todo):
        text, pause = parts[k]
        body = {"text": text, "model_id": model, "language_code": cfg.get("language") or "vi", "seed": seed,
                # v3 knows three stabilities (0 creative, 0.5 natural, 1 robust): robust keeps one even narrator
                "voice_settings": {"stability": 1.0 if v3 else 0.6, "similarity_boost": 0.8, "speed": float(cfg.get("audiostory_speed") or 0.9)}}
        req = urllib.request.Request(f"https://api.elevenlabs.io/v1/text-to-speech/{vid}/with-timestamps?output_format=pcm_24000",
                                     json.dumps(body, ensure_ascii=False).encode("utf-8"), {"xi-api-key": key, "Content-Type": "application/json"})
        try:
            d = json.loads(urllib.request.urlopen(req, timeout=900 if long else 300).read())
        except urllib.error.HTTPError as e:
            raise AudioStoryError(f"ElevenLabs từ chối phần {k + 1}: {e.read()[:300].decode('utf-8', 'replace')}") from e
        pcm = base64.b64decode(d["audio_base64"])
        subprocess.run([config.find_tool("ffmpeg"), "-v", "error", "-y", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "-", str(folder / f"{k:03d}.wav")],
                       input=pcm, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        (folder / f"{k:03d}.json").write_text(json.dumps({"text": text, "pause": pause, "alignment": d.get("alignment")}, ensure_ascii=False), encoding="utf-8")
        tick((n + 1) / len(todo))
    return [folder / f"{k:03d}.wav" for k in range(len(parts))]


# ------------------------------------------------------------------------------------------------ 5. the video
def _seconds(p: Path) -> float:
    r = subprocess.run([config.find_tool("ffprobe") or "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return float(r.stdout.strip() or 0)


SENTENCE = re.compile(r'[^.?!…\n]+[.?!…]*["”]?')


def sentences(folder: Path) -> tuple[list[list], float, list[tuple[Path, float]]]:
    """[[start, end, sentence]] over the whole reading, its length (each part followed by its pause) and the parts'
    (file, pause after it)."""
    subs, t0, wavs = [], 0.0, []
    for p in sorted(folder.glob("[0-9][0-9]*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        al = d.get("alignment") or {}
        chars, st, en = al.get("characters") or [], al.get("character_start_times_seconds") or [], al.get("character_end_times_seconds") or []
        text = "".join(chars)
        for m in SENTENCE.finditer(text):
            raw = m.group()
            s = raw.strip().strip('"“”').strip()
            if len(re.sub(r"\W", "", s)) < 2:
                continue
            a = m.start() + (len(raw) - len(raw.lstrip()))
            b = m.end() - 1
            subs.append([round(t0 + st[a], 3), round(t0 + en[b], 3), s])
        wav = p.with_suffix(".wav")
        pause = float(d.get("pause", GAP))
        wavs.append((wav, pause))
        t0 += _seconds(wav) + pause
    return subs, t0, wavs


def _ts(x: float) -> str:
    return f"{int(x // 3600)}:{int(x % 3600 // 60):02d}:{x % 60:05.2f}"


def write_ass(subs: list[list], out: Path, font: str = "Palatino Linotype") -> None:
    rows = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0", "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            f"Style: S,{font},50,&H00DCE8F2,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0.5,0,1,0,2,5,{TEXT_BOX[0]},{TEXT_BOX[1]},0,1", "",
            "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for i, (a, b, s) in enumerate(subs):
        nxt = subs[i + 1][0] if i + 1 < len(subs) else b + 1.5
        end = nxt - 0.05 if nxt - b < 1.2 else b + 0.6   # a sentence stays until the next one, unless a long pause comes
        rows.append(f"Dialogue: 0,{_ts(max(0.0, a - 0.15))},{_ts(end)},S,,0,0,0,,{{\\fad(250,250)}}{s.replace(chr(10), ' ')}")
    out.write_text("\n".join(rows), encoding="utf-8-sig")


def _loop_free(img0, frames: Path, seed: int) -> None:
    """A picture of any composition: a slow breathing push-in and a few warm motes drifting on the left, every
    movement a whole number of turns in LOOP seconds so the loop joins seamlessly."""
    from PIL import Image, ImageDraw, ImageFilter

    rnd = random.Random(seed)
    motes = [(rnd.uniform(0.04, 0.5) * W, rnd.uniform(0.1, 0.92) * H, rnd.uniform(1.2, 2.6), rnd.uniform(12, 40), rnd.uniform(8, 30),
              rnd.choice([1, 1, 2]), rnd.uniform(0, 6.28), rnd.randint(60, 150)) for _ in range(36)]
    warm = Image.new("RGB", (W, H), (255, 214, 150))
    for k in range(LOOP * FPS):
        t = k / FPS
        z = 1.035 + 0.02 * math.sin(2 * math.pi * t / LOOP)          # 1.015 .. 1.055
        cx, cy = W * 0.42, H * 0.5                                    # towards the picture's details, on the left
        img = img0.transform((W, H), Image.AFFINE, (1 / z, 0, cx - cx / z, 0, 1 / z, cy - cy / z), resample=Image.BICUBIC)
        m = Image.new("L", (W, H), 0)
        dm = ImageDraw.Draw(m)
        for x0, y0, r, ax, ay, n, ph, a in motes:
            w = 2 * math.pi * n * t / LOOP + ph
            x, y = x0 + ax * math.sin(w), y0 + ay * math.cos(w)
            dm.ellipse((x - r, y - r, x + r, y + r), fill=int(a * (0.6 + 0.4 * math.sin(2 * w + ph))))
        img = Image.composite(warm, img, m.filter(ImageFilter.GaussianBlur(1.4)))
        img.save(frames / f"{k:04d}.png")


def make_loop(bg: Path, out: Path, frames: Path, seed: int = 7) -> None:
    """LOOP seconds that join seamlessly. The channel's window (background.json "window", or none): snow falling behind
    the panes (each flake goes round a whole number of times), the lamp's glow breathing gently. Any other picture:
    _loop_free."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    info = bg.with_suffix(".json")
    mode = json.loads(info.read_text(encoding="utf-8")).get("mode") if info.exists() else "window"
    img0 = Image.open(bg).convert("RGB").resize((W, H), Image.LANCZOS)
    if mode != "window":
        shutil.rmtree(frames, ignore_errors=True)
        frames.mkdir(parents=True)
        _loop_free(img0, frames, seed)
        subprocess.run([config.find_tool("ffmpeg"), "-v", "error", "-y", "-framerate", str(FPS), "-i", str(frames / "%04d.png"), "-c:v", "libx264",
                        "-preset", "slow", "-crf", "20", "-pix_fmt", "yuv420p", "-g", str(FPS * 2), str(out)],
                       check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        shutil.rmtree(frames, ignore_errors=True)
        return
    pm = Image.new("L", (W, H), 0)
    dm = ImageDraw.Draw(pm)
    for x0, y0, x1, y1 in PANES:
        dm.rectangle((x0 * W, y0 * H, x1 * W, y1 * H), fill=255)
    pm = pm.filter(ImageFilter.GaussianBlur(3))
    top = max(y1 for _, _, _, y1 in PANES) * H
    left, right = min(p[0] for p in PANES) * W, max(p[2] for p in PANES) * W
    rnd = random.Random(seed)
    flakes = [(rnd.uniform(left, right), rnd.uniform(0, top), rnd.choice([1, 1, 2]), rnd.choice([1, 1, 2]), rnd.uniform(0, 6.28), rnd.randint(110, 220)) for _ in range(140)]
    fx, fy = FLAME[0] * W, FLAME[1] * H
    glow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(glow).ellipse((fx - 230, fy - 260, fx + 230, fy + 200), fill=255)
    glow = glow.filter(ImageFilter.GaussianBlur(70))
    warm = Image.new("RGB", (W, H), (255, 170, 80))
    snowc = Image.new("RGB", (W, H), (225, 232, 245))
    shutil.rmtree(frames, ignore_errors=True)
    frames.mkdir(parents=True)
    for k in range(LOOP * FPS):
        t = k / FPS
        snow = Image.new("L", (W, H), 0)
        ds = ImageDraw.Draw(snow)
        for x0, y0, r, laps, ph, a in flakes:
            y = (y0 + top * laps * t / LOOP) % top
            x = x0 + 6 * math.sin(2 * math.pi * 2 * t / LOOP + ph)
            ds.ellipse((x - r, y - r, x + r, y + r), fill=a)
        snow = ImageChops.multiply(snow.filter(ImageFilter.GaussianBlur(0.6)), pm)
        img = Image.composite(snowc, img0, snow)
        breath = 0.10 + 0.035 * math.sin(2 * math.pi * 5 * t / LOOP) + 0.02 * math.sin(2 * math.pi * 13 * t / LOOP + 1)
        img = Image.composite(warm, img, glow.point(lambda v, b=breath: int(v * b)))
        img.save(frames / f"{k:04d}.png")
    subprocess.run([config.find_tool("ffmpeg"), "-v", "error", "-y", "-framerate", str(FPS), "-i", str(frames / "%04d.png"), "-c:v", "libx264", "-preset", "slow",
                    "-crf", "20", "-pix_fmt", "yuv420p", "-g", str(FPS * 2), str(out)], check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    shutil.rmtree(frames, ignore_errors=True)


def _with_music(proj: Path, music: Path, total: float, ff: str, flags: int) -> Path:
    """mix.wav: the narration with the lullaby looped softly under it (MUSIC_LUFS), faded in and out at each turn of
    the loop so its seam is a breath, not a jump, and at the story's two ends."""
    turn = _seconds(music)
    bed = proj / "_music_turn.wav"
    subprocess.run([ff, "-v", "error", "-y", "-i", str(music), "-af", f"afade=t=in:d=2,afade=t=out:st={max(0.0, turn - 4):.2f}:d=4",
                    "-ar", "48000", "-ac", "2", str(bed)], check=True, creationflags=flags)
    mix = proj / "mix.wav"
    subprocess.run([ff, "-v", "error", "-y", "-i", "narration.wav", "-stream_loop", "-1", "-i", bed.name, "-filter_complex",
                    f"[1:a]atrim=0:{total:.2f},loudnorm=I={MUSIC_LUFS}:TP=-9:LRA=7,afade=t=in:d=3,afade=t=out:st={max(0.0, total - 4):.2f}:d=4[m];"
                    "[0:a][m]amix=inputs=2:duration=first:normalize=0[a]", "-map", "[a]", "-ar", "48000", "-ac", "2", mix.name],
                   check=True, cwd=str(proj), creationflags=flags)
    bed.unlink(missing_ok=True)
    return mix


def render(proj: Path, log=print, music: Path | None = None) -> float:
    """narration.wav, subs.json, subs.ass, final.mp4 and teaser_src.mp4 (no words) from voice/ and background.png;
    with `music` (the channel's lullaby) softly under the voice."""
    ff = config.find_tool("ffmpeg")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subs, total, wavs = sentences(proj / "voice")
    total += 2.5
    gaps = {}
    for pause in sorted({p for _, p in wavs}):
        gaps[pause] = proj / f"_gap{int(pause * 1000)}.wav"
        subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", str(pause), str(gaps[pause])], check=True, creationflags=flags)
    lst = proj / "_concat.txt"
    lst.write_text("".join(f"file '{w.as_posix()}'\nfile '{gaps[p].as_posix()}'\n" for w, p in wavs), encoding="utf-8")
    subprocess.run([ff, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-af", "apad=pad_dur=2.5,loudnorm=I=-20:TP=-2:LRA=9",
                    "-ar", "48000", "-ac", "2", str(proj / "narration.wav")], check=True, creationflags=flags)
    (proj / "subs.json").write_text(json.dumps(subs, ensure_ascii=False), encoding="utf-8")
    write_ass(subs, proj / "subs.ass")
    loop = proj / "loop.mp4"
    if not loop.exists():
        log("Dựng vòng lặp hình 20 giây cho ảnh nền...")
        make_loop(proj / "background.png", loop, proj / "_frames")
    audio = "narration.wav"
    if music and music.exists():
        log(f"Trộn nhạc ru của kênh ({music.name}) nhỏ dưới giọng đọc...")
        audio = _with_music(proj, music, total, ff, flags).name
    log(f"Ghép video {total / 60:.1f} phút, {len(subs)} câu...")
    fade = f"fade=t=in:st=0:d=1.5,fade=t=out:st={total - 2:.2f}:d=2"
    common = ["-t", f"{total:.2f}", "-af", f"afade=t=out:st={total - 2:.2f}:d=2", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart"]
    subprocess.run([ff, "-v", "error", "-y", "-stream_loop", "-1", "-i", "loop.mp4", "-i", audio, "-vf", f"ass=subs.ass,{fade}",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p", "-r", str(FPS), *common, "final.mp4"],
                   check=True, cwd=str(proj), creationflags=flags)
    subprocess.run([ff, "-v", "error", "-y", "-stream_loop", "-1", "-i", "loop.mp4", "-i", audio, "-vf", fade,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", "-r", str(FPS), *common, "teaser_src.mp4"],
                   check=True, cwd=str(proj), creationflags=flags)
    for f in (*gaps.values(), lst):
        f.unlink(missing_ok=True)
    return total


def thumbnail(bg: Path, lines: list[str], out: Path) -> None:
    """The story's picture with its name large on the dark half, in the channel's quiet serif. Measured to fit the
    right half (a long name ran off the edge), on a soft shade with a thin dark edge (cream letters sank into a light
    picture; Antigravity review, 2026-12-17)."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    im = Image.open(bg).convert("RGB").resize((1280, 720), Image.LANCZOS)
    font = next((f for f in ("C:/Windows/Fonts/pala.ttf", str(config.FONTS / "NotoSerif-Regular.ttf")) if Path(f).exists()), None)
    lines = [x.strip() for x in lines if x.strip()][:3] or [""]
    x0, x1 = 640, 1230   # the right half, short of the edge
    d = ImageDraw.Draw(im)
    size = 84
    while True:
        f = ImageFont.truetype(font, size) if font else ImageFont.load_default()
        if max(d.textlength(x, font=f) for x in lines) <= x1 - x0:
            break
        long_ = max(range(len(lines)), key=lambda k: d.textlength(lines[k], font=f))
        words = lines[long_].split()
        if size <= 60 and len(lines) < 3 and len(words) >= 2:   # a long name goes on two lines before it gets small
            cut = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
            lines[long_:long_ + 1] = [" ".join(words[:cut]), " ".join(words[cut:])]
            size = 84
            continue
        if size <= 36:
            break
        size -= 4
    # a soft dark shade over the right half, so the letters read on a bright picture too
    shade = Image.new("L", (256, 1), 0)
    shade.putdata([int(150 * (x / 255) ** 1.4) for x in range(256)])
    im.paste(Image.new("RGB", im.size, (8, 8, 16)), (0, 0), shade.resize(im.size))
    cx, y = (x0 + x1) // 2, 360 - (len(lines) * (size + 18)) // 2
    glow = Image.new("L", im.size, 0)
    gd, d = ImageDraw.Draw(glow), ImageDraw.Draw(im)
    rows = []
    for ln in lines:
        w_ = d.textlength(ln, font=f)
        rows.append((int(cx - w_ / 2), y, ln))
        gd.text(rows[-1][:2], ln, font=f, fill=150)
        y += size + 18
    im.paste(Image.new("RGB", im.size, (255, 190, 110)), (0, 0), glow.filter(ImageFilter.GaussianBlur(14)).point(lambda v: v // 3))
    for x, yy, ln in rows:
        d.text((x, yy), ln, font=f, fill=(246, 230, 196), stroke_width=max(2, size // 28), stroke_fill=(30, 20, 14))
    im.save(out, quality=92)
