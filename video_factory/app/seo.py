"""A video found by the words people really type (owner, 2026-12-22: "phải nghiên cứu phương án SEO tốt").

What the platforms themselves say (read 2026-12-22): YouTube ranks a search by how well the title, description and the
video itself match it, then by how long people watch (support answer/16090438); tags "play a minimal role"
(answer/146402); one or two main words belong in both the title and the first lines of the description, which are all a
viewer sees before "more" (answer/12948449); up to three hashtags show by the title, over 60 none counts, and one that
is not about the video can take it down (answer/6390658). So: the main phrase in the title and the first line, a few
true hashtags (hashtags.py), no stuffing.

The phrases are not guessed: they are the completions of YouTube's own search box (hashtags.suggestions). On the day this
was written "phim ai trung quốc" completed to "... full", "... vietsub", "... tu tiên", "... cổ trang", and no title of
the Vietsub film channel had any of those words. Nothing here stops a video: no answer leaves the text as it was."""
from __future__ import annotations

import re

from . import hashtags

SCHEMA = {"type": "object", "properties": {"phrase": {"type": "string"}, "title": {"type": "string"}, "summary": {"type": "string"},
                                           "tags": {"type": "array", "items": {"type": "string"}}, "hashtags": {"type": "array", "items": {"type": "string"}}},
          "required": ["phrase", "title", "summary", "tags", "hashtags"], "additionalProperties": False}
# an episode, a season, a whole series: said by the first title, never lost by the second
MARK = re.compile(r"(?:Tập|Mùa|Phần|Ep(?:isode)?\.?|Season|Part|Folge|Odcinek|Episodul|第)\s*\d+(?:\s*[-–]\s*\d+)?|Trọn bộ|Full bộ", re.I)


def typed(seeds: list[str], lang: str, suggest=None, most: int = 8) -> dict[str, list[str]]:
    """{phrase: what people type after it}, for the phrases the search box knows."""
    suggest = suggest or hashtags.suggestions
    out = {}
    for s in list(dict.fromkeys(str(x).strip() for x in seeds if str(x or "").strip()))[:most]:
        got = suggest(s, lang)
        if got:
            out[s] = got
    return out


def listing(found: dict[str, list[str]]) -> str:
    return "\n".join(f"- {s}: {' | '.join(v[:10])}" for s, v in found.items())


def note(seeds: list[str], lang: str, suggest=None) -> str:
    """For whoever writes a title: what this subject's viewers type ("" when it cannot be asked)."""
    rows = listing(typed(seeds, lang, suggest))
    return ("" if not rows else
            "\nSEARCH: what people type into YouTube about this subject, the most typed first in each row. Where one of these "
            "phrases is true of this video, let the title carry its words, near the front and as part of a natural sentence; a "
            f"title that wins the click still comes first, and words are never piled up for search.\n{rows}\n")


def polish(pack: dict, ch: dict, about: str = "", lang: str = "vi", ask=None, suggest=None, log=lambda m: None) -> dict:
    """A republished film's title, description, tags and hashtags with the words its viewers search by."""
    if not pack or not str(pack.get("title") or "").strip():
        return pack
    title = str(pack["title"]).strip()
    found = typed([*(pack.get("tags") or [])[:7], re.split(r"[:|–-]", title)[0]], lang, suggest)
    if not found:
        return pack
    if ask is None:
        from . import llm

        ask = llm.ask
    from . import languages

    rules = str((ch.get("config") or {}).get("title_rules") or "").strip()
    marks = list(dict.fromkeys(m.strip() for m in MARK.findall(title)))
    try:
        name = languages.get(lang)["name"]
        out = ask(
            f"You prepare a film for YouTube and Facebook search, for viewers who read {name}; everything you write is in natural {name}. "
            "You get its draft title and line, and what people really type into the search box (in each row the most typed first). "
            "First pick `phrase`: the typed phrase with the most demand that is TRUE of this film (its kind, its origin, its form), "
            "never one naming another film, actor or genre.\n"
            "`title`: at most 80 characters. The film's own name and hook first, then the phrase's words worked in as a viewer would "
            "say them, once, after a dash or a bar when they do not fit the sentence. Keep every episode, season or 'whole series' "
            "mark of the draft exactly. No tag in brackets (it is added by itself), no capitals shouting, no words piled up.\n"
            "`summary`: 2-3 short sentences, at most 350 characters. The first one hooks AND carries the phrase naturally (it is all "
            "that shows before 'more'); the next says what the film is about without giving its end; warm, as a fan would write. No "
            "hashtags, no links, no list of keywords, no maker's name.\n"
            "`tags`: 10-14 search phrases true of this film, the typed ones first. `hashtags`: 6 without '#', one joined word each, "
            f"as {name} viewers write them (Vietnamese: lower case, no accents), 1-2 for the film's name and the rest for its kind; "
            "nothing generic (viral, fyp, xuhuong) and nothing untrue: a misleading one can take the video down."
            + (f"\nThe owner's rules for titles (they win over all of the above): {rules}" if rules else ""),
            f"DRAFT TITLE: {title}\nDRAFT LINE: {pack.get('summary') or ''}\nOTHER TITLES: {' / '.join((pack.get('title_options') or [])[:4])}\n"
            f"ABOUT THE FILM: {about[:1800]}\n\nWHAT PEOPLE TYPE\n{listing(found)}",
            SCHEMA, max_tokens=1500)
    except Exception as e:  # noqa: BLE001 - the draft stands
        log(f"SEO: chưa hỏi được ({str(e)[:100]}), giữ tiêu đề và mô tả đầu.")
        return pack
    new, done = str(out.get("title") or "").strip(), dict(pack)
    if new and len(new) <= 90 and all(m.casefold() in new.casefold() for m in marks):
        done["title"] = new
        done["title_options"] = [t for t in dict.fromkeys([title, *(pack.get("title_options") or [])]) if t != new][:5]
    if str(out.get("summary") or "").strip():
        done["summary"] = str(out["summary"]).strip()[:420]
    tags = [str(t).strip().lstrip("#") for t in out.get("tags") or [] if str(t).strip()]
    if len(tags) >= 5:
        done["tags"] = tags[:15]
    hot = hashtags.clean(out.get("hashtags"))
    if len(hot) >= 3:
        done["hashtags"] = done["hot_tags"] = hot[:6]
    done["search_phrase"] = str(out.get("phrase") or "").strip()[:80]
    return done
