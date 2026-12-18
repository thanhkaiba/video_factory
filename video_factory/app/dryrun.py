"""The picture flow rehearsed on this PC, with no GPU and no picture drawn: every scene's brief is built by the same
code the drawing uses (jobs.set_brief), with what its picture check will be told (jobs._seen_as), and read by code for
what makes a picture come out wrong. Run before a video is drawn, or after a change to the staging code:

    python -m app.dryrun VIDEO_ID [--write DIR] [--sheets]     (DIR gets one NNN.txt per scene: the brief exactly as sent)

Made on 2026-12-07 after Tập 4: 109 of its 181 briefs contradicted themselves and each was found only after its
picture had been paid for and looked at."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from . import cast, config, db, jobs, layout, sets
from .pipeline import images

_NEG = re.compile(r"\b(?:no|not|never|without|nobody)\b", re.I)
KINDS = {
    "unstaged": "a place with a floor plan, but the scene is drawn from words alone",
    "words": "the words do not fit the computed blocking",
    "negative": "negative words reach the model (it draws what they name)",
    "shot": "drawn under another shot than it is framed",
    "look": "a look for another moment of the story (cast_as) with nobody of that name in view",
    "seat": "someone sits, and nothing says on what",
    "faces": "a named person facing the viewer has no face reference",
    "long": "a very long brief (the model loses its end)",
}


def briefs(ch: dict, cfg: dict, sb: dict, size: tuple[int, int]) -> list[dict]:
    """Every scene's brief as the drawing gets it: {scene, prompt, refs: [what], check: the scene as its check reads it}."""
    boxes = str(cfg.get("image_workflow") or config.get("image_workflow") or "").startswith("flux3_klein") and cfg.get("layout_boxes", True) is not False
    rows = []
    for i, sc in enumerate(sb["scenes"]):
        prompt, got = jobs.set_brief(ch, cfg, sb, sc, size, boxes)
        rows.append({"scene": i + 1, "prompt": prompt, "refs": [t for t, _ in got], "check": jobs._seen_as(sb, sc)})
    return rows


def findings(sb: dict, rows: list[dict]) -> list[dict]:
    """What code can see is wrong in the briefs, before any picture: [{scene, kind, what}]."""
    plans = (sb.get("sets") or {}).get("plans") or {}
    names = sorted({w for sc in sb["scenes"] for w in sc.get("cast") or []})
    out = []

    def add(n: int, kind: str, what: str = "") -> None:
        out.append({"scene": n, "kind": kind, "what": what})

    for row, sc in zip(rows, sb["scenes"]):
        n, st, shot = row["scene"], sc.get("staged") or {}, sc.get("shot") or ""
        figs = layout.people(sc.get("layout"))
        if sc.get("place") in plans and not st and shot != "pov" and (sc.get("cast") or shot not in ("object", "hands")):
            add(n, "unstaged", f"{shot}, cast {sc.get('cast') or []}")
        if st:
            off = [m for m in sets.words_off(sc, sets.words(sc), names) if "negative" not in m]
            if off:
                add(n, "words", "; ".join(off))
            frame = st.get("frame")
            if frame and (shot in ("hands", "object")) != (frame == "insert") or (frame == "close" and shot != "close"):
                add(n, "shot", f"shot {shot}, framed {frame}")
            inview = {f["who"] for f in figs} | {st.get("on") or ""}
            for a, b in (sc.get("cast_as") or {}).items():
                if a not in inview:
                    add(n, "look", f"{a} as {b}")
            for f in figs:
                if f.get("pose") == "sit" and not f.get("seat") and (plans.get(sc.get("place")) or {}).get("indoor"):
                    add(n, "seat", f["who"])
            if frame in ("medium", "close", "over_shoulder"):
                for f in figs:
                    if f.get("facing") != "back" and f["who"] in names and not any(f["who"] in t for t in row["refs"]):
                        add(n, "faces", f["who"])
        neg = sorted({m.group(0).lower() for m in _NEG.finditer(images.positive(row["prompt"]) if not st else row["prompt"])})
        if neg and st:
            add(n, "negative", ", ".join(neg))
        if len(row["prompt"]) > 6500:
            add(n, "long", f"{len(row['prompt'])} characters")
    return out


def sheets(ch: dict, sb: dict) -> dict[str, dict[str, str]]:
    """Each character of the episode: their reference pictures read against their look (an AI look, no GPU):
    {name: {view: what to change}} for those that disagree. Every scene copies these pictures."""
    out = {}
    for who in cast.load(ch["id"]):
        if who["name"] not in sets.cast_in(sb):
            continue
        files = {v: f for v in sets.VIEWS if (f := sets.pic(ch["id"], who["name"], v)).exists()}
        bad = sets._check_set(ch, who, files) if files else {"portrait": "no reference picture"}
        if bad:
            out[who["name"]] = bad
    return out


def report(sb: dict, rows: list[dict]) -> str:
    found = findings(sb, rows)
    lines = [f"{len(rows)} scenes rehearsed; {len({f['scene'] for f in found})} with something to look at."]
    for kind, about in KINDS.items():
        hits = [f for f in found if f["kind"] == kind]
        if hits:
            lines.append(f"\n== {kind}: {about} ({len(hits)})")
            lines += [f"   scene {f['scene']}: {f['what'][:200]}" for f in hits]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    vid = int(argv[1])
    v = db.get_video(vid)
    ch = db.get_channel(v["channel_id"])
    cfg = ch["config"]
    config.use_channel(cfg)
    sb = jobs.load_storyboard(vid)
    sb["_looks"] = {c["name"]: c.get("look", "") for c in cast.load(ch["id"])}
    sb["_faces"] = jobs.face_files(ch["id"])
    rows = briefs(ch, cfg, sb, images.size_for(cfg.get("format") or "16:9"))
    if "--write" in argv:
        out = Path(argv[argv.index("--write") + 1])
        out.mkdir(parents=True, exist_ok=True)
        for r in rows:
            (out / f"{r['scene']:03d}.txt").write_text(
                "REFERENCES:\n" + "\n".join(f"  - {t}" for t in r["refs"]) + f"\n\nPROMPT:\n{r['prompt']}\n\nTHE CHECK IS TOLD:\n"
                + json.dumps({k: r["check"].get(k) for k in ("image_prompt", "blocking", "people")}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(report(sb, rows))
    if "--sheets" in argv:
        bad = sheets(ch, sb)
        print()
        print(f"== reference sheets against the looks: {len(bad)} character(s) to draw again")
        for name, views in bad.items():
            print(f"   {name}: " + "; ".join(f"{v}: {m}" for v, m in views.items()))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
