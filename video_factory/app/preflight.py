"""The words of every picture read against the story BEFORE anything is drawn, with what the channel's rejected
pictures taught (learn.brief_lessons), and mended where they are wrong.

The owner, Tập 4 (2026-12-08): "check and learn at once, so that the next runs on a rented GPU do not draw again and
again - 7 $ on a rented GPU for nothing". Most of that morning's rejections were not the model's slips but words that
left out the winter sky, set a fence between the camera and the hands, or showed a face with no picture of it: each
was found only after its picture had been drawn and paid for. This costs AI calls, no GPU.

    python -m app.preflight VIDEO_ID [--all]      (reads and mends the storyboard of a video, as the drawing would)
"""
from __future__ import annotations

import hashlib
import re
import sys
from .threads import Pool as ThreadPoolExecutor

from . import cast, learn, llm, rules, sets
from .pipeline import script

BATCH = 6      # scenes per AI call
PARALLEL = 3


def set_words(sc: dict, text: str) -> None:
    """Mend the words the drawing reads (sets.words): the ones written from the blocking while it stands, else the
    director's own."""
    if sc.get("staged") and sc.get("staged_prompt") and sc.get("staged_for") == sets.blocking_key(sc):
        sc["staged_prompt"] = text
    else:
        sc["image_prompt"] = text


# "under a low grey sky with no sun and no blue": the model draws what is named, even after "no" (CFG 1). The review's
# first run on Tập 4 wrote it into 30 scenes, copied from a lesson that said it.
_NO_CLAUSE = re.compile(r",?\s+(?:with|and)\s+no\s+[^.,;]*|,?\s+without\s+[^.,;]*", re.I)


def positive(words: str) -> str:
    return _NO_CLAUSE.sub("", words)


def keeps_people(old: str, new: str, names: list[str]) -> bool:
    """A mend may not take a named person out of the picture: who is in it, where, comes from the floor plan and the
    references (the review moved Tập 4 scene 90 into a kitchen and left out Bà Nhung and Cường, still placed there)."""
    return all(n in new for n in names if n in old)


def _mark(sc: dict, lessons: list[str]) -> str:
    return hashlib.sha1((sets.words(sc) + "\n" + "\n".join(lessons)).encode()).hexdigest()[:12]


def review(ch: dict, sb: dict, todo: list[int], log=print) -> dict:
    """Review the words of scenes `todo` (indexes) not reviewed yet with these words and lessons; mend the faulty ones
    in sb. Returns {"read": n, "mended": [(scene index, problem)]}. A failed call leaves those scenes as they were."""
    cid = ch["id"]
    lessons = learn.brief_lessons(cid)
    scenes = sb.get("scenes") or []
    # (a spec scene's words are compiled from the director's spec, checked by code: scenespec.lint, never reworded)
    due = [i for i in todo if 0 <= i < len(scenes) and not scenes[i].get("spec") and scenes[i].get("brief_ok") != _mark(scenes[i], lessons)]
    if not due:
        return {"read": 0, "mended": []}
    who = cast.load(cid)
    # the people a mended brief must keep: the channel's cast, else the storyboard's own (never Tập 4's names)
    names = [c["name"] for c in who] or [str(c["name"]) for c in sb.get("cast") or [] if isinstance(c, dict) and c.get("name")]
    people = "; ".join(f"{c['name']}: {(c.get('look') or '')[:140]}" for c in who if c.get("look"))
    note = learn.brief_note(cid)
    log(f"Soát lời tả {len(due)} cảnh trước khi vẽ" + (f", với {len(lessons)} bài học của kênh" if lessons else "") + "...")

    def row(i: int) -> dict:
        sc = scenes[i]
        return {"scene": i + 1, "shot": sc.get("shot", ""), "narration": sc.get("narration", ""),
                "before": scenes[i - 1].get("narration", "") if i > 0 else "",
                "after": scenes[i + 1].get("narration", "") if i + 1 < len(scenes) else "",
                "words": sets.words(sc)}

    def story(i: int) -> str:
        told = " ".join(s.get("narration", "") for s in scenes[max(0, i - 40):i])
        return f"{sb.get('setting', '')} Characters: {people}. Told so far: ...{told[-2500:]}"

    batches = [due[k:k + BATCH] for k in range(0, len(due), BATCH)]

    def one(b: list[int]) -> list[dict]:
        try:
            with llm.channel(ch.get("config")):
                rows = [row(i) for i in b]
                more = str(rules.hook("review_note", "", rows) or "")   # data/rules/hooks.py, read live
                return script.review_briefs(rows, story(b[0]), note + (f"\n{more}" if more else ""),
                                            real_events=(ch.get("config") or {}).get("content_type") not in script.STORY_KINDS)
        except Exception as e:  # noqa: BLE001 - not reviewed: drawn as written, as before
            log(f"Chưa soát được lời tả cảnh {b[0] + 1}-{b[-1] + 1}: {str(e)[:120]}")
            return []

    mended = []
    with ThreadPoolExecutor(max_workers=PARALLEL, thread_name_prefix="preflight") as pool:
        for b, got in zip(batches, pool.map(one, batches)):
            ans = {int(s.get("scene", 0)) - 1: s for s in got}
            for i in b:
                if i not in ans:
                    continue
                s, sc = ans[i], scenes[i]
                words = positive(" ".join(str(s.get("words") or "").split()))
                if not s.get("ok") and words and words != sets.words(sc) and keeps_people(sets.words(sc), words, names):
                    sc.setdefault("words_before_review", sets.words(sc))
                    set_words(sc, words)
                    fitted, _ = sets.fit_to_words(cid, sb, sc)   # the blocking follows the mended words (#129)
                    sc.clear()
                    sc.update(fitted)
                    sc["brief_review"] = str(s.get("problem") or "")[:300]
                    mended.append((i, sc["brief_review"]))
                sc["brief_ok"] = _mark(sc, lessons)
    if mended:
        log(f"Soát lời tả: sửa {len(mended)}/{len(due)} cảnh trước khi vẽ - "
            + "; ".join(f"cảnh {i + 1}: {p[:80]}" for i, p in mended[:6]) + ("..." if len(mended) > 6 else ""))
    else:
        log(f"Soát lời tả: {len(due)} cảnh đều ổn.")
    return {"read": len(due), "mended": mended}


def main(argv: list[str]) -> int:
    from . import db, jobs

    vid = int(argv[0])
    v = db.get_video(vid)
    ch = db.get_channel(v["channel_id"])
    sb = jobs.load_storyboard(vid)
    n = len(sb["scenes"])
    todo = list(range(n)) if "--all" in argv else [i for i in range(n) if not jobs.scene_files(vid, i)[1].exists()]
    got = review(ch, sb, todo)
    jobs.save_storyboard(vid, sb)
    print(f"{got['read']} read, {len(got['mended'])} mended")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
