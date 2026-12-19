"""Finding a channel worth starting: Claude (Opus 5.5, high effort) searches the web for niches in one market
that people watch but few channels serve well, and answers with ideas ready to fill a new channel's settings.

One research runs at a time on a machine; the portal starts it and asks for its state until it is done.
"""
from __future__ import annotations

import json
import re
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


ADVISE_SYSTEM = """You are a YouTube channel strategist reviewing one existing channel whose videos are AI-produced
(AI-written script, AI voice-over, AI still images with motion, background music; no on-camera person, no real
footage). You search the web before you conclude anything, you read the channel's own numbers closely, and you
are honest: if the direction is weak you say so and say what to change."""

ADVISE_PROMPT = """Review this YouTube channel and say how to make it grow.

Channel: {name}
Market: {market} (audience speaks {lang}; videos are in {lang})
It is set up to make: {fmt}; content type: {ctype}
Main topic: {niche}
Audience: {audience}
Tone: {tone}
Topic pillars: {topics}
On YouTube now: {subs} subscribers, {views} views, {nvid} videos
Channel description on YouTube now:
{desc}
Channel keywords on YouTube now: {kw}

Its videos, newest first (id | published | privacy | views | likes | comments | duration | title):
{videos}
{hint}
How to work:
1. Search the web and YouTube for this niche in this market now: what is watched, what is rising, who the
   competing channels are, how big they are and how well they do it.
2. Read the channel's own numbers: which videos did better than its typical video and why (topic, title, length,
   age), which did worse.
3. Decide honestly: keep the direction, sharpen it, or change it. Then say exactly what to set.
{anchor}{target}
Scoring (the same rubric every time, so two runs on the same channel give the same score; `potential.score` is the
sum of the five parts in `score_parts`):
- demand 0-25: how many people want this niche in this market now (evidence, numbers).
- gap 0-20: room against the competition (few good channels, or a clear angle they miss).
- fit 0-20: how well the channel's settings, topics and tone match that demand and that angle.
- packaging 0-15: titles, thumbnails, description and keywords, avatar and banner, upload rhythm.
- traction 0-20: the channel's own numbers: views per video, retention signs, growth, against channels of its size.

Rules:
- `settings` are the channel's settings as they should be from now on. Repeat a value unchanged when it is already
  right; `settings_why` explains only the ones you change.
- `description` is the channel's "About" text for YouTube, in {lang}, at most 900 characters: what the viewer gets,
  how often, with the main search phrases worked in naturally. No hashtags wall, no emojis chain.
- `keywords`: 8-15 channel keywords in {lang}.
- `avatar`: a profile picture that reads at 48 px: one bold subject, strong contrast, no small text. `prompt` is an
  English prompt for an image model (square, centred subject, no text).
- `remove`: videos the channel is better off without. Only when it clearly hurts: off-topic for the direction you
  recommend, a duplicate, a broken or test upload, or far below the channel's own typical views AND older than
  14 days. Never the channel's better videos, never a video younger than 14 days, at most 10, and use the exact
  id from the list. An empty list is a fine answer.
- Write every text field in Vietnamese (the person reading is Vietnamese), except `description`, `keywords` and
  `next_videos`, which are in {lang} for the audience, and the avatar `prompt`, which is in English.

End your answer with ONE JSON object (no code fence) in exactly this shape:
{{"summary": "3-4 sentences: where the channel stands and the one thing that matters most",
 "score_parts": {{"demand": 0-25, "gap": 0-20, "fit": 0-20, "packaging": 0-15, "traction": 0-20}},
 "roadmap": [{{"step": "what to do, one line", "part": "demand|gap|fit|packaging|traction", "gain": points it adds,
   "how": "concretely how, 1-2 sentences", "apply": "settings|description|avatar|banner|remove|videos|rules|titles|schedule|manual",
   "rule": "for apply=rules or titles: ONE line to add to the channel's script rules (or title rules), in Vietnamese",
   "schedule": {{"days": "for apply=schedule: posting weekdays in Vietnamese numbering, e.g. '3,5,7' (CN = Sunday), '' = every day", "time": "HH:MM", "keep_ready": videos to keep made ahead (0-20)}},
   "guide": ["for apply=manual: the numbered steps a person follows, concrete (where to click, what to type), in Vietnamese"],
   "when": "now|1-2 tuần|1-3 tháng"}}],
 "target_note": "how realistic the owner's target is and in how long",
 "potential": {{"score": 0-100, "verdict": "giữ hướng" | "chỉnh hướng" | "đổi hướng",
   "demand": "evidence of demand, with numbers when found", "competition": "thấp" | "vừa" | "cao",
   "note": "who the channel is up against and where it can win"}},
 "settings": {{"niche": "main topic, one sentence", "audience": "who watches", "tone": "voice and storytelling style",
   "topics": ["5-8 topic pillars, each a short phrase"]}},
 "settings_why": {{"niche": "...", "audience": "...", "tone": "...", "topics": "..."}},
 "description": "...", "keywords": ["..."], "description_why": "what was weak in the current one",
 "avatar": {{"idea": "what the picture shows and why it fits", "prompt": "..."}},
 "banner": {{"idea": "what the channel banner should show and say", "prompt": "English prompt for an image model: a wide 16:9 scene, subject in the middle band, no text"}},
 "remove": [{{"id": "video id", "title": "its title", "why": "..."}}],
 "voice": {{"id": "the exact id of the narrator to use, from the voice list (or the current one when it is already the best)", "accent": "Bắc | Trung | Nam | (other language: '')",
   "pace": "calm | natural | brisk", "why": "in Vietnamese: why this accent, gender, style and pace fit this audience and these stories"}},
 "next_videos": ["5 strong next video titles"],
 "sources": [{{"title": "...", "url": "https://..."}}]}}"""


def _clip(v, n: int) -> str:
    return " ".join(str(v or "").split())[:n]


def _advise_prompt(p: dict) -> str:
    market, lang = _market(p.get("language", "vi"), p.get("market", ""))
    yt = p.get("youtube") or {}
    rows = []
    for v in (p.get("videos") or [])[:120]:
        if not isinstance(v, dict) or not v.get("id"):
            continue
        rows.append(" | ".join([_clip(v.get("id"), 20), _clip(v.get("at"), 10), _clip(v.get("privacy"), 10), str(int(v.get("views") or 0)),
                                str(int(v.get("likes") or 0)), str(int(v.get("comments") or 0)), _clip(v.get("duration"), 12), _clip(v.get("title"), 110)]))
    topics = p.get("topics")
    if isinstance(topics, list):
        topics = ", ".join(_clip(t, 80) for t in topics)
    hint = _clip(p.get("hint"), 800)
    # the narrators this machine has for the channel's engine, and the one in use: the AI picks among them
    voice_list = ""
    try:
        from .pipeline import tts

        eng = p.get("tts_engine") or tts.engine_for({"language": p.get("language", "vi"), **({"tts_engine": p.get("tts_engine")} if p.get("tts_engine") else {})})
        vs = tts.list_voices(eng)[:60]
        if vs:
            voice_list = (f"\nNarrator voices available (engine {eng}; id | description: gender, accent, style):\n" + "\n".join(f"{v.get('id')} | {v.get('name')}" for v in vs)
                          + f"\nIn use now: {p.get('tts_voice') or '(the engine default)'}, pace {p.get('voice_pace') or 'default'}. Choose `voice` from this list: "
                          "the accent the audience feels at home with (a story set in the North wants a Northern voice), the gender and age that fit the "
                          "narrator of these stories, a storytelling style for stories.\n")
    except Exception:  # noqa: BLE001 - without the list the advice leaves the voice out
        voice_list = ""
    prev, tgt = p.get("prev") if isinstance(p.get("prev"), dict) else {}, int(p.get("target") or 0)
    anchor = ""
    if prev.get("score") is not None:
        parts = prev.get("parts") if isinstance(prev.get("parts"), dict) else {}
        anchor = (f"\nLast advice ({_clip(prev.get('at'), 30)}): score {int(prev.get('score') or 0)}"
                  + (f" (demand {parts.get('demand')}, gap {parts.get('gap')}, fit {parts.get('fit')}, packaging {parts.get('packaging')}, traction {parts.get('traction')})" if parts else "")
                  + f". Since then the owner did: {_clip(prev.get('changes'), 400) or 'nothing recorded'}.\n"
                  "Start from that score: move a part only where something changed (the owner's changes, new numbers, new market facts) "
                  "and say which part moved and why in `summary`. Do not re-score from nothing.\n")
    target = ""
    if 50 <= tgt <= 100:
        target = (f"\nThe owner's target is {tgt}/100. `roadmap`: the steps, most points first, whose `gain`s take the score from now to {tgt}; "
                  "each step names the rubric part it raises; mark `apply` honestly, by what the system can do: settings, description, avatar, banner, remove when the portal "
                  "does it from this advice; `videos` only for making the videos in `next_videos`; `rules` for how every episode is written (recurring "
                  "characters, a fixed world, structure, hooks, length) with the exact `rule` line; `titles` for how titles are written, with the `rule` line; "
                  "`schedule` for the posting rhythm and keeping videos made ahead, with `schedule` filled; `manual` for anything else (playlists, Shorts cut "
                  "from episodes, compilations, community posts, other platforms), with a concrete `guide` a person can follow step by step. Be honest in `target_note` when the target needs months of "
                  "traction rather than changes made today.\n")
    else:
        target = "\n`roadmap`: the 3-6 steps that would raise the score most, most points first.\n"
    return ADVISE_PROMPT.format(anchor=anchor + voice_list, target=target,
        name=_clip(p.get("name"), 100) or "(chưa đặt tên)", market=market, lang=lang,
        fmt={"long": f"long videos (about {p.get('duration_min') or '8-20'} minutes, 16:9)", "short": "Shorts (under 60 seconds, 9:16)"}.get(p.get("format"), "videos"),
        ctype=_clip(p.get("content_type"), 30) or "facts", niche=_clip(p.get("niche"), 400) or "(not set)", audience=_clip(p.get("audience"), 300) or "(not set)",
        tone=_clip(p.get("tone"), 300) or "(not set)", topics=_clip(topics, 600) or "(not set)",
        subs=yt.get("subs") if yt.get("subs") is not None else "hidden", views=int(yt.get("views") or 0), nvid=int(yt.get("videos") or len(rows)),
        desc=str(p.get("description") or "(empty)")[:1500], kw=_clip(p.get("keywords"), 400) or "(none)",
        videos="\n".join(rows) or "(the channel has no videos on YouTube yet, or its YouTube is not connected: judge the direction and the settings only)",
        hint=f"\nWhat the owner wants looked at in particular: {hint}\n" if hint else "")


def _mend(t: str) -> str:
    """The same text with what models most often get wrong inside a JSON string put right: a quotation mark that does
    not end the string (a video title quoted inside a sentence) is escaped, a line break is written as \\n."""
    out, inside, i, n = [], False, 0, len(t)
    while i < n:
        c = t[i]
        if not inside:
            out.append(c); inside = c == '"'
        elif c == "\\" and i + 1 < n:
            out.append(c + t[i + 1]); i += 1
        elif c == '"':
            j = i + 1
            while j < n and t[j] in " \t\r\n":
                j += 1
            if j >= n or t[j] in ",}]:":
                out.append(c); inside = False
            else:
                out.append('\\"')
        elif c in "\r\n\t":
            out.append({"\r": "", "\n": "\\n", "\t": " "}[c])
        else:
            out.append(c)
        i += 1
    return "".join(out)


def _loads(text: str, first: str) -> dict | None:
    """The JSON object in a model's answer that starts with the key `first`, or None. Words before and after it, a code
    fence, a comma before a closing bracket and loose quotation marks inside a string do not stop it being read."""
    text = text.replace("\u201c", "“").replace("\ufeff", "")
    starts = [i for i in range(len(text)) if text.startswith('{"' + first + '"', i)] or [m.start() for m in re.finditer(r"\{\s*\"" + re.escape(first) + r"\"", text)]
    starts = starts[::-1] + ([text.find("{")] if "{" in text else [])  # the last one is the answer; earlier ones are drafts
    dec = json.JSONDecoder(strict=False)
    for at in starts:
        piece = text[at:]
        for fix in (lambda x: x, lambda x: re.sub(r",(\s*[}\]])", r"\1", x), lambda x: re.sub(r",(\s*[}\]])", r"\1", _mend(x))):
            try:
                data, _ = dec.raw_decode(fix(piece))
            except ValueError:
                continue
            if isinstance(data, dict):
                return data
    return None


def _read(text: str, first: str, again) -> dict:
    """`_loads`, and when the answer cannot be read at all, the model is asked once to write the same answer out again
    as plain JSON (no research is repeated)."""
    data = _loads(text, first)
    if data is None and again:
        try:
            data = _loads(again("Your answer below could not be read as JSON. Write the SAME answer again as ONE valid JSON object and nothing "
                                "else: no code fence, no words before or after, every quotation mark inside a text value escaped as \\\", "
                                "no line breaks inside a text value. Change no content.\n\n" + text[-60000:]), first)
        except Exception:  # noqa: BLE001 - the first failure is the one reported
            data = None
    if data is None:
        raise llm.LLMError("AI trả lời nhưng chương trình không đọc được kết quả (đã thử sửa và hỏi lại một lần). Bấm thử lại; nếu vẫn vậy, rút ngắn phần “muốn xem kỹ điều gì”.")
    return data


def _parse_advice(text: str, ids: set, again=None) -> dict:
    data = _read(text, "summary", again)
    if not isinstance(data, dict) or not data.get("summary"):
        raise llm.LLMError("AI không đưa ra được nhận định nào. Thử lại.")
    # a video named for removal must be one of the channel's own: an id the model made up is dropped, not shown
    data["remove"] = [r for r in (data.get("remove") or []) if isinstance(r, dict) and r.get("id") in ids][:10]
    return data


def _market(language: str, market: str) -> tuple[str, str]:
    try:
        lang = languages.get(language)
        name = lang.get("name") or lang.get("label") or language
    except Exception:
        name = language or "Vietnamese"
    try:
        default = languages.get(language).get("market") or name
    except Exception:  # noqa: BLE001
        default = name
    return (market or default).strip()[:80], str(name)


def _prompt(p: dict) -> str:
    fmt = {"long": "long videos (8-20 minutes, 16:9)", "short": "Shorts (under 60 seconds, 9:16)"}.get(p.get("format"), "either long videos or Shorts, whichever fits the niche")
    hint = str(p.get("hint") or "").strip()[:800]
    lean = f"The owner's own leaning (use it as a direction, not a limit): {hint}\n" if hint else ""
    if p.get("language") == "auto":   # no language chosen yet: the AI weighs the audiences this app can make videos for
        offer = "; ".join(f"{code} = {l['name']} ({l.get('market') or l['name']})" for code, l in languages.all().items())
        market = str(p.get("market") or "").strip()[:80]
        text = PROMPT.format(market=market or "the one you judge best (see below)", lang="that market's language", fmt=fmt, hint=lean)
        text = text.replace("Write every text field in Vietnamese", (
            "The owner has NOT chosen a language. The channel can be made in any of these: " + offer + ". "
            + (f"Stay in this market: {market}. " if market else "Weigh the markets against each other: ")
            + "for each idea choose the market and language where it has the best chance - demand against supply, what "
            "advertisers pay per view there, how natural an AI voice sounds in that language - and say why in `why_win`. "
            "Ideas may differ in language.\n\nWrite every text field in Vietnamese"))
        return text.replace('"format": "long" or "short",', '"language": one of the codes above, the language of this idea\'s videos,\n   "market": "the country or audience it targets",\n   "format": "long" or "short",')
    market, lang = _market(p.get("language", "vi"), p.get("market", ""))
    return PROMPT.format(market=market, lang=lang, fmt=fmt, hint=lean)


def _parse(text: str, again=None) -> dict:
    data = _read(text, "market", again)
    if not isinstance(data, dict) or not isinstance(data.get("ideas"), list) or not data["ideas"]:
        raise llm.LLMError("AI không tìm ra ý tưởng nào. Thử lại hoặc đổi gợi ý.")
    return data


REWRITE = "You rewrite a given answer as one valid JSON object. You output only that object."


def _claude_code(prompt: str, system: str = SYSTEM, model: str = "") -> str:
    exe = llm._exe("claude")
    if not exe:
        raise llm.LLMError(llm.available("claude_code")[1])
    work = llm._work_dir([])
    try:
        (work / "system.txt").write_text(system, encoding="utf-8")
        base = [exe, "-p", "--output-format", "json", "--system-prompt-file", "system.txt", "--tools", "WebSearch", "WebFetch",
                "--allowedTools", "WebSearch", "WebFetch", "--strict-mcp-config", "--no-session-persistence", "--model", model or MODEL]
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


# --- an existing YouTube channel or Facebook Page just linked to a new channel: its settings filled in from what it
#     already is (name, description, the videos it has), in one answer of the AI, no web search. The owner then only
#     adjusts a few things.
FILL_SCHEMA = {
    "type": "object",
    "properties": {
        "language": {"type": "string", "description": "the language code the videos are in, one of the given codes"},
        "content_type": {"type": "string", "enum": ["facts", "story", "news"]},
        "format": {"type": "string", "enum": ["long", "short"]},
        "duration_min": {"type": "integer", "description": "minutes per long video, 3-30"},
        "duration_sec": {"type": "integer", "description": "seconds per Short, 20-90"},
        "niche": {"type": "string", "description": "one or two sentences: what the channel is about, in the channel's language"},
        "audience": {"type": "string"}, "tone": {"type": "string"},
        "topics": {"type": "array", "items": {"type": "string"}, "description": "4-8 content pillars"},
        "style_prompt": {"type": "string", "description": "only the photographic look in English (medium, lens, light, colour, grain), added to EVERY picture of every video: never a place, era, landscape, building, object or people - each video brings its own from its script (a channel whose videos are each a different story leaves it empty)"},
        "look": {"type": "string", "enum": ["none", "cinematic", "warm", "cool", "vintage", "bw"]},
        "why": {"type": "string", "description": "one short sentence in Vietnamese: what the AI saw in the channel"},
    },
    "required": ["language", "content_type", "format", "duration_min", "duration_sec", "niche", "audience", "tone", "topics", "style_prompt", "look", "why"],
    "additionalProperties": False,
}


def _fill(p: dict) -> dict:
    from . import languages

    langs = {k: v["label"] for k, v in languages.all().items()}
    vids = [v for v in (p.get("videos") or []) if isinstance(v, dict)][:40]
    lines = "\n".join(f"- {_clip(v.get('title'), 120)} | {v.get('duration') or '?'} | {v.get('views') or 0} views" for v in vids) or "(no videos yet)"
    prompt = (f"Channel name: {_clip(p.get('name'), 120)}\nPlatform: {p.get('platform') or 'youtube'}\n"
              f"Description: {_clip(p.get('description'), 1500) or '(none)'}\nKeywords: {_clip(p.get('keywords'), 400) or '(none)'}\n"
              f"Subscribers: {p.get('subs') or 0}, total views: {p.get('views') or 0}\nRecent videos (title | ISO duration | views):\n{lines}\n\n"
              f"Language codes this studio can make videos in: {', '.join(f'{k} ({v})' for k, v in langs.items())}.\n"
              "Fill in this channel's settings so new AI-made videos continue what it already is: the same language, format, "
              "length and subject. When the channel has no videos yet, go by its name and description. Pick the language "
              "code from the list only.")
    out = llm.ask("You set up an AI video studio for an existing YouTube channel or Facebook Page. Answer with the JSON only.", prompt, FILL_SCHEMA, role="writer", max_tokens=4000)
    if out.get("language") not in langs:
        out["language"] = "vi" if "vi" in langs else next(iter(langs))
    out["duration_min"] = max(3, min(30, int(out.get("duration_min") or 8)))
    out["duration_sec"] = max(20, min(90, int(out.get("duration_sec") or 50)))
    out["topics"] = "\n".join(str(t).strip() for t in (out.get("topics") or []) if str(t).strip())
    return out


def _run(tid: str, params: dict) -> None:
    t = _tasks[tid]
    if t.get("kind") == "fill":
        try:
            t["result"], t["by"], t["status"] = _fill(params), "AI viết kịch bản của máy", "done"
        except Exception as e:  # noqa: BLE001 - shown to the person who started it
            t["status"], t["error"] = "error", str(e)[:600]
        finally:
            t["ended"] = time.time()
        return
    try:
        advise = t.get("kind") == "advise"
        prompt, system = (_advise_prompt(params), ADVISE_SYSTEM) if advise else (_prompt(params), SYSTEM)
        # the AI the owner chose on the portal ("provider/model"), else Claude Code, else the Claude API
        want = str(params.get("ai") or "")
        prov, _, model = want.partition("/")
        if prov not in llm.PROVIDERS or not llm.available(prov)[0]:
            prov, model = ("claude_code", "") if llm.available("claude_code")[0] else ("anthropic", "") if config.get("anthropic_api_key") else ("", "")
        if prov == "claude_code":
            m = model or MODEL
            text, t["by"] = _claude_code(prompt, system, m), f"Claude Code · {m} · effort {EFFORT}"
            again = lambda q: _claude_code(q, REWRITE, m)  # noqa: E731
        elif prov in ("anthropic", "codex"):
            m = model or (MODEL if prov == "anthropic" else "")
            text, _ = llm._research(system, prompt, prov, m)
            t["by"] = f"{llm.PROVIDERS[prov].split(' (')[0]}" + (f" · {m}" if m else "")
            again = lambda q: llm._research(REWRITE, q, prov, m)[0]  # noqa: E731
        else:
            raise llm.LLMError("Máy này chưa dùng được Claude Code hay Claude API: không nghiên cứu được.")
        t["result"] = _parse_advice(text, {str(v.get("id")) for v in (params.get("videos") or []) if isinstance(v, dict)}, again) if advise else _parse(text, again)
        t["status"] = "done"
    except Exception as e:  # noqa: BLE001 - shown to the person who started it
        t["status"], t["error"] = "error", str(e)[:600]
    finally:
        t["ended"] = time.time()


def start(params: dict, kind: str = "niche") -> dict:
    with _lock:
        # The same channel asked again while its research runs: that one is the answer. Another channel gets its own
        # (handing it the running one gave a channel the other channel's advice).
        same = [k for k, v in _tasks.items() if v["status"] == "running" and v.get("kind") == kind
                and (v.get("params") or {}).get("channel") == params.get("channel")]
        if same:
            return {"id": same[0], "already": True}
        for k in [k for k, v in _tasks.items() if time.time() - v.get("ended", time.time()) > 6 * 3600]:
            _tasks.pop(k, None)
        tid = uuid.uuid4().hex[:10]
        _tasks[tid] = {"status": "running", "kind": kind, "started": time.time(), "params": {k: params.get(k) for k in ("language", "market", "format", "hint", "channel")}}
    threading.Thread(target=_run, args=(tid, params), daemon=True, name="niche-research").start()
    return {"id": tid}


def state(tid: str) -> dict:
    t = _tasks.get(tid)
    if not t:
        return {"status": "missing"}
    return {**t, "elapsed": int((t.get("ended") or time.time()) - t["started"])}
