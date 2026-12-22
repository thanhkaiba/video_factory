"""Script + storyboard generation with Claude.

Long videos are written outline-first, then chapter by chapter, because a
single long call drifts and repeats. Every scene carries two texts:
`narration` (shown as subtitle) and `spoken` (what the voice engine reads:
numbers spelled out, abbreviations expanded, risky kanji written in kana).
"""
from __future__ import annotations

import json
import math
import threading
from ..threads import Pool as ThreadPoolExecutor
import re
from pathlib import Path

from . import explgfx
from .. import cast as castlib
from .. import config, db, figure_style, languages, llm, seo

STORY_KINDS = ("story", "book")  # channels that tell stories: invented ones, or a book adapted episode by episode
MOTIONS = ["zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down", "push_tl", "push_tr", "push_bl", "push_br", "drift_diag", "punch_in"]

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
    "pillar": {"type": "string"},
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
    "properties": {"ok": {"type": "boolean"}, "problem": {"type": "string"}, "score": {"type": "integer", "description": "0-10, how usable the image is"}},
    "required": ["ok", "problem", "score"],
    "additionalProperties": False,
}
# The scene check as a checklist: each question answered on what is SEEN, hard faults (the picture cannot be used)
# apart from small ones (a viewer at video speed does not notice). A free verdict over-rejected: judges fail correct
# but unusual pictures and miscount people; asked one checkable question at a time they agree with people far more.
CHECK_SCHEMA = {
    "type": "object",
    "properties": {
        "seen": {"type": "string"},
        "story_wrong": {"type": "boolean"}, "anatomy_broken": {"type": "boolean"}, "wrong_period": {"type": "boolean"},
        "writing": {"type": "boolean"}, "sides_wrong": {"type": "boolean"}, "people_wrong": {"type": "boolean"},
        "space_wrong": {"type": "boolean"}, "logic_wrong": {"type": "boolean"}, "scale_wrong": {"type": "boolean"},
        "small_flaws": {"type": "string"}, "problem": {"type": "string"}, "score": {"type": "integer"},
    },
    "required": ["seen", "story_wrong", "anatomy_broken", "wrong_period", "writing", "sides_wrong", "people_wrong",
                 "space_wrong", "logic_wrong", "scale_wrong", "small_flaws", "problem", "score"],
    "additionalProperties": False,
}

# the check with the character pictures of the people facing the viewer: their faces against those pictures
FACE_SCHEMA = {**CHECK_SCHEMA, "properties": {**CHECK_SCHEMA["properties"], "face_wrong": {"type": "boolean"}},
               "required": [*CHECK_SCHEMA["required"], "face_wrong"]}

ScriptError = llm.LLMError


def performance(ch: dict) -> list[dict]:
    """This channel's published videos with YouTube numbers, best first by views per day."""
    import time

    rows = []
    for v in db.list_videos(ch.get("id")) if ch.get("id") else []:
        st = v["meta"].get("stats") or {}
        if not v.get("youtube_id") or "viewCount" not in st:
            continue
        views, likes, comments = (int(st.get(k) or 0) for k in ("viewCount", "likeCount", "commentCount"))
        days = max(1.0, ((st.get("at") or time.time()) - (v["meta"].get("published_at") or v.get("created_at") or time.time())) / 86400)
        rows.append({"title": v["title"] or v["topic"], "views": views, "likes": likes, "comments": comments, "days": round(days, 1),
                     "per_day": round(views / days, 1), "like_rate": round(100 * likes / views, 1) if views else 0.0})
    return sorted(rows, key=lambda r: -r["per_day"])


def performance_block(ch: dict) -> str:
    """What worked and what did not on this channel, as a note for the writer. Empty until there is enough to learn from."""
    rows = performance(ch)
    if len(rows) < 4:
        return ""
    line = lambda r: f"- {r['title']} | {r['views']} views in {r['days']:.0f} days ({r['per_day']}/day), {r['like_rate']}% likes, {r['comments']} comments"  # noqa: E731
    k = max(2, min(5, len(rows) // 3))
    return (
        "HOW THIS CHANNEL'S PUBLISHED VIDEOS PERFORMED (YouTube numbers; views per day is the fairest comparison).\n"
        f"Best {k}:\n" + "\n".join(line(r) for r in rows[:k]) + f"\nWeakest {k}:\n" + "\n".join(line(r) for r in rows[-k:]) + "\n"
        "Learn from the difference - which subjects, conflicts, title shapes and promises the audience chose - and lean "
        "towards what works when you pick topics, angles, titles and thumbnail text. Do not repeat a past video, and do "
        "not copy a title; the sample is small, so treat it as a hint, not a rule."
    )


_TIME_LEAD = re.compile(r"^\s*(?:(?:chương|chapter|phần|part)\s*\d+\s*[:.\-–—]\s*)?\(?\d{1,2}:\d{2}(?::\d{2})?\)?(?:\s*(?:[-–—~]|to\b|đến\b)\s*\(?\d{1,2}:\d{2}(?::\d{2})?\)?)?\s*(?:[·•|:.\-–—]+\s*|(?=\S))", re.I)


def chapter_name(text: str) -> str:
    """A chapter heading without any time stamp or time range in front ("0:00–1:25 · Mở đầu" -> "Mở đầu").
    The real start time is added when the video is rendered; a planned one in the name shows up twice."""
    name = _TIME_LEAD.sub("", str(text or "")).strip()
    return name or str(text or "").strip()


def has_key() -> bool:
    """True when the writer's provider is usable (API key present, or the CLI is installed)."""
    return llm.ready("writer")


def _ask_as(role: str, *a, **k) -> dict:
    k.setdefault("role", role)
    return _ask(*a, **k)


def _ask(system: str, content: str, schema: dict, max_tokens: int = 32000, role: str = "writer", images: list | None = None) -> dict:
    return llm.ask(system, content, schema, role=role, images=images, max_tokens=max_tokens)


TEASER_SCHEMA = {"type": "object", "properties": {"first": {"type": "integer"}, "last": {"type": "integer"}, "hook": {"type": "string"}, "why": {"type": "string"}},
                 "required": ["first", "last", "hook", "why"], "additionalProperties": False}


@llm.acting("director")
def pick_teaser(lines: list[dict], lo: float, hi: float, title: str = "", lang: str = "") -> dict:
    """lines: [{start, dur, text}] of a finished long video, sentence by sentence (or scene by scene). The run that makes
    the best Short pointing to it: {first, last, hook, why} (indexes, inclusive; hook: its on-screen headline and title).

    What a Short cut from a long video needs (2026 practice): the first second IS the hook (no scene-setting, no
    context it needs, the most arresting line first); a hook of its own written for it, not the episode's title; one
    small arc (grab, rise, a turn) that stands alone; an end left open that makes the full episode the answer and that
    runs back into its first line when the Short replays; never the ending or the twist."""
    rows = "\n".join(f"[{i}] {s['start']:.0f}-{s['start'] + s['dur']:.0f}s: {s['text']}" for i, s in enumerate(lines))
    system = (
        "You cut a YouTube Shorts clip out of a long narrated episode; its job is to stop the scroll and send viewers to "
        f"the full episode. Pick ONE run of consecutive lines lasting between {lo:.0f} and {hi:.0f} seconds in total.\n"
        "- Its FIRST line is the hook and must grab within the first second for someone who knows nothing: a conflict, "
        "a danger, a strange detail, a sharp question, a line of dialogue in the middle of the action. Never a line that "
        "sets the scene (dates, places, 'once upon a time'), introduces people or needs what came before to make sense.\n"
        "- The run is one small arc that stands alone: grab, something rises or gets worse, a turn.\n"
        "- It ENDS on a line that leaves the viewer wanting the answer (a question, a threat, a decision not yet taken), "
        "ideally one that runs naturally back into the first line when the Short replays. Never the story's ending, "
        "the twist or the line that resolves it.\n"
        "- Prefer runs with feeling (tension, humour, something moving) and concrete pictures over summary or explanation.\n"
        f"Then write HOOK: the headline shown big over the whole clip and used as its title, in {lang or 'the language of the narration'}, "
        "at most 8 words, a curiosity gap about exactly what this clip shows (a number, a stake or a question works); "
        "true to the clip, no spoiler, no clickbait it does not pay off, not the episode's title." + NO_GORE
    )
    return _ask(system, f"Episode: {title}\n\nLines (index, time, narration):\n{rows}\n\nReturn the first and last index of the run, the hook, and in one short sentence why it works.",
                TEASER_SCHEMA, max_tokens=1500)


# Real events, real people: a face the model invents is taken by viewers for the real person (2026-12-19: "the ministry
# announced" drawn as a made-up grey-haired official at a podium, read as the minister).
REAL_PEOPLE_PICTURES = (
    "These are REAL events and real people. In `image_prompt` never show the face of a real person, nor of an invented "
    "stand-in for one - the minister, the official or spokesperson who announced, a company's head, a named witness: "
    "a made-up face is taken by viewers for the real person. Show the place (the ministry building, the port, the "
    "plant), the object (the document, an empty podium with its microphones, the tanker), or hands without a face. "
    "Unnamed ordinary people in a crowd or at work, seen as a crowd, are fine.")
# a channel with a drawn host (cfg puppet; puppet.host_scenes puts him on these lines). Owner, 2026-12-22: he leads the
# video, and one working person seen again keeps a map explainer human (JP #144: 34 of 39 scenes had nobody in them)
HOST_LEADS = (
    "This channel has a drawn host who asks and answers. In the first 40 seconds one scene is the video's single "
    "question, put to the viewer as a direct question; the last chapter answers that same question in plain words, "
    "before the goodbye. Keep the picture scenes human as well: when the topic has people who do the work (a repair "
    "crew, a driver, a harbour worker), let one such unnamed worker come back in 3 to 5 picture scenes - near the "
    "start, at the crisis and at the end - always the same clothes, seen from behind or as working hands, the face "
    "never visible, and never given a name, words or deeds in the narration.")
# the thumbnail too (RO #139, 2026-12-20: "a face is always the focal point" gave the real killer staring into the camera)
REAL_PEOPLE_THUMB = (
    "\n\nREAL EVENTS, REAL PEOPLE: this video tells real events. The thumbnail never shows the face of a real person "
    "nor of a stand-in for one (the accused, the victim, an investigator, a witness, an official): a made-up face is "
    "taken for the real person. Instead of a face, the focal point is a silhouette against light, a figure from behind, "
    "a face lost in deep shadow, hands, or the key object or place; the emotion comes from the light and the stake.")
# owner 2026-12-20 ("triển hết" after the YouTube research): since July 2026 YouTube takes channels made of off-putting
# or distressing content out of its Partner Program, AI or not - the packaging intrigues through the mystery instead
NO_GORE = (" Never lean on gore: no blood, bodies, wounds, weapons in use or words of graphic violence in the title, "
           "the thumbnail or a Short's headline; intrigue through the mystery instead (a question, a contradiction, a "
           "missing detail, a stake). A real victim is named and shown with respect.")
# Each new long video of a channel that asks for it (vary_structure) is told in another shape than its last ones:
# YouTube's "inauthentic content" means the same template upload after upload (same structure, voice and pictures)
STRUCTURES = {
    "chronological": "Tell it in time order, from the first warning sign to the end, each chapter one step further.",
    "from_the_end": "Open on the end (the verdict, the discovery, the arrest or the outcome), then go back and show how "
                    "it came to that, the last chapter returning to the opening moment with all it now means.",
    "witness": "Tell it through what one witness or person close to it saw and knew, step by step, the rest filled in "
               "as they learned it.",
    "clue": "Build it around one object, document or clue: open on it, come back to it in each chapter as its meaning "
            "changes, close on what it finally proved.",
    "investigation": "Follow the search for the truth: each chapter is one question that was asked and what was found.",
    "two_timelines": "Cut between two times - the days before, and the search for answers after - until they meet in "
                     "the last chapter.",
}


def _structures_file(cid) -> Path:
    from .. import config

    return config.DATA / "channels" / str(cid) / "structures.json"


def next_structure(ch: dict) -> str:
    """The shape the channel used longest ago (never used first), '' when the channel does not ask for it."""
    if not (ch.get("config") or {}).get("vary_structure") or not ch.get("id"):
        return ""
    try:
        used = [x for x in json.loads(_structures_file(ch["id"]).read_text(encoding="utf-8")) if x in STRUCTURES]
    except (OSError, ValueError):
        used = []
    return min(STRUCTURES, key=lambda k: (used[::-1].index(k) * -1 if k in used else -10 ** 6, list(STRUCTURES).index(k)))


def used_structure(ch: dict, key: str) -> None:
    if key not in STRUCTURES or not ch.get("id"):
        return
    f = _structures_file(ch["id"])
    try:
        used = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        used = []
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(([x for x in used if x != key] + [key])[-len(STRUCTURES):]), encoding="utf-8")


REAL_PEOPLE_REVIEW = (
    "- real people: this video tells real events. A picture showing the face of a real person, or of an invented "
    "stand-in for one (the minister, the official who announced, a company's head), is a fault: a made-up face is taken "
    "for the real person. Rewrite it to the place, the object, or hands without a face; ordinary unnamed people at work "
    "or in a crowd are fine.\n")


def _system(ch: dict) -> str:
    cfg = ch["config"]
    lang = languages.get(cfg["language"])
    parts = [
        f"You write scripts and storyboards for the YouTube channel \"{ch['name']}\". "
        f"All viewer-facing text (title, description, tags, narration, thumbnail text) is in natural, native {lang['name']}. "
        "Image prompts are always in English.",
        ("The episode is an animated dialogue film where characters speak their own lines in sync and the narrator "
         "speaks only brief off-screen bridges: every line must work for the ear, concrete and conversational, with a "
         "strong hook in the first two sentences and no filler. "
         if cfg.get("dialogue_drama") else
         "The narration is read aloud by a voice engine over still images with slow camera motion, so it must work as "
         "audio alone: concrete, conversational, with a strong hook in the first two sentences and no filler. ")
        + "Each video needs its own angle and real substance; do not reuse a fixed template across videos.",
        "Stories written by AI drift toward the pleasant: everything goes well, the turning point comes early and "
        "nothing is ever really lost. Do the opposite. Plan, before you write, at least two real SETBACKS - moments "
        "where what the people in the story want moves further away, a plan fails, something is lost for good - and "
        "at least one REVERSAL, where the situation turns into its opposite; place the main turning point late (past "
        "the middle), and let the low point come just before the strongest moment. Each scene follows from the last "
        "by 'but' or 'therefore', never by 'and then'. Raise a question only when the viewer already knows enough to "
        "want the answer (give half of it, withhold half), and pay every one off; do not announce what is coming "
        "('in this video we will see') - show it. "
        "Make it gripping: the first scene drops the viewer into a concrete moment and poses a question or stake "
        "the video promises to answer (not a greeting, not a summary); every later scene adds something new - a "
        "detail, a turn, a reaction; build to ONE strongest moment at about 60-90% of the video; and let the "
        "last scene answer the opening by echoing an image, object or line from it, changed by what happened. "
        "Write for the ear: short clauses, one idea per sentence. Vary the length - after two or three flowing "
        "sentences, a very short one lands (\"Rồi im lặng.\"). Let punctuation carry the reading: a comma where "
        "the narrator breathes, a full stop where a thought ends, an ellipsis (...) only where a real beat of "
        "hesitation or suspense belongs, a question mark for a question actually asked of the viewer. Put the "
        "word that matters at the END of the sentence, where the voice naturally lands. No long chains of "
        "clauses joined by 'and', no brackets, no lists read in one breath. "
        + (CALM_SCENES if calm_pace(cfg) else
           "Each scene is ONE short sentence or clause of narration (roughly 3-6 seconds read aloud) with exactly one "
           "image, so the picture changes every few seconds; split a long sentence into two scenes. ")
        + "In the tensest passages the sentences are the shortest and carry no figures, dates or lists (a viewer "
        "watching fast pictures does not take in numbers): put the numbers, years and names in the calmer scenes "
        "before or after. "
        + lang["spoken_rule"]
        + " `narration` and `spoken` must say exactly the same thing."
        + (" " + DIALOGUE_DRAMA if ch["config"].get("dialogue_drama") else ""),
        "`image_prompt` describes one concrete picture that illustrates the scene: subject, action, setting, "
        "composition, lighting. The image model reads ONLY that one prompt: it knows nothing about the story, the "
        "other scenes or who the characters are. So never refer to a person by name, role or pronoun alone "
        "(\"Lan\", \"the mother-in-law\", \"she\") - spell out who is in the picture every time ("
        + figure_style.who(cfg, "age, gender, nationality, hair, clothing, expression")
        + "), where and when it happens, the object the moment turns on, and "
        "who is doing what to whom. Show the literal moment of the narration, not a metaphor. Objects stay objects: never give a thing eyes, a face or a mouth unless the story says it is alive. A thing named after an animal or a body part is described by how it looks, not by its name (a \"cat's-eye marble\" / \"bi mắt mèo\" is a clear glass marble with a coloured twisted swirl inside; a \"dog-ear\" is a folded page corner), because the image model draws the words literally. Do not mention art "
        "style (it is appended automatically) and never ask for text, captions or logos inside the image. Vary "
        "`motion` between scenes. " + PEOPLE_RULE + (" " + CLOSE_FRAMING if ch["config"].get("close_framing") else "")
        # the channel's people drawn as silhouettes or painted (figure_style.py; owner, 2026-12-19): said last, it wins
        + (" " + figure_style.rule(cfg) if figure_style.rule(cfg) else ""),
        "YouTube metadata, written for search and click-through but always honest about the content: "
        "`title` is the best title (under 70 characters, main keyword near the front, a concrete promise or question "
        "rather than vague hype); `title_options` are 3 alternative titles with clearly different angles; "
        "`description` opens with two sentences that contain the main search keywords (these show in search "
        "results), then a short paragraph on what the viewer will learn, then one line inviting comments. Do not put "
        "timestamps, links or hashtags in the description: chapters and hashtags are appended automatically. "
        "`tags` are 12-18 search phrases a viewer would type, mixing broad and specific ones; `hashtags` are 3 "
        "single-word hashtags without the # sign. Title style of this channel (wins over the title rule above): "
        + title_brief(cfg),
        _clip_rule(cfg),
        "Thumbnail (high click-through design): `thumbnail_lines` is 1-2 very short punchy lines, 2-4 words total, big and "
        "readable (not a repeat of the title, and honest about the content); `thumbnail_highlight` is the single most "
        "important word/phrase from those lines to emphasise. `thumbnail_prompt` is an English prompt for a striking "
        "background: ONE clear subject — ideally a person with a strong, exaggerated emotion (surprise, shock, joy, worry) "
        "that fits the story — shot close, dramatic lighting, bold saturated colours, strong depth with a blurred or simple "
        "high-contrast background, and deliberate empty space on the LEFT third for the text to sit. No text, letters, "
        "words, captions or logos anywhere in the image. "
        + (f"This channel's thumbnail template (it wins over the advice above, keep every thumbnail recognisably the same): {cfg['thumb_template']}. " if cfg.get("thumb_template") else "")
        + (f"The character {cfg['thumb_face']} is on every thumbnail: name them in `thumbnail_cast` and describe them in `thumbnail_prompt`. " if cfg.get("thumb_face") else "")
        + ("`pillar` is the channel's content pillar this video belongs to: exactly one line of the channel's content pillars, copied as "
           "written; it decides the playlist the video goes into. A viewer's memory (a topic starting with the viewer-story series name) belongs "
           "to the pillar about viewers' stories when the channel has one. '' only when the channel has no pillars. ")
        + "`music_mood` is one of: calm, dramatic, upbeat, mysterious, emotional, epic. `music_prompt` is an English "
        "description for an AI music generator of instrumental background music that fits under narration: genre, "
        "instruments, mood, tempo. No vocals, nothing busy.",
    ]
    if cfg.get("content_type") == "book":
        parts.append(
            "This channel ADAPTS A BOOK as a series, one stretch of the book per episode. Where the story rules below "
            "speak of inventing a situation or of a self-contained episode, the book decides instead: the events, "
            "people and outcomes come from the source text you are given, and an episode ends where its plan says, "
            "which is often an open moment that leads into the next one. The rules on HOW to tell it all apply."
        )
    if cfg.get("content_type") == "news":
        parts.append(
            "This is a NEWS video. Open with the news itself in one sentence - what happened, where, when - before any "
            "background. Say when each thing happened, and attribute every claim to its source in the narration "
            "(\"theo Reuters\", \"theo thông báo của Bộ Y tế\"). Use only what the research brief supports; keep "
            "confirmed facts apart from what is alleged or expected, and say so in plain words. Neutral tone: no "
            "opinion, no adjectives that judge, no speculation dressed as fact. Then why it matters to the viewer, "
            "and what happens next. The title states the fact; it must not promise more than the story holds."
        )
    if cfg.get("content_type") not in STORY_KINDS:
        parts.append(REAL_PEOPLE_PICTURES)
        if cfg.get("explainer_graphics"):
            parts.append(EXPLAIN_PLAIN)
        if cfg.get("puppet") and cfg.get("format") != "short":
            parts.append(HOST_LEADS)
    if cfg.get("content_type") in STORY_KINDS:
        parts.append(
            "This channel tells FICTIONAL stories; it is not an informational channel. Each video is one self-contained "
            "episode with the channel's recurring characters: open inside a concrete everyday situation, build the "
            "conflict through what the characters do and say, and end on a turn, a comeback or a punchline. "
            "Open with a choice, a vivid action or a line of conflict. Weave necessary context into the action. "
            "Track elapsed time, what each person knows and who holds each prop. Plant a detail that changes "
            "meaning at the turn. Let one decisive action land in silence before any reaction or second joke. "
            "Cut repeated explanations and leave soon after the changed relationship becomes visible. "
            "For hard physical action, use separate shots of cause, contact detail and reaction. Prefer one or "
            "two active bodies per shot. Maintain eyelines and hand ownership through cuts. "
            + ("Characters speak their own quoted lines directly (one speaker per scene, no 'Mẹ chồng nói:' tag inside "
               "the line). " if cfg.get("dialogue_drama") else
               "Put short lines of dialogue inside the narration, always attributed (\"Mẹ chồng nói: ...\") so that a "
               "single narrator can read every part; never write a bare script with speaker labels. ")
            + "Keep each character's personality and "
            "way of speaking the same from scene to scene. Do not present the story as real events or real people, and do "
            "not add facts, statistics or advice. In `image_prompt`, show the characters in the moment of the scene "
            f"(who is there, what they are doing, {'their posture' if figure_style.style(cfg) else 'their expression'}), repeating each character's full look every time."
        )
        parts.append(
            "HOW TO TELL IT. Enter each moment late and leave it early; the first two sentences already hold a want "
            "and something wrong, and they raise the question the outline names - answer it only near the end. Show, "
            "do not explain: instead of \"she felt hurt\", say what she did with her hands, what she left unsaid, what "
            "she put back in the cupboard. Avoid naming feelings (cảm thấy, nhận ra, nghĩ rằng, biết rằng) when an "
            "action or a detail can carry them. Dialogue is a tug of war, never an exchange of information: each line "
            "probes, dodges, pushes or bluffs, and people rarely say the thing they mean - the viewer should hear what "
            "is under the words. Every character sounds like themselves: their own sentence length, their own pet "
            "phrase used sparingly, the subject they run to when cornered and the one they will not touch - a viewer "
            "should know who is speaking without being told. This is written for the ear: the listener cannot look "
            "back, so it is always clear who is speaking, and a returning character is recognisable in their first "
            "line. "
            + ("Never add speech attribution tags ('Bà nói:', 'Lan khẽ đáp:') - the character's voice and face carry it. "
               if cfg.get("dialogue_drama") else
               "Keep attributions short and in front of the line (\"Bà nói:\", \"Lan khẽ đáp:\") and drop adverb tags "
               "that explain the tone - the line itself and the reading carry it. ")
            + "Never more than three spoken lines in a row without "
            "something happening in the room. Each attempt fails because of what the character did, and the second "
            "failure is worse than the first; nobody is saved by luck. The high point is a choice that costs the "
            "character something, followed by what they DO. The detail planted early pays off at the end, and the last "
            "image or line answers the first. Leave one beat of silence after the turn: do not explain the moral. "
            "Every scene turns something: it ends with the relationship, the hope or the power between the people "
            "in a different place than it began - a scene where nothing changes is cut. Each step is caused by the "
            "one before ('because of that', never 'and then'). Give the viewer what the outline calls the irony "
            "early and let them wait for the character to find out. Who a person really is shows in what they "
            "choose when it costs them, not in what the narrator says about them. Explanations of the past arrive "
            "only when someone uses them as a weapon or a plea, never as a paragraph of background. Concrete nouns "
            "and plain verbs carry it: the cracked rim of the bowl, not 'an old sad thing'; cut adverbs and any "
            "sentence the story survives without."
        )
        # the viewer is never lost, and the episode is closed, not cut off (owner 2026-12-13 after Tập 5: "người dẫn nên
        # giải thích ngay đầu 1 chút", the sold cow was vague, "kết hụt, không có outro")
        parts.append(
            "SET-UP, FACTS AND CLOSE. (1) The opening narration tells a new viewer, in two to four plain sentences, when "
            "and where this is (month and year, the village), who the people are to each other and what is about to "
            "happen or is wanted ('Tháng Chạp năm 1991, ở làng Rơm, nhà ông Cường đang chờ nhà trai bên kia sông gọi về "
            "định ngày ăn hỏi cho cái Hạnh. Nhưng...'), ending on the 'but' that starts the trouble - a striking moment may "
            "come first, but the set-up follows within the first twenty seconds. (2) Every fact the story turns on (what "
            "was sold and why, who owes whom, who is marrying whom, what was promised) is said plainly once, by the "
            "narrator or a character, at the moment it starts to matter - never left for the viewer to guess from a "
            "picture or a half line. (3) After the last story beat and the question to the viewers, the narrator closes "
            f"the episode in one or two short scenes: thanks the listeners for listening and invites them to subscribe to "
            f"{ch.get('name') or 'the channel'} to follow the next episodes - warm and brief, in the channel's own voice.")
        if cfg.get("dialogue_drama"):   # "say what she did with her hands" above is the clip's job here, not the narrator's
            parts.append("On this channel the advice to show rather than explain is done by the PICTURE and the characters' "
                         "own lines: a gesture or an expression goes into a scene's `image_prompt`, never into the narrator's words.")
        bible = castlib.bible(ch.get("id"), ch.get("serial", ""), ch.get("_own") or ())
        if bible:
            parts.append(bible)
    for label, key in (("Niche", "niche"), ("Content pillars of the channel (one per line)", "topics"), ("Audience", "audience"), ("Tone", "tone"), ("Narration", "narrator"), ("Recurring characters", "characters"), ("Channel brief from the owner", "script_rules")):
        if cfg.get(key):
            parts.append(f"{label}: {cfg[key]}")
    perf = performance_block(ch)
    if perf:
        parts.append(perf)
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
        "sentence describing small, gentle motion of what is ALREADY in the picture and a slow camera move (e.g. 'snow "
        "drifts down, the fox turns its head, slow push in'). The video model invents whatever the sentence lets it: "
        "never write that someone arrives, enters, walks in or appears, or that a crowd gathers; never move an object "
        "nobody is holding; keep the camera steady or a slow push in (a pan or a turn shows parts of the place the "
        "picture does not have, and the model fills them with new people). Name who moves by what they do, so the "
        "model has nothing to add, and name every person by their name, never 'the young woman' or 'the old man in "
        "indigo' (a video model cannot tell who that is and draws a stranger). Choose scenes whose picture already holds the moment (a face, a hand at work, fire, "
        "rain, a few people), not ones that need someone to come or go. For every other scene it is an empty string."
    )


RATES_FILE = "voice_rates.json"   # in the data folder: {voice key: {"rate", "videos"}}


def voice_key(cfg: dict) -> str:
    """The voice a channel reads with, as one key: engine, voice, language (one voice reads each language at its own pace)."""
    from . import tts

    voice = str(cfg.get("voice_api") or cfg.get("tts_voice") or "")
    return f"{tts.engine_for(cfg)}|{voice}|{cfg.get('language') or ''}"


def _rates() -> dict:
    from .. import config

    try:
        return json.loads((config.DATA / RATES_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def note_rate(cfg: dict, vid: int, units: int, seconds: float) -> float | None:
    """A finished long video's pace: units of narration (words, or characters) per second of the whole video, pauses
    included. Kept per voice (the last few videos, one entry each however often a video is rendered again), so the
    next script is written to the length it will really have (RO's Jora read 3381 words in 42 minutes where the
    language's 2.5 words a second promised 22, 2026-12-19)."""
    from .. import config

    if cfg.get("format") == "short" or units < 200 or seconds < 120:
        return None
    rates = _rates()
    k = voice_key(cfg)
    row = rates.get(k) or {}
    by = {str(a): float(b) for a, b in (row.get("by_video") or {}).items()}
    by.pop(str(vid), None)
    by[str(vid)] = round(units / seconds, 4)
    by = dict(list(by.items())[-5:])
    rates[k] = {"rate": round(sum(by.values()) / len(by), 4), "videos": len(by), "by_video": by}
    f = config.DATA / RATES_FILE
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(rates, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(f)
    return rates[k]["rate"]


def units_per_sec(cfg: dict) -> float:
    """How many words (or characters) fit in one second of this channel's finished video: measured on its own voice
    when it has made a video (note_rate), else the language's rate from languages.json (no pauses in that one)."""
    got = (_rates().get(voice_key(cfg)) or {}).get("rate")
    return float(got) if got else float(languages.get(cfg["language"])["units_per_sec"])


def _budget(cfg: dict) -> tuple[int, float]:
    seconds = cfg["duration_sec"] if cfg["format"] == "short" else cfg["duration_min"] * 60
    return int(seconds * units_per_sec(cfg)), float(seconds)


def length_of(cfg: dict, sb: dict) -> tuple[int, int]:
    """(units of narration in this script, units the channel's length allows) - words, or characters for Japanese."""
    lang = languages.get(cfg["language"])
    text = " ".join(sc.get("narration", "") for sc in sb.get("scenes", []))
    used = len(re.sub(r"\s+", "", text)) if lang["unit"] == "characters" else len(text.split())
    return used, _budget(cfg)[0]


def fit_length(ch: dict, sb: dict, log=print, research_text: str = "") -> dict:
    """Cut a script that runs well past the channel's length back to it (adaptations of a long source
    tend to keep too much). Tries twice; returns the shortest version it got."""
    cfg = ch["config"]
    lang = languages.get(cfg["language"])
    for _ in range(2):
        used, allowed = length_of(cfg, sb)
        if used <= allowed * 1.3:
            break
        log(f"Kịch bản dài {used} {lang['unit']}, kênh đặt khoảng {allowed}: cắt gọn lại...")
        shorter = rewrite(
            ch, sb,
            f"This script is {used} {lang['unit']} of narration but the video must be about {allowed} (never more than "
            f"{int(allowed * 1.2)}). Cut it down to that: drop whole scenes that do not turn the story, merge scenes "
            "that do the same job, shorten what stays. Keep the opening hook, every turning point, the best lines of "
            "dialogue and the planned last beat. Do not summarise in the abstract - what remains is still told as "
            "scenes. Fewer scenes, not thinner ones.",
            [], lambda m: None, research_text,
        )
        if length_of(cfg, shorter)[0] >= used:
            break
        sb = {**sb, **shorter}
    return sb


def _clean_scenes(scenes) -> list[dict]:
    """CLI providers are not schema-enforced: keep usable scenes and fill in what is safe to default."""
    out = []
    for sc in scenes if isinstance(scenes, list) else []:
        if not isinstance(sc, dict) or not str(sc.get("narration") or "").strip():
            continue
        narration = str(sc["narration"]).strip()
        item = {
            "narration": narration,
            "spoken": str(sc.get("spoken") or narration),
            "image_prompt": str(sc.get("image_prompt") or narration),
            "motion": sc.get("motion") if sc.get("motion") in MOTIONS else MOTIONS[len(out) % len(MOTIONS)],
            "video_prompt": str(sc.get("video_prompt") or ""),
        }
        if sc.get("chapter"):
            item["chapter"] = chapter_name(sc["chapter"])
        out.append(item)
    return out


def research(ch: dict, topic: str, notes: str, existing: list[str], log=print) -> tuple[str, str]:
    """Look the subject up on the web before writing. With an empty `topic` the AI first picks one that fits
    the channel. Returns (topic, research brief)."""
    cfg = ch["config"]
    lang = languages.get(cfg["language"])
    about = "\n".join(f"{label}: {cfg[key]}" for label, key in (("Niche", "niche"), ("Content pillars (one per line)", "topics"), ("Audience", "audience"), ("Tone", "tone"), ("Narration", "narrator"), ("Recurring characters", "characters"), ("Channel brief from the owner", "script_rules")) if cfg.get(key))
    if cfg.get("content_type") in STORY_KINDS:
        return _story_premise(ch, topic, notes, existing, about, log)
    seconds = cfg["duration_sec"] if cfg["format"] == "short" else cfg["duration_min"] * 60
    system = (
        f"You are the researcher for the YouTube channel \"{ch['name']}\", which publishes in {lang['name']}. Before a "
        "script is written you look the subject up on the web and hand the writer a brief they can trust. Search "
        "in the language where the best sources are (often English or the channel's language), prefer primary and "
        "reputable sources, cross-check surprising numbers, and note the year of time-sensitive facts. Never present "
        "a guess as a fact: if you could not confirm something, say so."
    )
    news = cfg.get("content_type") == "news"
    if news:
        import datetime as _dt

        system += (
            f"\n\nThis is a NEWS channel and today is {_dt.date.today().isoformat()}. Report only what happened in the "
            "last three days (older facts only as background, marked as such). Every bullet says WHEN it happened and "
            "WHICH outlet or official body reported it; the main claim needs at least two independent sources. Keep "
            "what is confirmed apart from what is alleged, expected or rumoured, and drop anything you cannot date."
        )
    if topic:
        task = f"Research this video topic: {topic}"
    else:
        done = "\n".join(f"- {t}" for t in existing[-60:] if t) or "(none yet)"
        # hot first, where the channel can still win (the owner, 2026-12-19: a story ten months old that every channel
        # had covered was picked as "timely"): what the audience talks about and searches now, checked against how
        # many videos already explain it
        task = (
            "First choose ONE video topic for this channel, inside its niche and content pillars, not overlapping with "
            f"videos the channel already made:\n{done}\n"
            "Choose it like this:\n"
            f"1. Search the web (news, search-trend and social posts) in {lang['name']} and in the audience's country for "
            "subjects inside these pillars that people are talking about or searching for in the LAST 14 DAYS and that "
            "are rising, not fading. Note 3 to 5 candidates with the date each became news.\n"
            f"2. For each candidate, look on YouTube (search results of the last weeks, in {lang['name']}) how many videos "
            "already explain it, from which channels, and how they did.\n"
            "3. Pick the candidate that is rising and still lacks a good video of this channel's kind. A subject the "
            "audience has followed for months, or one many channels already explained, only with an angle nobody has "
            "made yet - else drop it. If no hot candidate fits, choose a lasting, little-known subject in the pillars "
            "that people search for all year.\n"
            "Then research the topic you chose."
        )
        if news:
            task = (
                "First search the web for what happened in this channel's niche in the last 48 hours and choose the ONE "
                "story that matters most to its audience (or is most talked about), not overlapping with videos the "
                f"channel already made:\n{done}\nThen research that story."
            )
    prompt = (
        f"CHANNEL\n{about or '(no details given)'}\n\n{task}\n"
        + (f"Notes from the channel owner: {notes}\n" if notes else "")
        + f"\nThe video will be about {int(seconds)} seconds of narration, so gather enough for that and no more.\n\n"
        "Answer in exactly this layout, in plain text:\n"
        f"TOPIC: <the video topic as one line in {lang['name']}>\n"
        "ANGLE: <one sentence: the specific angle or promise of the video>\n"
        + ("" if topic or news else "WHY: <in Vietnamese, one or two sentences: why this topic now - what made it hot and when "
           "(or why it is a lasting search), and how many videos already cover it>\n")
        + 
        "BRIEF:\n"
        "- 8 to 15 bullet points of concrete, checkable facts, numbers, names, dates and short examples, each ending with its source URL in parentheses\n"
        "- then a line 'UNCERTAIN:' followed by anything you could not confirm or where sources disagree (or 'none')\n"
        "Write the bullet points in English or in the channel's language, whichever keeps names and numbers exact."
    )
    log(f"AI đang {'chọn chủ đề và ' if not topic else ''}tìm hiểu trên web ({llm.describe('writer')})...")
    text, used_web = llm.research(system, prompt)
    chosen, brief = topic, text
    lines = text.splitlines()
    for i, line in enumerate(lines):
        label = line.strip().lstrip("*# ").upper()
        if label.startswith("TOPIC") and ":" in line and not topic:
            chosen = line.split(":", 1)[1].strip().strip("*").strip()
        if label.startswith("BRIEF"):
            head = [ln for ln in lines[:i] if ln.strip().lstrip("*# ").upper().startswith(("ANGLE", "WHY"))]
            why = next((ln.split(":", 1)[1].strip() for ln in head if ln.strip().lstrip("*# ").upper().startswith("WHY") and ":" in ln), "")
            if why:
                log(f"Lý do chọn chủ đề: {why[:400]}")
            brief = "\n".join(head + lines[i + 1 :]).strip()
            break
    if not chosen:
        raise ScriptError("AI không chọn được chủ đề. Hãy nhập chủ đề cho video này.")
    if not used_web:
        brief = "(Lưu ý: nhà cung cấp AI này không tìm kiếm web, nội dung dưới đây là kiến thức sẵn có của model.)\n" + brief
    return chosen[:200], brief[:12000]


PREMISE_SCHEMA = {
    "type": "object",
    "properties": {k: {"type": "string"} for k in ("topic", "premise", "hook", "question", "want", "stakes", "bond", "subtext", "irony", "try1", "try2", "crisis", "climax", "turn", "plant", "ending")},
    "required": ["topic", "premise", "hook", "question", "want", "stakes", "bond", "subtext", "irony", "try1", "try2", "crisis", "climax", "turn", "plant", "ending"],
    "additionalProperties": False,
}


def _story_premise(ch: dict, topic: str, notes: str, existing: list[str], about: str, log=print) -> tuple[str, str]:
    """Story channels need no web research: the AI invents this episode's premise (or outlines the one given)."""
    lang = languages.get(ch["config"]["language"])
    done = "\n".join(f"- {t}" for t in existing[-80:] if t) or "(none yet)"
    log(f"AI đang {'nghĩ ý tưởng cho tập mới' if not topic else 'lên dàn ý cho tập này'} ({llm.describe('writer')})...")
    out = _ask(
        f"You are the story editor of the YouTube channel \"{ch['name']}\", a channel of short fictional episodes in "
        f"{lang['name']} with recurring characters. You plan one episode at a time. A good episode starts from a small, "
        "recognisable everyday situation, lets the characters clash in a way that fits who they are, and turns on "
        "something the viewer did not see coming. Fresh situations matter: never reuse the conflict of an earlier episode.\n\n"
        "Plan it as a chain of cause and effect, not a list of incidents:\n"
        "- `premise`: the whole episode in one line of the form 'this trait or choice leads to that outcome' "
        "(\"pride that cannot ask for help ends up alone at the table\"). Everything in the episode proves it; cut what does not.\n"
        "- `stakes`: who wants what from whom, what happens if they do not get it, and why it has to be today.\n"
        "- `bond`: why neither of the two can simply walk away from the other (the house, the child, the debt, the "
        "love under it). Without it there is no drama, only a quarrel.\n"
        "- `irony`: one thing the VIEWER is shown early that a character does not know. A secret the audience is "
        "in on turns waiting into suspense; a surprise lasts one second, suspense lasts the whole episode.\n"
        "- `hook`: the opening moment, entered as late as possible - someone already wants something and something is "
        "already wrong. No scene-setting, no waking up, no weather.\n"
        "- `question`: the one thing the viewer must stay to find out. It is raised in the first ten seconds and "
        "answered only near the end.\n"
        "- `want`: what the main character concretely tries to get in this episode.\n"
        "- `subtext`: for each of the two main characters, what they say they want versus what they really want and "
        "why they cannot say it (pride, fear, love they do not know how to show). The clash is between the unsaid things.\n"
        "- `try1`: the first attempt and how it fails. `try2`: the second attempt, which fails WORSE - and because of "
        "what the character did, never by bad luck. No coincidence may rescue anyone.\n"
        "- `crisis`: a real either/or the main character faces, where both choices cost something.\n"
        "- `climax`: the choice they make and the thing they DO because of it. It must be their own act.\n"
        "- `turn`: the reversal - the situation flips to its opposite at the same moment a character finally sees "
        "what they had wrong about the other. The viewer did not see it coming but, looking back, it could not have "
        "gone any other way: surprising and inevitable.\n"
        "- `plant`: one small concrete detail or object shown early and what it turns out to mean at the end.\n"
        "- `ending`: what is different between these people now, and the closing image or line - ideally echoing the opening.",
        f"CHANNEL\n{about or '(no details given)'}\n\nEPISODES ALREADY MADE\n{done}\n\n"
        + (f"Outline this episode: {topic}\n" if topic else "Invent the next episode. Pick one of the channel's content pillars and find a new situation inside it.\n")
        + (f"Notes from the channel owner: {notes}\n" if notes else "")
        + (castlib.bible(ch.get("id"), ch.get("serial", ""), ch.get("_own") or ()) + "\n" if castlib.bible(ch.get("id"), ch.get("serial", ""), ch.get("_own") or ()) else "")
        + f"\nWrite every field in {lang['name']}: `topic` is the episode title idea in one line; every other field is one or two sentences.",
        PREMISE_SCHEMA,
        max_tokens=4000,
    )
    chosen = topic or str(out.get("topic") or "").strip()
    if not chosen:
        raise ScriptError("AI không nghĩ ra được ý tưởng. Hãy nhập chủ đề cho video này.")
    brief = "\n".join(f"{label}: {out.get(key, '')}" for label, key in (
        ("Ý chính của tập (một câu)", "premise"), ("Mở đầu (vào thẳng tình huống)", "hook"), ("Câu hỏi giữ chân người xem", "question"),
        ("Nhân vật chính muốn gì", "want"), ("Được mất và vì sao phải hôm nay", "stakes"), ("Vì sao không ai bỏ đi được", "bond"),
        ("Điều không nói ra", "subtext"), ("Điều người xem biết mà nhân vật chưa biết", "irony"), ("Thử lần 1 - thất bại", "try1"), ("Thử lần 2 - tệ hơn", "try2"), ("Thế khó phải chọn", "crisis"),
        ("Cao trào (lựa chọn và hành động)", "climax"), ("Bước ngoặt", "turn"), ("Chi tiết gieo trước - gặt sau", "plant"), ("Kết", "ending")) if out.get(key))
    return chosen[:200], "DÀN Ý TẬP NÀY (do AI nghĩ, bạn sửa được)\n" + brief


def _research_block(research_text: str) -> str:
    if research_text.startswith("CHUYỂN THỂ SÁCH"):
        return (
            "\nADAPTATION BRIEF. This episode adapts the stretch of a book given below (\"NGUYÊN TÁC\"). Follow the "
            "plan for THIS episode (what to keep, what to drop, where it ends) and stay faithful to the source: its "
            "events, their order, the names, who says and does what, and how it turns out. Do not invent plot, "
            "characters or facts, and do not run past the episode's planned ending into the next episode. Compress "
            "hard - this is a few minutes, not a reading: keep the scenes that turn the story, merge the ones that "
            "repeat, drop description and digressions. Turn inner thoughts into what the person does, chooses or "
            "says; keep the book's best lines of dialogue close to the original, shortened; a letter, message or sign "
            "is read out with a lead-in (\"Bức thư viết:\"). Unless this is the opening episode, start with one or two "
            "sentences that remind the viewer where things stood, then go straight into the scene. End on the "
            "planned last beat; no 'to be continued' speech.\n" + research_text.strip() + "\n"
        )
    if research_text.startswith("DÀN Ý"):
        return f"\nEPISODE OUTLINE (agreed for this episode, possibly edited by the channel owner; follow it):\n{research_text.strip()}\n"
    if not research_text.strip():
        return ""
    return (
        "\nRESEARCH BRIEF (gathered from the web for this video, possibly edited by the channel owner). Base every "
        "factual claim on it; do not add numbers, names or dates that are not in it; treat anything under UNCERTAIN "
        f"as unconfirmed and either leave it out or say it is unconfirmed.\n{research_text.strip()}\n"
    )


def generate(ch: dict, topic: str, notes: str, log=print, research_text: str = "", split: bool = False) -> dict:
    """Return a storyboard dict: metadata + scenes. `split`: the director may make it the first part of a serial
    (sb["parts"]: one line per video, when it chose more than one)."""
    if not has_key():
        log("Chưa cấu hình AI viết kịch bản: dùng kịch bản mẫu (chế độ chạy thử).")
        return demo_storyboard(ch, topic)
    cfg = ch["config"]
    lang = languages.get(cfg["language"])
    units, seconds = _budget(cfg)
    system = _system(ch)
    brief = f"Topic: {topic}\n" + (f"Notes from the channel owner: {notes}\n" if notes else "") + _research_block(research_text)
    shape = next_structure(ch) if cfg["format"] != "short" and cfg.get("content_type") not in STORY_KINDS else ""
    if shape:   # (owner 2026-12-20: not the same template every upload)
        brief += (f"\nSTRUCTURE OF THIS VIDEO (the channel's recent videos were told other ways): {STRUCTURES[shape]} "
                  "The first thirty seconds still open on the most gripping question of the story, with no greeting and "
                  "no channel introduction, and tell a new viewer who, when and where within them.\n")

    if cfg["format"] == "short" or seconds <= 180:
        kind = "vertical YouTube Short" if cfg["format"] == "short" else "short video"
        log(f"Đang viết kịch bản ({llm.describe('writer')})...")
        sb = _ask(system, f"{brief}\nWrite a complete {kind} of about {int(seconds)} seconds: roughly {units} {lang['unit']} of narration in total.", SHORT_SCHEMA)
    else:
        # a channel with a range (duration_min..duration_max): the writer picks the length this story needs
        lo, hi = int(cfg["duration_min"]), int(cfg.get("duration_max") or 0)
        choose = hi > lo
        # (owner, 2026-12-20: the Japanese explainer's 11 chapters in 14 minutes were too many - a channel says how long a part runs)
        n_chapters = max(3, round((hi * 60 if choose else seconds) / max(60, int(cfg.get("chapter_seconds") or 100))))
        # a story channel that allows serials (max_parts): the director may tell a big story over several videos
        most = min(5, int(cfg.get("max_parts") or 1)) if split and cfg.get("content_type") in STORY_KINDS else 1
        schema = dict(OUTLINE_SCHEMA, properties=dict(OUTLINE_SCHEMA["properties"]), required=list(OUTLINE_SCHEMA["required"]))
        if choose:
            schema["properties"]["minutes"] = {"type": "integer"}
            schema["required"].append("minutes")
        if most > 1:
            schema["properties"]["parts"] = {"type": "array", "items": {"type": "string"}}
            schema["required"].append("parts")
        log(f"Đang lập dàn ý ({llm.describe('writer')})...")
        sb = _ask(
            system,
            f"{brief}\n"
            + (f"You direct this story: decide whether it is told in ONE video or as a serial of 2 to {most} videos. Most "
               "stories fit one video - split only when the story truly holds that much (several turns, a conflict that "
               "grows over time), never to stretch a small one. `parts`: one line per video saying what that video covers "
               "and how it ends (a single line when it is one video). Each part is a whole episode with its own rise and "
               "turn; every part but the last ends on a question that makes the viewer want the next; the last one "
               "resolves everything. Everything below (length, metadata, chapters) is for the FIRST video only. "
               if most > 1 else "")
            + (f"Plan a video of {lo} to {hi} minutes: choose the length THIS story needs (a lean story is shorter, never "
               f"padded to fill time) and give it in `minutes`. " if choose else f"Plan a {cfg['duration_min']}-minute video. ")
            + f"Give the metadata and an outline of {n_chapters} chapters. "
            "A chapter `heading` is a short name only - no times, time ranges or numbering (real time stamps are added automatically). "
            "The first chapter opens with the hook; the last one closes with a payoff and a natural call to action.",
            schema,
            max_tokens=8000,
        )
        plan = [str(x).strip() for x in sb.pop("parts", None) or [] if str(x).strip()][:most]
        if len(plan) > 1:
            sb["parts"] = plan
            log(f"Đạo diễn chia câu chuyện thành {len(plan)} phần.")
        asked = sb.pop("minutes", None)
        if choose:
            minutes = max(lo, min(hi, int(asked or hi)))
            sb["minutes"] = minutes
            units, seconds = _budget({**cfg, "duration_min": minutes})
            log(f"Biên kịch chọn độ dài {minutes} phút (kênh cho {lo}–{hi} phút).")
        chapters = [c for c in sb.pop("chapters", None) or [] if isinstance(c, dict) and c.get("heading")]
        if not chapters:
            raise ScriptError("AI không trả về dàn ý. Hãy thử lại.")
        per = math.ceil(units / len(chapters))
        outline = "\n".join(f"{i + 1}. {c['heading']}: {c.get('summary', '')}" for i, c in enumerate(chapters))
        sb["scenes"] = []
        for i, c in enumerate(chapters):
            log(f"Đang viết chương {i + 1}/{len(chapters)}: {c['heading']}")
            tail = " ".join(s["narration"] for s in sb["scenes"][-2:])
            part = _ask(
                system,
                f"{brief}\nVideo title: {sb['title']}\nFull outline:\n{outline}\n\n"
                f"Write the scenes for chapter {i + 1} (\"{c['heading']}\") only: about {per} {lang['unit']} of narration. "
                + (f"The previous chapter ended with: \"{tail}\" Continue smoothly without repeating it." if tail else "This is the opening of the video."),
                CHAPTER_SCHEMA,
            )
            for s in _clean_scenes(part.get("scenes")):
                s["chapter"] = chapter_name(c["heading"])
                sb["scenes"].append(s)
    sb["scenes"] = _clean_scenes(sb.get("scenes"))
    if not sb["scenes"]:
        raise ScriptError("Kịch bản không có cảnh nào.")
    sb["title"] = str(sb.get("title") or topic)
    budget = int(cfg.get("ai_clips") or 0)  # chapters are written separately, so enforce the total here
    for sc in sb["scenes"]:
        if sc.get("video_prompt") and budget > 0:
            budget -= 1
        else:
            sc["video_prompt"] = ""
    if shape:
        sb["structure"] = shape
        used_structure(ch, shape)
    return sb


REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["approve", "revise"]},
        "score": {"type": "integer"},
        "summary": {"type": "string"},
        "issues": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "scene": {"type": "integer"},
                    "severity": {"type": "string", "enum": ["high", "medium", "low"]},
                    "problem": {"type": "string"},
                    "fix": {"type": "string"},
                },
                "required": ["scene", "severity", "problem", "fix"],
                "additionalProperties": False,
            },
        },
        "fact_checks": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["verdict", "score", "summary", "issues", "fact_checks"],
    "additionalProperties": False,
}

REVISE_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "description": {"type": "string"},
        "thumbnail_lines": {"type": "array", "items": {"type": "string"}},
        "thumbnail_highlight": {"type": "string"},
        "scenes": {
            "type": "array",
            "items": {
                "type": "object",
                # action: "edit" the scene at index, "delete" it, or "insert" a new scene right after it
                "properties": {"index": {"type": "integer"}, "action": {"type": "string", "enum": ["edit", "delete", "insert"]},
                               "narration": {"type": "string"}, "spoken": {"type": "string"}, "image_prompt": {"type": "string"}},
                "required": ["index", "action", "narration", "spoken", "image_prompt"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["title", "description", "thumbnail_lines", "thumbnail_highlight", "scenes"],
    "additionalProperties": False,
}


def _script_text(sb: dict) -> str:
    # a scene with no `spoken` is read from its narration (jobs: sc.get("spoken") or sc["narration"]): shown so. Shown
    # empty, the reviewer took it for a line the voice would skip and held #135 (2026-12-19) under 7 for it twice
    head = {k: sb.get(k) for k in ("title", "title_options", "description", "tags", "thumbnail_lines", "thumbnail_highlight")}
    scenes = "\n".join(
        f"[{i}]{' (' + sc['chapter'] + ')' if sc.get('chapter') else ''}\n  narration: {sc['narration']}\n  spoken: {sc.get('spoken') or sc['narration']}\n  image_prompt: {sc['image_prompt']}"
        for i, sc in enumerate(sb["scenes"])
    )
    return json.dumps(head, ensure_ascii=False, indent=1) + "\n\nSCENES\n" + scenes


# News and map/data explainers are watched to be understood: the owner, 2026-12-20, on JP #133 (245 scenes of 4.8 s,
# 132 maps and charts cut away before they could be read, every map before its animation ended): "1 cảnh dài hơn và
# tập trung hơn". One idea per scene, a map or a chart held while the narration talks about it.
def calm_pace(cfg: dict) -> bool:
    """A long video of a news or map-and-data channel: scenes of one idea, held long enough to read."""
    return cfg.get("format") != "short" and bool(cfg.get("explainer_graphics") or cfg.get("content_type") == "news")


CALM_SCENES = (
    "Each scene is ONE IDEA under one picture: two or three sentences (roughly 8-15 seconds read aloud) that stay on "
    "the same subject, so the viewer has time to look at the picture and read what is on it. A passage about a map or "
    "a chart (a route, a share, a price, a comparison) is ONE scene that carries everything said about it (10-20 "
    "seconds), never split sentence by sentence. Start a new scene when the subject changes, not at every sentence. ")

# how long a shot stays on screen (seconds): (at least, at most). A map's animation (geomap.py: the globe turns 1.4 s,
# the route draws, the stops pop up, the flow starts at 4.8 s) needs ~7 s before it can be read; a chart builds in ~2 s.
SHOT_HOLD = {"photo": (6.0, 16.0), "map_route_full": (12.0, 24.0), "chart_bar": (9.0, 22.0), "split_compare": (10.0, 22.0),
             "flow_chain": (10.0, 22.0), "stat_big": (6.0, 16.0), "before_after": (8.0, 20.0), "donut": (9.0, 22.0),
             "unit_grid": (8.0, 20.0), "line_chart": (10.0, 22.0),
             "case_board": (9.0, 20.0), "case_doc": (8.0, 18.0), "case_timeline": (8.0, 18.0), "case_phone": (8.0, 18.0),
             "case_testimony": (8.0, 16.0),
             "cross_section": (9.0, 20.0), "collage": (9.0, 18.0)}
SHOT_MAX = 30.0

# what a full-screen graphic may say, so its type can be big enough to read on a phone (owner, 2026-12-20: a flow of
# five stages in small type over empty boxes, "chữ bé thì người xem video thấy đc k")
GRAPHIC_TEXT = (
    "READABLE ON A PHONE: a graphic is read in a few seconds on a small screen, in big type, so it carries few words: "
    "a stage name or heading at most 8 Japanese/Chinese characters or 3 words; a detail or point at most 14 characters "
    "or 6 words, one line of meaning; a metric at most 10 characters ('約6.1倍', '1,224万kL', '+4.4%'); a title at most "
    "18 characters or 8 words. Never copy the narration's sentence onto the graphic: the voice says it, the graphic "
    "shows only the names and the numbers. ")

SHOTS_SCHEMA = {"type": "object", "properties": {"shots": {"type": "array", "items": {"type": "object", "properties": {
    "first": {"type": "integer"}, "last": {"type": "integer"}, "show": {"type": "integer"}},
    "required": ["first", "last", "show"], "additionalProperties": False}}}, "required": ["shots"], "additionalProperties": False}


def _visual(sc: dict) -> str:
    g = sc.get("graphic") or {}
    return str(g.get("kind")) if g.get("kind") in SHOT_HOLD else "photo"


def _own_start(tl: dict, sc: dict, prev: dict | None) -> bool:
    """A scene that must open a shot of its own: a new chapter, a date or place label, a card, an AI clip."""
    return bool(prev is None or sc.get("chapter") != prev.get("chapter") or tl.get("mark") or tl.get("cards") or tl.get("clip"))


def plan_shots(ch: dict, sb: dict, timeline: list[dict], log=print) -> int:
    """Group the scenes of a calm-paced video into shots: runs of scenes on one idea that keep ONE picture on screen
    (`show`, one of them) while their lines are read, each long enough to read and to finish its animation
    (SHOT_HOLD). Voices and subtitles stay scene by scene; only the picture is held. Stored on the scenes: the first
    scene of a shot carries span={to, show}, the others in_span=<first>. Returns how many scenes joined a shot."""
    scenes = sb.get("scenes") or []
    n = len(scenes)
    for sc in scenes:
        sc.pop("span", None)
        sc.pop("in_span", None)
    if n < 4 or len(timeline) != n:
        return 0
    durs = [float(t.get("dur") or 0) for t in timeline]
    must = [_own_start(timeline[i], scenes[i], scenes[i - 1] if i else None) for i in range(n)]
    lang_name = languages.get((ch.get("config") or {}).get("language") or "en")["name"]

    def label(i: int) -> str:
        g = scenes[i].get("graphic") or {}
        v = _visual(scenes[i])
        if v == "map_route_full":
            return "MAP " + str(g.get("title") or "") + " [" + " > ".join(str(s.get("name")) for s in g.get("stops") or []) + "]"
        return v.upper() + " " + str(g.get("title") or "") if v != "photo" else "photo: " + str(scenes[i].get("image_prompt") or "")[:90]

    listing = "\n".join(f"[{i}]{' NEW SHOT' if must[i] else ''} {durs[i]:.1f}s | {label(i)} | {(scenes[i].get('narration') or '')[:150]}" for i in range(n))
    out = {}
    try:
        out = _ask(
            f"You are the film editor of a {lang_name} news and data-explainer video. Viewers said the picture changes so "
            "often that they cannot read the maps and charts before they are gone, and the maps cut away before their "
            "animation ends. Group the scenes into SHOTS: a run of consecutive scenes about ONE idea that keeps ONE "
            "picture on screen while all their lines are read. For each shot give `first`, `last` and `show` (the scene "
            "whose picture is kept, between first and last). Rules: every scene belongs to exactly one shot, in order; a "
            "scene marked NEW SHOT always starts one; length (the sum of its scenes' seconds): a MAP shot at least "
            f"{SHOT_HOLD['map_route_full'][0]:.0f} s, a chart / comparison / chain at least {SHOT_HOLD['chart_bar'][0]:.0f} s, "
            f"a photo shot {SHOT_HOLD['photo'][0]:.0f}-{SHOT_HOLD['photo'][1]:.0f} s, none over {SHOT_MAX:.0f} s. Keep the chart "
            "whose numbers the lines of the shot say; when two maps of the same places come close together keep one and "
            "let it stay; never show the same map twice in a row; keep the video varied (map, photo, chart...), and "
            "never drop a chart whose numbers are not shown elsewhere unless it would be on screen under 5 s.",
            f"TITLE: {sb.get('title', '')}\n\nSCENES ([index] seconds | picture | narration):\n{listing}",
            SHOTS_SCHEMA, max_tokens=16000) or {}
    except Exception as e:  # noqa: BLE001 - the plain rule below still holds the pictures that are too short
        log(f"Gộp cảnh: AI chưa chia được ({str(e)[:120]}); dùng quy tắc giữ hình tối thiểu.")
    # the editor's shots, checked: in order, no gap, no overlap, a NEW SHOT scene always first, none too long
    heads: dict[int, tuple[int, int]] = {}
    i = 0
    for s in sorted((x for x in out.get("shots") or [] if isinstance(x, dict)), key=lambda x: int(x.get("first", -1))):
        try:
            a, b, show = int(s["first"]), int(s["last"]), int(s["show"])
        except (KeyError, TypeError, ValueError):
            continue
        if a != i or b < a or b >= n:
            continue
        for k in range(a + 1, b + 1):
            if must[k]:
                b = k - 1
                break
        heads[a] = (b, show if a <= show <= b else a)
        i = b + 1
    k = 0
    while k < n:   # what the editor left out: a shot of its own each
        if k not in heads:
            heads[k] = (k, k)
        k = heads[k][0] + 1
    # none too long: split at the scene nearest the middle, each half shows its own picture
    for a in sorted(heads):
        b, show = heads[a]
        while sum(durs[a:b + 1]) > SHOT_MAX and b > a:
            half, acc, m = sum(durs[a:b + 1]) / 2, 0.0, a
            while m < b and acc + durs[m] < half:
                acc += durs[m]
                m += 1
            m = max(a + 1, m)
            heads[a] = (m - 1, show if show < m else a)
            heads[m] = (b, show if show >= m else m)
            a, (b, show) = m, heads[m]
    # the plain rule: a map or chart still shorter than it needs keeps the screen through the next shots of plain
    # pictures (never across a NEW SHOT scene, never over a map or a chart)
    order = sorted(heads)
    for idx, a in enumerate(order):
        if a not in heads:
            continue
        b, show = heads[a]
        need = SHOT_HOLD[_visual(scenes[show])][0]
        nxt = order[idx + 1:] if idx + 1 < len(order) else []
        for c in nxt:
            if c not in heads or sum(durs[a:b + 1]) >= need or must[c] or _visual(scenes[heads[c][1]]) != "photo":
                break
            if sum(durs[a:heads[c][0] + 1]) > SHOT_MAX:
                break
            b = heads.pop(c)[0]
        heads[a] = (b, show)
    # a video carried by its graphics has a few pictures, put there on purpose (its people, its places): one read long
    # enough by itself is not kept under the chart beside it, when that chart has its time without it (JP #144,
    # 2026-12-22: five of its twelve pictures, two of the engineer who comes back, were never on screen)
    if sum(_visual(sc) == "photo" for sc in scenes) <= min(16, n // 2):
        for a in sorted(heads):
            b, show = heads[a]
            need = SHOT_HOLD[_visual(scenes[show])][0]
            if _visual(scenes[show]) == "photo":
                continue
            while a < show and _visual(scenes[a]) == "photo" and durs[a] >= SHOT_HOLD["photo"][0] and sum(durs[a + 1:b + 1]) >= need:
                heads[a] = (a, a)
                a += 1
                heads[a] = (b, show)
            while b > show and _visual(scenes[b]) == "photo" and durs[b] >= SHOT_HOLD["photo"][0] and sum(durs[a:b]) >= need:
                heads[b] = (b, b)
                b -= 1
                heads[a] = (b, show)
    joined = 0
    for a, (b, show) in heads.items():
        if b > a or show != a:
            scenes[a]["span"] = {"to": b, "show": show}
        for m in range(a + 1, b + 1):
            scenes[m]["in_span"] = a
            joined += 1
    shots = len(heads)
    kept = sum(1 for a, (b, s) in heads.items() if _visual(scenes[s]) != "photo")
    log(f"Gộp cảnh cho dễ theo dõi: {n} câu thành {shots} cảnh (trung bình {sum(durs) / max(1, shots):.1f} giây), "
        f"{kept} cảnh bản đồ/biểu đồ được giữ đủ lâu.")
    return joined


# owner, 2026-12-22 (JP #144 read seven cable names in one breath): "trình bày và cách diễn đạt thực sự dễ hiểu và thú vị"
EXPLAIN_PLAIN = (
    "EXPLAIN IT SO ANYONE ENJOYS IT. The viewer is clever but knows nothing of the subject, hears each line once and is "
    "free to leave. (a) ONE everyday comparison carries the whole video (a country's cable landings are the front doors of "
    "a house, a strait is a single till at a busy shop): give it early, name the technical thing once beside it, then go "
    "on speaking in the comparison's words, and bring it back in the answer. (b) One idea and at most ONE number a "
    "scene; make the number felt with a comparison anybody can picture that is correct arithmetic (a third of the way "
    "round the Earth), and leave out every number, model name and code name the story does not need: the graphic can show them. "
    "Never read out a list of names. (c) Lead with the question or the consequence, then the reason: 'the line was cut, "
    "yet nothing stopped. Why?' At least every fourth scene opens a small question that the next scene answers. (d) Say "
    "what it means for the viewer's own day - the phone, the shop, the bill - wherever the brief supports it. (e) Follow "
    "ONE thing (one cable, one ship, one parcel) from start to end instead of describing all of them. (f) Plain spoken "
    "sentences, verbs before nouns, no officialese; a source is named in a few words, at its first use and where a claim "
    "is striking. (g) Plain never means loose: keep every figure's true meaning (a share of WHAT, counted how, as of "
    "when), compare only things counted the same way, and mark what is only a supposition.")
# a map and data explainer (the channel's explainer_graphics; the owner, 2026-12-19, after measuring the Japanese
# economy explainers that win): what its review checks besides the general list
EXPLAINER_REVIEW = (
    "This is a MAP AND DATA EXPLAINER: maps and charts carry long passages of it. Also check, and weigh as much as the "
    "hook: (9) its own angle: an analysis, a comparison or a question the viewer cannot get from the news it draws on - "
    "a script that only retells reports is a high issue (YouTube does not pay for mass-produced retellings); (10) every "
    "number, ranking and date says where it comes from and as of when (\"according to METI, March 2026\"); a number "
    "with neither is medium; (11) a question-and-answer spine: the opening asks one concrete question, each chapter "
    "answers part of it, and each says plainly what it means for the viewer's country and daily life; a chapter that "
    "does not is medium; (12) mappable: each passage names the places, routes and quantities a map or a chart can show "
    "(ports, straits, pipelines, tonnes, days, prices), so the picture can follow the words - a passage of abstract talk "
    "with nothing to show is medium; (13) the title: specific to this video's finding, not a generic question many "
    "channels already use (\"why does X never run out\"), and promising nothing the video does not answer, with every figure "
    "in it meaning what it means in the source; (14) easy and enjoyable: a viewer who knows nothing of the subject "
    "follows it at one hearing - a scene with two or more numbers, a list of names or an unexplained term is medium, and "
    "so is a video without one everyday comparison running through it.\n\n")


def review(ch: dict, sb: dict, topic: str, research_text: str = "", before: list[dict] | None = None) -> dict:
    """Independent second pass over a finished script, by the provider configured for the reviewer role. `before`: the
    notes of the last round, which the writer has since worked in: each is checked, not raised again once fixed."""
    cfg = ch["config"]
    lang = languages.get(cfg["language"])
    units, seconds = _budget(cfg)
    system = (
        f"You are the editor who signs off scripts for the YouTube channel \"{ch['name']}\" before production. You did "
        f"not write this script; judge it as a demanding outside reader. The narration is in {lang['name']} and is read "
        "aloud by a text-to-speech engine over still images.\n\n"
        + ("This is a FICTIONAL story episode, so invented events and people are expected and are not accuracy problems. "
           "Weigh hook, motive, chronology and payoff at 15% each. Give dialogue, pacing, ending and "
           "filmability 10% each. Trace every time jump, especially tomorrow vs several nights, and each "
           "character's knowledge and change of mind. Flag continuity contradictions as high. Verify that "
           "a crowded climax has room for its emotional beat. Identify redundant scenes after the payoff. "
           "For tangled limbs, animal contact or crowds, suggest a simpler angle or cutaway showing the same action. "
           "Check, in this order: (1) story: does it follow the agreed outline, do the characters stay in character, is "
           "there a clear conflict and a real turn or punchline, "
           + ("do the characters carry the story in their own lines while the narrator speaks only where needed: flag as "
              "medium EVERY narrator scene that tells what the clip will show (an action, a gesture, a posture, a look, an "
              "expression, someone coming in or turning away - the picture already moves and acts it), with the fix 'delete "
              "the scene and put the gesture in the image_prompt of the dialogue scene it belongs to', and every narrator "
              "scene after the opening that a character's own line could carry, with the fix 'give it to that character as "
              "a quoted line'. " if cfg.get("dialogue_drama") else "is every line of dialogue attributed so one narrator can read it. ")
           + "Then read it as a story doctor and flag, with the scene number and a concrete rewrite: a want that "
           "is not clear in the opening; an opening that does not tell a new viewer, within twenty seconds, when and where it "
           "is, who the people are to each other and what is wanted; a fact the story turns on (what was sold and why, who "
           "owes whom, who marries whom) left vague or never said plainly; an episode that ends without the narrator "
           "thanking the listeners and inviting them to subscribe to the channel for the next episodes; attempts that succeed too easily or fail by bad luck instead of by what the "
           "character did, or a second setback no worse than the first; a rescue by coincidence; no real either/or at "
           "the high point, or a high point where the main character does not choose and act; a planted detail that "
           "never pays off or a payoff nothing set up; feelings announced instead of shown; dialogue that only passes "
           "information or says exactly what the speaker means; two characters who sound alike (cover the names: could "
           "you tell who is speaking?); an ending that explains the moral or changes nothing between the people; "
           "anything that contradicts what earlier episodes established; story machinery the series bible lists as "
           "ALREADY USED (the same kind of evidence or turning point, the same place for the showdown, the same shape of "
           "ending, an earlier episode's object or record leaned on again, a recurring gesture or image): a high issue, "
           "since a viewer who watched the earlier episodes is bored by it; (2) the hook" if cfg.get("content_type") in STORY_KINDS else
           "Check, in this order: (1) accuracy: claims, numbers, names or dates that look invented, outdated or too "
           "confident; (2) the hook")
        + ": do the first two sentences earn the next thirty seconds; (3) substance: filler, "
        "repetition, padding, sections that say nothing new; (4) flow between scenes and chapters; (5) `spoken` must "
        "say exactly what `narration` says, with numbers, symbols and foreign words written the way they are read "
        f"aloud. The channel's rule for it: {lang['spoken_rule']} (6) image prompts: each must describe one concrete "
        "picture, in English, with no text in the image (unless the story needs a few words read: then quoted exactly), and recurring characters described the same way each time; "
        "(7) honesty: the title and thumbnail text must match what the video delivers; (8) risk: medical, legal or "
        "financial advice stated as fact, hateful content, or impersonating a real person.\n\n"
        + (EXPLAINER_REVIEW if cfg.get("explainer_graphics") and cfg.get("content_type") not in STORY_KINDS else "")
        + f"Target length is about {units} {lang['unit']} of narration ({int(seconds)} seconds); only flag length when it is far off.\n\n"
        "Report real problems only. `scene` is the scene number in brackets, or -1 for the title, description, "
        "thumbnail or the script as a whole. `verdict` is `revise` when any high or medium issue should be fixed "
        "before production, otherwise `approve`. `score` is 1-10. `fact_checks` lists specific claims a human should "
        "verify before publishing (empty when there are none). Write `summary`, `problem`, `fix` and `fact_checks` in Vietnamese."

    )
    extra = "\n".join(f"{label}: {cfg[key]}" for label, key in (("Niche", "niche"), ("Audience", "audience"), ("Tone", "tone"), ("Narration", "narrator"), ("Channel rules", "script_rules")) if cfg.get(key))
    own = [*(ch.get("_own") or ()), *(sb.get("facts") or []), *(sb.get("devices") or [])]   # (this video's own: castlib.not_own)
    if cfg.get("content_type") in STORY_KINDS and castlib.bible(ch.get("id"), ch.get("serial", ""), own):
        extra += "\n\n" + castlib.bible(ch.get("id"), ch.get("serial", ""), own)
    facts = ""
    if research_text.startswith("CHUYỂN THỂ SÁCH"):
        facts = ("\nADAPTATION BRIEF AND SOURCE TEXT the writer worked from. Besides the story checks, flag anything that "
                 "departs from the source (invented events or characters, a changed outcome, wrong names), anything from "
                 "the plan's 'keep' list that is missing, and an episode that runs past its planned ending:\n" + research_text.strip() + "\n")
    elif research_text.startswith("DÀN Ý"):
        facts = f"\nEPISODE OUTLINE the writer was given:\n{research_text.strip()}\n"
    elif research_text.strip():
        facts = f"\nRESEARCH BRIEF the writer was given (claims in the script that go beyond or contradict it are accuracy issues):\n{research_text.strip()}\n"
    prev = ""
    if before:
        prev = ("\nYOUR NOTES FROM THE LAST PASS, fixed in the script since (match by content if scene numbers shifted):\n"
                + "\n".join(f"- scene {i['scene']} [{i['severity']}]: {i['problem'][:400]} -> {i.get('fix', '')[:300]}" for i in before[:12])
                + "\nFirst check each of them in the script below: one that is fixed is not raised again. Then look for problems "
                "the revision brought in. The score is for the script as it is now: when the earlier high and medium notes are "
                "fixed and no new high or medium problem appeared, it has earned the channel's minimum; do not hold it back "
                "for small notes you did not raise before.\n")
    out = _ask(system, f"Topic given to the writer: {topic}\n{extra}\n{facts}{prev}\nSCRIPT TO REVIEW\n{_script_text(sb)}", REVIEW_SCHEMA, max_tokens=8000, role="reviewer")
    # CLI providers are only loosely schema-checked, so normalise the shape here.
    issues = []
    for i in out.get("issues") or []:
        if isinstance(i, dict) and i.get("problem"):
            try:
                scene = int(i.get("scene", -1))
            except (TypeError, ValueError):
                scene = -1
            issues.append({"scene": scene, "severity": i.get("severity") if i.get("severity") in ("high", "medium", "low") else "medium", "problem": str(i["problem"]), "fix": str(i.get("fix", ""))})
    try:
        score = max(1, min(10, int(out.get("score", 0))))
    except (TypeError, ValueError):
        score = 5
    return {
        "verdict": "revise" if out.get("verdict") == "revise" else "approve",
        "score": score,
        "summary": str(out.get("summary", "")),
        "issues": issues,
        "fact_checks": [str(f) for f in out.get("fact_checks") or []],
    }


REVISE_BATCH = 8   # notes per call: Wattenbüll (video 129, 270 scenes, 2026-12-17) got ~40 notes back as one answer
# so long that Claude Code returned only its last piece ("not valid JSON") and the whole review step was skipped


def _revise_batches(issues: list[dict]) -> list[list[dict]]:
    """The notes in groups of about REVISE_BATCH, every note on one scene in the same group (two answers editing one
    scene would overwrite each other), the whole-script notes (scene -1) first."""
    by: dict = {}
    for i in issues:
        by.setdefault(str(i.get("scene")), []).append(i)
    keys = sorted(by, key=lambda k: (k != "-1", int(k) if re.fullmatch(r"-?\d+", k) else 10 ** 6))
    out, cur = [], []
    for k in keys:
        if cur and len(cur) + len(by[k]) > REVISE_BATCH:
            out.append(cur)
            cur = []
        cur += by[k]
    return out + ([cur] if cur else [])


def revise(ch: dict, sb: dict, issues: list[dict], small_too: bool = False, role: str = "writer") -> int:
    """The writer fixes what the reviewer found. Edits `sb` in place and returns the number of scenes changed (edited,
    cut or added). `small_too`: the low-severity notes are worked in as well (a script under the channel's minimum
    score: the reviewer counts them, so leaving them out keeps the score where it was). Asked a few notes at a time,
    every answer naming scenes by their index in the script as it was before any change, merged at the end. A group
    whose answer fails is left out; when every group fails the last error is raised."""
    todo = [i for i in issues if small_too or i["severity"] != "low"]
    scenes = sb["scenes"]
    edits, cuts, adds, err, ok = {}, set(), {}, None, 0
    text = _script_text(sb)
    groups, failed = list(_revise_batches(todo)), 0
    while groups:
        group = groups.pop(0)
        notes = "\n".join(f"- scene {i['scene']} [{i['severity']}]: {i['problem']} -> {i['fix']}" for i in group)
        try:
            out = _ask(
                _system(ch),
                "An editor reviewed your script and asked for the changes below. Apply them and nothing else: change as few "
                "scenes as you can (the ones a note names, and any other only where it must change for the story to stay "
                "consistent); every other line stays word for word. A rewrite of the whole script brings in new problems. "
                "A note that names several scenes (\"[95], [209]\", \"prompts 139-172\") is about every one of them: change "
                "them all, or the editor finds the same fault again.\n\n"
                f"EDITOR NOTES (scene -1 means the title, description, thumbnail or the whole script)\n{notes}\n\nYOUR SCRIPT\n{text}\n\n"
                "Return the title, description, thumbnail_lines and thumbnail_highlight (unchanged if no note concerns them), "
                "and in `scenes` ONLY the scenes you touch, each with its `index` (the number in brackets of the current script) "
                "and an `action`: \"edit\" gives that scene's full new narration, spoken and image_prompt; \"delete\" cuts that "
                "scene out (its texts empty); \"insert\" adds a NEW scene right after that index, with its full narration, "
                "spoken and image_prompt (to add before the first scene use index -1). Every index names a scene of the script "
                "as it is now, before any of your changes.",
                REVISE_SCHEMA, role=role,
            )
        except Exception as e:  # noqa: BLE001 - this group's notes are left out, the others still go in
            err = e
            if len(group) > 1 and not isinstance(e, llm.QuotaError):
                # an answer too long to come back whole (a note on 30 scenes): its notes asked one by one (#134/#135,
                # 2026-12-19: the reviewer found the same faults "chưa sửa" after the fix)
                groups[:0] = [[i] for i in group]
            else:
                failed += len(group)
            continue
        ok += 1
        for key in ("title", "description", "thumbnail_lines", "thumbnail_highlight"):
            if out.get(key) and out[key] != sb.get(key) and any(str(i.get("scene")) == "-1" for i in group):
                sb[key] = out[key]
        for sc in out.get("scenes") or []:
            try:
                idx = int(re.search(r"-?\d+", str(sc["index"])).group())   # "[12]" and "12" both name scene 12
            except (TypeError, ValueError, KeyError, AttributeError):
                continue
            fields = {k: str(sc[k]) for k in ("narration", "spoken", "image_prompt") if sc.get(k)}
            act = str(sc.get("action") or "").lower()
            if act not in ("edit", "delete", "insert"):
                act = "edit" if fields else "delete"   # an older answer without an action: a scene sent back empty is one to cut
            if act == "insert" and -1 <= idx < len(scenes) and fields.get("narration"):
                adds.setdefault(idx, []).append(fields)
            elif act == "delete" and 0 <= idx < len(scenes):
                cuts.add(idx)
            elif act == "edit" and 0 <= idx < len(scenes) and fields:
                edits[idx] = fields
    if err is not None and not ok:
        raise err
    sb["_revise_left"] = failed   # notes no answer came back for (review_loop says so)
    if len(cuts) >= len(scenes):
        cuts = set()   # never the whole script
    for idx, fields in edits.items():
        if idx not in cuts:
            scenes[idx].update(fields)
    new = []
    for idx in range(-1, len(scenes)):
        if idx >= 0 and idx not in cuts:
            new.append(scenes[idx])
        for fields in adds.get(idx, []):
            # a new scene takes its neighbour's chapter and motion; no AI clip of its own (the clip budget is already shared out)
            near = scenes[max(0, idx)]
            new.append({**{k: v for k, v in near.items() if k in ("chapter", "motion")}, "spoken": "", "image_prompt": "", **fields, "video_prompt": ""})
    sb["scenes"] = new
    return len([i for i in edits if i not in cuts]) + len(cuts) + sum(len(v) for v in adds.values())


REWRITE_SCHEMA = {
    "type": "object",
    "properties": {
        **META_PROPS,
        "scenes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {**SCENE_SCHEMA["properties"], "chapter": {"type": "string"}},
                "required": [*SCENE_SCHEMA["required"], "chapter"],
                "additionalProperties": False,
            },
        },
    },
    "required": [*META_PROPS, "scenes"],
    "additionalProperties": False,
}

REF_SCHEMA = {
    "type": "object",
    "properties": {"style": {"type": "string"}},
    "required": ["style"],
    "additionalProperties": False,
}


def rewrite(ch: dict, sb: dict, feedback: str, images: list[Path], log=print, research_text: str = "") -> dict:
    """The channel owner read the script and asked for changes, optionally with pictures. Returns a full new storyboard."""
    log(f"Viết lại kịch bản theo góp ý của bạn ({llm.describe('writer')})...")
    has_chapters = any(sc.get("chapter") for sc in sb["scenes"])
    prompt = (
        "The channel owner reviewed your script and asks for the changes below. Their word is final: follow it even "
        "where it overrides your earlier choices, and keep everything they did not mention.\n\n"
        f"OWNER'S REQUEST\n{feedback or '(no text; see the attached images)'}\n\n"
        + ("The attached image(s) come from the owner as reference material: use what they show (facts, subjects, look) "
           "in the narration and image prompts where relevant.\n\n" if images else "")
        + _research_block(research_text)
        + f"\nYOUR CURRENT SCRIPT\n{_script_text(sb)}\n\n"
        "Return the complete revised script: all metadata and every scene, changed or not. "
        + ("Keep each scene's `chapter` heading (scenes of one chapter stay together)." if has_chapters else "Set `chapter` to an empty string for every scene.")
    )
    out = _ask(_system(ch), prompt, REWRITE_SCHEMA, images=images)
    out["scenes"] = _clean_scenes(out.get("scenes"))
    if not out["scenes"]:
        raise ScriptError("Bản viết lại không có cảnh nào.")
    out["title"] = str(out.get("title") or sb.get("title") or "")
    budget = int(ch["config"].get("ai_clips") or 0)
    for sc in out["scenes"]:
        if not sc.get("chapter"):
            sc.pop("chapter", None)
        if sc.get("video_prompt") and budget > 0:
            budget -= 1
        else:
            sc["video_prompt"] = ""
    return out


@llm.acting("visual")
def describe_refs(images: list[Path]) -> str:
    """Turn the owner's reference pictures into a style paragraph that is appended to every image prompt."""
    out = _ask(
        "You brief an image-generation model. Look at the reference image(s) and write ONE English paragraph of at "
        "most 70 words that makes new images match them: rendering medium, line and texture, colour palette, "
        "lighting, mood, and how recurring people or objects look. Describe only what is visible; no names of real "
        "people, no brand names.",
        "Write the style paragraph for these reference images.",
        REF_SCHEMA,
        max_tokens=2000,
        images=images[:6],
    )
    return str(out.get("style", "")).strip()


class LowScore(ScriptError):
    """The script stayed under the channel's minimum review score: the video stops before anything is produced."""


def min_score(cfg: dict) -> int:
    """The review score a script of this channel must reach before production (0 = no minimum)."""
    try:
        return max(0, min(10, int(cfg.get("script_min_score") or 0)))
    except (TypeError, ValueError):
        return 0


def _cancel_point(log) -> None:
    """Stop here when the owner cancelled the video (jobs.py gives the log a .check): a long AI pass of many calls -
    the art direction of 426 scenes - otherwise ran on to its end after Huỷ (#134, 2026-12-19)."""
    f = getattr(log, "check", None)
    if f:
        f()


def _step(log, text: str) -> None:
    """The running step's count on the video's row (jobs.py gives the log a .step); a plain print has none."""
    f = getattr(log, "step", None)
    if f:
        try:
            f(text)
        except Exception:  # noqa: BLE001 - a count that cannot be written never stops the work
            pass


REVIEW_PASSES = 3


def review_loop(ch: dict, sb: dict, topic: str, log=print, research_text: str = "") -> None:
    """The reviewer reads the script and fixes what it finds itself, up to three passes (each pass checks the last
    one's fixes first), and then the script is done: no score to reach, no stop for a score (owner, 2026-12-19: "AI
    review đến đâu AI đó tự sửa luôn, có 3 lượt review, xong là done" - a minimum of 8 had sent #133-#135 round after
    round and still held them at 7). A pass with nothing to fix ends it early."""
    cfg = ch["config"]
    try:
        passes = max(1, min(5, int(cfg.get("script_review_passes") or REVIEW_PASSES)))
    except (TypeError, ValueError):
        passes = REVIEW_PASSES
    first, notes, result, revised, k = None, None, None, False, 0
    for k in range(1, passes + 1):
        _cancel_point(log)
        log(f"AI duyệt kịch bản lượt {k}/{passes} ({llm.describe('reviewer')})...")
        _step(log, f"Kịch bản: AI duyệt lượt {k}/{passes}")
        result = review(ch, sb, topic, research_text, notes)
        first = result["score"] if first is None else first
        log(f"Lượt {k}: {result['score']}/10 - {result['summary'][:200]}")
        if not result["issues"]:
            break
        _step(log, f"Kịch bản: AI duyệt tự sửa {len(result['issues'])} lỗi (lượt {k}/{passes})")
        changed = revise(ch, sb, result["issues"], small_too=True, role="reviewer")
        left = sb.pop("_revise_left", 0)
        log(f"Lượt {k}: AI duyệt tự sửa {changed} cảnh theo {len(result['issues'])} lỗi"
            + (f" ({left} lỗi chưa sửa được)" if left else "") + ".")
        revised = revised or bool(changed)
        notes = result["issues"]
        if not changed:
            break
    sb["review"] = {**result, "rounds": k, "initial_score": first, "revised": revised, "by": llm.describe("reviewer"),
                    "passed": True}
    log(f"Xong {k} lượt AI duyệt kịch bản.")


def suggest_topics(ch: dict, count: int, existing: list[str]) -> list[dict]:
    if not has_key():
        return [{"topic": f"Chủ đề mẫu {i + 1}", "angle": "Cấu hình AI ở trang Cài đặt để nhận gợi ý thật."} for i in range(count)]
    done = "\n".join(f"- {t}" for t in existing[-60:]) or "(none yet)"
    out = _ask(
        _system(ch),
        f"Suggest {count} new video topics for this channel. Each needs a specific angle that makes it worth watching, "
        f"not a generic subject. Avoid overlap with what the channel already made:\n{done}",
        TOPICS_SCHEMA,
        max_tokens=4000,
    )
    return out["topics"]


# Shot types the art director plans per scene. Only `close` pictures of recurring characters are drawn from
# their reference portraits (the costly model); everything else stays on the cheap model.
SHOTS = {
    "establishing": "a wide view of the place, people tiny in it or the place empty and quiet",
    "object": "a close view of the object or detail the moment turns on, filling the frame",
    "hands": "hands doing the action, faces out of frame, seen as their owner sees them: the forearms reach in from the "
             "bottom edge, left hand on the left",
    "group_back": "several people seen from behind, from above or out of focus, their faces turned away",
    "wide": "a character small in the frame, recognisable by build and clothes",
    "medium": "one to three characters from the knees or waist up",
    "close": "one character's face and shoulders, for the moments that carry emotion",
    "low_angle": "the camera low, looking up at a figure, a wall, a ship or a crowd to give it weight",
    "over_shoulder": "over one person's shoulder toward what they face: a rival, a fleet, a city, a battlefield",
    "pov": "what a character sees, from their own eyes; their face is not in the picture",
    "aerial": "from high above, looking down on the land, a river, a city, a fleet or an army",
}
# how a conversation is cut (the owner's choice 2026-12-10, from the animated channel "Hiên Nhà 199x"; the director's
# full version is sets.SHOT_GRAMMAR)
SHOT_GRAMMAR_SHORT = (
    "open on a wide or establishing view of where they are, then the two together (medium or over_shoulder), then the "
    "one who speaks, and cut to the one who listens reacting; back and forth between them from the same few camera "
    "positions so the viewer never loses where everyone stands; a wide again when someone comes, goes or the talk turns")
# framings that cut back and forth between two people (shot / reverse shot): the same framing twice in a row is right
# there when the second shows someone else
REVERSE_SHOTS = ("close", "medium", "over_shoulder")
MOTIONS = ("zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down", "push_tl", "push_tr", "push_bl", "push_br", "drift_diag", "punch_in")

# How a character's lines are coloured when one narrator voice plays everyone: a small shift in pitch (semitones)
# and tempo. Kept subtle on purpose - audiobook narrators suggest a character, they do not do impressions.
TIMBRES = {"child": (3.0, 1.04), "young_woman": (1.4, 1.02), "woman": (0.6, 1.0), "old_woman": (-1.0, 0.95),
           "young_man": (-1.2, 1.02), "man": (-2.2, 0.99), "old_man": (-3.0, 0.94)}


# How a line can be coloured (engines that understand delivery tags get them; the others read it plainly)
DELIVERIES = ["", "whispers", "soft", "loud", "shouts", "scared", "tense", "sad", "crying", "sighs", "tender", "playful", "laughs", "excited", "angry", "curious"]
# The same deliveries for engines that cannot act: (volume in dB, tempo, pitch in semitones) applied to the
# finished line. Small on purpose - loud and soft, quick and slow, a touch higher or lower is what an
# audiobook narrator really varies; anything bigger sounds processed.
EMOTE = {
    "whispers": (-6.0, 0.95, 0.0), "soft": (-4.0, 0.97, 0.0), "loud": (3.0, 1.0, 0.0), "shouts": (4.5, 1.04, 0.5),
    "scared": (-1.5, 1.06, 0.6), "tense": (-2.5, 0.94, -0.3), "sad": (-2.5, 0.93, -0.5), "crying": (-2.5, 0.93, 0.2),
    "sighs": (-2.5, 0.95, -0.3), "tender": (-3.0, 0.95, 0.0), "playful": (1.0, 1.05, 0.5), "laughs": (1.0, 1.03, 0.4),
    "excited": (2.0, 1.06, 0.5), "angry": (3.5, 1.02, -0.4), "curious": (0.0, 1.0, 0.3),
}

# A character played by a real voice that is not of their age still gets a little help: (semitones, tempo).
AGE_SHIFT = {"child": (2.6, 1.04), "young": (0.5, 1.02), "old": (-1.0, 0.93)}
AGE_OF = {"child": "child", "young_woman": "young", "young_man": "young", "woman": "adult", "man": "adult", "old_woman": "old", "old_man": "old"}
GENDER_OF = {"child": "", "young_woman": "female", "woman": "female", "old_woman": "female", "young_man": "male", "man": "male", "old_man": "male"}

VOICE_CAST_SCHEMA = {
    "type": "object",
    "properties": {"voices": {"type": "array", "items": {"type": "object", "properties": {
        "name": {"type": "string"}, "voice_id": {"type": "string"}, "why": {"type": "string"},
    }, "required": ["name", "voice_id", "why"], "additionalProperties": False}}},
    "required": ["voices"], "additionalProperties": False,
}


@llm.acting("sound")
def cast_voices(ch: dict, people: list[dict], voices: list[dict], narrator: str, taken: dict) -> dict[str, str]:
    """The casting director gives each character one of the engine's voices -> {character name: voice id}.
    `taken`: voices already given to other characters of the channel (kept distinct where the list allows)."""
    lang = languages.get(ch["config"]["language"])
    listing = "\n".join(f"- id {v['id']}: {v['name']}" + (f" | {v['gender']}" if v.get("gender") else "") + (f" | {v['age']}" if v.get("age") else "") + (f" | {v['note']}" if v.get("note") else "") for v in voices)
    who = "\n".join(f"- {c['name']}: {c.get('timbre') or 'unknown'}; {c.get('look', '')[:120]}; talks: {c.get('voice', '')[:120]}" for c in people)
    out = _ask(
        f"You are the casting director of a narrated {lang['name']} story channel. Each character must be read by a real voice "
        "that fits who they are and that they KEEP in every episode. From the voice list choose one voice per character.\n"
        f"Rules, in this order: (0) the voice must sound like a native {lang['name']} speaker: a voice whose label or name "
        f"says another accent or language (american, british, australian, an English name with no {lang['name']} mark) "
        f"is taken only when no {lang['name']} voice of the right gender is left - a {lang['name']} audience hears a "
        "foreign accent at once (owner 2026-12-20: the German channel's men spoke with American voices). "
        "(1) gender must match - a mother, grandmother or girl gets a female voice, a father or "
        "grandfather a male one; judge a voice's gender from its label, or from its name when there is no label "
        "(a given name usually tells). (2) Age next: an old character gets the oldest-sounding voice of that gender, a "
        "young one the youngest; for a child prefer a young female voice (it is pitched up a little afterwards). "
        "(3) Every character a different voice while the list allows; characters who talk to each other must not "
        "share one. (4) Never the narrator's voice. (5) Only ids from the list.\n"
        "`why`: a few words in the channel's language.",
        f"NARRATOR'S VOICE (do not use): {narrator or 'the default voice'}\nALREADY TAKEN by other characters: {json.dumps(taken, ensure_ascii=False) if taken else 'none'}\n\nVOICES:\n{listing}\n\nCHARACTERS:\n{who}",
        VOICE_CAST_SCHEMA, max_tokens=4000,
    )
    ids = {str(v["id"]) for v in voices}
    names = {c["name"] for c in people}
    return {str(x["name"]): str(x["voice_id"]) for x in out.get("voices") or [] if isinstance(x, dict) and str(x.get("voice_id")) in ids and x.get("name") in names and str(x.get("voice_id")) != str(narrator)}


DIRECT_SCHEMA = {
    "type": "object",
    "properties": {
        "setting": {"type": "string"},
        "cast": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "look": {"type": "string"}, "voice": {"type": "string"}, "timbre": {"type": "string", "enum": list(TIMBRES)}}, "required": ["name", "look", "voice", "timbre"], "additionalProperties": False}},
        "facts": {"type": "array", "items": {"type": "string"}},
        "devices": {"type": "array", "items": {"type": "string"}},
        "ambience": {"type": "string"},
        "prompts": {"type": "array", "items": {"type": "object", "properties": {
            "index": {"type": "integer"}, "image_prompt": {"type": "string"},
            "cast": {"type": "array", "items": {"type": "string"}},
            "pace": {"type": "string", "enum": ["slow", "normal", "fast"]},
            "delivery": {"type": "string", "enum": DELIVERIES},
            "pause": {"type": "number"},
            "sfx": {"type": "string"},
            "sfx_at": {"type": "number"},
            "sfx_beat": {"type": "number"},
            "place_sound": {"type": "string"},
            "place": {"type": "string"},
            "speakers": {"type": "array", "items": {"type": "string"}},
            "speech": {"type": "array", "items": {"type": "object", "properties": {"who": {"type": "string"}, "delivery": {"type": "string", "enum": DELIVERIES}}, "required": ["who", "delivery"], "additionalProperties": False}},
            "shot": {"type": "string", "enum": list(SHOTS)},
            "factions": {"type": "array", "items": {"type": "string"}},
            "motion": {"type": "string", "enum": list(MOTIONS)},
        }, "required": ["index", "image_prompt", "cast", "pace", "pause", "sfx", "sfx_at", "speakers", "shot", "motion", "place", "factions"], "additionalProperties": False}},
        "places": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "look": {"type": "string"}}, "required": ["name", "look"], "additionalProperties": False}},
        "thumbnail_prompt": {"type": "string"},
        "hook_text": {"type": "string"},
        "period_look": {"type": "string"},
        "factions": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "look": {"type": "string"}}, "required": ["name", "look"], "additionalProperties": False}},
        "anachronisms": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["setting", "cast", "facts", "devices", "ambience", "prompts", "thumbnail_prompt", "hook_text", "period_look", "anachronisms", "places", "factions"],
    "additionalProperties": False,
}


def _vary_motion(scenes: list[dict]) -> None:
    """No camera move repeats on neighbouring scenes (a run of identical zooms reads as a slideshow)."""
    for i in range(1, len(scenes)):
        if scenes[i].get("motion") and scenes[i].get("motion") == scenes[i - 1].get("motion"):
            nxt = scenes[i + 1].get("motion") if i + 1 < len(scenes) else None
            scenes[i]["motion"] = next(m for m in MOTIONS if m not in (scenes[i - 1]["motion"], nxt))


# scenes directed in one answer: more and the answer runs past its length limit. 70 held for Tập 4; Tập 5's longer
# prompts (each with its people's looks) came back cut off at 70, twice, and the whole direction - feelings, pace, who
# reads each line - was skipped (2026-12-09). A part that still comes back cut off is halved, never skipped.
# Owner (2026-12-09): parts of 10, "chưa baoh thấy dàn lâu thế này". After the first part has fixed the cast and the
# places, the other parts run a few at a time.
DIRECT_BATCH = 10
DIRECT_MIN = 3
DIRECT_PARALLEL = 6   # (3 took 22 min for 377 scenes, #137 2026-12-19; owner: "tối ưu app")


def _learned_block(ch: dict) -> str:
    """What this channel's picture checks taught (learn.py), for the art director; '' when off or nothing yet."""
    if (ch.get("config") or {}).get("image_learn") is False or not ch.get("id"):
        return ""
    from .. import learn

    try:
        return learn.director_note(learn.load(ch)) + learn.brief_note(ch.get("id"))
    except Exception:  # noqa: BLE001 - the direction goes on without it
        return ""


@llm.acting("visual")
def direct_images(ch: dict, sb: dict, log=print, known_cast: list[dict] | None = None) -> int:
    """Rewrite every scene's image prompt with the whole story in view, so each one stands on its own.

    The writer produces prompts scene by scene and the image model sees a single prompt with no story
    around it; names, pronouns and half-described places then come out as the wrong people in the wrong
    room. This pass fixes one look per character and one description of the setting, then writes each
    prompt in full from them. Returns how many prompts changed."""
    scenes = sb["scenes"]
    cfg = ch["config"]
    lang_name = languages.get(cfg.get("language") or "vi")["name"]
    listing = "\n".join(f"[{i}] narration: {sc['narration']}\n    current image_prompt: {sc['image_prompt']}" for i, sc in enumerate(scenes))
    system = (
        "You are the art director of a narrated YouTube video illustrated with one AI-generated still per scene. "
        "The image model receives each prompt separately and knows NOTHING else: not the story, not the previous "
        "scene, not who anyone is. A prompt that says \"she hands him the envelope\" produces two random people. "
        "Your job is to make every prompt a complete, literal description of its own picture.\n\n"
        "First decide, for the whole video: `setting` (country, era, kind of home or place, in one or two sentences) "
        "and `cast` - every person who appears more than once, each with ONE fixed look written as a reusable phrase "
        "(age, gender, nationality, build, hair, face, exact clothing with colours), with one signature piece in a clear "
        "colour nobody else wears so the viewer knows them at a glance. Keep the look - the same outfit - identical "
        "across scenes unless the story itself turns on a change of clothes.\n\n"
        "Then write `prompts`, one per scene index, in English, 45-90 words each: who is in the picture (paste each "
        "cast member's full look, never a name, role word or pronoun on its own; say how many people there are; a "
        "hat, helmet, scarf or glasses of the look stays on unless the narration has it taken off), "
        "what exactly they are doing at this moment of the narration and their expressions, the object or detail "
        "the moment turns on, the concrete place and time of day, then framing (close-up, medium shot, wide) and "
        "lighting - the light of the story's hour and weather, the same in every scene of one stretch (soft even "
        "daylight with gentle shadows and clear true colours for day scenes), never a mood light (golden rim light, "
        "dark dramatic shadows) that makes one scene look unlike its neighbours. Show the literal event the narration describes at that point, including what a viewer needs to "
        "recognise the story beat; Objects stay objects: never give a thing eyes, a face or a mouth unless the story says it is alive. A thing named after an animal or a body part is described by how it looks, not by its name (a \"cat's-eye marble\" / \"bi mắt mèo\" is a clear glass marble with a coloured twisted swirl inside; a \"dog-ear\" is a folded page corner), because the image model draws the words literally. No metaphors, no split panels, no text, captions, speech bubbles, logos or "
        "watermarks. Do not mention art style or rendering - it is appended automatically. Keep a current prompt's "
        "idea when it already fits the narration; replace it when it is vague, generic or shows something else. "
        "`thumbnail_prompt` follows the same rules for the single most gripping moment of the video.\n\n"
        "PERIOD AND PLACE. Image models draw the present day by default - new clean buildings, smooth tiles, turned "
        "wooden balusters, glossy pots, glass windows, plastic and stainless steel, tidy gardens - and they do not know "
        "local vernacular. When the story is set in the past, or in a poor or rural place, `setting` and every prompt "
        "must name that place and decade's own material culture concretely: the kind of house and its roof material, "
        "walls, floors, furniture, cookware, lighting, tools, vehicles and clothes, worn as real use leaves them (soot, "
        "moss, damp stains, dents, patches, faded paint, bare earth). Example for a northern Vietnamese village in the "
        "1980s-90s: low single-storey houses with a plain STRAIGHT two-slope roof (no curved or upturned eaves, no "
        "barrel tiles - that is the Chinese look image models fall into) of small flat mossy clay tiles or faded red flat "
        "tiles, plastered brick gable walls, square brick veranda pillars, some roofs of thick rice-straw thatch; yellow "
        "lime-washed walls stained by damp, a separate thatched kitchen with a clay hearth blackened by smoke and dented "
        "soot-blackened aluminium pots, packed-earth or worn red-brick yards, bamboo hedges, a tall round haystack (a thick "
        "column of tightly packed golden rice straw taller than a man, rounded on top, only the tip of the bamboo pole "
        "it is built around poking out of the very top), kerosene lamps, enamel mugs, bamboo beds and woven baskets. Put the specific period "
        "objects of each scene into its prompt. The image model does not know local names: describe every local or "
        "period object by shape, material and colour, never by name alone (not 'a pith helmet' but 'an olive-green "
        "pith helmet, a rigid rounded dome with a broad brim sloping down all the way around'; not 'a conical hat' "
        "but 'a pale palm-leaf conical hat, a wide flat cone tied under the chin'). `period_look`: at most 40 words of English that anchor EVERY picture in that time and "
        "place - when the story moves between countries or very different places (a Vietnamese river and the Mongol "
        "court), only what they share (the century, materials, wear, light): each place's own land and buildings go in "
        "its `places` look, which replaces the period look for the scenes there - "
        "place (architecture, materials, wear, the colours of the era); it is appended to every prompt automatically, "
        "so do not repeat it word for word. `anachronisms`: up to 14 short English phrases naming things an image "
        "model is likely to add that would be wrong here: only what did not exist yet at that time and place, or what "
        "the story's own facts rule out (its people light a kerosene lamp: no electric bulb in their house). Never a "
        "thing that existed then and was merely uncommon or modest - check the year: what the country had by then "
        "belongs in the pictures - and never a thing the story itself shows. For a present-day setting both are empty.\n\n"
        "ARMS, ARMOUR AND DRESS. Image models fall back on MEDIEVAL EUROPE for anything military or old: a bare 'sword' "
        "comes out as a knight's cross-guard longsword, 'helmet' as a knight's helm, 'armour' as plate, 'shield' as a "
        "heraldic kite shield, 'fortress' as a stone castle. So NEVER write those words bare: give the form of that people "
        "and century by shape, material and colour - a blade straight or curved, single- or double-edged, its guard (none, "
        "a small round disc, a cross-guard), grip and pommel; armour by its construction (lacquered leather lamellae laced "
        "in rows, quilted cloth, iron scales); headgear by shape (a conical iron helmet with a leather neck flap, a cloth "
        "headwrap, a fur-trimmed round hat); shields by shape and material (a round woven-rattan shield); bows (a short "
        "recurved composite bow, a bamboo longbow, a crossbow); boats, banners and horses likewise. For a story set outside "
        "Europe, `anachronisms` MUST include the European look the model would add: 'European cross-guard longsword', "
        "'knight helmet', 'plate armour', 'heraldic kite shield', 'stone castle with towers', 'Roman or Greek armour'. "
        "`factions`: when groups of people take sides (armies, navies, courts, rival clans, two peoples), each side once, "
        "`name` in English ('Dai Viet army', 'Mongol-Yuan army') and `look`: 40-70 words for its rank and file - clothes "
        "and colours, armour, headgear, weapons, shields, banners, boats or horses - true to that people and century and "
        "clearly DIFFERENT from the other side's, so a viewer tells them apart at a glance (colours, headgear and "
        "silhouette first). Never words, letters or characters in a look (a tattoo, banner or headband is described by "
        "its marks and colours, not by what it says: the image model writes garbled text). It is added automatically to "
        "every scene that shows that side, so the prompt itself names "
        "the side ('Dai Viet soldiers ...') and need not repeat it all. For each scene, `factions`: the sides whose people "
        "are in the picture; an empty list when none. A story without sides: `factions` is empty.\n"
        "THE LAND. Outdoors, every prompt names the land of that place and time in its own words - for northern Vietnam: "
        "jagged limestone karst towers, mangrove banks, flooded rice paddies, brown tidal rivers, bamboo groves; for the "
        "Mongol homeland: open grassy steppe, felt gers - never just 'a river', 'hills' or 'a forest', which the model "
        "draws as Europe.\n\n"
        "PLACES. For each scene `place`: the short English name of where it happens, in the SAME words every time "
        "the story is in that place ('Teo's family kitchen', 'the village pond'); an empty string when the place does "
        "not show (a close object, hands, a face filling the frame). `places`: every place named in two or more scenes, "
        "once, with `look`: 30-60 words of English a painter could follow to draw that same place again and again - "
        "its layout, building materials, colours, light and the fixed objects in it, an empty and quiet place.\n\n"
        "For each scene also return: `cast` - the names (exactly as in your cast list) of the cast members visible "
        "in that picture, empty when none; `pace` - how the narrator reads it: slow for weight, grief, a reveal or "
        "the closing line, fast for bickering, panic or a quick list, otherwise normal (most scenes are normal); "
        "`pause` - EXTRA seconds of silence after the scene (a normal breath between sentences is added "
        "automatically), 0 for most, 0.4-1.0 after a reveal, a punchline, a question left hanging or before the "
        "story turns - a good narrator lets the big moments ring, so use it at every real turn; `delivery` - the "
        "colour and LOUDNESS of the voice for that line, the way a storyteller acts a story out: whispers (a "
        "secret, someone hiding), soft (intimate, a memory, night), loud (a declaration, a crowd, a warning), "
        "shouts (a scream, an order, a quarrel at its peak), scared (fear, something is behind the door), tense "
        "(dread building, a held breath), sad, crying, sighs (resignation), tender (love, comfort, a child "
        "asleep), playful (a joke, teasing, comic timing - use it for the funny lines), laughs (real amusement), "
        "excited, angry, curious; an empty string for plain narration. A story told at one level is flat: "
        "roughly one scene in three or four gets a delivery, and the levels must CONTRAST - soft before loud, "
        "tense before the shout, playful before the turn to serious. Never the same delivery more than three "
        "scenes in a row, and choose it from what happens in the line, not from the genre; `sfx` - ONE short everyday sound that is literally happening in "
        "the picture and would make the moment land (\"door slams shut\", \"phone notification chime\", \"water "
        "running from a tap\", \"porcelain bowl shatters on tile floor\"), in English, for at most one scene in "
        "three; an empty string everywhere else. Never music, voices or crowd laughter. For a struck sound (a knock, a "
        "tap, a slap, a strike on metal or wood) say how many hits are heard, as many as the story has: \"one heavy "
        "knock of a bamboo walking stick on brick\", \"a flat palm tapping twice on a wooden box\", \"four slow strikes "
        "on a hanging iron bar\" - it is built hit by hit, and without a number it comes out as a run of knocks.\n\n"
        "VOICES. For each scene, `speakers` lists who says each quoted line of that scene's narration, in order - "
        "one name per pair of quotation marks, spelled exactly as in your cast list (use the word narrator for a "
        "quote nobody in the cast says); an empty list when the scene has no quoted speech. For each cast member "
        "give `timbre`: child, young_woman, woman, old_woman, young_man, man or old_man - chosen from who the "
        "person IS (a grandmother is old_woman, a mother is woman, a seven-year-old is child), because each "
        "character is given a real voice of that kind and keeps it in every episode.\n"
        "`speech`: the same quoted lines, one entry per pair of quotation marks in order: `who` (as in `speakers`) "
        "and `delivery` - how THAT person says THAT line, from what the line means and what is happening to them "
        "at that moment: a child begging for a toy is not the same as a child frightened in the dark; a mother "
        "scolding is angry or tense, the same mother comforting is tender; a grandmother remembering is soft or "
        "sad. Use the list of deliveries above; an empty string only for a line said in a plain, even voice. "
        "Most spoken lines carry a feeling - give it. The scene's own `delivery` is then for the narrator's words "
        "around the quotes.\n\n"
        "SOUND, as a film sound editor would lay it. `ambience`: one continuous background bed for the place where "
        "most of the video happens, in English (\"quiet kitchen room tone with a wall clock ticking and distant street "
        "traffic\"), or an empty string for a video that is not a story. For a scene with `sfx`, `sfx_at` is where in "
        "the scene the sound goes. A sound should not cut across a spoken line, so choose 1 (in the silence right "
        "after the narration - the natural place for the hit a sentence builds up to: the vase shatters after "
        "\"...tuột khỏi tay\") or 0 (just as the scene opens, before the first word: a knock, a phone buzzing); "
        "use a value in between only for a soft continuous sound that runs under the action (frying, rain). Less is "
        "more: only sounds a listener would hear in their head from the words alone, and only ones that identify "
        "themselves without explanation (a door, a phone, glass breaking - not an ambiguous thud). Never more than "
        "one effect in a scene, never one in every scene. Keep the ambience bed sparse - two or three elements, not "
        "everything a real room would have. Leave the scene of the turn itself silent: silence is the loudest effect.\n"
        "SOUND-ONLY BEATS. A film lets a sound play alone while nobody speaks: footsteps coming up the stairs "
        "before we learn who it is, three knocks on the door, a clock ticking in a room where nobody answers. For "
        "such a moment give `sfx_beat` - the seconds (1.5 to 3) the narrator stays SILENT while only that scene's "
        "`sfx` is heard: with `sfx_at` 0 the sound plays first and the line follows, with `sfx_at` 1 the line "
        "ends and the sound is left alone. Write the `sfx` for a beat as something that lasts that long "
        "(\"slow heavy footsteps climbing a wooden staircase\", \"three firm knocks on a wooden door, then "
        "silence\"). Use two to four beats in a story, at the moments of waiting, arrival, dread or aftermath; 0 "
        "everywhere else, and 0 for a video that is not a story.\n"
        "`place_sound`: when the story moves to a different place or time of day whose air sounds different, "
        "describe the new background there, in English, on the FIRST scene of that stretch (\"summer night in the "
        "countryside, crickets and distant frogs\", \"busy morning market, distant chatter\", \"heavy rain on a "
        "tin roof\"); it is heard while the story stays at that `place` and the video's main background comes back "
        "when it leaves. An empty string on every other scene; at most six in a video, for the places the story "
        "spends longest at (the others keep the main background).\n\n"
        + (DIALOGUE_SOUND if cfg.get("dialogue_drama") else "")
        + f"Series memory, written in {languages.get(cfg['language'])['name']}: for each cast member also give `voice` - how this person "
        "talks, in one line a writer can follow in later episodes (short or long sentences, a pet phrase, what they "
        "talk about when cornered, what they never say out loud), taken from how they actually speak in this script. "
        "`facts`: up to 3 LASTING things this episode established that later episodes must not contradict (a debt, "
        "a secret now known, a change in how two people stand with each other, a new habit or possession); nothing "
        "that ends with the episode; an empty list for a video that is not a story. Each one short plain sentence (at most 25 words) of what happened in THIS script, in the script's language: the main turn of the plot, not small details, and nothing that is not in the script. "
        "`devices`: up to 6 short phrases (in the script's language) naming the story MACHINERY this episode used, so "
        "later episodes do not use it again: the kind of conflict; how the truth came out or the plot turned (e.g. a "
        "written record proves who lied); the evidence or object the plot hinged on; where the high point happened; "
        "the shape of the ending (e.g. the wrongdoer confesses in front of everyone); any image, gesture or phrase the "
        "script leans on again and again. Name the kind of thing, not only this episode's names; an empty list for a "
        "video that is not a story.\n\n"
        "SHOT PLAN - plan the pictures like a film, not a row of portraits. For each scene choose `shot`: "
        + "; ".join(f"{k} = {v}" for k, v in SHOTS.items())
        + ". Rules: (1) not every scene needs people - at least a third of the scenes are establishing, object, hands "
        "or group_back shots, chosen where the narration is about a place, an object, an action or a crowd; (2) at "
        "most three people with visible faces in any picture: for a family meal or a crowd use group_back, a top-down "
        "view of the tray and hands, or one face in focus with the others blurred, and still say the exact headcount; "
        "(3) close shots for the one who speaks a line that matters and for the face of the one who listens and reacts, "
        "about one scene in four; (4) never the same shot type twice in a row except shot / reverse shot between two people "
        "talking (close on one, then close on the other), and establishing + wide together at most 3 scenes in 10 - use low_angle, over_shoulder, pov, aerial, "
        "hands and object to vary the eye; a conversation is cut the way animated films cut it: "
        + SHOT_GRAMMAR_SHORT
        + "; outside a conversation, scenes in the same place are seen from DIFFERENT camera positions (from the "
        "water, from the bank, from above, from ground level, through reeds or a doorway); "
        "start every prompt with its subject and action, never with 'Medium shot of' / 'Close view of' - the framing words "
        "go near the end; (5) pick 1-3 story objects (a tin can, a pot, a sweet potato...) and describe each one "
        "identically every time it appears, so it carries the story from scene to scene; (6) write every cast look "
        "build-first, as anchors in this order: age and build (say it strongly - 'a noticeably plump, round-bellied "
        "8-year-old boy', not just 'chubby'), face, hair, top, bottom, footwear; and paste the full look into every "
        "prompt that shows that person, whatever the shot - a hat or helmet of the look stays on the head unless the "
        "narration has it taken off, a shirt worn as the look says. Choose `motion` for the slow camera move over the still: "
        "never the same move on two neighbouring scenes; zoom_in to draw the viewer to a face or object, zoom_out to "
        "reveal a place, pans across wide or group pictures; push_tl / push_tr / push_bl / push_br to push in toward "
        "the corner where the subject is (a face upper right: push_tr); drift_diag for a slow diagonal glide over a "
        "landscape, a battlefield or a map; punch_in (a quicker, stronger push) only for a shock, a reveal or a turning "
        "point, at most once every ten scenes.\n\n"
        f"`hook_text`: 3-7 words in {lang_name}, shown big on screen for the first 3 seconds (feeds autoplay muted): "
        "the question or stake of the opening, in the viewer's words. No hashtags, no quotes, no emoji."
        # a channel that draws its people as silhouettes or painted (figure_style.py): its rule last, over the faces,
        # expressions and close shots asked above
        + (f"\n\n{figure_style.rule(cfg)}" if figure_style.rule(cfg) else "")
    )
    prompt = (
        f"Video title: {sb.get('title', '')}\n"
        + "".join(f"{label}: {str(cfg[k]).strip()[:600]}\n" for k, label in (("niche", "Channel niche (owner's words)"), ("audience", "Audience"), ("script_rules", "Channel rules")) if str(cfg.get(k) or "").strip())
        + (f"Channel's recurring characters (owner's description - follow it):\n{cfg['characters']}\n" if cfg.get("characters") else "")
        + ("Looks already fixed for this channel in earlier videos - reuse these names and looks word for word for the same people:\n"
           + "\n".join(f"- {c['name']}: {c['look']}" for c in known_cast) + "\n" if known_cast else "")
        + (f"Reference look from the owner's pictures: {sb['ref_style']}\n" if sb.get("ref_style") else "")
        + f"Aspect: {'vertical 9:16' if cfg.get('format') == 'short' else 'horizontal 16:9'}\n\n"
        + _learned_block(ch)
    )
    thumb = f"Current thumbnail prompt: {sb.get('thumbnail_prompt', '')}\n\n"
    if len(scenes) <= DIRECT_BATCH:
        out = _ask(system, prompt + f"SCENES\n{listing}\n\n{thumb}Return a prompt for every index from 0 to {len(scenes) - 1}.", DIRECT_SCHEMA, max_tokens=32000)
    else:
        # A long script in parts: one answer for every scene is longer than an answer can be and came back cut off, so the
        # whole direction was lost. Every part sees the whole story; the first fixes the cast, places and period, the
        # next ones are handed those decisions and write only their own scenes.
        out: dict = {}
        size = [DIRECT_BATCH]   # shrinks for the rest of the video once a part comes back cut off
        lock = threading.Lock()
        done = [0]

        def part_of(a: int, b: int) -> None:
            _cancel_point(log)
            story = "\n".join(f"[{i}] narration: {sc['narration']}" + (f"\n    current image_prompt: {sc['image_prompt']}" if a <= i < b else "") for i, sc in enumerate(scenes))
            fixed = ""
            if out:
                fixed = ("DECISIONS ALREADY MADE for this video while its earlier scenes were directed. Keep them word for word: return the same "
                         "`setting`, `period_look`, `ambience`, `hook_text`, `thumbnail_prompt`, `anachronisms`, `facts` and `devices`; in `cast`, `places` and "
                         "`factions` return these entries unchanged and add one only for a person, place or side that first appears in the "
                         "scenes you write now; use these looks and place names in the prompts:\n"
                         + json.dumps({k: out.get(k) for k in ("setting", "period_look", "cast", "places", "factions", "anachronisms", "ambience")}, ensure_ascii=False) + "\n\n")
            ask = (prompt + fixed + f"SCENES (the whole story, so you know what happens; only the scenes of this part carry their current prompt)\n{story}\n\n{thumb}"
                   f"This video is directed in parts. Return `prompts` ONLY for the indexes from {a} to {b - 1}, every one of them.")
            part = None
            for attempt in (1, 2):
                try:
                    # the model's thinking counts against this cap too: 32000 cut Tập 5's parts of 35 and of 17 scenes
                    part = _ask(system, ask, DIRECT_SCHEMA, max_tokens=64000)
                    break
                except llm.QuotaError:
                    raise
                except ScriptError as e:
                    if b - a >= 2 * DIRECT_MIN:   # cut off: the same scenes in two shorter answers
                        log(f"Đạo diễn hình ảnh, cảnh {a + 1}–{b}: câu trả lời bị cắt ({str(e)[:80]}); chia đôi làm tiếp.")
                        m = (a + b) // 2
                        size[0] = min(size[0], max(DIRECT_MIN, m - a))
                        part_of(a, m)
                        part_of(m, b)
                        return
                    if attempt == 2 and not out:
                        raise   # not even the first part: the step is skipped as before
                    log(f"Đạo diễn hình ảnh, cảnh {a + 1}–{b}: chưa nhận được trả lời hợp lệ ({str(e)[:120]})" + ("; thử lại." if attempt == 1 else "; các cảnh này giữ mô tả của người viết."))
            if part is None:
                return
            mine = [p for p in part.get("prompts") or [] if isinstance(p, dict) and str(p.get("index", "")).lstrip("-").isdigit() and a <= int(p["index"]) < b]
            with lock:
                merge(part, mine)
                done[0] += b - a
                log(f"Đạo diễn hình ảnh: xong cảnh {a + 1}–{b} ({done[0]}/{len(scenes)} cảnh).")
                _step(log, f"Đạo diễn hình ảnh: xong {done[0]}/{len(scenes)} cảnh")

        def merge(part: dict, mine: list) -> None:
            if not out:
                out.update({**part, "prompts": mine})
            else:
                out["prompts"] += mine
                for key in ("cast", "places", "factions"):   # someone or somewhere that first appears in this part
                    have = {str(x.get("name")) for x in out.get(key) or [] if isinstance(x, dict)}
                    out[key] = list(out.get(key) or []) + [x for x in part.get(key) or [] if isinstance(x, dict) and x.get("name") and str(x["name"]) not in have]
                out["anachronisms"] = list(dict.fromkeys([*(out.get("anachronisms") or []), *(part.get("anachronisms") or [])]))

        # the first part alone: it fixes the cast, places and period every other part is handed
        first = min(len(scenes), size[0])
        part_of(0, first)
        rest = [(a, min(len(scenes), a + size[0])) for a in range(first, len(scenes), size[0])]
        with ThreadPoolExecutor(max_workers=DIRECT_PARALLEL) as pool:
            for f in [pool.submit(part_of, a, b) for a, b in rest]:
                f.result()
    changed = 0
    for item in out.get("prompts") or []:
        try:
            i, text = int(item["index"]), str(item["image_prompt"]).strip()
        except (KeyError, TypeError, ValueError):
            continue
        if not (0 <= i < len(scenes)):
            continue
        sc = scenes[i]
        story = cfg.get("content_type") in STORY_KINDS
        if len(text) > 20 and text != sc["image_prompt"]:
            sc["image_prompt"] = text
            changed += 1
        sc["cast"] = [str(n) for n in item.get("cast") or [] if n][:4]
        sc["pace"] = item.get("pace") if item.get("pace") in ("slow", "fast") else "normal"
        sc["delivery"] = item.get("delivery") if item.get("delivery") in DELIVERIES[1:] else ""
        try:
            beat = float(item.get("sfx_beat") or 0)
        except (TypeError, ValueError):
            beat = 0.0
        sc["sfx_beat"] = round(max(1.2, min(3.0, beat)), 1) if beat >= 0.5 and str(item.get("sfx") or "").strip() and story else 0.0
        sc["place_sound"] = str(item.get("place_sound") or "").strip()[:200] if story else ""
        sc["place"] = str(item.get("place") or "").strip()[:80]
        try:
            sc["pause"] = round(max(0.0, min(1.2, float(item.get("pause") or 0))), 2)
        except (TypeError, ValueError):
            sc["pause"] = 0.0
        sc["sfx"] = str(item.get("sfx") or "").strip()[:120]
        try:
            sc["sfx_at"] = round(max(0.0, min(1.0, float(item.get("sfx_at") or 0))), 2)
        except (TypeError, ValueError):
            sc["sfx_at"] = 0.0
        sc["speakers"] = [str(n).strip() for n in item.get("speakers") or [] if str(n).strip()][:8]
        lines = [x for x in item.get("speech") or [] if isinstance(x, dict) and str(x.get("who") or "").strip()][:8]
        if lines:  # the fuller form wins: who says each quote, and how
            sc["speakers"] = [str(x["who"]).strip() for x in lines]
        sc["speech"] = [{"who": w, "delivery": (lines[k].get("delivery") if k < len(lines) and lines[k].get("delivery") in DELIVERIES[1:] else "")} for k, w in enumerate(sc["speakers"])]
        if item.get("shot") in SHOTS:
            sc["shot"] = item["shot"]
        sc["factions"] = [str(x).strip()[:60] for x in item.get("factions") or [] if str(x).strip()][:3]
        if item.get("motion") in MOTIONS:
            sc["motion"] = item["motion"]
    _vary_motion(scenes)
    hook = re.sub(r"\s+", " ", str(out.get("hook_text") or "")).strip(" \"'#")
    # words, or characters for languages written without spaces
    if (4 <= len(hook) <= 24) if languages.get(cfg.get("language") or "vi")["unit"] == "characters" else (2 <= len(hook.split()) <= 10):
        sb["hook_text"] = hook
    if len(str(out.get("thumbnail_prompt") or "")) > 20:
        sb["thumbnail_prompt"] = str(out["thumbnail_prompt"]).strip()
    sb["cast"] = [{"name": str(c.get("name", "")), "look": str(c.get("look", "")), "voice": str(c.get("voice", "")).strip()[:300],
                   "timbre": c.get("timbre") if c.get("timbre") in TIMBRES else ""} for c in out.get("cast") or [] if isinstance(c, dict)]
    sb["ambience"] = str(out.get("ambience") or "").strip()[:200] if cfg.get("content_type") in STORY_KINDS else ""
    sb["places"] = [{"name": str(p["name"]).strip()[:80], "look": str(p.get("look") or "").strip()[:600]}
                    for p in out.get("places") or [] if isinstance(p, dict) and str(p.get("name") or "").strip()][:8]
    sb["facts"] = [str(x).strip()[:240] for x in out.get("facts") or [] if str(x).strip()][:3] if cfg.get("content_type") in STORY_KINDS else []
    sb["devices"] = [str(x).strip()[:160] for x in out.get("devices") or [] if str(x).strip()][:6] if cfg.get("content_type") in STORY_KINDS else []
    sb["setting"] = str(out.get("setting") or "")
    sb["period_look"] = " ".join(str(out.get("period_look") or "").split()[:45])
    sb["anachronisms"] = [str(x).strip()[:60] for x in out.get("anachronisms") or [] if str(x).strip()][:14]
    sb["factions"] = [{"name": str(f["name"]).strip()[:60], "look": " ".join(str(f.get("look") or "").split()[:80])}
                      for f in out.get("factions") or [] if isinstance(f, dict) and str(f.get("name") or "").strip()][:4]
    paced = sum(1 for sc in scenes if sc.get("pace", "normal") != "normal" or sc.get("pause"))
    sounds = sum(1 for sc in scenes if sc.get("sfx"))
    log(f"Đạo diễn: viết lại {changed}/{len(scenes)} mô tả ảnh ({len(sb['cast'])} nhân vật cố định), chỉnh nhịp đọc {paced} cảnh, sắc thái giọng {sum(1 for sc in scenes if sc.get('delivery'))} cảnh, {sum(1 for sc in scenes if sc.get('sfx_beat'))} quãng lặng chỉ có tiếng động, đặt tiếng động {sounds} cảnh.")
    return changed


FAR = ("establishing", "wide")
FRAMING_OPENERS = re.compile(r"^\s*(an?\s+)?(medium|close|wide|high|low|extreme|establishing)[\s-]+(shot|view|angle|close-up)\b", re.I)


def shot_problems(scenes: list[dict], openers: bool = True) -> dict[int, str]:
    """The shot plan read like a first assistant director would: the same framing twice in a row, too many views
    from afar, the same place seen twice from the same position, a prompt that leads with its framing (which image
    models then copy into a row of look-alike pictures). {scene index: what is wrong}."""
    n, out = len(scenes), {}
    last_at: dict[str, str] = {}
    last_place = ""
    for i, sc in enumerate(scenes):
        shot, place = sc.get("shot") or "", sc.get("place") or ""
        prev = scenes[i - 1] if i else {}
        # shot / reverse shot: close on one, close on the other is how a conversation is cut, not a repeat
        reverse = shot in REVERSE_SHOTS and set(sc.get("cast") or []) != set(prev.get("cast") or [])
        if i and shot and shot == prev.get("shot") and not reverse:
            out[i] = f"the same framing ({shot}) as the scene before"
        # back in a place after somewhere else; a conversation going on in one place returns to its few camera positions
        # (a close face or object has no place: the story is still where it was)
        back = last_place != place
        if place and shot and back and last_at.get(place) == shot and i not in out:
            out[i] = f"{place} again from the same position ({shot}) as the last time the story was there"
        if place:
            last_at[place] = shot
            last_place = place
        if openers and FRAMING_OPENERS.match(sc.get("image_prompt") or "") and i not in out:
            out[i] = "the prompt leads with its framing words instead of its subject"
    far = [i for i, sc in enumerate(scenes) if sc.get("shot") in FAR]
    excess = len(far) - int(0.33 * n)
    for i in far[1::2]:   # every second view from afar is brought in closer, until there are few enough
        if excess <= 0:
            break
        if i not in out:
            out[i] = "too many views from afar in this video: bring the camera in (medium, low_angle, over_shoulder, pov, hands, object)"
            excess -= 1
    return out


SHOT_REVISE_SCHEMA = {"type": "object", "properties": {"prompts": {"type": "array", "items": {"type": "object", "properties": {
    "index": {"type": "integer"}, "shot": {"type": "string", "enum": list(SHOTS)}, "image_prompt": {"type": "string"}},
    "required": ["index", "shot", "image_prompt"], "additionalProperties": False}}}, "required": ["prompts"], "additionalProperties": False}


# What makes the image model break bodies (the owner's rejections: a melted face, a missing arm, a background person
# with no torso, a lying woman in an impossible pose): too many people, people half hidden behind others, hard poses.
# Kept out of the picture description from the start, so fewer pictures fail and get drawn again.
PEOPLE_RULE = ("People in `image_prompt`: at most THREE people in clear view (the fewer the better: one or two is best); "
               "each one whole and apart from the others, never half hidden behind another person or cut by the frame "
               "edge at the waist or neck; a simple everyday pose - standing, walking, sitting upright, bending a "
               "little, one hand doing the action - never lying down, kneeling with tangled limbs, hugging, fighting "
               "bodies or a crowd of overlapping people unless the story cannot be told without it (then fewer people, "
               "seen from further away, each still whole). Hands hold at most one thing each. A group or a feast is "
               "shown through two or three people near the camera, the rest far away as small whole figures or left out.")


OWNER_FIX_SCHEMA = {
    "type": "object",
    "properties": {"scenes": {"type": "array", "items": {"type": "object", "properties": {
        "index": {"type": "integer"}, "image_prompt": {"type": "string"}, "video_prompt": {"type": "string"},
        "closer": {"type": "string"}},
        "required": ["index", "image_prompt", "video_prompt", "closer"], "additionalProperties": False}}},
    "required": ["scenes"],
    "additionalProperties": False,
}


VOICE_FIX_SCHEMA = {"type": "object", "properties": {"scenes": {"type": "array", "items": {"type": "object", "properties": {
    "index": {"type": "integer"}, "delivery": {"type": "string", "enum": DELIVERIES},
    "speech": {"type": "array", "items": {"type": "object", "properties": {"who": {"type": "string"}, "delivery": {"type": "string", "enum": DELIVERIES}},
                                          "required": ["who", "delivery"], "additionalProperties": False}}},
    "required": ["index", "delivery", "speech"], "additionalProperties": False}}}, "required": ["scenes"], "additionalProperties": False}


def apply_voice_notes(ch: dict, sb: dict, notes: dict[int, str], log=print) -> int:
    """The owner listened to scenes' voices and noted what is wrong ({index: note}, their words): who reads each quoted
    line and how (the narrator's delivery, each speaker's) is set anew. The words themselves are never touched."""
    scenes = sb["scenes"]
    names = [c["name"] for c in sb.get("cast") or []]
    rows = []
    for i, t in sorted(notes.items()):
        sc = scenes[i]
        rows.append(f"Scene {i}: text: {sc.get('narration', '')}\n  quoted lines are read by, in order: {sc.get('speakers') or []}\n"
                    f"  deliveries: narrator {sc.get('delivery', '')!r}, lines {[x.get('delivery', '') for x in sc.get('speech') or []]}\n"
                    f"  OWNER SAYS: {t}")
    out = _ask(_system(ch),
               "The channel owner listened to these scenes and says the reading is wrong. For each, give the narrator's "
               "`delivery` and `speech`: one entry per quoted line (in the text's order) with `who` (exactly one of the "
               f"characters: {names}) and its `delivery`. Fix what the owner says - the wrong person reading a line, a "
               "line that should sound sad, angry, whispered... - and keep the rest as it was.\n\n" + "\n".join(rows),
               VOICE_FIX_SCHEMA, max_tokens=3000)
    changed = 0
    for row in out.get("scenes") or []:
        i = int(row.get("index", -1))
        if i in notes:
            sc = scenes[i]
            sp = [x for x in row.get("speech") or [] if x.get("who")]
            if sp:
                sc["speech"] = [{"who": str(x["who"]), "delivery": str(x.get("delivery") or "")} for x in sp]
                sc["speakers"] = [x["who"] for x in sc["speech"]]
            sc["delivery"] = str(row.get("delivery") or "")
            changed += 1
    if changed:
        log(f"Sửa cách đọc {changed} cảnh theo góp ý của bạn.")
    return changed


@llm.acting("visual")
def apply_owner_fixes(ch: dict, sb: dict, notes: dict[int, dict], log=print) -> int:
    """The owner watched the video and flagged scenes ({index: {"image": note, "clip": note}}, in their words): each
    flagged scene's picture description and/or AI motion is rewritten so the fault cannot come back. The narration is
    never touched. Returns how many scenes changed."""
    from .. import scenespec, sets

    scenes = sb["scenes"]
    # a scene drawn from the director's spec (scenespec.py): the note goes to the director, who writes the spec again so
    # the fault cannot come back; its words are compiled from it, never rewritten here
    spec_ = {i: str(n.get("image") or "") for i, n in notes.items() if n.get("image") is not None and 0 <= i < len(scenes)
             and (scenes[i].get("spec") or (ch.get("config") or {}).get("scene_specs"))}
    spec_changed = 0
    if spec_:
        got_ = scenespec.write(ch, sb, sorted(spec_), {i: (t or "it looked wrong: make it again") for i, t in spec_.items()}, log=log)
        spec_changed = len(got_["done"])
        # a scene with no spec yet whose spec could not be written keeps the old way: its words rewritten below
        spec_ = {i: t for i, t in spec_.items() if i in got_["done"] or scenes[i].get("spec")}
        notes = {i: ({**n, "image": None} if i in spec_ else n) for i, n in notes.items()}
        notes = {i: n for i, n in notes.items() if n.get("image") is not None or n.get("clip") is not None}
        if not notes:
            log(f"Sửa theo góp ý của bạn: đạo diễn viết lại bản mô tả của {spec_changed} cảnh.")
            return spec_changed
    rows = []
    for i, n in sorted(notes.items()):
        if 0 <= i < len(scenes):
            sc = scenes[i]
            # the words the scene is really drawn from: a staged scene's own (Tập 4: the owner's notes rewrote
            # image_prompt while the drawing read staged_prompt)
            rows.append(f"Scene {i}: narration: {sc.get('narration', '')}\n  picture: {sets.words(sc)}\n"
                        f"  motion: {sc.get('video_prompt', '')}\n"
                        + (f"  OWNER SAYS THE PICTURE IS WRONG: {n['image']}\n" if n.get("image") is not None else "")
                        + (f"  OWNER SAYS THE AI CLIP IS WRONG: {n['clip']}\n" if n.get("clip") is not None else ""))
    if not rows:
        return spec_changed
    got: list[dict] = []
    # a few scenes a call: 37 at once ran past the answer's 4000 tokens and none was rewritten (Tập 4, 2026-12-08)
    # ... and a batch whose answer comes back broken is asked again alone, then left: one bad answer no longer drops
    # every scene's rewrite (Tập 4: "không trả về JSON hợp lệ" on 8 long descriptions)
    for k in range(0, len(rows), OWNER_FIX_BATCH):
        for attempt in range(2):
            try:
                got += _owner_fix_batch(ch, rows[k:k + OWNER_FIX_BATCH])
                break
            except ScriptError as e:
                if attempt:
                    log(f"Chưa viết lại được mô tả của {len(rows[k:k + OWNER_FIX_BATCH])} cảnh theo góp ý ({str(e)[:120]}).")
    changed = 0
    # a note about framing (a face too small, too many people around one) is staged again, not only reworded: the 3D
    # layout of Tập 4's scene 39 kept it wide after the words asked for a waist-up view of Huệ
    closer = {int(r.get("index", -1)): str(r.get("closer") or "").strip() for r in got
              if str(r.get("closer") or "").strip() and int(r.get("index", -1)) in notes and notes[int(r.get("index", -1))].get("image") is not None}
    moved = set(sets.come_closer(sb, closer)) if closer else set()
    if moved:
        log("Dàn cảnh lại cho gần hơn theo góp ý: " + ", ".join(f"cảnh {i + 1} ({closer[i]})" for i in sorted(moved)) + ".")
    for row in got:
        i = int(row.get("index", -1))
        if i not in notes or not 0 <= i < len(scenes):
            continue
        sc = scenes[i]
        if notes[i].get("image") is not None and str(row.get("image_prompt") or "").strip():
            new_ = str(row["image_prompt"]).strip()
            if i in moved:   # written for the closer view: the words of the new blocking
                sc["staged_prompt"], sc["staged_for"] = new_, sets.blocking_key(sc)
            elif sc.get("staged_prompt") and sets.words(sc) == sc["staged_prompt"]:
                sc["staged_prompt"] = new_
            else:
                sc["image_prompt"] = new_
            # the blocking follows the new words (who is in it, their pose, the things, the shot): the drawing reads
            # it too, and kept as it was it drew back what the note took out (#129, 2026-12-18)
            fitted, _ = sets.fit_to_words(ch["id"], sb, sc)
            sc.clear()
            sc.update(fitted)
            changed += 1
        if notes[i].get("clip") is not None and sc.get("video_prompt") and str(row.get("video_prompt") or "").strip():
            sc["video_prompt"] = str(row["video_prompt"]).strip()
            changed += 1
    log(f"Sửa theo góp ý của bạn: viết lại mô tả của {changed + spec_changed} phần ở {len(notes) + len(spec_)} cảnh.")
    return changed + spec_changed


OWNER_FIX_BATCH = 4


def _owner_fix_batch(ch: dict, rows: list[str]) -> list[dict]:
    out = _ask(
        _system(ch),
        "The channel owner watched the finished video and flagged these scenes. For each one, rewrite only what was "
        "flagged so the same fault cannot happen again when it is made anew: the picture description (English, the same "
        "style and length as before) when the picture is wrong, the AI motion (one plain sentence: who moves and how, "
        "never anyone arriving or passing, the camera steady or a slow push in) when the clip is wrong. An empty note "
        "means 'make it again, it looked wrong'. Return every flagged scene with both fields; a field that was not "
        "flagged comes back exactly as it was. A picture that was wrong about a person's body (a face, hands, arms, legs, "
        "a pose, someone in the background) is usually wrong because the picture held too much: rewrite it with fewer "
        "people and a simpler pose. `closer`: the cast name of the one person the camera must come in on (a medium "
        "view of them) when the note is about a face too small or smeared, a shot too wide, or other people to leave out "
        "around one person; otherwise ''. Write the picture for that closer view then. " + PEOPLE_RULE + "\n\n" + "\n".join(rows),
        OWNER_FIX_SCHEMA,
        max_tokens=4000,
    )
    return list(out.get("scenes") or [])


@llm.acting("visual")
def revise_shots(ch: dict, sb: dict, log=print) -> int:
    """Before anything is drawn: the scenes whose shot plan breaks the rules are framed again by the director (a new
    camera position and a prompt rewritten for it), so the pictures do not have to be redrawn after the fact."""
    scenes = sb["scenes"]
    # a video being restyled keeps the pictures that are already drawn well: only real camera problems count there,
    # not the wording of a prompt whose picture is fine
    openers = not sb.get("_prompts_before")
    probs = shot_problems(scenes, openers)
    if not probs:
        return 0
    sides = "".join(f"- {f['name']}: {f['look']}\n" for f in sb.get("factions") or [])
    changed = 0
    idx = sorted(probs)
    for start in range(0, len(idx), 60):
        part = idx[start:start + 60]
        listing = "\n".join(
            f"[{i}] problem: {probs[i]}\n    shot before: {scenes[i - 1].get('shot', '') if i else '-'} | shot after: "
            f"{scenes[i + 1].get('shot', '') if i + 1 < len(scenes) else '-'} | place: {scenes[i].get('place', '')}\n"
            f"    narration: {scenes[i]['narration']}\n    current shot: {scenes[i].get('shot', '')}\n    current prompt: {scenes[i]['image_prompt']}"
            for i in part)
        out = _ask(
            "You are the director of photography of a narrated video illustrated with one AI still per scene. The shot plan "
            "below breaks the rules for the listed scenes. For each, choose a different `shot` ("
            + "; ".join(f"{k} = {v}" for k, v in SHOTS.items())
            + ") - never the same as the scene before or after, and a camera position that place has not been seen from yet "
            "(from the water, from the bank, from above, from ground level, through reeds, over a shoulder, from a soldier's "
            "eyes) - and rewrite its `image_prompt` for that new framing: 45-90 words of English that START with the subject "
            "and action, keep every person's full look, every side's dress and arms, the period objects and the land exactly "
            "as in the current prompt, and put the framing and lighting words near the end. Keep the moment of the narration.",
            f"Setting: {sb.get('setting', '')}\nSides:\n{sides or '(none)'}\n\nSCENES TO REFRAME\n{listing}\n\nReturn every listed index.",
            SHOT_REVISE_SCHEMA, max_tokens=16000)
        for item in out.get("prompts") or []:
            try:
                i, text = int(item["index"]), str(item["image_prompt"]).strip()
            except (KeyError, TypeError, ValueError):
                continue
            if i in probs and len(text) > 40 and item.get("shot") in SHOTS:
                scenes[i]["shot"], scenes[i]["image_prompt"] = item["shot"], text
                changed += 1
    left = len(shot_problems(scenes, openers))
    log(f"Duyệt kế hoạch góc máy: {len(probs)} cảnh phạm luật (trùng khung liền nhau, quá nhiều cảnh xa, cùng nơi cùng góc), "
        f"đã khuôn lại {changed} cảnh" + (f"; còn {left} cảnh chưa ổn." if left else "."))
    return changed


REFRAME_SCHEMA = {"type": "object", "properties": {"scenes": {"type": "array", "items": {"type": "object", "properties": {
    "index": {"type": "integer"}, "shot": {"type": "string", "enum": list(SHOTS)}, "cast": {"type": "array", "items": {"type": "string"}},
    "image_prompt": {"type": "string"}, "video_prompt": {"type": "string"}},
    "required": ["index", "shot", "cast", "image_prompt", "video_prompt"], "additionalProperties": False}}},
    "required": ["scenes"], "additionalProperties": False}

# The close, simple framing of the channels that animate every scene: one or two people near the camera, faces and
# hands, the object the moment turns on. Few bodies in a picture is also what keeps the image model from breaking
# them and the video model from walking strangers in.
# A channel whose characters speak their own lines in their own voices (and move their mouths on them): the story is
# carried by what people say to each other; the narrator only links (owner 2026-12-06, after the 199x Porch channel).
DIALOGUE_DRAMA = (
    "THE CHARACTERS SPEAK FOR THEMSELVES: on this channel every quoted line is read in that character's own voice and the "
    "character's mouth moves on it, while the narrator's voice reads the rest. So: (1) about TWO THIRDS of the running time is "
    "dialogue - the conflict, the secrets and who each person is come out in what they say to each other, in quarrels, "
    "hints, lies and silences, not in the narrator's explanations; (2) every spoken line is in quotation marks “...”, "
    "one or two short sentences (at most 18-20 Vietnamese words, under about 6 seconds aloud - every Flow clip is "
    "capped at 10 seconds and at most 2 Character faces, so split any longer speech at a sentence end into two "
    "scenes, each its own quoted line by the same speaker, and keep conversations focused between 1-2 people on screen "
    "at a time, cutting to the listener's reaction between lines), alone in its scene: a dialogue scene holds the quoted "
    "line and nothing else; (3) NEVER introduce a line with a speech tag (no 'Huệ nói:', 'bà hỏi:', 'Thảo đáp:', "
    "'chị gắt:') - the voice and the picture tell who speaks; `speakers` names the speaker of each quoted line; (4) "
    "the narrator speaks only where it is needed: a few lines at the opening that set the time, the place and the "
    "situation, and after that only what pictures and dialogue cannot carry - what nobody saw, what happened before, a "
    "thought someone keeps to themselves, a jump in time; most stretches have no narrator at all. Every scene is a clip "
    "in which the people move and their faces act, so the narrator NEVER tells an action, gesture, posture or "
    "expression ('bà Nhung nhíu mày', 'ông Cường thẳng lưng', 'Hạnh cúi mặt', 'bà quay đi', 'ông đặt cái bát xuống') - "
    "the clip shows it: put that gesture in the `image_prompt` of the dialogue scene it belongs to instead (the speaker "
    "frowns as she says her line, the listener looks away under it); the narrator never describes faces, clothes or "
    "the place in view and never repeats what a line just said; narrator scenes stay short (owner 2026-12-13: 'người "
    "dẫn chuyện nói hơi nhiều, nên để nhân vật tự thể hiện'); (5) people speak like real villagers of the time: plain words, "
    "short, with the forms of address of the family (chị, em, thím, u, bố, bà, cháu), interruptions and answers "
    "that dodge the question; (6) leave room for sound and music, which are laid under the words afterwards: a "
    "narrator scene may end on the action whose sound finishes it (the stake lands, the door shuts, the bowl is put "
    "down), a quarrel may turn on a silence or a sound instead of a reply, and a stretch of dialogue ends on its "
    "hardest line with nothing after it; never spell a sound out in words ('rầm', 'cạch', 'bốp') - it is heard, not "
    "read.")

DIALOGUE_SOUND = (
    "SOUND IN A STORY TOLD BY ITS CHARACTERS: about half the scenes are the characters' own lines, read in their own "
    "voices. (1) No effect plays under a quoted line: put it on a narrator scene, or at `sfx_at` 0 or 1 so it falls "
    "in the gap between two lines (a bowl put down hard before the answer, a bicycle bell in the lane before we see "
    "who comes); (2) in a quarrel one sound in the gap can stand for the reply nobody says - a stake pulled out of "
    "the ground, chopsticks laid down - make it a `sfx_beat`; (3) when a narrator line stops on the cause of a sound, "
    "give that scene the sound at `sfx_at` 1, so the sound finishes the sentence; (4) keep the ambience bed lower "
    "and sparser than for a narrated story - several voices already fill the space; (5) the hardest line of a "
    "quarrel is left with no effect at all." + "\n\n")

CLOSE_FRAMING = ("FRAMING: this channel animates EVERY scene and frames it close and simple, like a hand-drawn animated "
                 "film: most scenes are `close` (one face and shoulders, the emotion), `medium` (one or two people from the "
                 "waist up), `hands` (hands doing the action) or `object` (the thing the moment turns on); an "
                 "`establishing` or `wide` view only to open a new place or time, at most one scene in ten. One person in "
                 "the picture is best, two when they face each other; three only when the story cannot be told otherwise. "
                 "The person who speaks a line is the one in the picture, facing the camera or three-quarter, close enough "
                 "to see the mouth; when the one they speak to is in the picture too, the speaker looks at them, not at the "
                 "camera: over the listener's shoulder (the listener's back near the camera at one side, the speaker "
                 "beyond, turned three-quarter towards them) or both side-on facing each other. Never a crowd: a gathering is two people near the camera with the rest out of the frame.")


@llm.acting("visual")
def reframe_all(ch: dict, sb: dict, log=print) -> int:
    """Every scene framed again for a channel that now animates every scene in a close, simple style: a new shot, its
    picture described for it (few people, whole, simple poses) and the AI motion of the clip. The narration, the
    voices and the timing do not change. Returns how many scenes were rewritten."""
    scenes = sb["scenes"]
    cast_looks = "".join(f"- {c.get('name')}: {c.get('look', '')}\n" for c in sb.get("cast") or [] if isinstance(c, dict))
    changed = 0
    for start in range(0, len(scenes), 30):
        part = range(start, min(len(scenes), start + 30))
        listing = "\n".join(
            f"[{i}] narration: {scenes[i]['narration']}\n    people in it now: {', '.join(scenes[i].get('cast') or []) or '-'}"
            f" | place: {scenes[i].get('place', '')} | shot now: {scenes[i].get('shot', '')}\n    picture now: {scenes[i]['image_prompt']}"
            for i in part)
        before = scenes[start - 1]["image_prompt"] if start else ""
        out = _ask(
            _system(ch),
            "The narration and voices of this video are final. Its pictures are being made again in the channel's new "
            "look, and EVERY scene becomes a short AI clip. For each listed scene return:\n"
            f"- `shot` (one of: " + "; ".join(f"{k} = {v}" for k, v in SHOTS.items()) + "). " + CLOSE_FRAMING + " Two "
            "scenes in a row never have the same shot and the same person.\n"
            "- `cast`: the names (from 'people in it now') of the characters actually seen in the NEW picture.\n"
            "- `image_prompt`: 45-90 words of English for the new framing. It starts with the subject and the action, "
            "spells out every person in it with their full look as the cast list gives it (age, hair, clothes), the place "
            "and the 1990 village objects, and puts framing and light near the end. Keep the literal moment of the "
            "narration. " + PEOPLE_RULE + "\n"
            "- `video_prompt`: one English sentence of small, gentle motion of what is ALREADY in the picture and a steady "
            "camera or a slow push in (a person who speaks a line: 'she speaks, her lips moving, small nods'; otherwise "
            "breathing, a blink, hands at work, leaves or smoke moving). Never anyone arriving, entering, passing or "
            "appearing, never an object moving by itself, never a pan.\n\n"
            f"CAST\n{cast_looks or '(none)'}\nSetting: {sb.get('setting', '')}\n"
            + (f"The scene before these: {before}\n" if before else "")
            + f"\nSCENES\n{listing}\n\nReturn every listed index.",
            REFRAME_SCHEMA, max_tokens=16000)
        for row in out.get("scenes") or []:
            try:
                i = int(row["index"])
            except (KeyError, TypeError, ValueError):
                continue
            text = str(row.get("image_prompt") or "").strip()
            if i not in part or len(text) < 40 or row.get("shot") not in SHOTS:
                continue
            sc = scenes[i]
            sc["shot"], sc["image_prompt"] = row["shot"], text
            sc["video_prompt"] = str(row.get("video_prompt") or "").strip() or "slow push in, she breathes softly"
            had = set(sc.get("cast") or [])
            sc["cast"] = [x for x in row.get("cast") or [] if x in had]
            changed += 1
    log(f"Khuôn lại hình cho phong cách mới: {changed}/{len(scenes)} cảnh có góc máy, mô tả ảnh và chuyển động clip mới.")
    return changed


PERIOD_SCHEMA = {"type": "object", "properties": {
    "factions": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "look": {"type": "string"}}, "required": ["name", "look"], "additionalProperties": False}},
    "anachronisms": {"type": "array", "items": {"type": "string"}},
    "prompts": {"type": "array", "items": {"type": "object", "properties": {
        "index": {"type": "integer"}, "factions": {"type": "array", "items": {"type": "string"}}, "image_prompt": {"type": "string"}},
        "required": ["index", "factions", "image_prompt"], "additionalProperties": False}}},
    "required": ["factions", "anachronisms", "prompts"], "additionalProperties": False}


@llm.acting("reviewer")
def period_pass(ch: dict, sb: dict, log=print) -> int:
    """For a video already directed (its narration, voices and pacing stay exactly as they are): the pictures' words
    brought up to the period rules - each side's dress and arms fixed once and named in every scene that shows it,
    weapons, armour and headgear by their period form instead of the bare words that come out European, the real land
    of the place. Only image prompts change. Returns how many changed."""
    scenes = sb["scenes"]
    changed = 0
    sides = list(sb.get("factions") or [])
    for start in range(0, len(scenes), 90):
        part = range(start, min(len(scenes), start + 90))
        listing = "\n".join(f"[{i}] narration: {scenes[i]['narration']}\n    shot: {scenes[i].get('shot', '')} | place: {scenes[i].get('place', '')}\n"
                            f"    image_prompt: {scenes[i]['image_prompt']}" for i in part)
        out = _ask(
            "You are the art director of a history documentary illustrated with one AI-generated still per scene. The "
            "narration is final; you only correct the pictures' words. Image models fall back on MEDIEVAL EUROPE: a bare "
            "'sword' becomes a knight's cross-guard longsword, 'helmet' a knight's helm, 'armour' plate, 'shield' a heraldic "
            "kite shield, 'fortress' a stone castle, 'a river' or 'hills' a European landscape - and two armies come out "
            "dressed alike. `factions`: each side once (reuse the names given, if any), with `look`: 40-70 words of English "
            "for its rank and file - clothes and colours, armour by construction, headgear by shape, weapons by exact form "
            "(blade straight or curved, single- or double-edged, the guard), shields, bows, banners, boats or horses - true "
            "to that people and century and clearly different from the other side, never naming words or characters written "
            "on anything (marks and colours only). `anachronisms`: up to 14 phrases of what "
            "the model would wrongly add (for a story outside Europe include 'European cross-guard longsword', 'knight "
            "helmet', 'plate armour', 'heraldic kite shield', 'stone castle with towers'). For EVERY listed scene: "
            "`factions` - the sides whose people are in the picture (empty when none); `image_prompt` - the corrected prompt "
            "when it shows soldiers, weapons, armour, period buildings or an outdoor landscape that is not yet described in "
            "its period form (name the side, give each weapon and piece of armour its form, name the land: limestone karst, "
            "mangroves, rice paddies, steppe...), keeping everything else - the people's looks, the moment, the framing - as "
            "it is; an empty string when the prompt is already right.",
            f"Setting: {sb.get('setting', '')}\nLook of the period: {sb.get('period_look', '')}\n"
            + ("Sides already fixed:\n" + "".join(f"- {f['name']}: {f['look']}\n" for f in sides) if sides else "")
            + f"\nSCENES\n{listing}\n\nReturn every listed index.",
            PERIOD_SCHEMA, max_tokens=32000)
        if not sides:
            sides = [{"name": str(f["name"]).strip()[:60], "look": " ".join(str(f.get("look") or "").split()[:80])}
                     for f in out.get("factions") or [] if isinstance(f, dict) and str(f.get("name") or "").strip()][:4]
        if out.get("anachronisms"):
            sb["anachronisms"] = list(dict.fromkeys([*(sb.get("anachronisms") or []), *[str(x).strip()[:60] for x in out["anachronisms"] if str(x).strip()]]))[:16]
        for item in out.get("prompts") or []:
            try:
                i = int(item["index"])
            except (KeyError, TypeError, ValueError):
                continue
            if i not in part:
                continue
            scenes[i]["factions"] = [str(x).strip()[:60] for x in item.get("factions") or [] if str(x).strip()][:3]
            text = str(item.get("image_prompt") or "").strip()
            if len(text) > 40 and text != scenes[i]["image_prompt"]:
                scenes[i]["image_prompt"] = text
                changed += 1
    sb["factions"] = sides
    log(f"Chỉnh mô tả ảnh theo thời đại: {len(sides)} phe có trang phục và vũ khí riêng, sửa {changed}/{len(scenes)} mô tả ảnh (lời đọc giữ nguyên).")
    return changed


CAST_SCHEMA = {
    "type": "object",
    "properties": {"cast": {"type": "array", "items": {"type": "object", "properties": {
        "name": {"type": "string"}, "look": {"type": "string"}, "voice": {"type": "string"}, "timbre": {"type": "string", "enum": list(TIMBRES)},
    }, "required": ["name", "look", "voice", "timbre"], "additionalProperties": False}}},
    "required": ["cast"],
    "additionalProperties": False,
}


@llm.acting("visual")
def describe_cast(ch: dict, people: list[dict]) -> list[dict]:
    """The owner's short notes about each character -> a fixed look an image model can draw, how they talk, and
    their voice type. Used when a channel is set up, so the cast is fixed before the first episode."""
    lang = languages.get(ch["config"]["language"])["name"]
    listing = "\n".join(f"- {p['name']}: {p.get('about') or '(no description - invent one that fits the channel)'}" for p in people)
    out = _ask(
        "You are the casting and costume lead of a narrated YouTube story channel illustrated with AI images. For each "
        "character the owner lists, fix: `look` - ONE reusable English phrase an image model can draw the same way "
        "every time, build first (age and build, face, hair, top, bottom, footwear; nationality stated; exact colours), "
        f"30-50 words, no name in it; `voice` - one line in {lang} on how this person talks (sentence length, a pet "
        "phrase, what they talk about when cornered, what they never say out loud); `timbre` - child, young_woman, "
        "woman, old_woman, young_man, man or old_man. Keep each `name` exactly as given. Make the characters easy to "
        "tell apart at a glance (different silhouettes, hair, colours).",
        f"Channel: {ch['name']}\nNiche: {ch['config'].get('niche', '')}\nVisual style: {ch['config'].get('style_prompt', '')}\n\nCHARACTERS\n{listing}",
        CAST_SCHEMA, max_tokens=4000,
    )
    names = {p["name"] for p in people}
    return [{"name": str(c["name"]), "look": str(c.get("look", "")).strip(), "voice": str(c.get("voice", "")).strip()[:300],
             "timbre": c.get("timbre") if c.get("timbre") in TIMBRES else ""} for c in out.get("cast") or [] if isinstance(c, dict) and c.get("name") in names and c.get("look")]


MARKET_SCHEMA = {
    "type": "object",
    "properties": {
        "titles": {"type": "array", "items": {"type": "object", "properties": {"title": {"type": "string"}, "angle": {"type": "string"}, "score": {"type": "integer"}}, "required": ["title", "angle", "score"], "additionalProperties": False}},
        "title": {"type": "string"},
        "thumbnail_lines": {"type": "array", "items": {"type": "string"}},
        "thumbnail_highlight": {"type": "string"},
        "thumbnail_prompt": {"type": "string"},
        "thumbnail_cast": {"type": "array", "items": {"type": "string"}},
        "layout": {"type": "string", "enum": ["left", "right", "bottom"]},
        "accent": {"type": "string", "enum": ["yellow", "red", "orange", "green", "cyan", "white"]},
    },
    "required": ["titles", "title", "thumbnail_lines", "thumbnail_highlight", "thumbnail_prompt", "thumbnail_cast", "layout", "accent"],
    "additionalProperties": False,
}
# How a channel names its videos. "" = automatic: numbered episodes for a book adaptation, the hook style otherwise.
TITLE_STYLES = ("episode", "chapter", "free", "hook", "clickbait", "question", "emotional", "quote", "number", "seo")
NUMBERED = ("episode", "chapter")  # the app puts the number in front; the AI writes only the name
_NUM_WORDS = {"vi": ("Tập {n}", "Chương {n}"), "ja": ("第{n}話", "第{n}章"), "zh": ("第{n}集", "第{n}章"), "ko": ("{n}화", "{n}장")}
_NUM_PREFIX = re.compile(r"^\s*(?:tập|chương|phần|episode|chapter|ep\.?|part|第)\s*\d+\s*(?:話|章|集)?\s*[:\-–—|.]?\s*", re.I)
_TITLE_RULES = {
    "episode": "The app puts the episode number in front by itself (\"Tập 12: ...\"). Write only the NAME of this "
               "episode, never a number or the word for episode: 20-45 characters, a name a viewer following the series "
               "recognises - what happens or what is at stake in THIS episode, concrete, a small hook is fine, no "
               "clickbait wording.",
    "chapter": "The app puts the chapter number in front by itself (\"Chương 3: ...\"). Write only the NAME of this "
               "chapter, never a number or the word for chapter: 15-45 characters, like a chapter title in a novel - "
               "the place, person, object or turn this part is about.",
    "free": "A natural title, like the name of a story or a documentary: say plainly what the video is, in the "
            "channel's own voice; 20-60 characters; no forced hook, no capitals for emphasis, no question unless the "
            "video is one.",
    "hook": (
        "Take different routes (a concrete stake or number, a reversal, a line a "
        "character says, a 'why' or 'what happened when', a plain strong statement, and at most two open questions - "
        "for stories a statement that leaves a gap usually beats a question). Each: 30-50 characters is the sweet "
        "spot and 60 the ceiling (phones cut the rest); the hook in the first words, because many viewers see only "
        "the start; ONE concrete, slightly unexpected detail from THIS story rather than a vague tease; a gap the "
        "video closes - the opening scene must pay off what the title promises, or viewers leave and the video "
        "stops being recommended. This channel is found on the home feed, not by search: write to intrigue, not to "
        "match keywords. At most one word in capitals, no 'bạn sẽ không tin' filler."
    ),
    "clickbait": "Clickbait headlines, as strong as YouTube allows while staying TRUE: open with the most shocking "
                 "concrete detail, a twist, a confrontation or a secret; up to two words in capitals, strong emotional "
                 "verbs, a line left hanging so it is hard not to click (\"... và cái kết\"); 40-70 characters. Everything "
                 "it suggests must happen in the video: no invented events, no promise the video breaks.",
    "question": "Every candidate is a question the viewer can only answer by watching (\"Vì sao...\", \"Chuyện gì xảy "
                "ra khi...\", \"Ai đã...\"), concrete to this video and answered in it; 30-60 characters.",
    "emotional": "Emotional, nostalgic titles that make the audience feel the memory or the feeling of the story - a "
                 "sensory detail, a time of life, a bittersweet line (\"Mùa gặt năm ấy, đống rơm sau nhà\"); warm and "
                 "sincere, 30-60 characters, no shock words, no capitals.",
    "quote": "Each candidate quotes the strongest line a character says in the video, in quotation marks, optionally "
             "followed by a short context after a dash; 30-65 characters.",
    "number": "Each candidate leads with a number or a list that is true to the video (\"3 lần...\", \"5 trò chơi...\", "
              "\"10 năm sau...\"); 30-60 characters.",
    "seo": "Titles written to be FOUND by search: the phrase people would type for this subject at the very front, "
           "then what is specific to this video; plain and clear, 40-70 characters, no teasing.",
}


def title_style(cfg: dict) -> str:
    style = str(cfg.get("title_style") or "")
    if style in TITLE_STYLES:
        return style
    return "episode" if cfg.get("content_type") == "book" else "hook"


def title_brief(cfg: dict) -> str:
    """The channel's title rules for whoever writes titles: the chosen style, then the owner's own rules."""
    own = str(cfg.get("title_rules") or "").strip()
    return (_TITLE_RULES[title_style(cfg)] + " No emoji, no hashtags, and never an episode number or the channel "
            "name at the front (the app adds numbers itself where the channel wants them)." + NO_GORE
            + (f" THE CHANNEL OWNER'S OWN TITLE RULES, which win over everything above: {own[:800]}" if own else ""))


def numbered_title(cfg: dict, name: str, number: int, series: str = "") -> str:
    """'Tập 12: name' (or 'Chương 3: name', in the channel's language), with ' | series' for a book adaptation."""
    lang = cfg.get("language") or "vi"
    ep, chap = _NUM_WORDS.get(lang) or (languages.text(lang, "episode"), languages.text(lang, "chapter"))
    label = (chap if title_style(cfg) == "chapter" else ep).format(n=number)
    name = _NUM_PREFIX.sub("", str(name or "")).strip(" :-–|")
    if series and name.endswith(f"| {series}"):
        name = name[: -len(f"| {series}")].strip(" :-–|")
    out = f"{label}: {name}" if name else label
    return (out + f" | {series}" if series else out)[:100]


ACCENTS = {"yellow": "#FFE600", "red": "#FF2D2D", "orange": "#FF8A00", "green": "#3DDC68", "cyan": "#22D3EE", "white": "#FFFFFF"}

PROMISE_SCHEMA = {
    "type": "object",
    "properties": {
        "ok": {"type": "boolean", "description": "true when the opening already keeps the title's promise"},
        "problem": {"type": "string"},
        "scenes": {"type": "array", "items": {"type": "object", "properties": {"i": {"type": "integer"}, "narration": {"type": "string"}},
                                              "required": ["i", "narration"], "additionalProperties": False}},
    },
    "required": ["ok", "problem", "scenes"],
    "additionalProperties": False,
}


MARKS_SCHEMA = {
    "type": "object",
    "properties": {"marks": {"type": "array", "items": {"type": "object", "properties": {
        "i": {"type": "integer"}, "when": {"type": "string"}, "place": {"type": "string"},
        "lat": {"type": ["number", "null"]}, "lon": {"type": ["number", "null"]}},
        "required": ["i", "when", "place", "lat", "lon"], "additionalProperties": False}}},
    "required": ["marks"],
    "additionalProperties": False,
}


@llm.acting("director")
def history_marks(ch: dict, sb: dict, log=print) -> None:
    """A history channel shows when and where: the scenes where the story moves to another time or place get a mark
    (the date and the place on screen, and a small map when the place has coordinates). Stored as scene["mark"]."""
    scenes = sb.get("scenes") or []
    if not scenes:
        return
    lang = languages.get(ch["config"].get("language") or "en")["label"] if ch.get("config") else "English"
    listing = "\n".join(f"[{i}] {(sc.get('narration') or '')[:220]}" for i, sc in enumerate(scenes))
    out = _ask(
        "You mark a history documentary's scenes for on-screen labels. Pick the scenes where the story moves to another "
        "time or another place (the first scene too, when the story has a time and place). At most one mark every 8 "
        "scenes, never two in a row. `when`: the date as viewers should read it, short (\"1288\", \"April 1288\", "
        "\"938 AD\", \"13th century\"); empty when the time does not change. `place`: the place's name, short "
        f"(\"Bach Dang River\", \"Thang Long\"); empty when the place does not change. Both written in {lang}. `lat`/`lon`: "
        "the real coordinates of that place in decimal degrees when it is a real, known location, else null. Never invent "
        "a date or a place the narration does not support.",
        f"TITLE: {sb.get('title', '')}\n\nSCENES:\n{listing}",
        MARKS_SCHEMA, max_tokens=8000,
    )
    n, last = 0, -99
    for m in sorted(out.get("marks") or [], key=lambda x: x.get("i", -1)):
        i = m.get("i")
        if not isinstance(i, int) or not 0 <= i < len(scenes) or i - last < 4 or not (m.get("when") or m.get("place")):
            continue
        scenes[i]["mark"] = {k: m.get(k) for k in ("when", "place", "lat", "lon")}
        last, n = i, n + 1
    log(f"Đánh dấu thời gian và địa điểm: {n} cảnh có nhãn trên màn hình.")



RHYTHM_SCHEMA = {
    "type": "object",
    "properties": {
        "scenes": {"type": "array", "items": {"type": "object", "properties": {
            "i": {"type": "integer"}, "tension": {"type": "string", "enum": ["calm", "rising", "peak"]},
            "alt_prompt": {"type": "string"}, "alt_cast": {"type": "array", "items": {"type": "string"}}, "callout": {"type": "string"}},
            "required": ["i", "tension", "alt_prompt", "alt_cast", "callout"], "additionalProperties": False}},
        "routes": {"type": "array", "items": {"type": "object", "properties": {
            "i": {"type": "integer"}, "from": {"type": "string"}, "from_lat": {"type": "number"}, "from_lon": {"type": "number"},
            "to": {"type": "string"}, "to_lat": {"type": "number"}, "to_lon": {"type": "number"}},
            "required": ["i", "from", "from_lat", "from_lon", "to", "to_lat", "to_lon"], "additionalProperties": False}},
    },
    "required": ["scenes", "routes"],
    "additionalProperties": False,
}
TENSIONS = ("calm", "rising", "peak")


def _same_sound(a: str, b: str) -> bool:
    wa, wb = set(re.findall(r"[a-z]{3,}", a.lower())), set(re.findall(r"[a-z]{3,}", b.lower()))
    return bool(wa and wb) and len(wa & wb) >= 0.7 * min(len(wa), len(wb))


def vary_sounds(scenes: list[dict]) -> int:
    """A sound heard again and again stops being noticed (listeners habituate to a repeated effect within a few
    plays): the same effect is not used twice within six scenes. Returns how many repeats were taken out."""
    cut, recent = 0, []   # (scene index, sound) of the last few sounds kept
    for i, sc in enumerate(scenes):
        s = str(sc.get("sfx") or "").strip()
        if not s:
            continue
        if any(i - j <= 6 and _same_sound(s, t) for j, t in recent):
            sc["sfx"], sc["sfx_beat"] = "", 0.0
            cut += 1
        else:
            recent = [*recent[-5:], (i, s)]
    return cut


@llm.acting("director")
def rhythm_pass(ch: dict, sb: dict, log=print) -> None:
    """The edit's rhythm, planned from the whole story the way an editor does (what the research on film and video
    says holds attention): how tense each scene is - the render moves the camera gently in calm scenes and pushes in
    hard at the peaks, as popular films shorten their shots and raise motion into the climax; a second camera
    position for the tensest scenes, so the picture changes inside the same place (a cut within one scene raises
    attention without the load of a new scene); a short on-screen fact where the narration gives a number, a year or
    a name worth reading (signalling); and the few journeys worth showing as a line drawn across a map (animation
    earns its place where something changes). Stored per scene: tension, alt_prompt, callout, route."""
    scenes = sb.get("scenes") or []
    if len(scenes) < 8:
        return
    cfg = ch.get("config") or {}
    lang = languages.get(cfg.get("language") or "en")["name"]
    n = len(scenes)
    max_alt, max_call, max_route = max(2, n // 9), max(3, n // 7), (4 if cfg.get("explainer_graphics") else 3 if sb.get("period_look") else 0)
    listing = "\n".join(
        f"[{i}] ({sc.get('shot') or '-'} @ {sc.get('place') or '-'}{', has a date label' if sc.get('mark') else ''}) {(sc.get('narration') or '')[:200]}\n"
        f"     picture: {(sc.get('image_prompt') or '')[:230]}" for i, sc in enumerate(scenes))
    out = _ask(
        "You are the film editor of a narrated documentary made of still pictures with camera moves. Plan its rhythm.\n"
        "1. `tension` for EVERY scene: calm (set-up, explanation, aftermath), rising (stakes building), peak (the few "
        "moments of action, shock or decision). Follow the story's shape: mostly calm and rising, peaks in runs of two "
        f"to five scenes at the turning points and the climax - at most a quarter of all scenes.\n"
        f"2. `alt_prompt` for at most {max_alt} PEAK scenes (the tensest, never two in a row), else '': a SECOND picture of "
        "the SAME moment in the SAME place from another camera position and another shot size (a close detail after a "
        "wide view, a low angle after an eye-level one), 40-70 words of English, complete on its own: every person by "
        "their full look as in the scene's picture, the place, the light. No text in the picture. With it `alt_cast`: "
        "the names, exactly as in CAST, of everyone seen in that second picture (it may show someone the first one does "
        "not: the one the line is about), [] when nobody of CAST is in it.\n"
        f"3. `callout` for at most {max_call} scenes, else '': the ONE fact the narration of that scene says that is worth "
        f"reading on screen - a number, a year, a distance, a name of a thing - in {lang}, AT MOST FOUR WORDS, exactly "
        "as the narration supports it (\"400 warships\", \"April 1288\"). Never on a scene that has a date label, never "
        "on two scenes in a row, never a sentence, never something the narration does not say.\n"
        + (f"4. `routes`: at most {max_route} journeys the narration describes between two REAL places (an army's march, a "
           "fleet's voyage, a retreat) - the scene `i` where it is told, both places' short names in "
           f"{lang} and their real coordinates in decimal degrees. Places 20 to 2500 km apart. Empty when the story has "
           "none or you are not sure of the coordinates.\n" if max_route else "4. `routes`: always empty.\n"),
        f"TITLE: {sb.get('title', '')}\nSETTING: {sb.get('setting', '')}\n\n"
        + ("CAST:\n" + "\n".join(f"- {c['name']}: {str(c.get('look') or '')[:120]}" for c in sb.get("cast") or [] if isinstance(c, dict) and c.get("name")) + "\n\n"
           if sb.get("cast") else "")
        + f"SCENES:\n{listing}",
        RHYTHM_SCHEMA, max_tokens=20000,
    )
    by = {m.get("i"): m for m in out.get("scenes") or [] if isinstance(m, dict)}
    peaks = alts = calls = 0
    last_alt = last_call = -9
    for i, sc in enumerate(scenes):
        m = by.get(i) or {}
        sc["tension"] = m.get("tension") if m.get("tension") in TENSIONS else "rising"
        peaks += sc["tension"] == "peak"
        alt = str(m.get("alt_prompt") or "").strip()
        sc.pop("alt_prompt", None)
        sc.pop("alt_cast", None)
        if sc["tension"] == "peak" and len(alt.split()) >= 20 and alts < max_alt and i - last_alt > 1:
            sc["alt_prompt"], alts, last_alt = alt[:700], alts + 1, i
            # who the second picture shows: their faces are drawn and checked, not the first picture's people
            names = {str(c.get("name")) for c in sb.get("cast") or [] if isinstance(c, dict) and c.get("name")}
            sc["alt_cast"] = [x for x in dict.fromkeys(str(x).strip() for x in m.get("alt_cast") or []) if x in names]
        call = " ".join(str(m.get("callout") or "").split())
        sc.pop("callout", None)
        if call and len(call.split()) <= 4 and len(call) <= 32 and not sc.get("mark") and i > 0 and calls < max_call and i - last_call > 1:
            sc["callout"], calls, last_call = call, calls + 1, i
    if peaks > n * 0.3:   # everything a peak is nothing a peak: the surplus (the ones without a second picture) is rising
        for sc in scenes:
            if sc["tension"] == "peak" and not sc.get("alt_prompt") and peaks > n * 0.3:
                sc["tension"], peaks = "rising", peaks - 1
    routes = 0
    for sc in scenes:
        sc.pop("route", None)
    for r in out.get("routes") or []:
        try:
            i = int(r["i"])
            a, b = (float(r["from_lat"]), float(r["from_lon"])), (float(r["to_lat"]), float(r["to_lon"]))
        except (KeyError, TypeError, ValueError):
            continue
        span = max(abs(a[0] - b[0]), abs(a[1] - b[1]))
        max_span = 165 if cfg.get("explainer_graphics") else 25
        if not (0 <= i < n and routes < max_route and 0.15 <= span <= max_span and all(-80 <= p[0] <= 80 and -180 <= p[1] <= 180 for p in (a, b))):
            continue
        if scenes[i].get("mark") or scenes[i].get("route") or i == 0:
            continue
        scenes[i]["route"] = {"from": str(r.get("from") or "")[:28], "to": str(r.get("to") or "")[:28], "a": list(a), "b": list(b)}
        scenes[i].pop("callout", None)
        routes += 1
    cut = vary_sounds(scenes)
    log(f"Nhịp dựng: {peaks} cảnh cao trào, {alts} cảnh có góc máy thứ hai, {calls} thẻ số liệu, {routes} bản đồ hành trình"
        + (f", bỏ {cut} tiếng động lặp." if cut else "."))


# the full-screen graphics built in code (motion.py). The data cards (2026-12-21, owner: "cách hiện số liệu, anim hiện
# biểu đồ, trôi số") all carry their numbers in `items` like chart_bar, so a translation and the checks treat them alike.
DATA_CARDS = ("stat_big", "before_after", "donut", "unit_grid", "line_chart")
GRAPHIC_KINDS = ("map_route_full", "chart_bar", "flow_chain", "split_compare") + DATA_CARDS + explgfx.KINDS
ITEM_KINDS = ("chart_bar",) + DATA_CARDS
CHART_KINDS = ("chart_bar", "split_compare", "flow_chain") + DATA_CARDS   # what real_charts may make
DATA_CARD_TEXT = (
    "- `stat_big`: ONE key number said in the scene, shown huge and rolled in like an odometer (one item: `display` "
    "such as '月250万円' or '3.2兆円', `label` what it counts, `value` the number).\n"
    "- `before_after`: a price, count or share that changed (exactly two items in order, before then after, same unit: "
    "`label` such as '2019年' / '2024年' or '値上げ前' / '値上げ後', `display`, numeric `value`; the change badge is worked "
    "out from the values).\n"
    "- `donut`: shares of one whole (2-4 items, `value` in percent adding up to at most 100, `highlight` the key one; "
    "put the rest in an 'others' item only when the narration or brief gives it).\n"
    "- `unit_grid`: 'X in 10' of something (one item: `value` the percent 0-100, `display` such as '6割' or '60%', "
    "`label` what share it is), drawn as ten squares with X lit.\n"
    "- `line_chart`: one quantity over time (3-8 items in time order: `label` the year or period, numeric `value`, "
    "short `display`; `highlight` the turning point the narration talks about).\n")


def _num_in(text: str) -> bool:
    return bool(re.search(r"\d", str(text or "")))


EXPLAINER_SCHEMA = {
    "type": "object",
    "properties": {
        "graphics": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "i": {"type": "integer"},
                    "kind": {"type": "string", "enum": list(GRAPHIC_KINDS)},
                    "title": {"type": "string"},
                    "subtitle": {"type": "string"},
                    "source": {"type": "string"},
                    "countries": {"type": "array", "items": {"type": "string"}},
                    "route_note": {"type": "string"},
                    "traffic": {"type": "string", "enum": ["ships", "signal", "none"]},
                    **explgfx.SCHEMA,
                    "stops": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"}, "lat": {"type": "number"}, "lon": {"type": "number"}, "hot": {"type": "boolean"},
                            },
                            "required": ["name", "lat", "lon", "hot"],
                            "additionalProperties": False,
                        },
                    },
                    "items": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "label": {"type": "string"}, "value": {"type": "number"}, "display": {"type": "string"}, "highlight": {"type": "boolean"},
                            },
                            "required": ["label", "value", "display", "highlight"],
                            "additionalProperties": False,
                        },
                    },
                    "steps": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "stage": {"type": "string"}, "detail": {"type": "string"}, "metric": {"type": "string"}, "hot": {"type": "boolean"},
                            },
                            "required": ["stage", "detail", "metric", "hot"],
                            "additionalProperties": False,
                        },
                    },
                    "left": {
                        "type": "object",
                        "properties": {
                            "heading": {"type": "string"}, "metric": {"type": "string"},
                            "points": {"type": "array", "items": {"type": "string"}}, "tone": {"type": "string"},
                        },
                        "required": ["heading", "metric", "points", "tone"],
                        "additionalProperties": False,
                    },
                    "right": {
                        "type": "object",
                        "properties": {
                            "heading": {"type": "string"}, "metric": {"type": "string"},
                            "points": {"type": "array", "items": {"type": "string"}}, "tone": {"type": "string"},
                        },
                        "required": ["heading", "metric", "points", "tone"],
                        "additionalProperties": False,
                    },
                },
                "required": ["i", "kind", "title", "subtitle", "source", "stops", "items", "steps", "left", "right", "countries", "route_note", "traffic", *explgfx.SCHEMA],
                "additionalProperties": False,
            },
        }
    },
    "required": ["graphics"],
    "additionalProperties": False,
}


def _clean_graphic(g: dict) -> dict | None:
    """Validate and normalize one full-frame explainer graphic spec so the renderer never draws broken data."""
    kind = str((g or {}).get("kind") or "")
    title = " ".join(str(g.get("title") or "").split())[:60]
    subtitle = " ".join(str(g.get("subtitle") or "").split())[:80]
    source = " ".join(str(g.get("source") or "").split())[:72]
    if not title or kind not in GRAPHIC_KINDS:
        return None
    base = {"kind": kind, "title": title, "subtitle": subtitle, "source": source}
    if kind in explgfx.KINDS:
        return explgfx.clean(g)
    if kind == "map_route_full":
        stops = []
        for s in (g.get("stops") or [])[:5]:
            if not isinstance(s, dict):
                continue
            try:
                lat, lon = float(s["lat"]), float(s["lon"])
            except (KeyError, TypeError, ValueError):
                continue
            name = " ".join(str(s.get("name") or "").split())[:30]
            if name and -80 <= lat <= 80 and -180 <= lon <= 180:
                stops.append({"name": name, "lat": round(lat, 3), "lon": round(lon, 3), "hot": bool(s.get("hot"))})
        if len(stops) < 2:
            return None
        extra = {"fan": bool(g["fan"])} if isinstance(g.get("fan"), bool) else {}   # one place the flow splits from (geomap)
        if g.get("land") is True or (isinstance(g.get("land"), list) and all(isinstance(x, int) for x in g["land"])):
            extra["land"] = g["land"]   # a pipeline: straight over land (geomap)
        lit = [" ".join(str(c).split())[:40] for c in (g.get("countries") or g.get("hot_countries") or []) if str(c).strip()][:4]
        if lit:
            extra["hot_countries"] = lit   # lit up on the map (geomap matches them to the atlas's names)
        note = " ".join(str(g.get("route_note") or g.get("note") or "").split())[:24]
        if g.get("traffic") in ("signal", "none"):
            extra["traffic"] = g["traffic"]   # (ships unless said: a cable carries light, a border nothing)
        if _num_in(note):
            extra["note"] = note   # a distance or the days at sea, rolled in on the route
        return {**base, "stops": stops, **extra}
    if kind == "chart_bar":
        items = []
        for it in (g.get("items") or [])[:6]:
            if not isinstance(it, dict):
                continue
            try:
                val = float(it["value"])
            except (KeyError, TypeError, ValueError):
                continue
            lbl = " ".join(str(it.get("label") or "").split())[:26]
            disp = " ".join(str(it.get("display") or "").split())[:20] or f"{val:g}"
            if lbl and val > 0:
                items.append({"label": lbl, "value": val, "display": disp, "highlight": bool(it.get("highlight"))})
        if len(items) < 2:
            return None
        return {**base, "items": items}
    if kind in DATA_CARDS:
        items = []
        for it in (g.get("items") or [])[:8]:
            if not isinstance(it, dict):
                continue
            try:
                val = float(it["value"])
            except (KeyError, TypeError, ValueError):
                continue
            lbl = " ".join(str(it.get("label") or "").split())[:26]
            disp = " ".join(str(it.get("display") or "").split())[:14] or f"{val:g}"
            items.append({"label": lbl, "value": val, "display": disp, "highlight": bool(it.get("highlight"))})
        if not all(_num_in(it["display"]) for it in items):   # a number card without a number on it says nothing
            return None
        if kind in ("stat_big", "unit_grid"):
            if not items or not items[0]["label"]:
                return None
            if kind == "unit_grid" and not 0 < items[0]["value"] <= 100:
                return None
            return {**base, "items": items[:1]}
        if kind == "before_after":
            if len(items) < 2 or not (items[0]["value"] > 0 and items[1]["value"] >= 0) or items[0]["value"] == items[1]["value"]:
                return None
            return {**base, "items": items[:2]}
        if kind == "donut":
            items = [it for it in items[:4] if it["label"] and it["value"] > 0]
            if len(items) < 2 or sum(it["value"] for it in items) > 100.5:
                return None
            return {**base, "items": items}
        if kind == "line_chart":
            items = [it for it in items if it["label"]]
            if len(items) < 3:
                return None
            hot = [k for k, it in enumerate(items) if it["highlight"]]
            for k, it in enumerate(items):   # one turning point at most
                it["highlight"] = bool(hot) and k == hot[0]
            return {**base, "items": items}
    if kind == "flow_chain":
        steps = []
        for st in (g.get("steps") or [])[:4]:   # (GRAPHIC_TEXT: four stages at most, big type)
            if not isinstance(st, dict):
                continue
            stage = " ".join(str(st.get("stage") or "").split())[:28]
            detail = " ".join(str(st.get("detail") or "").split())[:68]
            metric = " ".join(str(st.get("metric") or "").split())[:20]
            if stage:
                steps.append({"stage": stage, "detail": detail, "metric": metric, "hot": bool(st.get("hot"))})
        if len(steps) < 3:
            return None
        return {**base, "steps": steps}
    if kind == "split_compare":
        def side(d) -> dict | None:
            if not isinstance(d, dict):
                return None
            h = " ".join(str(d.get("heading") or "").split())[:32]
            m = " ".join(str(d.get("metric") or "").split())[:24]
            pts = [" ".join(str(p).split())[:58] for p in (d.get("points") or [])[:3] if str(p).strip()]
            tone = "warn" if str(d.get("tone") or "") == "warn" else "cool"
            return {"heading": h, "metric": m, "points": pts, "tone": tone} if (h and (m or pts)) else None
        left, right = side(g.get("left")), side(g.get("right"))
        if not (left and right):
            return None
        return {**base, "left": left, "right": right}
    return None


@llm.acting("director")
def explainer_pass(ch: dict, sb: dict, research_text: str = "", log=print) -> int:
    """Plan full-frame Wendover/RealLifeLore-style data & map visuals (map_route_full, chart_bar, flow_chain,
    split_compare) for roughly half the scenes of an explainer channel, grounded in the verified research brief."""
    scenes = sb.get("scenes") or []
    if len(scenes) < 4:
        return 0
    cfg = ch.get("config") or {}
    lang_info = languages.get(cfg.get("language") or "en")
    lang_name = lang_info["name"]
    n = len(scenes)
    target = max(3, min(int(n * 0.55), 36))
    listing = "\n".join(
        f"[{i}]{' (chapter start: ' + sc['chapter'] + ')' if i > 0 and sc.get('chapter') != scenes[i - 1].get('chapter') else ''} "
        f"{(sc.get('narration') or '')[:240]}" for i, sc in enumerate(scenes)
    )
    out = _ask(
        f"You are the data-graphics director of a high-retention {lang_name} YouTube channel in the style of Wendover "
        "Productions / RealLifeLore (maps, global supply chains, economics, logistics, infrastructure). "
        f"Choose about {target} scenes (roughly 45-55% of the video, alternating with atmospheric documentary photos so "
        "the video stays visually dynamic; skip scene 0 and chapter-opening scenes) to replace the background picture "
        "with a FULL-SCREEN animated graphic.\n"
        "Map and diagram types:\n"
        "- `map_route_full`: shipping lanes, chokepoints, cables, pipelines, trade routes across 2-5 REAL places in order "
        "(real decimal `lat`, `lon`; set `hot=true` on the bottleneck/chokepoint; the camera leans toward it). `countries`: "
        "0-3 countries the line is about, in plain English ('Iran', 'Japan'), lit up on the map. `route_note`: the "
        "route's distance or time when the narration or brief says it ('約12,000km', '20日'), else ''. `traffic`: what runs "
        "along the line - ships (a sea route), signal (a data or power cable, a pipeline), none (only the places are the point: "
        "no line joins them - never a line between places nothing travels between). Leave `items`/`steps` "
        "empty and `left`/`right` empty.\n"
        "- `chart_bar`: 3-6 ranked bars comparing market shares, volumes, costs, distances or capacities mentioned in that scene "
        "(positive numeric `value`, concise `display` string like '90%' or '$14B', `highlight=true` on the key entry). "
        "NEVER invent numbers that contradict the narration or research brief.\n"
        "- `flow_chain`: 3-4 linked supply-chain or causal stages (`stage`, short `detail`, key `metric`, `hot=true` on the single point of failure).\n"
        "- `split_compare`: side-by-side comparison (`left` vs `right`: `heading`, big KPI `metric`, 2-3 crisp `points`, `tone`: 'cool' or 'warn').\n"
        "Number cards (fill `items`, leave `stops`/`steps`/`left`/`right` empty), pick the one that fits what the line says:\n"
        + DATA_CARD_TEXT +
        "Choose the simplest card for the point: one number -> `stat_big`, a change -> `before_after`, a share -> `donut` "
        "or `unit_grid`, a trend over years -> `line_chart`, a ranking of 3-6 -> `chart_bar`.\n"
        "Two richer pictures, each at most twice in a video, where they fit better than a chain or a comparison "
        "(leave the other kinds' fields empty):\n" + explgfx.HELP +
        "ONE MAP THAT GROWS: the camera flies from each map to the next without a cut, and the places already named stay "
        "on it. So give one place the same name and the same coordinates every time, and let the maps move through the "
        "story: the wide picture, closer in, then the same region again with what is new on it.\n"
        + GRAPHIC_TEXT +
        f"Rules: write EVERY visible label, title, subtitle and point in natural, crisp {lang_name} (short scannable phrases, never long sentences). "
        "Include a short `source` line (e.g. 'Source: METI / World Bank 2025') whenever the brief gives a source, else ''. "
        "Vary the types across the video; never put two identical types back-to-back when another type fits.",
        f"TITLE: {sb.get('title', '')}\n\n"
        + (f"VERIFIED RESEARCH BRIEF (ground every number and source in this):\n{research_text[:6000]}\n\n" if research_text else "")
        + f"SCENES:\n{listing}",
        EXPLAINER_SCHEMA, max_tokens=20000,
    )
    for sc in scenes:
        sc.pop("graphic", None)
    placed = 0
    seen_idx: set[int] = set()
    for g in out.get("graphics") or []:
        if not isinstance(g, dict):
            continue
        try:
            idx = int(g.get("i", -1))
        except (TypeError, ValueError):
            continue
        if idx <= 0 or idx >= n or idx in seen_idx or placed >= target + 4:
            continue
        if idx > 0 and scenes[idx].get("chapter") and scenes[idx].get("chapter") != scenes[idx - 1].get("chapter"):
            continue
        clean = _clean_graphic(g)
        if not clean:
            continue
        scenes[idx]["graphic"] = clean
        scenes[idx].pop("route", None)
        scenes[idx].pop("callout", None)
        seen_idx.add(idx)
        placed += 1
    log(f"Đồ hoạ dữ liệu toàn màn hình: {placed}/{n} cảnh (bản đồ, biểu đồ, chuỗi cung ứng, so sánh).")
    placed += real_maps(ch, sb, log)
    placed += real_charts(ch, sb, research_text, log)
    return placed


MAP_PICTURE = re.compile(r"\bmaps?\b", re.I)
MAPS_SCHEMA = {"type": "object", "properties": {"maps": {"type": "array", "items": {"type": "object", "properties": {
    "i": {"type": "integer"}, "title": {"type": "string"}, "subtitle": {"type": "string"}, "fan": {"type": "boolean"}, "land": {"type": "boolean"},
    "countries": {"type": "array", "items": {"type": "string"}}, "route_note": {"type": "string"},
    "traffic": {"type": "string", "enum": ["ships", "signal", "none"]},
    "stops": {"type": "array", "items": {"type": "object", "properties": {
        "name": {"type": "string"}, "lat": {"type": "number"}, "lon": {"type": "number"}, "hot": {"type": "boolean"}},
        "required": ["name", "lat", "lon", "hot"], "additionalProperties": False}}},
    "required": ["i", "title", "subtitle", "fan", "land", "stops", "countries", "route_note", "traffic"], "additionalProperties": False}}}, "required": ["maps"], "additionalProperties": False}


def real_maps(ch: dict, sb: dict, log=print, skip=lambda i: False) -> int:
    """The scenes the director wrote as an AI-drawn map become exact maps from real geography (map_route_full, drawn
    from Natural Earth on this machine). Owner, 2026-12-19: an image model draws coastlines and straits wrong (#133:
    8 Hormuz maps rejected in a row on the rented 4090), "bản đồ thì dùng bản đồ opensource"; a model may restyle the
    exact map later if it needs to look better. `skip(i)`: a scene whose picture is kept (drawn and passed already)."""
    scenes = sb.get("scenes") or []
    todo = [i for i, sc in enumerate(scenes) if not sc.get("graphic") and MAP_PICTURE.search(sc.get("image_prompt") or "") and not skip(i)]
    if not todo:
        return 0
    lang_name = languages.get((ch.get("config") or {}).get("language") or "en")["name"]
    system = (f"You turn scenes of a {lang_name} explainer video that were written as AI-drawn map pictures into exact data "
              "maps drawn from real geography. For EVERY scene given, return one map: 2-5 REAL places in the order the "
              "picture shows them (real decimal lat/lon; for one spot such as a strait, its two ends or the two nearest "
              "ports, so the map frames it), `hot=true` on the chokepoint or the place the narration is about. `fan=true` when "
              "the flow splits from one place to several destinations (the stops: the way to that place, then each "
              "destination), false for one journey from stop to stop. `traffic`: ships (a sea route), signal (a data or power "
              "cable, a pipeline), none (places only: no line is drawn between them). `land=true` for a pipeline, road or rail line drawn "
              "straight over land (false: ships, drawn along the real sea lanes). `countries`: 0-3 countries the line is "
              "about, in plain English, lit up on the map. `route_note`: the distance or time the narration gives for the "
              "route ('約12,000km', '20日'), else ''. A short "
              f"title saying what the map shows and a short subtitle or '', every label in natural {lang_name}. Never "
              "invent places the narration and the picture do not name or imply.")

    def part(chunk: list[int]) -> list:
        listing = "\n".join(f"[{i}] narration: {(scenes[i].get('narration') or '')[:220]}\n    picture: {(scenes[i].get('image_prompt') or '')[:400]}" for i in chunk)
        return (_ask(system, f"TITLE: {sb.get('title', '')}\n\nSCENES:\n{listing}", MAPS_SCHEMA, max_tokens=12000) or {}).get("maps") or []

    with ThreadPoolExecutor(max_workers=4) as pool:
        got = [m for res in pool.map(part, [todo[k:k + 12] for k in range(0, len(todo), 12)]) for m in res]
    done = 0
    for m in got:
        try:
            i = int(m["i"])
        except (KeyError, TypeError, ValueError):
            continue
        clean = _clean_graphic({**m, "kind": "map_route_full", "source": ""}) if i in todo else None
        if clean and len(clean.get("stops") or []) >= 2:
            scenes[i]["graphic"] = clean
            scenes[i].pop("route", None)
            scenes[i].pop("callout", None)
            done += 1
    log(f"Bản đồ thật thay ảnh AI vẽ bản đồ: {done}/{len(todo)} cảnh (dữ liệu Natural Earth, dựng trên máy này).")
    return done


# a picture whose subject is data: bars, a ring or pie of shares, a line of prices, an infographic, a chart on a page or
# a screen (not a nautical chart or a chart table)
CHART_PICTURE = re.compile(
    r"\b(?:bar (?:chart|graph)s?|(?:line|pie|donut|ring|share|data) (?:chart|graph|graphic)s?|ring-shaped|infographic|"
    r"(?:vertical|horizontal) bars?|glowing bars?|bars? (?:stand|standing|step|stepping|glow|glowing)|"
    r"(?:chart|graph) (?:of|showing)|statistics sheet|axis)\b", re.I)


def real_charts(ch: dict, sb: dict, research_text: str = "", log=print, skip=lambda i: False) -> int:
    """The scenes the director wrote as an AI-drawn chart become charts built in code (chart_bar, split_compare,
    flow_chain: exact numbers and labels, drawn on this machine). Owner, 2026-12-19: #133's chart pictures came back
    from the rented 4090 with garbled digits and were drawn again and again, "biểu đồ tại sao không dùng tool dựng
    bằng code mà phải vẽ". `skip(i)`: a scene whose picture is kept."""
    scenes = sb.get("scenes") or []
    todo = [i for i, sc in enumerate(scenes) if not sc.get("graphic") and CHART_PICTURE.search(sc.get("image_prompt") or "")
            and not re.search(r"\b(?:navigation|nautical|sea|ocean|paper) chart|chart table", sc.get("image_prompt") or "", re.I) and not skip(i)]
    if not todo:
        return 0
    lang_name = languages.get((ch.get("config") or {}).get("language") or "en")["name"]
    system = (f"You turn scenes of a {lang_name} explainer video that were written as AI-drawn data pictures (bar charts, "
              "share rings, price lines, statistics pages, a chart on a screen) into exact charts built in code. For each "
              "scene whose picture is about data, return one graphic showing that data: `chart_bar` (2-6 bars: real "
              "numeric `value`, short `display` such as '94%' or '1,224万kL', `highlight` on the key one), `split_compare` "
              "(this vs that in words: `left`/`right` with heading, big metric, 2-3 short points, tone 'cool' or "
              "'warn'), `flow_chain` (3-4 linked stages), or one of the number cards:\n" + DATA_CARD_TEXT + GRAPHIC_TEXT + " Every number comes from the scene's narration or the research "
              "brief, never invented; when the picture shows shapes without numbers, take the numbers the narration says. "
              f"Every label in natural, short {lang_name}. Return nothing for a scene whose chart is only a small part of a "
              "wider photo or whose numbers you cannot ground. Leave the fields of the other kinds empty.")
    listing = "\n".join(f"[{i}] narration: {(scenes[i].get('narration') or '')[:260]}\n    picture: {(scenes[i].get('image_prompt') or '')[:400]}" for i in todo)
    out = _ask(system, f"TITLE: {sb.get('title', '')}\n\n" + (f"RESEARCH BRIEF:\n{research_text[:6000]}\n\n" if research_text else "")
               + f"SCENES:\n{listing}", EXPLAINER_SCHEMA, max_tokens=12000) or {}
    done = 0
    for g in out.get("graphics") or []:
        try:
            i = int(g["i"])
        except (KeyError, TypeError, ValueError):
            continue
        clean = _clean_graphic(g) if i in todo and g.get("kind") in CHART_KINDS else None
        if clean:
            scenes[i]["graphic"] = clean
            scenes[i].pop("route", None)
            scenes[i].pop("callout", None)
            done += 1
    log(f"Biểu đồ dựng bằng code thay ảnh AI vẽ biểu đồ: {done}/{len(todo)} cảnh (số liệu chính xác, dựng trên máy này).")
    return done


LOCALIZE_META_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "title_options": {"type": "array", "items": {"type": "string"}},
        "description": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "hashtags": {"type": "array", "items": {"type": "string"}},
        "thumbnail_lines": {"type": "array", "items": {"type": "string"}},
        "thumbnail_highlight": {"type": "string"},
        "hook_text": {"type": "string"},
    },
    "required": ["title", "title_options", "description", "tags", "hashtags", "thumbnail_lines", "thumbnail_highlight", "hook_text"],
    "additionalProperties": False,
}

LOCALIZE_SCENES_SCHEMA = {
    "type": "object",
    "properties": {
        "scenes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "i": {"type": "integer"},
                    "chapter": {"type": "string"},
                    "narration": {"type": "string"},
                    "spoken": {"type": "string"},
                    "callout": {"type": "string"},
                    "graphic_texts": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["i", "chapter", "narration", "spoken", "callout", "graphic_texts"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["scenes"],
    "additionalProperties": False,
}


def _extract_graphic_texts(g: dict | None) -> list[str]:
    """Pull all localizable text strings from a `graphic` spec in deterministic order (coordinates & numeric values stay untouched)."""
    if not isinstance(g, dict):
        return []
    out = [str(g.get("title") or ""), str(g.get("subtitle") or ""), str(g.get("source") or "")]
    kind = g.get("kind")
    if kind == "map_route_full":
        out += [str(s.get("name") or "") for s in g.get("stops") or []]
        if g.get("note"):
            out.append(str(g["note"]))
    elif kind in ITEM_KINDS:
        for it in g.get("items") or []:
            out += [str(it.get("label") or ""), str(it.get("display") or "")]
    elif kind == "flow_chain":
        for st in g.get("steps") or []:
            out += [str(st.get("stage") or ""), str(st.get("detail") or ""), str(st.get("metric") or "")]
    elif kind == "split_compare":
        for side_k in ("left", "right"):
            sd = g.get(side_k) or {}
            out += [str(sd.get("heading") or ""), str(sd.get("metric") or "")] + [str(p) for p in sd.get("points") or []]
    elif kind in explgfx.KINDS:
        out += explgfx.texts(g)
    return out


def _apply_graphic_texts(g: dict | None, texts: list[str]) -> dict | None:
    """Write localized strings back into a copy of `g` if counts match; numbers and coordinates remain exact."""
    if not isinstance(g, dict):
        return None
    expected = _extract_graphic_texts(g)
    if not texts or len(texts) != len(expected):
        return json.loads(json.dumps(g))
    res = json.loads(json.dumps(g))
    it = iter(str(x).strip() for x in texts)
    res["title"], res["subtitle"], res["source"] = next(it), next(it), next(it)
    kind = res.get("kind")
    if kind == "map_route_full":
        for s in res.get("stops") or []:
            s["name"] = next(it) or s["name"]
        if res.get("note"):
            res["note"] = next(it) or res["note"]
    elif kind in ITEM_KINDS:
        for item in res.get("items") or []:
            item["label"] = next(it) or item["label"]
            item["display"] = next(it) or item["display"]
    elif kind == "flow_chain":
        for st in res.get("steps") or []:
            st["stage"] = next(it) or st["stage"]
            st["detail"] = next(it) or st["detail"]
            st["metric"] = next(it) or st["metric"]
    elif kind == "split_compare":
        for side_k in ("left", "right"):
            sd = res.get(side_k) or {}
            sd["heading"] = next(it) or sd.get("heading", "")
            sd["metric"] = next(it) or sd.get("metric", "")
            sd["points"] = [next(it) or p for p in sd.get("points") or []]
    elif kind in explgfx.KINDS:
        explgfx.put_texts(res, it)
    return res


def localize_storyboard(sb: dict, target_ch: dict, log=print) -> dict:
    """Adapt an existing researched explainer storyboard to another market/language (e.g. ja -> de / fr) while
    keeping verified facts, numbers, map coordinates, chart values, and visual architecture intact."""
    cfg = target_ch["config"]
    lang = languages.get(cfg.get("language") or "en")
    out_sb = json.loads(json.dumps(sb))
    out_sb.pop("thumb_set", None)
    out_sb.pop("thumb_design", None)
    out_sb.pop("continuity_checked", None)
    meta_src = {k: sb.get(k) for k in ("title", "description", "tags", "hashtags", "thumbnail_lines", "thumbnail_highlight", "hook_text")}
    log(f"Bản địa hoá tiêu đề & metadata sang {lang['label']} ({target_ch['name']})...")
    m = _ask(
        f"You are the native {lang['name']} packaging editor for the YouTube channel \"{target_ch['name']}\" "
        f"(market: {lang.get('market') or lang['name']}). Adapt this video's metadata into crisp, idiomatic, native "
        f"{lang['name']} — never a literal word-for-word translation. Match local documentary norms (calm, analytical, "
        "intellectually intriguing, zero cheap clickbait). Keep every factual number exact. "
        "`thumbnail_lines`: 1-2 punchy lines (3-5 words or 6-12 CJK characters) that complement the title without repeating it; "
        "`thumbnail_highlight`: one word/phrase inside `thumbnail_lines`.",
        json.dumps(meta_src, ensure_ascii=False, indent=1),
        LOCALIZE_META_SCHEMA, max_tokens=4000,
    )
    for k in ("title", "title_options", "description", "tags", "hashtags", "thumbnail_lines", "thumbnail_highlight", "hook_text"):
        if m.get(k) not in (None, "", []):
            out_sb[k] = m[k]
    scenes = out_sb.get("scenes") or []
    batch = 18
    for start in range(0, len(scenes), batch):
        chunk = scenes[start:start + batch]
        payload = [
            {"i": start + k, "chapter": sc.get("chapter") or "", "narration": sc.get("narration") or "",
             "callout": sc.get("callout") or "", "graphic_texts": _extract_graphic_texts(sc.get("graphic"))}
            for k, sc in enumerate(chunk)
        ]
        log(f"Bản địa hoá kịch bản & nhãn đồ hoạ sang {lang['label']}: cảnh {start + 1}-{start + len(chunk)}/{len(scenes)}...")
        got = _ask(
            f"You are a native {lang['name']} documentary scriptwriter adapting an economics/supply-chain explainer for "
            f"\"{target_ch['name']}\" ({lang.get('market') or lang['name']}). For EVERY scene in the input:\n"
            f"1. `chapter`: natural {lang['name']} chapter heading ('' if input is '').\n"
            f"2. `narration`: natural, idiomatic {lang['name']} narration of similar pacing/length, keeping EVERY fact, "
            "company name, place and number 100% accurate.\n"
            f"3. `spoken`: {lang['spoken_rule']}\n"
            f"4. `callout`: concise {lang['name']} on-screen fact ('' if input is '').\n"
            f"5. `graphic_texts`: translate EVERY string in the input `graphic_texts` list into crisp {lang['name']} "
            "(keeping the EXACT SAME array length and order; preserve numbers, units, and source institution names).",
            json.dumps(payload, ensure_ascii=False, indent=1),
            LOCALIZE_SCENES_SCHEMA, max_tokens=16000,
        )
        by = {int(x["i"]): x for x in got.get("scenes") or [] if isinstance(x, dict) and "i" in x}
        for k, sc in enumerate(chunk):
            r = by.get(start + k)
            if not r:
                continue
            if r.get("chapter"):
                sc["chapter"] = chapter_name(r["chapter"])
            if str(r.get("narration") or "").strip():
                sc["narration"] = str(r["narration"]).strip()
            sc["spoken"] = str(r.get("spoken") or sc["narration"]).strip()
            if sc.get("callout"):
                sc["callout"] = str(r.get("callout") or "").strip()[:36]
            if sc.get("graphic") and isinstance(r.get("graphic_texts"), list):
                sc["graphic"] = _apply_graphic_texts(sc["graphic"], r["graphic_texts"])
    return out_sb



MUSIC_MOODS = ("calm", "mysterious", "dramatic", "epic", "emotional", "upbeat")
MUSIC_SCHEMA = {
    "type": "object",
    "properties": {
        "idea": {"type": "string"},
        "stretches": {"type": "array", "items": {"type": "object", "properties": {
            "from_scene": {"type": "integer"}, "mood": {"type": "string", "enum": list(MUSIC_MOODS)},
            "prompt": {"type": "string"}, "level": {"type": "number"}},
            "required": ["from_scene", "mood", "prompt", "level"], "additionalProperties": False}},
        "holds": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["idea", "stretches", "holds"],
    "additionalProperties": False,
}


@llm.acting("sound")
def direct_music(ch: dict, sb: dict, timeline: list[dict], max_tracks: int, log=print) -> list[dict] | None:
    """The music director's plan for this video, decided from the whole story (not a rule per chapter): where the
    music should change and where it must NOT, what each stretch sounds like, how present it is. Returns
    [{"mood", "seconds", "prompt", "level"}] covering the video in order, or None when no plan could be made (the
    plain plan is used then). One stretch for the whole video is a valid answer."""
    scenes = sb.get("scenes") or []
    if len(scenes) < 6 or len(timeline) != len(scenes):
        return None
    total = timeline[-1]["start"] + timeline[-1]["dur"]
    lines, last = [], None
    for i, (sc, tl) in enumerate(zip(scenes, timeline)):
        name = chapter_name(sc.get("chapter") or "")
        if name != last:
            lines.append(f"-- chapter: {name or '(none)'} --")
            last = name
        if i % 3 == 0 or sc.get("tension") == "peak":
            lines.append(f"[{i}] {int(tl['start']) // 60}:{int(tl['start']) % 60:02d} {('(' + sc['tension'] + ') ') if sc.get('tension') else ''}{(sc.get('narration') or '')[:150]}")
    out = _ask(
        "You are the music director of a narrated documentary. A composer-model will write instrumental underscore "
        "from your words; it sits low under a narrator for the whole video. Decide the score the way a music director "
        "spots a film, from the story - not one cue per chapter by habit. Music that changes too often is noise; music "
        "that never changes is wallpaper. Change it only where the story truly turns (a new place or time, the build "
        "toward the climax, the climax, the aftermath), and let a long passage of one feeling keep one colour.\n"
        "WHAT IS KNOWN ABOUT MUSIC UNDER A STORY (follow it):\n"
        "- Music that matches the feeling of what is shown makes viewers remember the scene better and read it the "
        "intended way; music that contradicts it changes what they think they saw. So each stretch's mood is the "
        "mood of what happens there, never decoration.\n"
        "- Fast and loud instrumental music is what hurts understanding of spoken words; slow, steady, predictable "
        "music hardly does. Under dense narration: slow tempo, long notes, a steady pulse, few events.\n"
        "- The voice lives in the middle register. Lead instruments that sound like a singing voice in that register "
        "(a solo flute or fiddle melody in the middle, a vocal-like lead) fight the narrator: keep melody low or very "
        "high, short and rare, and let low drones, soft pulses and sustained strings carry the bed.\n"
        "- A sudden start or stop of music calls attention to itself; a gradual one works unnoticed. Write stretches "
        "that begin quietly and build, never ones that open with a hit.\n"
        "- The score must not peak before the story does: hold back through the build, arrive at the climax, and "
        "resolve after it. At the one line a scene turns on, less music is stronger than more.\n"
        "- Silence alone does not create tension (viewers need another cue); thinning the music to almost nothing "
        "under the decisive line does. Use `holds` for that.\n"
        "- This is about real people and events: underscore that over-dramatises sensationalises them. Restraint "
        "reads as respect; no horror stingers, no triumphant fanfares over deaths.\n"
        f"- Between ONE and {max(1, min(max_tracks, 6))} stretches, each at least 60 seconds, in order; the first has "
        "from_scene 0. `from_scene`: the scene where the stretch begins (a real turning point, preferably a chapter's "
        "first scene).\n"
        "- One musical identity for the whole video: the same small ensemble and the same sound world in every stretch "
        "(take it from the video's music brief), so the changes are of intensity, register, tempo and density - never "
        "a new band. Give the score one recurring idea (a short motif or a signature instrument) and say in each "
        "stretch how it appears.\n"
        + ("- THIS VIDEO IS TOLD MOSTLY IN THE CHARACTERS' OWN VOICES (dialogue about half the time; the quoted lines in "
           "the story below). Under the back-and-forth of a quarrel the music is nearly gone - level 0.8, long held "
           "notes or none - because music under dialogue fights the voices; it rises in the narrator's linking "
           "passages and the jumps in time, and comes back AFTER a stretch of dialogue ends on its hardest line, "
           "never on top of that line. Put that line among the `holds`.\n" if (ch.get("config") or {}).get("dialogue_drama") else "")
        + "- `prompt`: 35-60 words of English for the composer-model for THAT stretch: the instruments, what they do, "
        "tempo feel, register, density, how it relates to the motif. Instrumental only. Always sparse enough for a "
        "voice on top: no busy melodies, no sudden hits, no vocals, no choir words. Never name a real artist, song or "
        "film.\n"
        "- `mood`: the closest of calm, mysterious, dramatic, epic, emotional, upbeat (it sets tempo and key).\n"
        "- `level`: how present the music is there, 0.8 (far back, under dense narration) to 1.3 (the climax); 1.0 is "
        "normal.\n"
        "- `holds`: at most 3 scene numbers - the decisive lines of the whole video (the reveal, the turn, the last "
        "line) - where the music drops to almost nothing for that one line and comes back after it. Empty when no line "
        "deserves it.\n"
        "- `idea`: one sentence on the score's concept, for the production log.",
        f"TITLE: {sb.get('title', '')}\nSETTING: {sb.get('setting', '')}\nLENGTH: {int(total) // 60} min {int(total) % 60} s, {len(scenes)} scenes\n"
        f"MUSIC BRIEF OF THE VIDEO: {sb.get('music_prompt', '')} (mood: {sb.get('music_mood', '')})\n\nTHE STORY (every third scene; time, tension when known):\n"
        + "\n".join(lines),
        MUSIC_SCHEMA, max_tokens=6000,
    )
    cuts = []
    for s in sorted(out.get("stretches") or [], key=lambda x: x.get("from_scene", 0)):
        i = s.get("from_scene")
        if not isinstance(i, int) or not 0 <= i < len(scenes) or s.get("mood") not in MUSIC_MOODS or len(str(s.get("prompt") or "").split()) < 15:
            continue
        at = 0.0 if not cuts else timeline[i]["start"]
        if cuts and at - cuts[-1]["at"] < 55:
            continue   # too soon after the last change: that stretch runs on
        cuts.append({"at": at, "mood": s["mood"], "prompt": " ".join(str(s["prompt"]).split())[:600], "level": max(0.8, min(1.3, float(s.get("level") or 1.0)))})
    if not cuts:
        return None
    while len(cuts) > 1 and total - cuts[-1]["at"] < 55:
        cuts.pop()   # a last stretch too short to be a piece of music
    plan = [{**c, "seconds": (cuts[k + 1]["at"] if k + 1 < len(cuts) else total) - c["at"]} for k, c in enumerate(cuts)]
    holds = sorted({i for i in out.get("holds") or [] if isinstance(i, int) and 0 < i < len(scenes)})[:3]
    plan[0]["holds"] = [h for k, h in enumerate(holds) if k == 0 or h - holds[k - 1] > 3]   # (kept on the first stretch: one plan, one list)
    log(f"Đạo diễn âm nhạc: {str(out.get('idea') or '').strip()[:220]} " + "; ".join(f"{int(p['at']) // 60}:{int(p['at']) % 60:02d} {p['mood']}" for p in plan) + ".")
    return plan



FACTS_SCHEMA = {
    "type": "object",
    "properties": {"fixes": {"type": "array", "items": {"type": "object", "properties": {
        "i": {"type": "integer"}, "claim": {"type": "string"}, "why": {"type": "string"},
        "narration": {"type": "string"}, "spoken": {"type": "string"}},
        "required": ["i", "claim", "why", "narration", "spoken"], "additionalProperties": False}}},
    "required": ["fixes"],
    "additionalProperties": False,
}


@llm.acting("reviewer")
def verify_facts(ch: dict, sb: dict, research_text: str, log=print) -> int:
    """A story about real events, checked claim by claim against the research it was written from (history channels
    made with AI are attacked for errors and for stating guesses as fact): each checkable claim in the narration -
    a date, a number, a name, who did what, an outcome - is looked for in the brief; one the brief contradicts is
    corrected, one it does not support is cut down to what it does support or said as uncertain ("by some
    accounts", "tradition holds"). Only those scenes' narration changes, same length, before any voice is read.
    Returns how many scenes were corrected."""
    scenes = sb.get("scenes") or []
    if not scenes or len(research_text or "") < 400:
        return 0
    cfg = ch.get("config") or {}
    lang = languages.get(cfg.get("language") or "en")
    listing = "\n".join(f"[{i}] {sc.get('narration', '')}" for i, sc in enumerate(scenes))
    out = _ask(
        "You are the fact-checker of a narrated documentary. Below are the research brief the script was written from "
        "and the narration, one line per scene. Go through the narration claim by claim: every date, number, name, "
        "place, who did what to whom, cause and outcome. For each claim decide: SUPPORTED by the brief; CONTRADICTED "
        "by it; or NOT IN THE BRIEF. Report only the scenes that need changing, at most 12, the most damaging first:\n"
        "- contradicted: rewrite the line with what the brief says;\n"
        "- not in the brief AND specific (an exact figure, a quotation, a precise date, a named person's motive or "
        "words): rewrite it without the unsupported detail, or mark it as uncertain in a few natural words;\n"
        "- general framing, scene-setting and obvious common knowledge are fine: do not report them.\n"
        f"`narration` is the corrected line in {lang['name']}, about the same length and the same voice as the "
        "original, still one short spoken sentence; `spoken` is the same line as it is read aloud. "
        + lang["spoken_rule"] + " `claim`: the claim in question; `why`: what the brief says or that it is silent. "
        "An empty list when everything holds. Never add new facts of your own.",
        f"TITLE: {sb.get('title', '')}\n\nRESEARCH BRIEF:\n{research_text[:24000]}\n\nNARRATION:\n{listing}",
        FACTS_SCHEMA, max_tokens=8000,
    )
    n = 0
    for f in (out.get("fixes") or [])[:12]:
        i, line = f.get("i"), " ".join(str(f.get("narration") or "").split())
        if not isinstance(i, int) or not 0 <= i < len(scenes) or len(line) < 8 or line == scenes[i].get("narration"):
            continue
        if len(line) > 2.2 * max(40, len(scenes[i].get("narration") or "")):
            continue   # a "correction" that turns one line into a paragraph is not one
        scenes[i]["narration"] = line
        scenes[i]["spoken"] = " ".join(str(f.get("spoken") or line).split()) or line
        n += 1
        log(f"Kiểm chứng cảnh {i + 1}: {str(f.get('claim') or '')[:90]} - {str(f.get('why') or '')[:110]}")
    log(f"Kiểm chứng với tư liệu: sửa {n} câu." if n else "Kiểm chứng với tư liệu: không câu nào phải sửa.")
    return n


DISTINCT_SCHEMA = {
    "type": "object",
    "properties": {"templated": {"type": "boolean"}, "like": {"type": "string"}, "why": {"type": "string"}, "advice": {"type": "string"}},
    "required": ["templated", "like", "why", "advice"],
    "additionalProperties": False,
}


def distinct_check(ch: dict, sb: dict, earlier: list[dict], log=print) -> dict | None:
    """Is this video its own story, or the channel's last ones again with other names? YouTube takes monetisation
    from a whole channel for "templated storylines" and content that looks mass-produced; a new topic told on the
    same skeleton, with the same opening move and the same turns, is what that means. earlier: [{title, outline}]
    of the channel's recent videos. Returns the verdict (also kept in sb["distinct"]), None when there is nothing to
    compare with."""
    if len(earlier) < 2:
        return None
    def outline(scenes: list[dict]) -> str:
        names, first = [], ""
        for sc in scenes:
            name = chapter_name(sc.get("chapter") or "")
            if name and (not names or names[-1] != name):
                names.append(name)
        first = " ".join((sc.get("narration") or "") for sc in scenes[:3])[:300]
        return f"opens: {first} | chapters: {' / '.join(names)[:400]}"
    past = "\n".join(f"- {e.get('title', '')}: {e.get('outline', '')}" for e in earlier[:8])
    out = _ask(
        "You guard a YouTube channel against its videos becoming one template with the names swapped. Compare the NEW "
        "video with the channel's recent ones. `templated` is true only when a regular viewer would feel they had seen "
        "this video before: the same opening move, the same order of beats, the same kind of turn and the same ending "
        "move as one of the recent videos, on a topic of the same kind. A shared subject area, the channel's voice and "
        "its format (narration over pictures, chapters) are NOT a template. `like`: the recent title it resembles most "
        "('' when none); `why`: one sentence; `advice`: when templated, the one structural change that would make this "
        "video its own (another way in, another order, another point of view), else ''.",
        f"NEW VIDEO - {sb.get('title', '')}: {outline(sb.get('scenes') or [])}\n\nRECENT VIDEOS OF THE CHANNEL:\n{past}",
        DISTINCT_SCHEMA, max_tokens=1500,
    )
    sb["distinct"] = {k: out.get(k) for k in ("templated", "like", "why", "advice")}
    if out.get("templated"):
        log(f"Cảnh báo trùng khuôn: video này giống \"{str(out.get('like') or '')[:80]}\" ({str(out.get('why') or '')[:160]}). Gợi ý: {str(out.get('advice') or '')[:200]}")
    else:
        log("Kiểm trùng khuôn: video này có câu chuyện riêng so với các video gần đây của kênh.")
    return sb["distinct"]



FINAL_SCHEMA = {
    "type": "object",
    "properties": {
        "frames": {"type": "array", "items": {"type": "object", "properties": {
            "n": {"type": "integer"}, "seen": {"type": "string"}, "broken": {"type": "boolean"}, "off_story": {"type": "boolean"},
            "text_fault": {"type": "boolean"}, "fix": {"type": "string"}},
            "required": ["n", "seen", "broken", "off_story", "text_fault", "fix"], "additionalProperties": False}},
        "opening_keeps_promise": {"type": "boolean"},
        "looks_like_one_video": {"type": "boolean"},
        "notes": {"type": "string"},
    },
    "required": ["frames", "opening_keeps_promise", "looks_like_one_video", "notes"],
    "additionalProperties": False,
}


def review_final(sb: dict, shots: list[dict]) -> dict:
    """The finished video looked at before it goes out, the way an editor screens a cut: frames taken from the file
    itself at the opening, the first minute, the middle, the strongest moment and the end, each beside what is being
    said there. shots: [{"file", "at" (seconds), "where" (opening...), "narration"}]. Returns {"hard": [problems
    that hold the video back, each saying where and what to fix], "soft": [things worth knowing], "notes"}.
    A fault is hard only when a viewer would see it at once: a broken or empty frame, a picture that shows another
    story than the words, an on-screen text that is cut off, garbled or covers what matters."""
    listing = "\n".join(f"Frame {k + 1} - {s['where']}, at {int(s['at']) // 60}:{int(s['at']) % 60:02d}. Being said: \"{(s.get('narration') or '')[:200]}\""
                        + f" Action: {s.get('visual', '')[:160]}. Visible cast: {s.get('cast') or 'unspecified'}."
                        for k, s in enumerate(shots))
    out = _ask(
        "You screen a finished narrated video before it is published. You get frames taken from the final file, in "
        "order, each with the line being spoken at that moment. For each frame write `seen` (what is on screen, one "
        "plain sentence, including any text overlay). Check adjacent views for unexplained changes in cast, clothes "
        "and props, allowing camera cuts. Flag clear mismatches as off_story. Answer from what you SEE:\n"
        "- `broken`: the frame is black, blank, torn, half-rendered, or a person or object in it is plainly "
        "malformed in a way a viewer notices at once.\n"
        "- `off_story`: the picture clearly shows something else than the line being spoken (another place, other "
        "people, another event). A different angle, a detail or a symbolic object of the same moment is NOT off_story.\n"
        "- `text_fault`: an on-screen text (title card, label, number, subtitle) is cut off at an edge, garbled, "
        "unreadable against its background, or covers a face or the thing the frame is about.\n"
        "- `fix`: when any is true, one sentence saying what to change, else ''.\n"
        "Then: `opening_keeps_promise` - does the first frame, with its line, begin the story the title promises "
        "(false only when it plainly opens on something else); `looks_like_one_video` - do the frames share one "
        "visual style and world (false when some look like they come from a different production); `notes`: one or "
        "two sentences an editor would say after this screening. When unsure, it is not a fault.",
        f"TITLE: {sb.get('title', '')}\nSETTING: {sb.get('setting', '')}\n\n{listing}",
        FINAL_SCHEMA, max_tokens=max(3000, 350 * len(shots)), images=[s["file"] for s in shots],
    )
    by = {int(f.get("n", 0)): f for f in out.get("frames") or [] if isinstance(f, dict)}
    offset = 0 if 0 in by else 1
    hard, soft = [], []
    for k, s in enumerate(shots):
        f = by.get(k + offset)
        if not f:
            hard.append(f"{s['where']}: chưa kiểm tra được khung hình")
            continue
        kinds = [name for key, name in (("broken", "khung hình hỏng"), ("off_story", "hình lệch lời kể"), ("text_fault", "chữ trên màn hình lỗi")) if f.get(key)]
        if kinds:
            hard.append(f"{s['where']} ({int(s['at']) // 60}:{int(s['at']) % 60:02d}): {', '.join(kinds)} - {str(f.get('fix') or f.get('seen') or '')[:160]}")
    if out.get("opening_keeps_promise") is False:
        soft.append("mở đầu chưa khớp lời hứa của tiêu đề")
    if out.get("looks_like_one_video") is False:
        soft.append("các đoạn trông không cùng một phong cách")
    return {"hard": hard, "soft": soft, "notes": str(out.get("notes") or "")[:300]}


def keep_promise(ch: dict, sb: dict, log=print) -> None:
    """The first minute keeps the title's promise: a viewer who clicked for the title must see within about 60 seconds
    that this video is about exactly that and will pay it off (the most common reason a well-clicked video is left
    early). When it does not, only the narration of those opening scenes is rewritten, same number of scenes and
    about the same length, before any voice is read; the pictures stay."""
    scenes = sb.get("scenes") or []
    if not scenes or not sb.get("title"):
        return
    opening, chars = [], 0
    for i, sc in enumerate(scenes[:14]):
        opening.append((i, sc.get("narration") or ""))
        chars += len(sc.get("narration") or "")
        if chars >= 900:  # about a minute of narration
            break
    listing = "\n".join(f"[{i}] {t}" for i, t in opening)
    out = _ask(
        "You are a YouTube retention editor. The viewer clicked because of the title and the thumbnail text. Check whether "
        "the opening narration (about the first 60 seconds) makes it plain that this video is about exactly what the title "
        "promises and that the promise will be paid off: the stakes and the question the title raises are on the table early, "
        "with a teaser of the payoff, without giving the ending away unless the title already does. If it already does, "
        "answer ok=true and no scenes. If not, rewrite ONLY the narration of the scenes that need it, keeping the same "
        "language, tone and facts, each scene about the same length as before (within 20%), and nothing invented beyond "
        "what the rest of the script says. Return the scene index `i` and its new narration.",
        f"TITLE: {sb['title']}\nTHUMBNAIL TEXT: {' / '.join(sb.get('thumbnail_lines') or [])}\nCHANNEL: {ch.get('name', '')} - {ch['config'].get('niche', '')}\n\n"
        f"OPENING SCENES:\n{listing}\n\nWHAT THE REST OF THE VIDEO COVERS (summary): {' '.join((sc.get('narration') or '') for sc in scenes[len(opening):])[:2500]}",
        PROMISE_SCHEMA, max_tokens=6000,
    )
    if out.get("ok"):
        log("Kiểm câu mở đầu: 60 giây đầu đã giữ đúng lời hứa của tiêu đề.")
        return
    allowed, changed = {i for i, _ in opening}, []
    for r in out.get("scenes") or []:
        i, text = r.get("i"), str(r.get("narration") or "").strip()
        if i in allowed and text and 0.6 <= len(text) / max(1, len(scenes[i].get("narration") or "")) <= 1.6:
            scenes[i]["narration"] = text
            scenes[i].pop("spoken", None)  # the director's reading of the old line no longer fits
            changed.append(i)
    log(f"Kiểm câu mở đầu: {out.get('problem') or 'chưa giữ lời hứa của tiêu đề'} → viết lại {len(changed)} cảnh mở đầu.")
    if changed:
        try:
            refit_scenes(ch, sb, changed, log)
        except llm.QuotaError:
            raise
        except Exception as e:  # noqa: BLE001 - the new lines stay; only their check and pictures are not brought up to them
            log(f"Chưa soát lại được các cảnh mở đầu vừa viết lại ({str(e)[:160]}).")
            for i in changed:   # the old speakers only while they still match the new line's quotes
                if len(_QUOTED.findall(scenes[i].get("narration") or "")) != len(scenes[i].get("speakers") or []):
                    _respeak(scenes[i], None)


REFIT_SCHEMA = {
    "type": "object",
    "properties": {"scenes": {"type": "array", "items": {"type": "object", "properties": {
        "i": {"type": "integer"}, "narration": {"type": "string"}, "image_prompt": {"type": "string"}, "fixed": {"type": "string"},
        "speakers": {"type": "array", "items": {"type": "string"}}},
        "required": ["i", "narration", "image_prompt", "fixed", "speakers"], "additionalProperties": False}}},
    "required": ["scenes"],
    "additionalProperties": False,
}


_QUOTED = re.compile(r'("[^"]+"|“[^”]+”|「[^」]+」|『[^』]+』)')   # (as jobs._QUOTE: the quoted lines the voices read)


def _respeak(sc: dict, speakers) -> None:
    """A scene whose narration changed after the director split it among the voices: who says each quoted line is set
    again from `speakers` (each keeping the feeling the director gave that speaker's line), or, when it does not match
    the quotes, cleared - the narrator reads the scene rather than the wrong character reading a line."""
    names = [str(n).strip() for n in speakers or [] if str(n).strip()][:8]
    if not sc.get("speakers") and not names:
        return
    if names and len(_QUOTED.findall(sc.get("narration") or "")) == len(names):
        old = {str(x.get("who") or ""): x.get("delivery") or "" for x in sc.get("speech") or [] if isinstance(x, dict)}
        sc["speakers"] = names
        sc["speech"] = [{"who": w, "delivery": old.get(w, "")} for w in names]
    else:
        sc.pop("speakers", None)
        sc.pop("speech", None)


def refit_scenes(ch: dict, sb: dict, idxs: list[int], log=print) -> None:
    """Scenes whose narration was rewritten after the review and the art direction (the opening, by keep_promise):
    their new lines checked against the rest of the script (names, how people address each other, numbers, what has
    happened so far) and fixed where they break it, and their picture described again for what the new line says -
    the old picture was planned for the old words."""
    scenes = sb.get("scenes") or []
    idxs = [i for i in idxs if 0 <= i < len(scenes)]
    if not idxs:
        return
    looks = "\n".join(f"- {c.get('name')}: {c.get('look')}" for c in sb.get("cast") or [] if isinstance(c, dict))
    rest = "\n".join(f"[{i}] {sc.get('narration') or ''}" for i, sc in enumerate(scenes) if i not in idxs)[:9000]
    mine = "\n".join(f"[{i}] narration: {scenes[i].get('narration') or ''}\n    picture planned for the OLD line: {scenes[i].get('image_prompt') or ''}"
                     f"\n    shot: {scenes[i].get('shot') or ''} | cast: {', '.join(scenes[i].get('cast') or [])} | place: {scenes[i].get('place') or ''}" for i in idxs)
    out = _ask(
        "The opening lines of a narrated video were just rewritten so the first minute keeps the title's promise, after the "
        "script had been reviewed and its pictures planned. Bring those scenes up to the rest of the video:\n"
        "1. `narration`: the new line, fixed ONLY where it contradicts the rest of the script - a name, how a character "
        "addresses another (keep the same form of address as everywhere else), a number or amount, the time of day, "
        "something told as already known that the viewer has not learned yet. Same language and about the same length. "
        "When nothing contradicts, return it unchanged. `fixed`: what you changed in a few words, '' when nothing.\n"
        "2. `image_prompt`: the picture for the NEW line, in English, written like the old one (same style of description, "
        "same shot size, the same people by their fixed looks, the same place), changed only so it shows what the new "
        "line says. Never letters, numbers or words to be read in the picture.\n"
        "3. `speakers`: who says each quoted line (in quotation marks) of your final narration, in order, by the "
        "character's name as the script uses it ('narrator' for a quote the narrator reads); [] when it has no quotes.",
        f"Setting: {sb.get('setting', '')}\nFixed looks of the cast:\n{looks or '(none)'}\n\n"
        f"REWRITTEN SCENES:\n{mine}\n\nTHE REST OF THE SCRIPT (for consistency):\n{rest}",
        REFIT_SCHEMA, max_tokens=8000,
    )
    fixed, redrawn = [], 0
    for r in out.get("scenes") or []:
        i = r.get("i")
        if i not in idxs:
            continue
        text, prompt = str(r.get("narration") or "").strip(), str(r.get("image_prompt") or "").strip()
        if text and text != scenes[i].get("narration") and 0.6 <= len(text) / max(1, len(scenes[i].get("narration") or "")) <= 1.6:
            scenes[i]["narration"] = text
            fixed.append(f"[{i + 1}] {str(r.get('fixed') or '')[:80]}")
        if prompt and prompt != scenes[i].get("image_prompt"):
            scenes[i]["image_prompt"] = prompt
            scenes[i].pop("alt_prompt", None)   # a second angle planned for the old picture
            redrawn += 1
        _respeak(scenes[i], r.get("speakers"))
    for i in idxs:   # a scene the answer left out: its quotes no longer match the old speakers, so none is guessed
        if not any(r.get("i") == i for r in out.get("scenes") or []):
            _respeak(scenes[i], None)
    log(f"Soát lại {len(idxs)} cảnh mở đầu vừa viết: " + (f"sửa cho khớp kịch bản ({'; '.join(fixed)}), " if fixed else "khớp với phần còn lại, ")
        + f"mô tả lại ảnh {redrawn} cảnh theo lời mới.")


def market(ch: dict, sb: dict, log=print) -> None:
    """The packaging team: a headline writer and a thumbnail designer work on the finished script.

    The writer's own title and thumbnail idea are a first draft made while thinking about the story.
    Packaging is a different job: it decides whether anyone clicks, and it is judged in a feed, at the
    size of a postage stamp, next to other videos."""
    cfg = ch["config"]
    lang = languages.get(cfg["language"])
    short = cfg.get("format") == "short"
    story = "\n".join(f"[{i}] {sc['narration']}" for i, sc in enumerate(sb["scenes"]))
    system = (
        f"You are the packaging team of the YouTube channel \"{ch['name']}\": a headline writer and a thumbnail "
        f"designer. Titles and thumbnail text are in natural, native {lang['name']}; the image prompt is in English. "
        "The viewer meets this video in a feed, as a small picture with a line of text under it, between other "
        "videos, and decides in under two seconds. Your work is that picture and that line.\n\n"
        "TITLE. Write 6 candidates in the channel's title style. " + title_brief(cfg) + " Score each 1-10 for how "
        "likely this channel's audience is to click AND feel the video kept the promise, then put the best one in "
        "`title`.\n\n"
        "THUMBNAIL TEXT (`thumbnail_lines`): a hook phrase, not a sentence - 3 words is best, 5 is fine, never "
        "more than 6 in total, over 1-2 lines, so it stays huge on a phone. It must NOT repeat or paraphrase the "
        "title, and must not reuse its key words: the title says what happens, the thumbnail says the feeling or "
        "the stake (a shocked line of dialogue, an accusation, a number, a single loaded word). "
        "`thumbnail_highlight` is the one word or short phrase inside those lines that carries the punch (copied "
        "exactly).\n\n"
        "THUMBNAIL PICTURE (`thumbnail_prompt`, English, 50-90 words). A face is always the focal point: one "
        "person in close-up whose head and shoulders fill 30-50 percent of the frame (or two faces in "
        "confrontation), sharp, with ONE instantly readable emotion chosen for this story - shock (wide eyes, open "
        "mouth), suspicion or curiosity (raised eyebrow, narrowed eyes), confident and direct (calm, straight at "
        "the camera), or anger and a strong stand (intense glare, a pointing hand). The eyes look either straight "
        "at the camera or across the frame towards the text side. Describe every person in full (age, gender, "
        "nationality, hair, clothing) and never by name, because the image model knows nothing else. Add exactly ONE supporting "
        "element that tells the story at a glance - the prop the conflict turns on, held up or in the foreground "
        "(a broken vase, a wad of cash, a phone screen, an envelope). Put the subject on the side opposite the "
        "text and leave the text side dark, soft and empty, and keep the bottom-right corner free of anything "
        "important (YouTube covers it with the video length). Two colours dominate the whole picture: one deep "
        "background colour and one warm subject or light colour that contrasts with it; a simple uncluttered "
        "background, dramatic directional or rim lighting, rich saturated colour - it must still read when you "
        "squint. No text, letters, captions, logos, arrows or watermarks in the picture, no collage, no split "
        "screen. Do not mention art style. `thumbnail_cast`: names of the channel's cast members shown, empty if "
        "none.\n\n"
        + ("`layout`: use bottom (vertical video: text sits in the lower third, the face fills the upper part)." if short else
           "`layout`: left or right = the side the TEXT sits on (the subject goes on the other side); bottom only when a wide two-person shot needs the full width.")
        + " `accent`: the colour of the highlighted word - the one that contrasts hardest with the picture you described."
        + (f" The channel keeps one recognisable thumbnail style: the text normally sits on the {cfg['thumb_layout']}; build the picture for that." if cfg.get("thumb_layout") in ("left", "right", "bottom") else "")
    )
    if cfg.get("content_type") not in STORY_KINDS:
        system += REAL_PEOPLE_THUMB
    system += NO_GORE
    cast_names = ", ".join(c["name"] for c in sb.get("cast") or [])
    prompt = (
        f"The writer's working title: {sb.get('title', '')}\nThe writer's thumbnail idea: {' / '.join(sb.get('thumbnail_lines') or [])}\n"
        + (f"Cast (fixed looks):\n" + "\n".join(f"- {c['name']}: {c['look']}" for c in sb.get("cast") or []) + "\n" if cast_names else "")
        + (performance_block(ch) + "\n" if performance_block(ch) else "")
        + seo.note([*(sb.get("tags") or [])[:6]], cfg.get("language") or "en")
        + f"\nTHE VIDEO\n{story}"
    )
    out = _ask(system, prompt, MARKET_SCHEMA, max_tokens=8000)
    titles = [t for t in out.get("titles") or [] if isinstance(t, dict) and str(t.get("title") or "").strip()]
    def score(t: dict) -> float:
        m = re.search(r"\d+(?:\.\d+)?", str(t.get("score") or ""))
        return float(m.group(0)) if m else 0.0

    best = str(out.get("title") or "").strip() or (max(titles, key=score)["title"] if titles else "")
    if best:
        sb["title_options"] = list(dict.fromkeys([sb.get("title", "")] + [str(t["title"]).strip() for t in sorted(titles, key=lambda t: -score(t))]))
        sb["title_options"] = [t for t in sb["title_options"] if t and t != best][:6]
        sb["title"] = best[:100]
    lines = [str(x).strip() for x in out.get("thumbnail_lines") or [] if str(x).strip()][:2]
    if lines:
        sb["thumbnail_lines"] = lines
        hl = str(out.get("thumbnail_highlight") or "").strip()
        sb["thumbnail_highlight"] = hl if any(hl and hl in ln for ln in lines) else ""
    if len(str(out.get("thumbnail_prompt") or "")) > 30:
        sb["thumbnail_prompt"] = str(out["thumbnail_prompt"]).strip()
    sb["thumbnail_cast"] = [str(n) for n in out.get("thumbnail_cast") or [] if n][:2]
    fixed = cfg.get("thumb_layout") if cfg.get("thumb_layout") in ("left", "right", "bottom") else ""
    sb["thumb_layout"] = "bottom" if short else fixed or (out.get("layout") if out.get("layout") in ("left", "right", "bottom") else "left")
    # One accent colour per channel keeps its thumbnails recognisable; the designer's pick is used only when the channel has none.
    sb["thumb_accent"] = "" if cfg.get("thumb_color") else ACCENTS.get(out.get("accent"), "")
    words = sum(len(ln.split()) for ln in sb.get("thumbnail_lines") or [])
    if words > 6:
        log(f"Chữ thumbnail hơi dài ({words} từ) - nên sửa còn 3-5 từ ở trang video.")
    log(f"Marketing: chọn tiêu đề \"{sb['title']}\" trong {len(titles)} phương án; chữ thumbnail \"{' / '.join(sb.get('thumbnail_lines') or [])}\".")


SEO_SCHEMA = {
    "type": "object",
    "properties": {
        "titles": {"type": "array", "items": {"type": "string"}},
        "title": {"type": "string"},
        "description": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "hashtags": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["titles", "title", "description", "tags", "hashtags"],
    "additionalProperties": False,
}


def remake_meta(ch: dict, sb: dict) -> dict:
    """Title, description and keywords written again from the finished script. Returns the new fields."""
    lang = languages.get(ch["config"]["language"])
    story = "\n".join(f"[{i}] {sc['narration']}" for i, sc in enumerate(sb["scenes"]))
    system = (
        f"You write the YouTube packaging text for the channel \"{ch['name']}\", in natural, native {lang['name']}. "
        "`titles`: 6 candidates in the channel's title style. " + title_brief(ch["config"]) + " Nothing the video "
        "does not deliver. `title`: the strongest of them. `description`: the first two lines are what shows before "
        "'more' - make them a hook that restates the promise with the main search phrase, then 2-4 short lines on "
        "what the viewer gets, then one question that invites a comment. No time stamps, no chapter list, no links "
        "and no hashtags in it (chapters and hashtags are appended automatically). `tags`: 12-18 search phrases "
        "people actually type, from broad to specific, no duplicates, no '#'. `hashtags`: exactly 3, without '#'."
    )
    perf = performance_block(ch)
    out = _ask(system, (perf + "\n\n" if perf else "") + f"Current title: {sb.get('title', '')}\n\nTHE VIDEO\n{story}", SEO_SCHEMA, max_tokens=8000)
    titles = [str(t).strip() for t in out.get("titles") or [] if str(t).strip()]
    title = str(out.get("title") or (titles[0] if titles else sb.get("title", ""))).strip()[:100]
    return {
        "title": title,
        "title_options": [t for t in dict.fromkeys([sb.get("title", "")] + titles) if t and t != title][:7],
        "description": str(out.get("description") or "").strip(),
        "tags": [str(t).strip().lstrip("#") for t in out.get("tags") or [] if str(t).strip()][:20],
        "hashtags": [str(t).strip().lstrip("#") for t in out.get("hashtags") or [] if str(t).strip()][:3],
    }


THUMB_QA_SCHEMA = {
    "type": "object",
    "properties": {"ok": {"type": "boolean"}, "fix": {"type": "string", "enum": ["keep", "text_left", "text_right", "text_bottom", "new_picture"]}, "problem": {"type": "string"}},
    "required": ["ok", "fix", "problem"],
    "additionalProperties": False,
}


THUMB_DESIGN_SCHEMA = {
    "type": "object",
    "properties": {
        "lines": {"type": "array", "items": {"type": "string"}},
        "highlight": {"type": "string"},
        "x": {"type": "number"}, "y": {"type": "number"}, "w": {"type": "number"}, "h": {"type": "number"},
        "shift": {"type": "number"},
        "align": {"type": "string", "enum": ["left", "center", "right"]},
        "scrim": {"type": "string", "enum": ["left", "right", "top", "bottom", "none"]},
        "text_color": {"type": "string"},
        "accent": {"type": "string"},
        "reason": {"type": "string"},
    },
    "required": ["lines", "highlight", "x", "y", "w", "h", "shift", "align", "scrim", "text_color", "accent", "reason"],
    "additionalProperties": False,
}
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _words(lines: list[str]) -> list[str]:
    return [w.casefold() for ln in lines for w in ln.split()]


def design_thumbnail(bg: Path, lines: list[str], highlight: str, fmt: str, accent: str, feedback: str = "") -> dict | None:
    """The designer places the thumbnail text on the ACTUAL picture: an empty, calm area away from faces,
    hands, the key object and the duration badge; line breaks, colours and a soft shade chosen for that
    spot. Returns a checked layout (fractions of the frame) or None (the fixed layouts are used then)."""
    words = [ln.strip() for ln in lines if ln and ln.strip()]
    if not words:
        return None
    vertical = fmt == "short"
    out = _ask(
        "You are a senior YouTube thumbnail designer. The picture has NO text; you decide where and how the given "
        "text goes on it. Pick a calm, fairly empty area that covers no face, eyes, hands or the key object, keeps "
        "clear of the bottom-right corner (the last 25% of the width in the bottom 20% of the height, where YouTube "
        "shows the video length) and of a 4% margin all round. Make the text BIG: the box spans at least 40% of the "
        f"frame width ({'at least 60% on this vertical frame' if vertical else '40-55% is typical'}). The text is sized "
        "to FILL the box and 2-3 lines need height, so make the box as large as the free area allows: with the subject "
        "on one side, take the whole free column, typically 65-85% of the frame height. Big text that reads when the "
        "thumbnail is 160 pixels wide matters more than a tidy margin. When the subject fills the "
        "middle and leaves no room that big, use `shift` to slide the picture sideways (it zooms in slightly): "
        "positive moves the subject to the right, negative to the left, by up to 0.3 of the frame; give the box "
        "for the picture AFTER the shift (the side the subject left is now free); 0 when no shift is needed. Keep the exact words; you may re-break them into 1-3 lines "
        "(short lines, the punchiest word alone if that helps) and choose which word or words to highlight (taken "
        "from the text). Colours as #RRGGBB: `text_color` near white unless the area is very light (then near "
        "black); `accent` (the highlight block) a saturated colour that stands out against the picture's own "
        "palette. `scrim` adds a soft dark gradient from that edge behind the text, or none when the area is already "
        "dark and plain. Box x, y, w, h are fractions (0-1) of the frame width and height, from the top-left.",
        f"Frame: {'720x1280 vertical' if vertical else '1280x720'}\nText lines: {words}\nSuggested highlight: {highlight}\n"
        f"Channel accent colour: {accent}\n" + (f"Your previous layout was rejected: {feedback}\n" if feedback else "")
        + "Design the text layout for this picture.",
        THUMB_DESIGN_SCHEMA, max_tokens=2000, images=[bg],
    )
    new = [str(ln).strip() for ln in out.get("lines") or [] if str(ln).strip()][:3]
    if _words(new) != _words(words):  # re-broken only, never reworded
        new = words[:3]
    try:
        x, y, w, h = (max(0.0, min(1.0, float(out[k]))) for k in ("x", "y", "w", "h"))
    except (KeyError, TypeError, ValueError):
        return None
    m = 0.04
    x, y = max(m, x), max(m, y)
    w, h = min(w, 1 - m - x), min(h, 1 - m - y)
    if w < (0.6 if vertical else 0.38) or h < 0.3:
        return None
    try:
        shift = round(max(-0.3, min(0.3, float(out.get("shift") or 0))), 3)
    except (TypeError, ValueError):
        shift = 0.0
    if x + w > 0.75 and y + h > 0.80:  # still over the duration badge: lift the box above it
        h = max(0.12, 0.80 - y)
    hl = str(out.get("highlight") or "").strip()
    if hl and hl.casefold() not in " ".join(new).casefold():
        hl = highlight if highlight and highlight.casefold() in " ".join(new).casefold() else ""
    return {
        "lines": new, "highlight": hl, "box": [round(x, 3), round(y, 3), round(w, 3), round(h, 3)], "shift": 0.0 if vertical else shift,
        "align": out.get("align") if out.get("align") in ("left", "center", "right") else "left",
        "scrim": out.get("scrim") if out.get("scrim") in ("left", "right", "top", "bottom", "none") else "none",
        "text_color": out["text_color"] if _HEX.match(str(out.get("text_color", ""))) else "#FFFFFF",
        "accent": out["accent"] if _HEX.match(str(out.get("accent", ""))) else accent,
        "reason": str(out.get("reason") or "")[:200],
    }


THUMB_KINDS = {
    "moment": "the decisive moment of the story as one dramatic picture (a fleet caught on stakes and burning at low tide)",
    "face": "one person's face filling a third of the frame with a strong, readable emotion, holding or facing the key object",
    "versus": "two sides or two moments split down the middle (two commanders face to face, the same river in 938 and 1288)",
    "artifact": "one mysterious object in close-up, lit like a museum piece, that makes the viewer ask what it is",
    "map": "an aged map of the region with one area or route lit in a bright colour, no lettering on it",
}
# a story film's own kinds (a drama of everyday people, not a history lesson): the museum object, the map and the two
# armies drew cold pictures nobody clicks for a village drama (Antigravity review, 2026-12-17)
DRAMA_KINDS = {
    "confront": "two of the film's people face to face in close-up with opposite emotions (one smug, one stunned or in "
                "tears), the moment their quarrel turns",
    "secret": "dramatic irony: one person in front, unaware, while behind them someone or something they must not see "
              "is plainly visible to the viewer",
    "evidence": "the key object of the story large and sharp close to the camera, with a shocked face behind it, softly "
                "out of focus",
    "face": THUMB_KINDS["face"],
}
THUMB_CONCEPTS_SCHEMA = {"type": "object", "properties": {"concepts": {"type": "array", "items": {"type": "object", "properties": {
    "kind": {"type": "string", "enum": list(dict.fromkeys([*THUMB_KINDS, *DRAMA_KINDS]))}, "prompt": {"type": "string"}, "lines": {"type": "array", "items": {"type": "string"}},
    "highlight": {"type": "string"}, "cast": {"type": "array", "items": {"type": "string"}}},
    "required": ["kind", "prompt", "lines", "highlight", "cast"], "additionalProperties": False}}}, "required": ["concepts"], "additionalProperties": False}


def _four_words(lines: list[str], unit: str) -> list[str]:
    """At most four words in all (or a short phrase in scripts without spaces), at most two lines."""
    out, n = [], 0
    for ln in lines[:2]:
        words = str(ln).split() if unit != "characters" else [str(ln)]
        take = words[: max(0, 4 - n)]
        if take:
            out.append(" ".join(take) if unit != "characters" else take[0][:10])
            n += len(take)
    return out


def is_drama(cfg: dict, sb: dict) -> bool:
    """A story film of the channel's own people (a dialogue drama, or a film drawn on Flow with a cast)."""
    return bool(sb.get("cast")) and bool(cfg.get("dialogue_drama") or cfg.get("image_provider") == "flow")


def thumbnail_concepts(ch: dict, sb: dict, recent: list[str] | None = None, log=print) -> list[dict]:
    """Three thumbnails of different kinds for one video (a studio shows options, then tests them): each with its own
    picture prompt and its own text of at most four words. `recent`: the kinds this channel's last thumbnails used,
    so the lead concept varies from video to video."""
    cfg = ch["config"]
    lang = languages.get(cfg.get("language") or "vi")
    past = bool(sb.get("period_look"))
    kinds = THUMB_KINDS if past else {k: v for k, v in THUMB_KINDS.items() if k not in ("map",)}
    if is_drama(cfg, sb):
        kinds = DRAMA_KINDS
    looks = "\n".join(f"- {c.get('name')}: {c.get('look')}" for c in sb.get("cast") or [])
    out = _ask(
        "You are the packaging lead of a YouTube channel. Design THREE thumbnail concepts for one video, each of a "
        "DIFFERENT kind: " + "; ".join(f"{k} = {v}" for k, v in kinds.items()) + ". Rules from what works: one clear "
        "focal subject (never a collage, never the whole video crammed in); an information gap - an anomaly, a stake or "
        "a question the viewer wants answered, true to the video (it must not promise what the video does not show); "
        "dramatic, high-contrast light with a strong rim light separating the subject from a darker, uncluttered "
        "background; the subject and any face in the centre-left two thirds of the frame, the bottom-right corner left "
        "empty (YouTube's duration badge covers it). `prompt`: 50-80 words of English for the picture ONLY - no text, "
        "letters, captions or signs in it - with every person by their full look and every object by its period form. "
        f"`lines`: the thumbnail text in {lang['name']}, one or two lines, AT MOST FOUR WORDS IN ALL, different from the "
        "title (it adds to it, never repeats it); `highlight`: the one word or number that carries the payoff, taken "
        "from the lines. `cast`: the cast names shown (exactly as listed), empty when none. Order the three best first."
        + (REAL_PEOPLE_THUMB if cfg.get("content_type") not in STORY_KINDS else "") + NO_GORE,
        f"Title: {sb.get('title', '')}\nHook: {sb.get('hook_text', '')}\nSetting: {sb.get('setting', '')}\n"
        f"Look of the period: {sb.get('period_look', '')}\nCast:\n{looks or '(none)'}\n"
        + "".join(f"Side - {f['name']}: {f['look']}\n" for f in sb.get("factions") or [])
        + (f"This channel's last thumbnails were: {', '.join(recent)} - lead with a different kind.\n" if recent else "")
        + f"The video's story (first scenes):\n" + "\n".join(sc["narration"] for sc in sb["scenes"][:12]),
        THUMB_CONCEPTS_SCHEMA, max_tokens=6000)
    names = {c.get("name") for c in sb.get("cast") or []}
    seen, concepts = set(), []
    for c in out.get("concepts") or []:
        if c.get("kind") not in kinds or c["kind"] in seen or len(str(c.get("prompt") or "")) < 30:
            continue
        seen.add(c["kind"])
        lines = _four_words([str(x).strip() for x in c.get("lines") or [] if str(x).strip()], lang["unit"])
        hl = str(c.get("highlight") or "").strip()
        concepts.append({"kind": c["kind"], "prompt": str(c["prompt"]).strip(), "lines": lines,
                         "highlight": hl if hl and hl.casefold() in " ".join(lines).casefold() else "",
                         "cast": [n for n in c.get("cast") or [] if n in names][:2]})
    log(f"Thumbnail: 3 phương án ({', '.join(c['kind'] for c in concepts[:3])}).")
    return concepts[:3]


THUMB_SCORE_SCHEMA = {"type": "object", "properties": {"scores": {"type": "array", "items": {"type": "object", "properties": {
    "index": {"type": "integer"}, "focus": {"type": "integer"}, "legible": {"type": "integer"}, "curiosity": {"type": "integer"},
    "period_ok": {"type": "boolean"}, "problem": {"type": "string"},
    "faces": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}}},
    "required": ["index", "focus", "legible", "curiosity", "period_ok", "problem", "faces"], "additionalProperties": False}}},
    "required": ["scores"], "additionalProperties": False}


def score_thumbnails(small: list[Path], medium: list[Path], sb: dict) -> list[dict]:
    """Each finished thumbnail judged as viewers see it - on a phone (120 px wide) and in the home feed (320 px):
    one clear focal point, text that reads, a reason to click, nothing out of period. Also where the faces are
    (fractions of the frame), so the layout rules can be measured. [{index, focus, legible, curiosity, period_ok,
    problem, faces}] in the given order."""
    n = len(small)
    out = _ask(
        "You judge YouTube thumbnails the way viewers meet them: tiny in a phone feed and small on the home page. For "
        "each candidate you get two images, the same thumbnail at 120 px and at 320 px wide. Score 0-10: `focus` - one "
        "subject the eye lands on at once at 120 px; `legible` - the text reads at 120 px (0 when it cannot be read or is "
        "cut off at an edge); `curiosity` - it makes you want to know something the title alone does not answer, without "
        "lying about the video. `period_ok` false when anything is out of the story's time or culture (wrong armour, "
        "weapons, buildings of a later age, readable writing in the picture other than the thumbnail text). `problem`: the "
        "biggest weakness in one sentence. `faces`: every human face as [x, y, w, h] fractions of the frame (0-1, from "
        "the top-left), an empty list when none.",
        script_period(sb) + f"Video title: {sb.get('title', '')}\nThere are {n} candidates; images come in pairs (120 px, then 320 px) in candidate order.",
        THUMB_SCORE_SCHEMA, max_tokens=3000, images=[p for pair in zip(small, medium) for p in pair])
    by = {int(s.get("index", -1)): s for s in out.get("scores") or [] if isinstance(s, dict)}
    res = []
    for i in range(n):
        s = by.get(i) or by.get(i + 1) or {}
        clamp = lambda v: max(0, min(10, int(v or 0)))  # noqa: E731
        res.append({"focus": clamp(s.get("focus")), "legible": clamp(s.get("legible")), "curiosity": clamp(s.get("curiosity")),
                    "period_ok": bool(s.get("period_ok", True)), "problem": str(s.get("problem") or "")[:200],
                    "faces": [[float(v) for v in f[:4]] for f in s.get("faces") or [] if isinstance(f, list) and len(f) >= 4]})
    return res


def script_period(sb: dict) -> str:
    return period_note(sb)


AI_NOTE_SCHEMA = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"], "additionalProperties": False}


def ai_note_text(ch: dict, sb: dict, sources: list[str]) -> str:
    """The channel's note under its video, in the channel's language: how the video was made, said plainly."""
    cfg = ch["config"]
    lang = languages.get(cfg.get("language") or "vi")["name"]
    out = _ask(
        f"You write, as the channel itself, one short comment in {lang} to sit under its own video. Say plainly and warmly: "
        "the pictures (and the voices) were made with AI to bring the period to life, drawing on historical sources; some "
        "details of clothing, weapons, tools or places may not be exact; viewers who know better are welcome to correct "
        "them in the comments. 2-4 short sentences, no hashtags, at most one emoji, no promises the video does not keep. "
        "When sources are given, end with one line that names them (by site or title, or the links as given).",
        f"Channel: {ch.get('name', '')}\nVideo: {sb.get('title', '')}\nSetting: {sb.get('setting', '')}\n"
        + ("Sources the research used:\n" + "\n".join(sources) if sources else "No sources listed."),
        AI_NOTE_SCHEMA, max_tokens=1500)
    text = str(out.get("text") or "").strip()
    return text[:1500] if len(text) > 20 else ""


def judge_thumbnail(image_path: Path, title: str, layout: str) -> tuple[bool, str, str]:
    """A designer's last look at the finished thumbnail. Returns (ok, fix, problem)."""
    out = _ask(
        "You are a senior YouTube thumbnail designer giving a finished thumbnail its last look. Imagine it at the "
        "size it has in a phone feed (about 320 pixels wide) and squint. Approve it unless something clearly "
        "hurts it: there is no face as the focal point, or the face is tiny (well under a third of the frame) or "
        "not sharp; the text covers a face or the key object; the text is hard to read against what is behind it; "
        "the picture is cluttered or has no clear contrast between subject and background; important text or a "
        "face sits in the bottom-right corner where YouTube shows the video length; a face or hand is deformed; "
        "the picture itself contains garbled letters or a watermark. Choose ONE fix: text_left / text_right / text_bottom to move the text to "
        "where the picture is emptier (do not choose the side it is already on), new_picture when the picture "
        "itself is the problem, keep when it is good. Be decisive; small imperfections are fine.",
        f"Video title: {title}\nThe text currently sits on: {layout}\nIs this thumbnail ready to publish?",
        THUMB_QA_SCHEMA, max_tokens=2000, images=[image_path],
    )
    return bool(out.get("ok")), str(out.get("fix") or "keep"), str(out.get("problem") or "")


def check_image(image_path: Path, scene: dict) -> tuple[bool, str]:
    """Ask Claude whether a generated image is usable for its scene."""
    out = _ask(
        "You review AI-generated illustrations for a narrated video. Look HARD at any people: count the fingers on "
        "every visible hand and the number of arms, hands and legs on every person. Reject the image if a hand does "
        "not have exactly five normal fingers, if anyone has an extra (or missing) arm/hand/leg, if limbs are fused, "
        "duplicated or bent the wrong way, if a face is distorted, or if there is garbled text or a watermark. Also "
        "reject it when it tells a different story from the intended image: the wrong number of people, a person of "
        "clearly the wrong gender or age group, the wrong kind of place, or the key action or object of the scene "
        "missing. Minor stylistic, colour, clothing-detail or framing differences are fine.",
        f"Intended image: {scene['image_prompt']}\nNarration it illustrates: {scene['narration']}\nCheck the people and hands carefully. Is this image usable? If not, say what is wrong in one sentence. "
        "Also give `score` 0-10 for how usable it is (10 perfect, 5 noticeable flaw, 0 unusable), so the best of several tries can be kept.",
        QA_SCHEMA,
        max_tokens=2000,
        images=[image_path],
    )
    return bool(out["ok"]), out.get("problem", "")


def period_note(sb: dict, scene_text: str = "") -> str:
    """The era a video's pictures must stay in, for the image checks (empty for present-day stories), and the faults
    this channel's image model was found to keep adding (learn.py) - less what this scene (`scene_text`) asks for."""
    from .. import learn

    learned = learn.check_note(sb, scene_text)
    if not (sb.get("period_look") or sb.get("anachronisms")):
        return learned
    # what the story's own words have in this scene is never wrong for it (a story's motorbike, its electric lamp)
    wrong = [a for a in sb.get("anachronisms") or [] if not learn.named({"avoid": a}, scene_text)]
    # and only what the story lists: the check, told "late 1980s Vietnam", rejected glass windows, gutters and roof
    # tiles of its own idea of the period, things a village of the time had (the owner, Tập 4, 2026-12-08)
    return (f"Setting: {sb.get('setting', '')}\nLook of the period: {sb.get('period_look', '')}\n"
            + (f"Wrong for this period: {', '.join(wrong)}\n" if wrong else "")
            + "Anything else that existed at that time and place is right, however modest the home; do not reject a "
              "picture for a period detail that is not listed as wrong here.\n"
            + "".join(f"How the {f['name']} look: {f['look']}\n" for f in sb.get("factions") or []) + learned)


LEARN_SCHEMA = {
    "type": "object",
    "properties": {"rules": {"type": "array", "items": {"type": "object", "properties": {
        "avoid": {"type": "string"}, "instead": {"type": "string"}, "where": {"type": "array", "items": {"type": "string"}},
        "about": {"type": "array", "items": {"type": "string"}}, "period": {"type": "boolean"}, "hits": {"type": "integer"}},
        "required": ["avoid", "instead", "where", "about", "period", "hits"], "additionalProperties": False}}},
    "required": ["rules"],
    "additionalProperties": False,
}


# what one rule may be said about (owner, 2026-12-22: "quy tắc thế này hỏng hết các video"): JP #144's street was given a
# gas flow controller by a rule learned in a video on gas
RULE_ABOUT = (
    "the THING whose own look the rule corrects, as 1-6 lower-case English words a scene that has it would use (a "
    "tanker drawn too high: ['tanker', 'crude carrier']; a flow controller drawn too big: ['flow controller', 'mass "
    "flow']; a strait's coastline: ['hormuz']). Be exact: never a general word such as 'part', 'box', 'panel', 'map'. "
    "[] when the rule is about something the model adds by itself, wherever it is (garbled letters, a stray object in "
    "the foreground, an extra telephone, a wall clock, a blue sky, a floating hand).")


def image_rule_subjects(rules: list[str]) -> list[list[str]]:
    """For each standing rule ("fault -> what to paint"), the thing it is about ([]: none, a habit of the model)."""
    out = _ask(
        "Each line is a standing instruction for an image model: a fault, then what to paint. Say what each is about, so "
        "that a rule learned in a video on one subject is not used in videos on others. `about`: " + RULE_ABOUT +
        " Return one entry per line, in order.",
        "\n".join(f"{i + 1}. {r}" for i, r in enumerate(rules)),
        {"type": "object", "properties": {"rules": {"type": "array", "items": {"type": "object", "properties": {
            "n": {"type": "integer"}, "about": {"type": "array", "items": {"type": "string"}}}, "required": ["n", "about"],
            "additionalProperties": False}}}, "required": ["rules"], "additionalProperties": False}, max_tokens=2500, role="reviewer")
    by = {int(x["n"]): [str(w) for w in x.get("about") or []] for x in out.get("rules") or [] if isinstance(x, dict) and "n" in x}
    return [by[i + 1] for i in range(len(rules))] if all(i + 1 in by for i in range(len(rules))) else []


def learn_image_faults(problems: list[str], known: list[dict], sb: dict) -> list[dict]:
    """The channel's standing rules for its image model, updated from the reasons its pictures were just rejected
    (see learn.py). Returns the whole list: the known rules kept (their hits added to), new ones added."""
    listing = "\n".join(f"- {p[:300]}" for p in problems)
    out = _ask(
        "You keep the standing instructions an image model gets for every picture of one video channel. A picture "
        "checker rejected the pictures below; each reason is an instruction to a painter. Find the faults the image "
        "MODEL ITSELF keeps adding, the same kind of thing again and again across DIFFERENT scenes: an object, a kind of "
        "building or roof, a material, a kind of window, writing or letters, a body fault. NOT a rule: a fault of one "
        "scene's content (who stands where, how many people, a pose, the camera, the time of day, the wrong person), "
        "nor a thing wrong only for this story's own events (straw drawn where its threshed grain should be, the wrong "
        "tool for what a character does) - those teach nothing for the channel's next pictures. NOT a rule either: the "
        "ordinary furnishing of a lived-in place (a wall clock, a framed picture, a lamp, a shelf, a curtain, a window "
        "and what shows through it, a shed or cottage by a path) unless it is wrong for the story's period - rejected "
        "for those, the checker was too strict, and a rule would make it stricter (#141: 27 of 62 pictures).\n"
        "Count how many of the reasons each fault is behind (`hits`) and keep only faults behind at least 3. Merge with "
        "the KNOWN RULES: keep every known rule (add the new hits to its count), merge a new fault into a known rule "
        "that names the same thing, never return two rules for one thing.\n"
        "For each rule:\n"
        "- `avoid`: 2-6 English words naming the unwanted thing, as a negative-prompt phrase ('pendulum wall clock', "
        "'glass-paned windows', 'curved barrel roof tiles').\n"
        "- `instead`: at most 14 English words saying what to paint where the model puts that thing, WITHOUT naming "
        "the unwanted thing or any other kind of it (against wall clocks: no tower clock either) and without 'no' (an "
        "image model draws what a prompt names, even after 'no'), and naming nothing of this one story's own places "
        "(a ship rail, a church): it is added to every such scene of the channel's later videos. 'bare "
        "damp-stained lime-washed walls', 'small window openings closed by plank shutters or wooden bars', 'straight "
        "two-slope roofs of small flat mossy clay tiles'. '' when nothing should replace it.\n"
        "- `where`: 3-10 lower-case English words that, found in a scene's prompt, mean the scene shows a place or thing "
        "where the fault appears ('house', 'wall', 'interior', 'roof', 'village', 'kitchen'); `instead` is added only to "
        "those scenes. [] only for a fault that can appear in any picture (letters, a floating hand).\n"
        + "- `about`: " + RULE_ABOUT + "\n"
        "- `period`: true when the thing is wrong only because of when and where the story is set; false when it is "
        "wrong in any story (garbled letters, a floating hand).\n"
        f"At most {12} rules, the most hits first.",
        f"Setting of the video the pictures came from: {sb.get('setting', '') or '(present day)'}\n"
        f"Look of the period: {sb.get('period_look', '') or '(none)'}\n\n"
        f"KNOWN RULES:\n{json.dumps(known, ensure_ascii=False) if known else '(none yet)'}\n\n"
        f"REASONS PICTURES WERE REJECTED ({len(problems)}):\n{listing}",
        LEARN_SCHEMA,
        max_tokens=4000,
        role="reviewer",
    )
    return out.get("rules") or []


BRIEF_LESSONS_SCHEMA = {
    "type": "object", "properties": {"lessons": {"type": "array", "items": {"type": "string"}}},
    "required": ["lessons"], "additionalProperties": False,
}


def learn_brief_faults(rows: list[dict], known: list[str]) -> list[str]:
    """Lessons on WRITING a picture's words, from pictures rejected because of what their words said or left out (the
    owner, Tập 4: "check and learn at once, so a rented GPU does not draw again and again"). [] when the rejections were
    the image model's own slips (those are learn_image_faults' rules)."""
    out = _ask(
        "You teach the writer of an AI image model's prompts for one video channel. Below are pictures a checker "
        "rejected, each with the words the model was given and why it was rejected. For each, decide whether the WORDS "
        "caused it: they left out what the moment needs (the season, the weather, the time of day, the object the "
        "action turns on, which way a thing faces), contradicted themselves, set the camera where it cannot see the "
        "action (a fence between the camera and the hands), described a known character's face for a view that gives "
        "no face, or invited a misreading (an own-eye view that looks like handing something over). The model's own "
        "slips (a sixth finger, garbled letters, a floating arm the words never asked for) teach the writer nothing.\n"
        "Write a lesson only for a cause that can recur in other scenes and other videos: one general rule for writing "
        "a picture's words, in at most 30 English words, saying what to write (positive: 'State the season's sky and "
        "light in every outdoor picture of a story moment in winter.'); an example phrase in it never holds 'no', 'not' "
        "or 'without' (the review copies it into the picture's words, where the model draws what is named: 'with no "
        "sun' brought sunshine). Never a rule about one scene. Skip a lesson "
        "the KNOWN LESSONS already say. At most 5. [] when there is nothing general to learn.",
        f"KNOWN LESSONS:\n{json.dumps(known, ensure_ascii=False) if known else '(none)'}\n\n"
        f"REJECTED PICTURES:\n{json.dumps(rows, ensure_ascii=False)[:30000]}",
        BRIEF_LESSONS_SCHEMA, max_tokens=1500, role="reviewer")
    return [str(x) for x in out.get("lessons") or [] if str(x).strip()][:5]


BRIEF_REVIEW_SCHEMA = {
    "type": "object",
    "properties": {"scenes": {"type": "array", "items": {"type": "object", "properties": {
        "scene": {"type": "integer"}, "ok": {"type": "boolean"}, "problem": {"type": "string"}, "words": {"type": "string"}},
        "required": ["scene", "ok", "problem", "words"], "additionalProperties": False}}},
    "required": ["scenes"], "additionalProperties": False,
}


def review_briefs(rows: list[dict], story: str, lessons: str, real_events: bool = False) -> list[dict]:
    """The words for each picture read against its story moment before anything is drawn: [{scene, ok, problem,
    words}], `words` rewritten when not ok. Each fault found here is a picture not paid for twice (preflight.py)."""
    out = _ask(
        "You check the words an AI image model will be given for the pictures of a narrated story video, BEFORE any "
        "picture is drawn: each fault you find here saves a picture drawn, checked and thrown away. For each scene read "
        "its words against the narration of the moment, the narration just before and after, and the story so far:\n"
        "- the moment: the words show what this moment of the story shows - who is there, what they do, the object the "
        "action turns on and which way it faces (a measure turned upside down to hide it), the mood;\n"
        "- the time: the season, the weather and the time of day the story is at are written out (a winter morning's "
        "grey sky), never left to the model, which then copies a sunny reference picture;\n"
        "- the space: the camera can see the action - nothing stands between the camera and the hands or the object "
        "the scene is about; everyone stands or sits on something; sizes and places hold together;\n"
        "- the people: each person in the picture is described once, as themself; a view of hands or an object that "
        "shows a person's face describes that person in full;\n"
        "- the reading: a viewer reads the picture as the narration means it (an own-eye view of hands holding a "
        "thing out reads as handing it to someone).\n" + (REAL_PEOPLE_REVIEW if real_events else "") +
        "The place, the people in the picture and where each stands are fixed by the scene's floor plan and reference "
        "pictures: never move the scene to another place, never take a named " + ("character" if real_events else "person") +
        " out or add one; mend within them. Fix only real faults, keeping everything that is right; most scenes are ok. When a scene is not ok, `problem` "
        "says the fault in one sentence and `words` is the whole corrected text in the same style and about the same "
        "length, positive words only (the model draws whatever is named, even after 'no', 'not', 'never', 'without'), "
        "keeping every person's description as it is. When ok, `problem` and `words` are ''.\n\n" + lessons,
        f"THE STORY SO FAR (in brief): {story[:3000]}\n\nSCENES:\n{json.dumps(rows, ensure_ascii=False)}",
        BRIEF_REVIEW_SCHEMA, max_tokens=12000, role="reviewer")
    return [s for s in out.get("scenes") or [] if isinstance(s, dict)]


def _halves(image_path: Path) -> list[Path]:
    """The picture's left and right halves, enlarged: small people in the background are looked at as closely as the
    ones in front (a body missing behind the main figure was let through at the whole picture's size)."""
    out: list[Path] = []
    try:
        from PIL import Image
        with Image.open(image_path) as im:
            w, h = im.size
            for k, box in enumerate(((0, 0, w * 6 // 10, h), (w * 4 // 10, 0, w, h))):
                part = im.crop(box)
                part = part.resize((part.width * 3 // 2, part.height * 3 // 2), Image.LANCZOS)
                f = image_path.with_name(f"{image_path.stem}.half{k}.jpg")
                part.convert("RGB").save(f, quality=90)
                out.append(f)
    except Exception:  # noqa: BLE001 - the whole picture alone, as before
        for f in out:
            f.unlink(missing_ok=True)
        return []
    return out


# A picture or clip that failed only the director's tests (no fault of the check's own list): redrawn once, not again
TEST_HINT = "Director's tests failed (hint): "


def review_limit(times: float = 1.0) -> float:
    """Seconds a review may take (owner, 2026-12-09: "Để tránh agent review ảnh lan man hoặc quá tiểu tiết thì nên có cơ
    chế timeout review"): past it the reviewer is stopped and what it checked is kept. Setting review_timeout (s)."""
    try:
        base = float(config.get("review_timeout") or 120)
    except (TypeError, ValueError):
        base = 120.0
    return max(30.0, base * times)


def check_image_scored(image_path: Path, scene: dict, period: str = "") -> tuple[bool, str, int]:
    """check_image plus a 0-10 usability score (the best rejected try is kept when every try fails). People are looked
    at closely: the whole picture, then its two halves enlarged."""
    from .. import rules

    halves = _halves(image_path)
    try:
        try:
            with llm.time_limit(review_limit()):
                got = _check_image_scored(image_path, scene, period, halves)
        except llm.ReviewTimeout:   # a review that runs on: the picture is kept, as when no check can be made
            if scene.get("strict_qa"):
                raise ScriptError("Kiểm ảnh quá hạn")
            return True, f"soát quá {int(review_limit())} giây: giữ ảnh", 6
        # data/rules/hooks.py's verdict(), read live: a fault the owner said is none is let through mid-run
        fixed = rules.hook("verdict", got, *got, scene)
        return tuple(fixed) if isinstance(fixed, (tuple, list)) and len(fixed) == 3 else got
    finally:
        for f in halves:
            f.unlink(missing_ok=True)


def _check_image_scored(image_path: Path, scene: dict, period: str, halves: list[Path]) -> tuple[bool, str, int]:
    from .. import scenetests

    faces = [(n, f) for n, f in scene.get("faces") or [] if Path(f).exists()]
    tests = scene.get("tests_image") or []   # the director's tests for this picture (app/scenetests.py)
    schema = FACE_SCHEMA if faces else CHECK_SCHEMA
    if tests:
        schema = {**schema, "properties": {**schema["properties"], "tests": scenetests.RESULT}, "required": [*schema["required"], "tests"]}
    out = _ask(
        "You check one AI-made illustration of a narrated video against what it should show. The picture is on screen "
        "for 3-6 seconds, small on a phone. First write `seen`: what is actually in the picture, in one plain sentence "
        "(who, how many roughly, doing what, where). Then answer each question from what you SEE - true only when you "
        "can point at it:\n"
        "What matters most, in this order (the owner, Tập 4: 'review space, the story's context and the logic of people "
        "and things - not a grey bun'): the space, the story's moment, the logic of people and things. How a person's "
        "hair, headscarf, jewellery or a clothing detail looks is a small flaw unless it makes them another person.\n"
        "- `space_wrong`: the picture's space does not hold together: a person or thing of an impossible size against "
        "the doors, the house, the furniture or the people around it (a man taller than the doorway, a bowl as big as a "
        "basket, a child the size of a grown man); people or things not standing on the ground or on what holds them "
        "(floating, sinking into the floor, half inside a wall); a perspective that breaks (a floor that tilts up, a "
        "house seen from two sides at once); a building, door or path where it cannot be.\n"
        "- `scale_wrong`: look at each thing a person holds or stands by, and at each pair of people: a thing much "
        "bigger or much smaller than it would be next to the person holding it or standing by it (a flask or a glass "
        "bigger than the head of the one who holds it, a cup the size of a bucket, a notebook as big as a table top); or "
        "people at the same distance from the camera - side by side, at one table, talking to each other - drawn at very "
        "different sizes (one head half again as big as the other's, one person a doll beside the other). NOT "
        "scale_wrong: a person farther from the camera drawn smaller, a child beside a grown-up, the near shoulder of an "
        "over-the-shoulder view.\n"
        "- `logic_wrong`: people and things do not work together the way they would: a tool or a load held with no "
        "hand, held by the wrong part or used the wrong way (a carrying pole across the waist instead of on the "
        "shoulder, a broom held by the bristles), someone sitting on nothing, two people speaking to each other who "
        "look away from each other, a door opening into a wall, the same object twice, a thing the person needs for "
        "the action missing from their hands.\n"
        "- `story_wrong`: the picture tells a DIFFERENT story from the intended one, or another moment of it - the key "
        "action, person or object of the scene is missing or reversed, the place is of the wrong kind, people where "
        "there must be none (or the main figure absent), a person of clearly the wrong gender or age group, the mood "
        "or the time of day plainly against the narration (laughing at a funeral, noon light in a night scene). "
        "A missing, duplicated, replaced or additional person in an explicitly specified cast is story_wrong. "
        "Only unspecified distant crowds may vary in number. Respect inserts, crops and offscreen speakers. "
        "NOT story_wrong: another camera angle, a different pose that still shows the action, "
        "details the brief did not ask for, an unusual but correct way of showing it - and the ordinary furnishing of "
        "a lived-in place the brief did not name (a wall clock, a framed picture, a lamp, a shelf, a curtain, a window "
        "and the daylight or trees through it), even where the brief says bare or plain walls: those words give the "
        "look, they forbid no furniture (#141: 27 of 62 pictures were rejected for such things).\n"
        "- `anatomy_broken`: on ANY person, in front or in the background, however small: an extra or missing arm, "
        "hand, leg or head, a body that is not whole (a head or arms with no torso, a person cut off by nothing), "
        "bodies or a rider and horse fused together, a distorted or melted face, eyes of different sizes or out of "
        "place, a leg or arm bent where no joint is, feet turned the wrong way, a pose no body can take, an object "
        "passing through a body, a person holding more things than hands, a tool or thing they hold that floats beside "
        "the hand or rests on the shoulder with no hand on it, arms or hands that come into the picture from an edge "
        "with no body that could own them (a hand reaching up from the bottom, an arm hanging down from the top). "
        "Look at every person one by one. NOT "
        "anatomy_broken: only a finger count that is hard to make out.\n"
        "- `wrong_period`: (only when a period is given) something plainly of another era or culture that a viewer "
        "would notice: a thing the period's list names as wrong, a thing not yet made at that time (a phone, a "
        "television in a story before them), a European sword, helmet or castle in an Asian story, one side dressed as "
        "the other. NOT wrong_period: a thing that existed then, however modest the home (Tập 4: gutters and glass "
        "windows on 1990s village houses were rejected wrongly), a hat or tool that is merely not quite typical, nor "
        "anything the intended image itself asks for (the story put it there).\n"
        "- `writing`: readable or garbled writing, characters, a signature or a watermark that a viewer can see - "
        "except words the intended picture quotes in double quotes, which must be there and spelled exactly so (a clue "
        "the story needs read: a notebook's \"22 Uhr - stimmt\"; owner 2026-12-18); those misspelled or garbled are writing.\n"
        "- `sides_wrong`: (only when a blocking is given) two of its people are on the opposite sides of the picture from "
        "the blocking, one of its people is missing or drawn twice (the same face and clothes in two places - Tập 4 "
        "scene 145, the old woman both in front and on the daybed behind), someone not in the blocking stands among "
        "them, or the one it says is seen from behind shows the viewer their full "
        "face (or the reverse). The scenes around it keep these sides, so a swap breaks the film. NOT sides_wrong: a "
        "slightly different place along the same side, a three-quarter turn. False when no blocking is given.\n"
        "- `people_wrong`: (only when the people are described) a person in the picture would be taken for someone "
        "else: clothes of another colour or kind (a pink blouse for a maroon one), another age or build; or sizes "
        "against each other that their looks forbid (a tiny hunched old woman drawn bigger than a grown man sitting "
        "beside her). NOT people_wrong: how their hair, headscarf, hat, jewellery or a small clothing detail looks - "
        "a small flaw (Tập 4: Bà Nhung's white bun showing under her scarf was rejected again and again). False when "
        "no people are described.\n"
        "- `small_flaws`: anything else that is a little off, in a few words ('' when nothing).\n"
        "- `problem`: when any of these is true, one sentence saying exactly what must change, written as an "
        "instruction a painter could follow ('remove the two soldiers in front', 'put the riders on horses'); else ''.\n"
        "- `score` 0-10: 10 perfect, 8 small flaws only, 5 one clear fault, 2 several faults, 0 unusable.\n"
        "When you are not sure a fault is really there, it is not a hard fault: put it in small_flaws.",
        period + f"Intended image: {scene['image_prompt']}\nNarration it illustrates: {scene['narration']}"
        + (f"\nThe narration just before (the story's moment): {scene['before']}" if scene.get("before") else "")
        + (f"\nThe narration just after: {scene['after']}" if scene.get("after") else "")
        + (f"\nBlocking (where each person must be, from the scene's floor plan): {scene['blocking']}" if scene.get("blocking") else "")
        + (f"\nRequired visible cast, each once: {scene['visible_cast']}. Report count errors as story_wrong." if scene.get("visible_cast") else "")
        + (f"\nThe people of this picture and how each one looks: {scene['people']}" if scene.get("people") else "")
        + (("\nThe channel owner watched earlier videos and rejected pictures for these faults (their words): "
            + "; ".join(f'"{x}"' for x in scene["owner_faults"][:12])
            + ". Look HARD for each of them on every person, in front AND in the background (faces, eyes, how many "
            "arms, hands and legs, whether each body is whole, whether a pose is one a body can take): any of them you "
            "can see is a hard fault (anatomy_broken), however small the person.") if scene.get("owner_faults") else "")
        + (f"\nThe owner rejected the earlier picture of THIS scene for: \"{scene['image_fault']}\". The same fault "
           "again is a hard fault." if scene.get("image_fault") else "")
        + ("\nREAL EVENTS: this video tells real events about real people. A person the narration or the brief makes "
           "a real person (named, the killer, the victim, the investigator, a witness, an official), or a stand-in for "
           "one, whose face the viewer can see - from the front, three-quarter, or a profile with the features readable - "
           "is story_wrong, even when the brief forgot to say it: a made-up face is taken for the real person (RO #139, "
           "2026-12-20). `problem` then turns them away from the camera, or puts the face in deep shadow, or out of "
           "the frame. NOT a fault: a back view, a silhouette, a face too small or too dark to read, unnamed people in a "
           "crowd." if scene.get("real_events") else "")
        + (f"\nAlso for this picture: {scene['live_note']}" if scene.get("live_note") else "")
        + (("\nWhat you learned on this channel about pictures you rejected wrongly (keep to it):"
            + "; ".join(scene["lessons"][:24])) if scene.get("lessons") else "")
        + ("\nThe first image is the whole picture; the next two are its left and right halves enlarged, to look at "
           "every person closely (judge the picture, not where the halves are cut)." if halves else "")
        + (("\nThe last " + (f"{len(faces)} images are" if len(faces) > 1 else "image is") + " the character picture"
            + ("s" if len(faces) > 1 else "") + " of " + " and ".join(n for n, _ in faces) + " (in that order): every "
            "picture of the story draws them with THESE faces. `face_wrong`: one of them, facing the viewer, has clearly "
            "another face than their character picture - another face shape, another age (younger and smoother, or "
            "older), other features or brows - or another drawing style than the rest of the picture. A changed "
            "expression is not face_wrong.") if faces else "")
        + (("\nTHE DIRECTOR'S TESTS for this picture, written before it was drawn so that their intent is not misread. "
            "Answer EVERY test in `tests` (its id, `passed` true or false, and in `seen` what you see that decides it), "
            "judging only what the test says, from what you can see; a test you cannot decide from the picture is "
            "passed:\n" + scenetests.ask_words(tests)) if tests else ""),
        schema,
        max_tokens=2600 if tests else 2000,
        images=[image_path, *halves, *(Path(f) for _, f in faces)],
    )
    try:
        score = max(0, min(10, int(out.get("score", 0))))
    except (TypeError, ValueError):
        score = 0
    if scene.get("strict_qa") and any(not isinstance(out.get(k), bool) for k in ("anatomy_broken", "story_wrong")):
        raise ScriptError("Thiếu kết quả kiểm người hoặc giải phẫu")
    hard = [k for k in ("story_wrong", "space_wrong", "logic_wrong", "scale_wrong", "anatomy_broken", "wrong_period", "writing") if out.get(k)]
    if out.get("sides_wrong") and scene.get("blocking"):   # a picture that swaps the people the scenes around it keep
        hard.append("sides_wrong")
    if out.get("people_wrong") and scene.get("people"):   # the owner on Tập 4 scene 14: Huệ in pink, the tiny old woman
        hard.append("people_wrong")                       # bigger than her son - and the check said "passed at once"
    if out.get("face_wrong") and faces:   # the owner on Tập 4 scene 6: Thảo not her picture's face, another style
        hard.append("face_wrong")
    must, _soft = scenetests.failed(tests, out.get("tests"))
    if not hard and must:
        # only the director's tests failed: a hint, not a rule (owner, 2026-12-09, after the Tập 4 trial: with the tests
        # as rules the check rejected twice as many of the pictures he kept, half of them for small things) - drawn
        # again once for them, then the better of the two is kept (jobs.draw_pipelined, TEST_HINT)
        return False, TEST_HINT + scenetests.fault_words(must), score
    if not hard:
        return True, "", max(score, 7)
    if must:   # a real fault: the director's failed tests go into the words of the redraw too
        said = str(out.get("problem") or "").strip()
        return False, (said + " " if said else "") + "Director's tests failed: " + scenetests.fault_words(must), min(score, 5)
    # One reviewer: a rejected picture is rejected. (Tập 4 had an advocate argue back and the check answer it - two
    # more AI calls per rejection; the owner, 2026-12-09: one reviewer, no debate. Lessons saved then are still read.)
    return False, str(out.get("problem") or out.get("small_flaws") or ", ".join(hard)), min(score, 5)


def picture_words(scene: dict) -> str:
    """The words a scene's picture was drawn from: a spec's compiled words (scenespec.py), else the director's own. The
    clip checks and the continuity look read these - the old picture idea of a spec scene names people and things its
    picture does not have."""
    return str((scene.get("spec") or {}).get("words") or scene.get("image_prompt") or "")


MOTION_FIT_SCHEMA = {
    "type": "object",
    "properties": {"fits": {"type": "boolean"}, "wrong": {"type": "string"}, "video_prompt": {"type": "string"}},
    "required": ["fits", "wrong", "video_prompt"],
    "additionalProperties": False,
}


def motion_fits(picture: Path, scene: dict) -> tuple[bool, str, str]:
    """The clip's motion words read against the FINAL picture, before the GPU makes the clip. The director writes the
    motion with the first words of a picture; a redraw can change the picture after that (Tập 4 scene 65: 'the old
    hand turns the lamp's brass knob' over a picture where her hand shuts a betel box and the lamp is in another
    woman's hand - Wan turned the box into a lamp; scene 135: 'the basket sinks in her hands' over empty hands).
    (fits, what is wrong, motion words rewritten for this picture or '')."""
    talk = scene.get("clip") == "lipsync"
    try:
        with llm.time_limit(review_limit()):
            return _motion_fits(picture, scene, talk)
    except llm.ReviewTimeout:   # kept as the director wrote it
        return True, "", ""


def _motion_fits(picture: Path, scene: dict, talk: bool) -> tuple[bool, str, str]:
    out = _ask(
        "You check the one-sentence motion an image-to-video model will be given for this picture. The model animates "
        "exactly this picture and draws whatever the sentence names: a thing the sentence moves that is not in the "
        "picture, or is in someone else's hand, gets invented or turned out of something else. `fits` is false when the "
        "sentence names a person, object, part or action the picture does not have (a lamp knob where the hand holds a "
        "box, a basket in hands that are empty, a person not in the frame), or moves a thing with no hand on it that does "
        "not come in from the frame's edge. Small differences of wording are not a fault. When it does not fit, "
        "`wrong` says what in one sentence and `video_prompt` is the rewritten sentence: the same moment of the story "
        "told with only what this picture shows, " + ("how the speaker's body acts the line (one or two movements), "
        if talk else "who moves and how, ") + "and the camera steady or slowly pushing in. When it fits, both are ''.",
        f"Motion sentence: {scene.get('video_prompt', '')}\nNarration: {scene.get('narration', '')}\n"
        f"The picture's own words: {picture_words(scene)}",
        MOTION_FIT_SCHEMA, max_tokens=1200, role="visual", images=[picture],
    )
    new = " ".join(str(out.get("video_prompt") or "").split())
    if out.get("fits", True) or len(new) < 15:
        return True, "", ""
    return False, str(out.get("wrong") or "").strip(), new


CLIP_SCHEMA = {
    "type": "object",
    "properties": {"seen": {"type": "string"}, "new_people": {"type": "boolean"}, "things_move": {"type": "boolean"},
                   "melts": {"type": "boolean"}, "problem": {"type": "string"}},
    "required": ["seen", "new_people", "things_move", "melts", "problem"],
    "additionalProperties": False,
}


UNCHECKED = "Chưa kiểm được clip: "


def check_clip(strip: Path, scene: dict, rules: list[str] | None = None) -> tuple[bool, str]:
    """An AI clip (image-to-video) looked at as six frames from its start to its end, left to right. The video model
    invents: a person walks in who was not in the picture, a basket or a pot slides across the floor by itself, a face
    turns into another one. The picture itself was already checked: only what the motion did wrong is judged here."""
    from .. import scenetests

    tests = scene.get("tests_clip") or scenetests.of(scene, "clip")   # the director's test of the motion
    try:
        with llm.time_limit(review_limit(1.25)):
            return _check_clip(strip, scene, rules, tests)
    except llm.ReviewTimeout:   # a review that runs on: the clip is kept, as when no check can be made
        if scene.get("strict_qa"):
            return False, UNCHECKED + "quá hạn"
        return True, ""


def _check_clip(strip: Path, scene: dict, rules: list[str] | None, tests: list[dict]) -> tuple[bool, str]:
    from .. import scenetests

    schema = CLIP_SCHEMA if not tests else {**CLIP_SCHEMA, "properties": {**CLIP_SCHEMA["properties"], "tests": scenetests.RESULT},
                                            "required": [*CLIP_SCHEMA["required"], "tests"]}
    out = _ask(
        "You check a 5-second AI-animated clip of a narrated video, made from a still picture that was already approved. "
        "You see SIX frames of it side by side, about a second apart, left to right in time: the first is the approved picture, the last is "
        "the end of the clip. Judge only what the animation changed:\n"
        "- `new_people`: a person (or a head, a body, a hand) is there in a later frame who was not in the first one - "
        "or someone disappears without a scripted exit or occlusion. A new person includes "
        "someone who walked in or through, a passer-by crossing the background, a figure that appeared from nothing or split off "
        "from another person - even small, far away or in only one middle frame. NOT new_people: a person already in "
        "the first frame who moved or turned.\n"
        "- `things_move`: an object that should stay put moved, slid, floated, appeared or vanished by itself (a basket, a "
        "pot, a table, a house, a tree, a tool nobody is holding); a building or the ground warps. NOT things_move: wind "
        "in leaves or cloth, smoke, water, fire, light, an object a person in the picture is holding or using, the "
        "camera moving slowly. An object that falls, rises, rolls or bounces with no hand on it and that did not come in "
        "from the frame's edge is things_move EVEN WHEN the intended motion asks for it (a stake jumping up off the "
        "ground by itself).\n"
        "- `melts`: a face changes into another face, a body or a limb melts, bends wrongly or doubles, two people merge.\n"
        "`seen`: one sentence on what happens across the four frames. `problem`: when any is true, one sentence saying "
        "what goes wrong and in which frame; else ''. When you are not sure, it is not a fault - except a person who was "
        "not in the first frame: that is always a fault.",
        f"Intended motion: {scene.get('video_prompt', '')}\nThe picture: {picture_words(scene)}\nNarration: {scene.get('narration', '')}"
        + (f"\nThe channel owner rejected an earlier clip of this scene for: \"{scene['clip_fault']}\". The same fault "
           "again is a fault (put it under the field it belongs to)." if scene.get("clip_fault") else "")
        + ("\nThe channel owner rejected clips of this channel for these faults, in their words; any of them here is a fault:\n"
           + "\n".join(f"- {r}" for r in rules[:12]) if rules else "")
        + (("\nTHE DIRECTOR'S TESTS for this clip's motion, written before it was made so that their intent is not misread. "
            "Answer EVERY test in `tests` (its id, `passed` true or false, and in `seen` what the frames show that decides "
            "it); a test you cannot decide from the frames is passed:\n" + scenetests.ask_words(tests)) if tests else ""),
        schema,
        max_tokens=1900 if tests else 1500,
        images=[strip],
    )
    if scene.get("strict_qa") and any(not isinstance(out.get(k), bool) for k in ("new_people", "things_move", "melts")):
        return False, UNCHECKED + "thiếu kết quả kiểm chuyển động"
    hard = [k for k in ("new_people", "things_move", "melts") if out.get(k)]
    must, _soft = scenetests.failed(tests, out.get("tests"))
    if must and not hard:   # only the director's tests failed: a hint, made again once (jobs, TEST_HINT)
        return False, TEST_HINT + scenetests.fault_words(must)
    if must:
        said = str(out.get("problem") or "").strip()
        return False, (said + " " if said else "") + "Director's tests failed: " + scenetests.fault_words(must)
    return (not hard), str(out.get("problem") or ", ".join(hard))


SHEET_SCHEMA = {
    "type": "object",
    "properties": {"redo": {"type": "array", "items": {"type": "object", "properties": {
        "index": {"type": "integer"}, "problem": {"type": "string"}}, "required": ["index", "problem"], "additionalProperties": False}}},
    "required": ["redo"],
    "additionalProperties": False,
}


def critique_sheets(sheets: list[Path], scenes: list[dict], cast: list[dict], limit: int = 8, period: str = "") -> list[tuple[int, str]]:
    """A second look at ALL the pictures together, which a one-image check cannot do: the same character drawn
    differently from scene to scene (build, age, face, hair, clothes), the wrong headcount, a shot that breaks
    the setting. Returns up to `limit` (scene index, problem), worst first."""
    looks = "\n".join(f"- {c.get('name')}: {c.get('look')}" for c in cast) or "(no fixed characters)"
    listing = "\n".join(f"[{i}] cast: {', '.join(sc.get('cast') or []) or 'none'} | {picture_words(sc)[:160]}" for i, sc in enumerate(scenes))
    out = _ask(
        "You are a harsh continuity supervisor reviewing every still of a narrated video at once, laid out as numbered "
        "contact sheets (the yellow number on each tile is the scene index). Default to finding problems. Flag only "
        "real ones a viewer would notice: a recurring character whose build, apparent age, face, hair or outfit does "
        "not match the fixed look or the other scenes; the wrong number of people for the scene; a person who should "
        "not be there; a picture that contradicts the setting or era (a modern-looking house, object or material in "
        "a past-era story); weapons, armour, headgear, dress or buildings of the WRONG CULTURE (a European cross-guard "
        "sword, a knight's helmet, plate armour, a stone castle in an Asian story) or one side's soldiers dressed like the "
        "other's; buildings or objects of a LATER age than the story; readable writing (plaques, signs, banners with "
        "characters). Ignore style, colour grade and small clothing details. Worst first.",
        period + f"Fixed character looks:\n{looks}\n\nScenes (index, who should be visible, intended picture):\n{listing}\n\n"
        f"Look at the attached contact sheets. Return at most {limit} scenes to redraw, worst first, each with the problem in one short sentence.",
        SHEET_SCHEMA,
        max_tokens=4000,
        images=sheets,
    )
    seen, redo = set(), []
    for item in out.get("redo") or []:
        try:
            i = int(item["index"])
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= i < len(scenes) and i not in seen:
            seen.add(i)
            redo.append((i, str(item.get("problem", ""))[:300]))
    return redo[:limit]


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


# ------------------------------------------------------------------ true crime: the case's own graphics (casegfx.py)
CASE_KINDS = ("case_board", "case_doc", "case_timeline", "case_phone", "case_testimony", "stat_big")
_STR = {"type": "string"}
CRIME_SCHEMA = {"type": "object", "properties": {"graphics": {"type": "array", "items": {"type": "object", "properties": {
    "i": {"type": "integer"}, "kind": {"type": "string", "enum": list(CASE_KINDS)}, "title": _STR, "label": _STR,
    "people": {"type": "array", "items": {"type": "object", "properties": {
        "name": _STR, "role": {"type": "string", "enum": ["victim", "suspect", "witness", "police", "other"]}, "tag": _STR,
        "crossed": {"type": "boolean"}, "stamp": _STR}, "required": ["name", "role", "tag", "crossed", "stamp"], "additionalProperties": False}},
    "links": {"type": "array", "items": {"type": "object", "properties": {"a": _STR, "b": _STR, "label": _STR},
                                         "required": ["a", "b", "label"], "additionalProperties": False}},
    "focus": _STR,
    "doc_type": {"type": "string", "enum": ["newspaper", "report", "verdict", "letter", ""]}, "head": _STR, "date": _STR,
    "lines": {"type": "array", "items": _STR}, "highlight": {"type": "integer"}, "redact": {"type": "array", "items": _STR}, "stamp": _STR,
    "events": {"type": "array", "items": {"type": "object", "properties": {"date": _STR, "label": _STR},
                                          "required": ["date", "label"], "additionalProperties": False}},
    "now": {"type": "integer"}, "counter_display": _STR, "counter_label": _STR,
    "mode": {"type": "string", "enum": ["sms", "calls", ""]}, "owner": _STR,
    "items": {"type": "array", "items": {"type": "object", "properties": {
        "side": {"type": "string", "enum": ["in", "out", ""]}, "who": _STR, "text": _STR, "time": _STR, "dur": _STR, "missed": {"type": "boolean"}},
        "required": ["side", "who", "text", "time", "dur", "missed"], "additionalProperties": False}},
    "left": {"type": "object", "properties": {"who": _STR, "quote": _STR}, "required": ["who", "quote"], "additionalProperties": False},
    "right": {"type": "object", "properties": {"who": _STR, "quote": _STR}, "required": ["who", "quote"], "additionalProperties": False},
    "clash": _STR, "stat_display": _STR, "stat_label": _STR},
    "required": ["i", "kind", "title", "label", "people", "links", "focus", "doc_type", "head", "date", "lines", "highlight", "redact",
                 "stamp", "events", "now", "counter_display", "counter_label", "mode", "owner", "items", "left", "right", "clash",
                 "stat_display", "stat_label"], "additionalProperties": False}}},
    "required": ["graphics"], "additionalProperties": False}


def _t(x, n: int) -> str:
    return " ".join(str(x or "").split())[:n]


def _clean_case(g: dict) -> dict | None:
    """One case graphic from the director, made safe to draw (casegfx.py), or None."""
    kind = str(g.get("kind") or "")
    title, label = _t(g.get("title"), 60), _t(g.get("label"), 40)
    if kind == "case_board":
        people, names = [], set()
        for p in (g.get("people") or [])[:8]:
            nm = _t(p.get("name"), 32)
            if nm and nm.lower() not in names:
                names.add(nm.lower())
                people.append({"name": nm, "role": p.get("role") if p.get("role") in ("victim", "suspect", "witness", "police", "other") else "other",
                               "tag": _t(p.get("tag"), 26), "crossed": bool(p.get("crossed")), "stamp": _t(p.get("stamp"), 14)})
        if len(people) < 2:
            return None
        links = [{"a": _t(ln.get("a"), 32), "b": _t(ln.get("b"), 32), "label": _t(ln.get("label"), 22)} for ln in (g.get("links") or [])[:10]
                 if _t(ln.get("a"), 32).lower() in names and _t(ln.get("b"), 32).lower() in names]
        focus = _t(g.get("focus"), 32)
        return {"kind": kind, "title": title, "label": label, "people": people, "links": links,
                "focus": focus if focus.lower() in names else people[0]["name"]}
    if kind == "case_doc":
        lines = [_t(x, 64) for x in (g.get("lines") or []) if _t(x, 64)][:6]
        if len(lines) < 2:
            return None
        hi = g.get("highlight") if isinstance(g.get("highlight"), int) and 0 <= g["highlight"] < len(lines) else -1
        return {"kind": kind, "doc_type": g.get("doc_type") or "report", "head": _t(g.get("head"), 40), "date": _t(g.get("date"), 40),
                "lines": lines, "highlight": hi, "redact": [_t(w, 30) for w in (g.get("redact") or []) if _t(w, 30)][:4],
                "stamp": _t(g.get("stamp"), 16), "title": title}
    if kind == "case_timeline":
        evs = [{"date": _t(e.get("date"), 22), "label": _t(e.get("label"), 34)} for e in (g.get("events") or []) if _t(e.get("date"), 22)][:6]
        if len(evs) < 2:
            return None
        now = g.get("now") if isinstance(g.get("now"), int) and 0 <= g["now"] < len(evs) else len(evs) - 1
        out = {"kind": kind, "title": title, "events": evs, "now": now}
        if _num_in(_t(g.get("counter_display"), 16)):
            out["counter"] = {"display": _t(g.get("counter_display"), 16), "label": _t(g.get("counter_label"), 40)}
        return out
    if kind == "case_phone":
        mode = "calls" if g.get("mode") == "calls" else "sms"
        items = []
        for it in (g.get("items") or [])[:5]:
            if mode == "sms" and _t(it.get("text"), 90):
                items.append({"side": "out" if it.get("side") == "out" else "in", "text": _t(it.get("text"), 90), "time": _t(it.get("time"), 20)})
            elif mode == "calls" and _t(it.get("who"), 26):
                items.append({"who": _t(it.get("who"), 26), "time": _t(it.get("time"), 20), "dur": _t(it.get("dur"), 18), "missed": bool(it.get("missed"))})
        if not items:
            return None
        return {"kind": kind, "mode": mode, "label": label, "title": title, "owner": _t(g.get("owner"), 26), "items": items}
    if kind == "case_testimony":
        left, right = g.get("left") or {}, g.get("right") or {}
        if not (_t(left.get("quote"), 120) and _t(right.get("quote"), 120)):
            return None
        return {"kind": kind, "title": title, "clash": _t(g.get("clash"), 22),
                "left": {"who": _t(left.get("who"), 30), "quote": _t(left.get("quote"), 120)},
                "right": {"who": _t(right.get("who"), 30), "quote": _t(right.get("quote"), 120)}}
    if kind == "stat_big":
        return _clean_graphic({"kind": "stat_big", "title": title or _t(g.get("stat_label"), 60), "subtitle": "", "source": "",
                               "items": [{"label": _t(g.get("stat_label"), 50), "display": _t(g.get("stat_display"), 16),
                                          "value": float(re.sub(r"[^0-9.]", "", _t(g.get("stat_display"), 16).replace(",", ".")) or 0)}]})
    return None


@llm.acting("director")
def crime_pass(ch: dict, sb: dict, log=print, kinds: tuple | None = None) -> int:
    """The case's own graphics for a true-crime channel (owner, 2026-12-21): the investigation board at every chapter,
    documents, the night's timeline, phones, statements that clash, a striking number. Grounded in the script only.
    `kinds` (an explainer channel, owner the same day: "video trình bày bên Nhật cũng nên cải tiến để sinh động"):
    only those, among the maps and charts already placed - a report quoted, the dates walked through, two sources
    that disagree."""
    from . import casegfx

    explainer = kinds is not None
    kinds = tuple(k for k in (kinds or CASE_KINDS) if k in CASE_KINDS)

    scenes = sb.get("scenes") or []
    n = len(scenes)
    if n < 6:
        return 0
    cfg = ch.get("config") or {}
    lang_name = languages.get(cfg.get("language") or "en")["name"]
    chapters = len({sc.get("chapter") for sc in scenes if sc.get("chapter")})
    target = max(3, min(int(n * 0.06), 14)) if explainer else max(4, min(int(n * 0.16), 30))
    listing = "\n".join(f"[{i}]{' (chapter start: ' + str(sc['chapter']) + ')' if i == 0 or sc.get('chapter') != scenes[i - 1].get('chapter') else ''}"
                        f"{' [graphic]' if (sc.get('graphic') or {}).get('kind') and not sc['graphic'].get('_case') else ''} "
                        f"{(sc.get('narration') or '')[:260]}" for i, sc in enumerate(scenes))
    real = bool(sb.get("real_events") or cfg.get("real_events"))
    help_ = {
        "case_board": "- `case_board`: the investigation board - cards pinned on cork with red strings. Put ONE board in EVERY chapter "
        f"(there are {chapters}), on the scene where the narration sums up who is involved or a new person or lead enters, "
        "and one near the end when the case is settled. `people` (2-8): everyone the case has met SO FAR, by the name the "
        "narration uses ('the neighbour' when unnamed); `role` victim/suspect/witness/police/other; `tag`: 1-3 words of who "
        "they are ('her husband', 'saw the car'); `crossed`=true for a lead or suspect the story has RULED OUT by then; "
        "`stamp`: one word only once the story reached it (convicted, acquitted, missing, found), else ''. `links`: who is "
        "tied to whom, `label` 1-3 words ('married', 'last call', 'alibi'). `focus`: the person this scene is about. "
        "`label`: the chapter's number as the channel says it; `title`: the chapter's question in 2-5 words.\n",
        "case_doc": "- `case_doc`: where the narration quotes or describes a document - a newspaper article (`doc_type` newspaper, "
        "`head` = the paper's name as the narration gives it, else a plain local paper name), a police report, a verdict, a "
        "letter. `lines`: 2-5 short lines of what it says (as the narration says it), `highlight`: the index of the key "
        "line, `redact`: names to black out (minors, people the story keeps private), `stamp`: one word or ''.\n",
        "case_timeline": "- `case_timeline`: where the narration walks through times or dates (a night hour by hour, the years of a case): "
        "`events` 3-6 {date, label}, `now` the one this scene is at; `counter_display`/`counter_label` for a striking count "
        "the narration gives (6540 / 'days behind bars'), else ''.\n",
        "case_phone": "- `case_phone`: messages or calls the narration mentions. `mode` sms (`items`: side in/out, text, time) or calls "
        "(`items`: who, time, dur, missed). `owner`: whose phone. `label`: 2-5 words, `title`: the question it raises.\n",
        "case_testimony": "- `case_testimony`: two statements that do not agree: `left`/`right` {who, quote}, `clash` 1-3 words.\n",
        "stat_big": "- `stat_big`: one striking number the narration says (`stat_display` '25 years', `stat_label` what it counts).\n",
    }
    if explainer:   # the same kinds, read as an explainer's: a report or an announcement, a company's dates, two sources
        help_["case_doc"] = ("- `case_doc`: where the narration quotes a report, an article, a company's results or statement, a "
                             "law or an announcement: `doc_type` newspaper (an article; `head` = the outlet as the narration names "
                             "it) or report (a company's or a government's paper; `head` = whose), `date`, `lines` 2-5 short lines "
                             "of what it says as the narration says it, `highlight` the key line, `redact` [], `stamp` ''.\n")
        help_["case_timeline"] = ("- `case_timeline`: where the narration walks through dates or years (a plant built, prices over "
                                  "the years, a deadline): `events` 3-6 {date, label}, `now` the one this scene is at; "
                                  "`counter_display`/`counter_label` for a striking number the narration gives, else ''.\n")
        help_["case_testimony"] = ("- `case_testimony`: two sources or sides whose words or figures disagree (two reports, a "
                                   "company and its customer): `left`/`right` {who, quote} as the narration gives them, `clash` "
                                   "1-3 words.\n")
    intro = (f"You are the graphics director of a {lang_name} explainer YouTube channel. The maps and charts are already "
             f"placed (scenes marked [graphic]). Choose about {target} MORE scenes - none marked, none next to a marked one - "
             "whose picture becomes one of these FULL-SCREEN graphics, where it makes the passage clearer and livelier than a "
             "photo. Kinds:\n") if explainer else (
             f"You are the graphics director of a {lang_name} true-crime YouTube channel. Choose about {target} scenes whose "
             "picture becomes a FULL-SCREEN case graphic. Kinds:\n")
    out = _ask(
        intro + "".join(help_[k] for k in kinds) +
        "Rules: ONLY facts, names, dates, numbers and quotes the narration itself gives - never invent one. "
        + ("These are REAL people: never call anyone guilty the narration does not call guilty; an acquitted or cleared "
           "person is crossed or stamped as the story says, never shown as the culprit. " if real else "")
        + f"Every visible word in natural, crisp {lang_name}. Never scene 0, never the first scene of a chapter (its chapter "
        "card plays there), never two graphics back to back. Fill every field; fields of other kinds empty ('' / [] / 0 / false).",
        f"TITLE: {sb.get('title', '')}\n\nSCENES:\n{listing}",
        CRIME_SCHEMA, max_tokens=24000,
    )
    for sc in scenes:   # (a pass again: its own graphics give way; the maps and charts stay)
        if (sc.get("graphic") or {}).get("_case") or (not explainer and str((sc.get("graphic") or {}).get("kind") or "") in CASE_KINDS):
            sc.pop("graphic", None)
    placed, used = 0, set()
    for g in sorted((x for x in out.get("graphics") or [] if isinstance(x, dict)), key=lambda x: int(x.get("i") or 0)):
        try:
            i = int(g.get("i", -1))
        except (TypeError, ValueError):
            continue
        if i <= 0 or i >= n or i in used or i - 1 in used or scenes[i].get("graphic") \
                or scenes[i].get("chapter") != scenes[i - 1].get("chapter") or g.get("kind") not in kinds \
                or (explainer and any((scenes[j].get("graphic") or {}).get("kind") for j in (i - 1, i + 1) if 0 <= j < n)):
            continue
        clean = _clean_case(g)
        if not clean:
            continue
        scenes[i]["graphic"] = {**clean, "_case": True}
        used.add(i)
        placed += 1
    casegfx.continue_boards(scenes)
    kinds = {}
    for i in used:
        kinds[scenes[i]["graphic"]["kind"]] = kinds.get(scenes[i]["graphic"]["kind"], 0) + 1
    log(f"{'Đồ hoạ tài liệu & mốc thời gian' if explainer else 'Đồ hoạ vụ án'}: {placed}/{n} cảnh (" + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items())) + ").")
    return placed
