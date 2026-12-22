"""SQLite storage: channels, videos, logs."""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager

from . import config

DB_FILE = config.DATA / "factory.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS channels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    config TEXT NOT NULL DEFAULT '{}',
    yt_token TEXT,
    yt_channel_id TEXT,
    yt_title TEXT,
    created_at REAL
);
CREATE TABLE IF NOT EXISTS videos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id INTEGER NOT NULL,
    topic TEXT NOT NULL,
    notes TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'queued',
    stage TEXT DEFAULT '',
    progress REAL DEFAULT 0,
    title TEXT DEFAULT '',
    error TEXT DEFAULT '',
    meta TEXT NOT NULL DEFAULT '{}',
    youtube_id TEXT,
    publish_at TEXT,
    created_at REAL,
    updated_at REAL
);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id INTEGER,
    ts REAL,
    kind TEXT,
    text TEXT,
    read INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id INTEGER,
    ts REAL,
    msg TEXT
);
CREATE TABLE IF NOT EXISTS stage_log (
    video_id INTEGER,
    what TEXT,
    ts REAL
);
CREATE INDEX IF NOT EXISTS stage_log_vid ON stage_log(video_id);
CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id INTEGER,
    ts REAL,
    kind TEXT,
    sig TEXT,
    message TEXT,
    detail TEXT DEFAULT '',
    status TEXT DEFAULT 'new',
    actions TEXT NOT NULL DEFAULT '[]',
    pr_url TEXT DEFAULT '',
    updated_at REAL
);
"""

# Per-channel defaults. `language` drives voice, subtitles, fonts and prompts.
CHANNEL_DEFAULTS = {
    "language": "vi",  # vi | ja
    "voice_accent": "",          # how the channel's voices speak, for video models (Flow): "northern Vietnamese (Hà Nội countryside accent)"; '' = the language
    "flow_narrator_preset": "",  # Flow's preset voice for the narrator ('' = Charon)
    "format": "long",  # long (16:9) | short (9:16)
    "duration_min": 8,  # target minutes (long) ; shorts use duration_sec
    "max_parts": 1,     # story channels: the director may tell one story over up to this many videos (Phần 1, 2...; at most 5)
    "duration_max": 0,  # > duration_min: the writer picks each video's length between the two (long videos)
    "duration_sec": 50,
    "content_type": "facts",  # facts (researched on the web) | story (fictional episodes) | news (recent events, with sources) | vietsub (a foreign video + Vietnamese subtitles)
    # Vietsub channels
    "sources": "",  # pages to crawl, one URL per line (a channel, a playlist or a single video)
    "source_lang": "",  # language spoken in the source videos ("" = detect)
    "sub_lang": "",  # language the subtitles are translated into ("" = the channel's language)
    "title_tag": "",  # put in front of the title ("" = the usual tag for that language, "-" = none)
    "crawl_count": 3,  # how many new videos one scan takes
    "series_groups": [],   # the "#" groups (line without its note) that are series on a channel that is not all series
    "series_off": [],   # groups the owner said are not series, though their line reads like one ("phim bộ", "tập 1-12")
    "crawl_series": False,  # sources are series ("#" group = one series): finish one before the next; one playlist each
    "crawl_filter": False,  # crawl only source videos whose title/caption fits the niche, never sales clips (vietsub.fits_niche)
    "crawl_max_minutes": 20,  # skip source videos longer than this
    "credit_text": "",  # "" = "<Source in the subtitle language>: {uploader} ({platform})"  # shown on the video and in the description
    "book_episodes": 0,  # book channels: how many episodes to plan (0 = the AI decides)
    "title_style": "",  # "" = auto (book: episode, else hook) | episode | chapter | free | hook | clickbait | question | emotional | quote | number | seo
    "title_rules": "",  # the owner's own rules for titles, in their words
    "cite_sources": False,  # the pages the research drew on are listed in the description (a news channel always does)
    "picture_source": "",  # "" = drawn by AI | footage = the channel's own filmed videos (app/footage.py)
    "footage_dirs": "",  # folders of the owner's own videos, one per line (footage channels)
    "dub": False,  # Vietsub channels: the translation is also SPOKEN (Edge TTS) over the video, timed to each line
    "dub_voice": "vi-VN-HoaiMyNeural",  # voice of the dub: an Edge voice (vi-VN-HoaiMyNeural | vi-VN-NamMinhNeural) or "vieneu/<preset>" (on this machine)
    "sub_cover": "solid",  # how the source's own burned-in subtitle is hidden: a solid plate per line, or "blur"
    "sub_plate_color": "#111318",
    "dub_rate": 0,  # the dub's reading pace, percent faster (+) or slower (-) than the voice's own
    "source_audio": "separate",  # the original sound under a dub: separate (speech taken out, music and effects kept) | speech (only the speech, quiet: no copyrighted music) | check (the music muted/replaced only where it is a known recording, musiccheck.py) | duck | mute
    "source_volume": 0,  # % the original sound keeps under a dub (0 = the source_audio mode's own level)
    "source_speech": 100,  # % the original voices keep against the film's music when source_audio is "check" (100 = as in the film)
    "music_bed": "",  # source_audio mute: a data/music/<mood> folder whose royalty-free tracks play under the voice ("" = none)
    "fb_music": "",  # source_audio mute: a data/music_fb/<name> folder of Meta Sound Collection tracks (Facebook/Instagram only) the Page's copy plays instead of music_bed; sub-folders = kinds the AI picks from ("" = same sound as YouTube)
    "music_bed_volume": 12,  # % that music bed keeps under the voice
    "music_claim": "mute",  # source_audio check: a copyrighted stretch of music is muted, or "replace"d by a data/music track
    "rights_ok": False,  # the owner confirms they may republish the videos of these sources
    "hardsub_cover": False,  # Vietsub: the source has its own subtitles in the picture - read them (OCR) and lay the translation over them, blurred
    "niche": "",
    "topics": "",  # content pillars, one per line: what the AI picks from and researches when it chooses the topic itself
    "research": True,  # look the subject up on the web before writing
    "audience": "",
    "tone": "",
    "narrator": "",  # who tells it (non-story channels): "" = the AI picks | first | third | host
    "script_rules": "",
    "ai_review": True,  # a second AI agent reviews the script and the writer fixes what it finds
    "script_review_passes": 3,   # the reviewer's passes over a script, each fixing what it finds (owner, 2026-12-19)
    "script_min_score": 0,  # the review score (1-10) a script must reach before anything is produced; 0 = no minimum
    "script_review": True,  # pause after the script is written until the owner approves it
    "owner_gates": False,  # review stops while the rented GPU waits: character sets, places, pictures with voices, first two clips (gates.py)
    "gates_auto": False,   # the same flow (sets, places, the director's blocking) with every stop passed at once: the AI's checks review
    # the storyboard and the 3D try-out stops wait for the owner even with gates_auto (jobs._board_gate); off here
    # (owner 2026-12-21, "auto duyệt": #141 sat at both with gates_auto on - the keys could not even be saved)
    "board_review": True,
    "previz_review": True,
    "steps_auto": False,   # the channel's new videos run every step by themselves (no stop before the voice, the pictures...): owner 2026-12-15 for the 4090

    "script_first": False,  # the script of every video asked for is written at once, one after another, while the GPU makes another video
    "image_learn": True,  # what the picture checks keep rejecting becomes a rule for the channel's next pictures (learn.py)
    # Per-channel provider overrides. Empty = use the global default from Settings.
    "writer_ai": "",  # "" = default; else "provider/model" (picks AI + model together)
    "reviewer_ai": "",  # "" = default; else "provider/model"; "human" = the owner reviews the script
    "sound_ai": "",     # Nhân sự: the sound director (voices of the cast, music, sound effects); "" = as the writer
    "visual_ai": "",    # the picture director (shots, picture prompts, picture checks); "" = as the writer
    "director_ai": "",  # the overall director (rhythm, teaser, on-screen marks); "human" = the owner directs; "" = as the writer
    "factory": "",
    "where_peer": {},   # {step key: machine name} for a step the channel gives to "peer" (steps.apply); kept when the channel is saved
    "render_peer": "",  # the machine that renders this channel's videos (jobs._render_peer)
    "where": {},        # Xưởng, step by step: {voice|image|clip|music: "local"|"rent"} (missing: as "factory")      # Xưởng: "local" (this machine's card) | "rent" (a rented GPU) | "" = the machine's own choice
    "gpu_provider": "", # Xưởng, rented: vast | runpod ("" = the machine's)
    "writer_provider": "",  # legacy (read as fallback)
    "reviewer_provider": "",  # legacy
    "image_provider": "",  # "" | comfyui | placeholder | flow | <image provider id from providers.json>
    "flow_url": "",  # image_provider "flow": the Google Flow project the pictures are drawn in (app/flowdraw.py)
    "flow_tab": "",  # and the name of the tool window's tab it draws in, when not the default
    "flow_auto_playwright": False,  # image_provider "flow": the tools draw by themselves (else the owner, through the Chrome extension)
    "flow_make": False,  # ... each picture made new by Flow's agent from words + references (flowdraw.make), not by its capped Edit
    "flow_style_person": "",  # the channel's own style picture Flow draws a new person from (else an approved sheet)
    "flow_style_place": "",  # and a new place from (else an approved place picture)
    "asr_model": "",  # content_type "audiostory": the Whisper model that hears the story ("" = medium)
    "audiostory_model": "eleven_flash_v2_5",  # the ElevenLabs model that reads it (Flash: half the credits of v4)
    "audiostory_speed": 0.9,  # and how fast (ElevenLabs speed, 0.7-1.2): slow, for falling asleep
    "shorts_count": 1,  # how many Shorts each long video gets (1-5), each from another stretch the AI picks
    "face_provider": "",  # "" = off | an image provider that accepts reference pictures: keeps each character's face the same
    "character_voices": True,  # quoted lines are read as their speaker (own engine voice, or the narrator shifted in pitch)
    "voice_pace": "",  # reading pace: calm | natural | brisk; empty = calm for stories, natural otherwise
    "voice_master": True,  # the narration is treated like a studio voice (low rumble out, presence, even level)
    "voice_direction": True,  # the director sets reading pace and pauses per scene
    "handed_over": False,  # this channel now runs on another machine: nothing automatic happens for it here
    # Channels kept on the portal's server (the hub): any worker allowed for the channel may make its videos.
    "hub_key": "",  # the channel's key on the server ("" = a channel of this machine only)
    "hub_at": 0,  # version of the server's copy this machine last took
    "hub_files_at": 0,  # version of the channel's files (cast, book plan) this machine last took
    "hub_unlinked": {},  # {youtube|facebook: when} disconnections on the portal this machine has applied
    # Output quality of the channel, whichever machine makes the video ("" = that machine's own settings)
    "quality": "",  # "" | hd (1344 x 768, clips 480p) | fhd (1920 x 1088, clips 720p)
    "image_workflow": "",  # ComfyUI image workflow file ("" = the machine's own); needs its models on the machine
    "fb_publish": True,  # also post each video to the connected Facebook Page
    "platforms": {},  # multi-platform destinations: {youtube|facebook|tiktok|spotify|apple_music|instagram|x: {enabled, handle, url, mode, notes}}
    "fb_ad_account": "",  # the ad account that pays for boosts (digits, with or without act_)
    "fb_boost": "off",  # off | auto (boost by itself a video whose Facebook views pass the threshold)
    "boost_live": False,  # False: campaigns are created paused and spend nothing until the owner turns them on
    "boost_budget": 0,  # total for one boost, in the ad account's currency
    "boost_days": 3,
    "boost_monthly_cap": 0,  # all boosts of the channel in a calendar month; 0 = no boosting at all
    "boost_min_views": 500,  # automatic mode: Facebook views needed...
    "boost_window_hours": 48,  # ...within this long after posting
    "boost_countries": "VN",
    "boost_age_min": 18,
    "boost_age_max": 65,
    "video_comment": "off",   # the channel's own comment under each new video: off | text (video_comment_text) | ai (the AI writes one about the episode)
    "video_comment_text": "",  # for "text": {title} and {link} are filled in
    "teaser_comment": True,   # under the Short cut from an episode: a comment leading to the full episode
    "teaser_comment_text": "",  # its words ("" = the default thanks + link); {link} = the full episode
    "short_outro": True,  # Shorts end with the channel's approved subscribe ending (app/outro.py), once there is one
    "short_outro_text": "",  # what the voice says over it ("" = "Đăng ký kênh <name> để xem ..." with a reason)
    "outro_motion": "",
    "yt_account_email": "",  # the owner's own note: the Google account (email) the channel's YouTube belongs to
    "country": "",      # the viewers' country (ISO code) for the flag on the page; "" = from the language
    "name_vi": "",      # the channel's name in Vietnamese, shown after it in brackets
    "voice_after_pictures": True,   # pictures and thumbnail before the voices (owner, 2026-12-20: voice credits)
    "puppet": "",   # the channel's puppet host on its maps and charts: a folder of data/puppets (puppet.py)
    "chapter_seconds": 100,  # one chapter (an on-screen card, a YouTube chapter) per this many seconds; explainers want fewer, bigger parts
    "yt_owner_todo": [],  # what the owner must change by hand on YouTube Studio (the API cannot): [{what, value, file}]
    "yt_verify_note": "",  # the owner's own note: which phone number verified the channel's YouTube (shown on the overview)  # the owner's own action for the ending's figure on Flow ("" = it taps the subscribe button)
    "auto_reply": "off",  # replies to comments: off | draft (AI writes, the owner sends) | auto (posted by themselves)
    "reply_style": "",  # the owner's notes on how to answer viewers
    "reply_daily": 30,  # at most this many replies a day per channel (YouTube's daily allowance is shared with uploads)
    "reply_days": 14,  # comments are followed for this many days after a video is published
    "comment_every": 0,  # minutes between two reads of a video's comments (0 = by age: hourly while new, then rarer)
    "marketing": True,  # a packaging pass rewrites the title and designs the thumbnail, then a designer checks the result
    "sfx": True,  # sound effects on key moments (from the free library, files in data/sfx, or generated: sfx_api)
    "sfx_api": False,  # generate the sounds with ElevenLabs (spends that account's credits) instead of finding them in the free library
    "music_provider": "",  # "" | comfyui | library | none | <music provider id>
    "ask_refs": True,  # pause before image generation to ask the owner for reference images
    "style_prompt": "cinematic digital painting, dramatic lighting, rich colors, highly detailed",   # the look only: added to every picture, so never a place or object (RO 2026-12-19: rugs and stoves in every scene)
    "negative_prompt": "text, watermark, logo, blurry, deformed hands, extra fingers, extra arms, bad anatomy",
    "characters": "",
    "ai_clips": 0,  # max scenes per video animated by the AI video model (0 = off)
    "lip_sync": False,  # a character's line is a speaking clip, the mouth on the words (InfiniteTalk on the rented GPU)
    "rig3d": False,     # the 3D way (app/rig.py): every scene's start frame drawn on its 3D, clips by VACE and LivePortrait
    "clip_quality": "",  # "" fast (480p, 4 steps) | "mid": 720p, the first steps without the speed LoRA (config.CLIP_QUALITY)
    "image_qa": "",   # "on" / "off": the AI looks at each picture and clip and has the bad ones made again; "": the machine's setting
    # each scene drawn from one director-written spec, checked and compiled by code (scenespec.py; #129, 2026-12-18) -
    # without it a channel stays on the staging's boxes and reworded words
    "scene_specs": False,
    "layout_boxes": True,   # the staging's FLUX layout boxes for scenes without a spec
    "sound_on_peer": False,  # the music and the sound effects (ACE-Step, MMAudio, the CLAP listener) made on the owner's other machines (peerjob.py)
    "scale_check": True,    # faces of people at one depth measured after drawing (facesize.py)
    "layout_sketch": False,   # the director's blocking drawn as stick figures and given with each scene's picture (sets.scene_refs)
    "dialogue_drama": False,   # the characters speak their own lines (own voices, no "X nói:"); the narrator only links
    "close_framing": False,  # every scene framed close and simple (faces, hands, one or two people): for channels that animate every scene
    # a few scenes in a row at one place and moment share one master picture, each its own wide / medium / close cut of
    # it (reuse.py): a 30-40 min story drew 300-400 pictures, each one a new chance of a fault (owner, 2026-12-19)
    "picture_reuse": False,
    "picture_hold": "",        # "chapter": one picture held through each passage with a few key moments (reuse.plan_chapters)
    "chapter_keys": 3,         # key-moment pictures per passage
    "hook_pictures": 5,        # pictures in the opening minute
    # how people are drawn: "" as before | "silhouette" | "painterly" (figure_style.py; owner, 2026-12-19: fewer faces and
    # hands to get wrong)
    "figure_style": "",
    "watermark": False,  # the channel's round badge (brand.py: from its profile picture) in the video's top-left corner
    "transition": "cut",  # mix | fade | slide | zoom | cut - hard cuts, as animated films cut (owner, 2026-12-10)
    "look": "none",  # none | cinematic | warm | cool | vintage | bw
    "history_marks": False,  # a history channel: the date and the place on screen, with a small map, where the story moves
    "parallax": False,  # 2.5D: the camera's glide over a still moves the near parts more than the far ones (CPU, its own engine)
    "motion_graphics": False,  # HyperFrames: the opening line, chapter cards, names, animated date / map cards
    "chapter_styles": None,  # the chapter cards' looks, taken in turn (motion.CHAPTER_KINDS keys: rule, wipe, shutter, agenda, file)
    "crime_graphics": False,  # true crime: the investigation board each chapter, documents, timelines, phones, statements (casegfx.py)
    "story_graphics": False,  # an explainer's documents, dates and two-source cards among its maps and charts (casegfx.py)
    "explainer_graphics": False,  # full-frame map routes, bar charts, supply-chain flows and split comparisons (motion.py; zero Flow credits)
    "map_look": "",  # how its maps, charts and chapter cards look: "" (dark) | "paper" (one printed map, ink and one colour: papermap.py)
    "edit_rhythm": True,  # long videos: the edit planned from the story (camera by tension, a second angle at the peaks, facts and journeys on screen)
    "ai_note_comment": False,  # once a video is public, the channel posts one comment saying how it was made (AI pictures from historical sources)
    "motion_strength": "normal",  # subtle | normal | strong
    "tts_engine": "",  # empty = default for language
    "tts_voice": "",
    # the narrator's ElevenLabs voice on the ElevenLabs voice step (voicedesign.narrator), chosen by the owner; empty =
    # the one designed once for the channel. Not listed here, it was dropped at every save (2026-12-10)
    "voice_api_narrator": "",
    "tts_speed": 1.0,
    "tts_ref_audio": "",
    "tts_ref_text": "",
    "pronunciations": "",  # one "word=reading" per line
    "subtitle_enabled": True,
    "subtitle_style": "page",  # page | karaoke | word
    "subtitle_font": "",
    "subtitle_size": 0,  # 0 = auto
    "subtitle_color": "#FFFFFF",
    "subtitle_highlight": "#FFE600",
    "watermark_pos": "br",       # the badge's corner: br (bottom right, clear of the date/place card) or tr
    "subtitle_box": "",          # "#RRGGBB": a see-through plate behind each subtitle line instead of an outline
    "subtitle_box_alpha": 70,    # how see-through that plate is, 0 (solid) to 255 (invisible)
    "music_mood": "",
    "thumb_color": "#FFE600",
    "thumb_font": "",  # display font of the thumbnail text: a key of fonts.THUMB_FONTS ("" = default)
    "thumb_style": "",  # "" = bold headline look | cute: round font, coloured outline, pastel pill, an icon (cutetext.py)
    "thumb_outline": "",  # cute look: the outline colour ("" = a deeper shade of thumb_color)
    "thumb_icon": "",  # cute look: an emoji in the thumbnail's corner
    "sub_style": "",  # Vietsub: "" = usual subtitles | cute: drawn in the thumbnail's cute look, emoji in colour
    "sub_emoji": False,  # Vietsub: the translator ends a line with one fitting emoji when it carries a clear feeling
    "sub_icon": "",  # Vietsub cute subtitles: the channel's icon after every line that has no emoji of its own
    "thumb_template": "",  # the channel's own rule for every thumbnail (what is in it, how many words), in the owner's words
    "thumb_face": "",  # a character of the cast whose face is on every thumbnail (drawn from their portrait)
    "thumb_layout": "",  # where thumbnail text sits on every video of the channel: "" (designer decides) | left | right | bottom
    "privacy": "private",  # private | unlisted | public
    "category_id": "27",
    "auto_publish": False,
    # Made by the AI from start to finish, but held when finished: the video and its Short wait, saved on this machine,
    # for the owner to watch, flag and redo scenes, then publish themselves (choosing who can see it).
    "hold_for_review": False,
    # Who directs the channel: "ai" = made from start to finish and published with nobody asked; "human" = the owner
    # approves the script, gives reference pictures and approves the video before it goes out. It sets script_review,
    # ask_refs and auto_publish (a channel saved before it existed: "ai" when it already published by itself).
    "director": "",
    "publish_time": "",  # HH:MM local; empty = publish immediately on approval
    "publish_days": "",  # the weekdays a video goes public, e.g. "3,5,7" (thứ Ba, Năm, Bảy; CN = Sunday); empty = every day
    "keep_ready": 0,  # the server keeps this many videos made or being made ahead of the posting days (0 = off)
    "shorts_teaser": False,  # each long video also posts a vertical Short cut from it, linking to the full episode
    "teaser_pick": "best",  # which stretch the Short is: "best" = the one the AI finds strongest, "opening" = the start
    "sub_numbers": True,  # amounts, prices, percentages and dates in the subtitles kept whole and in the highlight colour
    "video_check": True,  # the finished file is checked (black picture, long silence, level, cut short); a problem holds it back
    "scene_refs": True,  # with faces kept on this machine: full-length pictures of the cast and pictures of recurring places
    "shorts_seconds": 50,  # how long that Short is (20-59 s)
    "compile_day": "",  # a weekly compilation of the week's episodes on that day: "CN", "7"... ("" = none)
    "compile_count": 5,  # how many of the latest episodes go into it (2-10)
    "compile_time": "20:00",  # when it goes public that day
    "viewer_story_day": "",  # 'Chuyện bạn kể': on that weekday an episode is made from a viewer's memory in the comments ("" = off)
    "viewer_story_name": "Chuyện bạn kể",  # what that series is called (in titles and the thank-you)
    "made_for_kids": False,
}


@contextmanager
def conn():
    c = sqlite3.connect(DB_FILE, timeout=30)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init() -> None:
    with conn() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)
        # what the running step has done, in words ("Vẽ ảnh: xong 40/187 cảnh"); emptied when the step or status changes
        if "step" not in {r[1] for r in c.execute("PRAGMA table_info(videos)")}:
            c.execute("ALTER TABLE videos ADD COLUMN step TEXT DEFAULT ''")
        # a notification's page, what makes repeats "the same thing", how many times it came, when it first came
        # (notes.py); an older app reading the table sees the columns it knows
        have = {r[1] for r in c.execute("PRAGMA table_info(notifications)")}
        for col, typ in (("link", "TEXT DEFAULT ''"), ("key", "TEXT DEFAULT ''"), ("count", "INTEGER DEFAULT 1"), ("first_ts", "REAL")):
            if col not in have:
                c.execute(f"ALTER TABLE notifications ADD COLUMN {col} {typ}")


def directed(cfg: dict) -> dict:
    """The owner's stops follow who directs the channel (see "director")."""
    who = cfg.get("director") if cfg.get("director") in ("ai", "human") else ("ai" if cfg.get("auto_publish") else "human")
    cfg.update(director=who, script_review=who == "human", ask_refs=who == "human", auto_publish=who == "ai" and not cfg.get("hold_for_review"))
    return cfg


def _channel(row) -> dict:
    d = dict(row)
    cfg = dict(CHANNEL_DEFAULTS)
    cfg.update(json.loads(d.pop("config") or "{}"))
    staffed = bool(config.get("machine_mode"))   # the new app: the channel's Nhân sự decides (a portal worker keeps the old switches)
    if staffed and cfg.get("director_ai"):       # Đạo diễn tổng: "human" = the owner approves the script, gives pictures, approves the video
        cfg["director"] = "human" if cfg["director_ai"] == "human" else "ai"
    directed(cfg)
    if staffed and cfg.get("reviewer_ai") == "human":   # Người review kịch bản = the owner: no second AI, the script waits for a yes
        cfg.update(ai_review=False, script_review=True)
    d["config"] = cfg
    d["yt_connected"] = bool(d.pop("yt_token"))
    if not d["yt_connected"] and remote_youtube:  # a GPU-only worker: the AI machine may hold this channel's YouTube login
        r = remote_youtube(d["name"], cfg.get("hub_key") or "")
        if r:
            d.update(yt_connected=True, yt_title="Đăng nhập lấy từ server" if r.get("by") == "server" else f"{r.get('youtube')} (đăng qua máy AI: {r.get('by')})", yt_remote=True)
    return d


remote_youtube = None  # set by the cloud module: channel name -> the AI machine's login for it, or None


def _video(row) -> dict:
    d = dict(row)
    d["meta"] = json.loads(d.get("meta") or "{}")
    return d


# --- channels ---------------------------------------------------------------
def list_channels() -> list[dict]:
    with conn() as c:
        return [_channel(r) for r in c.execute("SELECT * FROM channels ORDER BY id")]


def get_channel(cid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM channels WHERE id=?", (cid,)).fetchone()
        return _channel(r) if r else None


def save_channel(cid: int | None, name: str, cfg: dict) -> int:
    clean = {k: cfg[k] for k in CHANNEL_DEFAULTS if k in cfg}
    with conn() as c:
        if cid:
            c.execute("UPDATE channels SET name=?, config=? WHERE id=?", (name, json.dumps(clean, ensure_ascii=False), cid))
            return cid
        cur = c.execute(
            "INSERT INTO channels(name, config, created_at) VALUES(?,?,?)",
            (name, json.dumps(clean, ensure_ascii=False), time.time()),
        )
        return cur.lastrowid


def delete_channel(cid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM channels WHERE id=?", (cid,))


def get_channel_token(cid: int) -> str | None:
    with conn() as c:
        r = c.execute("SELECT yt_token FROM channels WHERE id=?", (cid,)).fetchone()
        return r["yt_token"] if r else None


def set_yt_title(cid: int, title: str) -> None:
    """The YouTube channel's name as YouTube shows it now (the owner may rename it after connecting)."""
    with conn() as c:
        c.execute("UPDATE channels SET yt_title=? WHERE id=? AND COALESCE(yt_title,'')<>?", (title, cid, title))


def set_channel_token(cid: int, token: str | None, yt_id: str | None = None, yt_title: str | None = None) -> None:
    with conn() as c:
        c.execute("UPDATE channels SET yt_token=?, yt_channel_id=?, yt_title=? WHERE id=?", (token, yt_id, yt_title, cid))


# --- videos -----------------------------------------------------------------
def create_video(channel_id: int, topic: str, notes: str = "") -> int:
    now = time.time()
    with conn() as c:
        cur = c.execute(
            "INSERT INTO videos(channel_id, topic, notes, created_at, updated_at) VALUES(?,?,?,?,?)",
            (channel_id, topic, notes, now, now),
        )
        return cur.lastrowid


def list_videos(channel_id: int | None = None) -> list[dict]:
    q, args = "SELECT * FROM videos", ()
    if channel_id:
        q, args = q + " WHERE channel_id=?", (channel_id,)
    with conn() as c:
        return [_video(r) for r in c.execute(q + " ORDER BY id DESC", args)]


def get_video(vid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone()
        return _video(r) if r else None


def update_video(vid: int, **fields) -> None:
    if "meta" in fields:
        fields["meta"] = json.dumps(fields["meta"], ensure_ascii=False)
    fields["updated_at"] = time.time()
    if ("stage" in fields or "status" in fields) and "step" not in fields:
        fields["step"] = ""   # a new step starts with no count of its own
    cols = ", ".join(f"{k}=?" for k in fields)
    with conn() as c:
        if "stage" in fields or "status" in fields:   # when each step began and each status was reached (chstats.py)
            row = c.execute("SELECT stage, status FROM videos WHERE id=?", (vid,)).fetchone()
            if row:
                for col in ("stage", "status"):
                    if col in fields and fields[col] and fields[col] != row[col]:
                        c.execute("INSERT INTO stage_log (video_id, what, ts) VALUES (?,?,?)", (vid, f"{col}:{fields[col]}", fields["updated_at"]))
        c.execute(f"UPDATE videos SET {cols} WHERE id=?", (*fields.values(), vid))


def delete_video(vid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM videos WHERE id=?", (vid,))
        c.execute("DELETE FROM logs WHERE video_id=?", (vid,))
        c.execute("DELETE FROM notifications WHERE video_id=?", (vid,))


def next_queued(later: bool = False) -> dict | None:
    """The next video to make. A video the owner approved "for later" (meta.later) is left out unless `later`: it
    waits until the server has nothing for this machine, so other channels go first."""
    with conn() as c:
        # a video already under way (a stage reached, some progress) first: one a restart sent back to the queue carries on
        # before a new one starts; then the oldest. A video whose script was only written ahead (meta.ahead) keeps its
        # place: written early, it does not jump the videos asked for before it.
        r = c.execute("SELECT * FROM videos WHERE status='queued' AND (? OR COALESCE(json_extract(meta, '$.later'), 0) = 0) "
                      "ORDER BY CASE WHEN (COALESCE(stage, '') != '' OR COALESCE(progress, 0) > 0) AND COALESCE(json_extract(meta, '$.ahead'), 0) = 0 THEN 0 ELSE 1 END, id LIMIT 1",
                      (1 if later else 0,)).fetchone()
        return _video(r) if r else None


def notify(video_id: int | None, kind: str, text: str, link: str | None = None) -> int | None:
    """kind: review | error | done | published (| info). Shown in the bell menu and as a desktop notification - only
    what the owner must act on (notes.py): routine news goes to the video's log, a repeat of the same thing updates the
    one already there. link: the page to open ("" = none; None = chosen from the kind and the text). Returns the
    notification's id (None when it went to the log only)."""
    from . import notes

    p = notes.plan(video_id, kind, text, link)
    if p is None:
        if video_id:
            with conn() as c:
                last = c.execute("SELECT msg FROM logs WHERE video_id=? ORDER BY id DESC LIMIT 1", (video_id,)).fetchone()
                if not last or last["msg"] != text:
                    c.execute("INSERT INTO logs(video_id, ts, msg) VALUES(?,?,?)", (video_id, time.time(), text))
        return None
    kind = p["kind"]
    if kind in ("error", "published"):  # a video that failed or went out belongs in the machine's history too
        try:
            from . import remote

            remote.audit("video", text, kind)
        except Exception:  # noqa: BLE001
            pass
    now = time.time()
    with conn() as c:
        if video_id and kind in ("done", "published"):   # it went on: its earlier faults are over
            c.execute("UPDATE notifications SET read=1 WHERE video_id=? AND kind='error' AND read=0", (video_id,))
        same = c.execute("SELECT id, count, first_ts FROM notifications WHERE video_id IS ? AND kind=? AND key=? AND ts>=? ORDER BY id DESC LIMIT 1",
                         (video_id, kind, p["key"], now - p["window"])).fetchone()
        if same and kind in ("review", "step"):   # a stop asked again waits for the owner again: one row, but a new pop-up
            c.execute("DELETE FROM notifications WHERE id=?", (same["id"],))
            cur = c.execute("INSERT INTO notifications(video_id, ts, kind, text, link, key, count, first_ts) VALUES(?,?,?,?,?,?,?,?)",
                            (video_id, now, kind, text, p["link"], p["key"], (same["count"] or 1) + 1, same["first_ts"] or now))
            return cur.lastrowid
        if same:
            c.execute("UPDATE notifications SET text=?, ts=?, read=0, count=COALESCE(count, 1)+1, link=? WHERE id=?",
                      (text, now, p["link"], same["id"]))
            return same["id"]
        cur = c.execute("INSERT INTO notifications(video_id, ts, kind, text, link, key, count, first_ts) VALUES(?,?,?,?,?,?,1,?)",
                        (video_id, now, kind, text, p["link"], p["key"], now))
        return cur.lastrowid


def prune_notifications() -> int:
    """Take away the notifications whose job is done (notes.stale_ids). Returns how many went."""
    from . import notes

    with conn() as c:
        rows = [dict(r) for r in c.execute("SELECT id, video_id, kind, ts FROM notifications ORDER BY ts DESC LIMIT 500")]
    ids = notes.stale_ids(rows, get_video)
    clear_notifications(ids)
    return len(ids)


def clear_notifications(ids: list[int] | None = None) -> None:
    """Delete these notifications (ids None: every one)."""
    with conn() as c:
        if ids is None:
            c.execute("DELETE FROM notifications")
        else:
            ids = [int(i) for i in ids][:500]
            if ids:
                c.execute(f"DELETE FROM notifications WHERE id IN ({','.join('?' * len(ids))})", ids)


def list_notifications(limit: int = 30) -> list[dict]:
    """The newest first; a row written by an older app gets its page and kind as notes.py would give them."""
    from . import notes

    with conn() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM notifications ORDER BY ts DESC, id DESC LIMIT ?", (limit,))]
    for r in rows:
        if r.get("link") is None or (r.get("link") == "" and not r.get("key")):
            r["link"] = notes.link_of(r.get("video_id"), notes.kind_of(r.get("kind") or "", r.get("text") or ""), r.get("text") or "")
        r["count"] = r.get("count") or 1
    return rows


def unread_notifications() -> int:
    with conn() as c:
        return c.execute("SELECT COUNT(*) FROM notifications WHERE read=0").fetchone()[0]


def mark_notifications_read(ids: list[int] | None = None, read: bool = True) -> None:
    """Every unread one (ids None), or only these, as read (or unread again)."""
    with conn() as c:
        if ids is None:
            c.execute("UPDATE notifications SET read=1 WHERE read=0")
        else:
            ids = [int(i) for i in ids][:500]
            if ids:
                c.execute(f"UPDATE notifications SET read=? WHERE id IN ({','.join('?' * len(ids))})", (1 if read else 0, *ids))


def log(video_id: int | None, msg: str) -> None:
    with conn() as c:
        c.execute("INSERT INTO logs(video_id, ts, msg) VALUES(?,?,?)", (video_id, time.time(), msg))


def last_log(video_id: int) -> dict | None:
    """The video's newest log line (the queue's live line of what is being done)."""
    with conn() as c:
        r = c.execute("SELECT * FROM logs WHERE video_id=? ORDER BY id DESC LIMIT 1", (video_id,)).fetchone()
        return dict(r) if r else None


def get_logs(video_id: int, after: int = 0) -> list[dict]:
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM logs WHERE video_id=? AND id>? ORDER BY id", (video_id, after))]
