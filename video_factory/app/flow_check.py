"""A made clip looked at against its script before it goes into the episode.

Tập 5 (owner, 2026-12-12): 18 clips had people on the wrong side of the tea stall's counter, a second Ba Tu, a stranger,
a second table and telephone, Cuong with black hair or the wrong shirt, a night scene in daylight, a scene in another
place. None of that was caught before the owner watched the episode. Here two frames of every scene in a clip are
shown to the visual AI with what the script says about that scene; its answer is compared here, in code, with the
staging: who may be seen, which side of a counter each one stands on, how many telephones, the light, the place.

    python -m app.flow_check <project id> <flow out dir> s020 [s141 ...] [--file s020=path.mp4]
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from . import config, llm
from .flow_pack import _ascii, _base, _in_frame, sides_of, stand_ins
from .dreamina_pack import _channel

SYSTEM = ("You check frames of a 2D hand-drawn animated film against its script. Answer only from what you see in the "
          "frames; when you cannot tell, say so (\"unsure\"). Never guess to please the script.")

SCHEMA = {
    "type": "object",
    "properties": {
        "frames": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "frame": {"type": "integer"},
                "people": {"type": "array", "items": {
                    "type": "object",
                    "properties": {
                        "who": {"type": "string", "description": "one of the listed names, or 'unknown' for anyone who matches none of them"},
                        "side": {"type": "string", "enum": ["front", "behind", "a", "b", "none", "unsure"],
                                 "description": "which side of the dividing thing (see the brief) this person stands on"},
                        "hair": {"type": "string", "description": "hair colour as seen: black, grey, white, covered, unsure"},
                        "clothes": {"type": "string"},
                    },
                    "required": ["who", "side", "hair", "clothes"]}},
                "telephones": {"type": "integer"},
                "counters": {"type": "integer", "description": "how many separate counters or tables the people stand at"},
                "light": {"type": "string", "enum": ["day", "dusk", "night", "unsure"]},
                "place_ok": {"type": "boolean", "description": "the frame shows the place described in the brief"},
                "place_seen": {"type": "string"},
            },
            "required": ["frame", "people", "telephones", "counters", "light", "place_ok", "place_seen"]}},
    },
    "required": ["frames"],
}


def norm(name: str) -> str:
    return _ascii(_base(str(name or ""))).strip().lower()


def _light(time_words: str) -> str:
    t = time_words.lower()
    return "night" if "night" in t or "midnight" in t else "dusk" if any(w in t for w in ("evening", "dusk")) else "day"


def _frames(video: Path, times: list[float], dst: Path) -> list[Path]:
    out = []
    for k, t in enumerate(times):
        f = dst / f"f{k}.jpg"
        subprocess.run([config.find_tool("ffmpeg") or "ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(video),
                        "-frames:v", "1", "-vf", "scale=960:-2", "-q:v", "3", str(f)], check=True)
        out.append(f)
    return out


def expect(sb: dict, cid: int, scene_no: int) -> dict:
    """What the script says one scene shows: who, which side of what, the light, the place."""
    sc = sb["scenes"][scene_no - 1]
    stand_in = stand_ins(sb, cid)
    framed = _in_frame(sc, stand_in)
    plan = ((sb.get("sets") or {}).get("plans") or {}).get(sc.get("place") or "")
    st = sc.get("staged") or {}
    on = stand_in.get(st.get("on") or "", st.get("on") or "")
    here = {_base(x) for x in framed} | {_base(q.get("who") or "") for q in st.get("present") or [] if isinstance(q, dict)}
    place = sc.get("place") or ""
    # the subject is somewhere else (flow_pack's "away": s085, Thinh at the mine's telephone): judged on that picture
    if on and _base(on) not in here and sc.get("image_prompt") and any(_base(on) == _base(c.get("name") or "")
                                                                       for c in sb.get("cast") or [] if isinstance(c, dict)):
        framed, place, plan = [on], f"elsewhere, as the director drew it: {sc['image_prompt'][:300]}", None
    return {"scene": scene_no, "people": framed, "sides": sides_of(sc, plan, stand_in, framed),
            "light": _light(str(st.get("time") or "")), "place": place,
            "insert": st.get("frame") == "insert" or sc.get("shot") == "object",
            "close": sc.get("shot") in ("close", "extreme_close"), "on": on}


def brief(exp: dict, looks: dict[str, str]) -> str:
    who = "; ".join(f"{_ascii(_base(x))}: {looks.get(x) or looks.get(_base(x)) or ''}".strip() for x in exp["people"])
    out = [f"The place: {exp['place']}. Light the script asks for: {exp['light']}."]
    out.append("List only people whose head or body is in the frame; a hand or forearm reaching in at the edge is not a "
               "person to list (s072's insert of hands at the telephone).")
    out.append(f"People the script allows in this shot: {who or 'nobody (an insert of a thing)'}. A close shot may show "
               "fewer of them; anyone else is 'unknown'. Name a person only when face, hair and clothes match the "
               "description; two people may match the same description only if they really look alike.")
    for s in exp["sides"]:
        if "front" in s:   # named by the place, not the camera: the AI has a landmark to judge by
            fw = f" (the {s['front_lm']} side)" if s.get("front_lm") else ""
            bw = f" (the {s['behind_lm']} side)" if s.get("behind_lm") else ""
            out.append(f"Dividing thing: the {s['what']}. side 'front' = in front of it{fw}; 'behind' = behind it{bw}.")
        else:
            out.append(f"Dividing thing: the {s['what']}. Say 'a' for one side of it and 'b' for the other, the same "
                       "letter for people on the same side; the check compares who shares a side.")
    if not exp["sides"]:
        out.append("There is no dividing thing to judge here: side 'none' for everyone.")
    return " ".join(out)


def judge(exp: dict, seen: list[dict], cuong_like: set[str]) -> list[str]:
    """Faults, in the owner's words, from what the AI saw against what the script says. A person the script puts in
    the shot and no frame shows is missing (a close shot needs only its subject)."""
    faults: list[str] = []
    allowed = {norm(x) for x in exp["people"]}
    seen_any: set[str] = set()
    for fr in seen:
        n = fr.get("frame", 0)
        for p in fr.get("people") or []:
            p["who"] = norm(p.get("who")) if norm(p.get("who")) in allowed else p.get("who")
            seen_any.add(p["who"])
        names = [p["who"] for p in fr.get("people") or []]
        unknown = [p for p in fr.get("people") or [] if p["who"] not in allowed]
        if unknown:
            faults.append(f"khung {n}: thừa {len(unknown)} người lạ ({', '.join(str(p.get('clothes') or '?')[:40] for p in unknown)})")
        twice = sorted({x for x in names if names.count(x) > 1 and x in allowed})
        if twice:
            faults.append(f"khung {n}: {', '.join(twice)} xuất hiện hai lần")
        if fr.get("telephones", 0) > 1:
            faults.append(f"khung {n}: có {fr['telephones']} cái điện thoại (chỉ được một)")
        if fr.get("counters", 0) > 1:
            faults.append(f"khung {n}: có {fr['counters']} cái quầy/bàn")
        if exp["light"] != "day" and fr.get("light") == "day":
            faults.append(f"khung {n}: kịch bản là {exp['light']} mà hình là ban ngày")
        if exp["light"] == "day" and fr.get("light") == "night":
            faults.append(f"khung {n}: kịch bản là ban ngày mà hình là ban đêm")
        if not fr.get("place_ok", True):
            faults.append(f"khung {n}: sai bối cảnh ({str(fr.get('place_seen') or '')[:80]})")
        for p in fr.get("people") or []:
            if p["who"] in cuong_like and str(p.get("hair") or "").strip().lower() == "black":
                faults.append(f"khung {n}: {p['who']} tóc đen (phải xám)")
            for s in exp["sides"]:
                if "front" in s:
                    want = "front" if p["who"] in {norm(x) for x in s["front"]} else "behind" if p["who"] in {norm(x) for x in s["behind"]} else ""
                    if want and p.get("side") not in (want, "unsure", "none"):
                        faults.append(f"khung {n}: {p['who']} đứng sai phía {s['what']} (thấy '{p['side']}', phải '{want}')")
        for s in exp["sides"]:   # no keeper's side: people the script keeps apart must not share a letter
            if "a" in s:
                side = {p["who"]: p.get("side") for p in fr.get("people") or [] if p.get("side") in ("a", "b")}
                a = {side[norm(x)] for x in s["a"] if norm(x) in side}
                b = {side[norm(x)] for x in s["b"] if norm(x) in side}
                if a & b:
                    faults.append(f"khung {n}: người hai bên {s['what']} lại đứng cùng một phía")
    # missing: never in an insert (hands, a thing); a close shot needs only its subject; a missing person and a
    # stranger in the same frames are one fault - the AI did not know the far or turned-away person (s141)
    need = set() if exp.get("insert") else {norm(exp["on"])} if exp.get("close") and exp.get("on") else allowed
    missing = sorted(x for x in need - seen_any if x)
    if seen and missing:
        strangers = [i for i, f in enumerate(faults) if "người lạ" in f]
        if strangers:
            for i in reversed(strangers):
                faults.pop(i)
            faults.append(f"không nhận ra {', '.join(missing)}: có người lạ thay vào (vẽ sai mặt/áo, hoặc AI không nhìn rõ)")
        else:
            faults += [f"thiếu {x}" for x in missing]
    return list(dict.fromkeys(faults))


def check_clip(pid: int, out: Path, clip: str, video: Path | None = None) -> dict:
    sb = json.loads((config.DATA / "projects" / str(pid) / "storyboard.json").read_text(encoding="utf-8"))
    cid = _channel(pid, sb)
    entry = next((c for c in json.loads((out / "clips.json").read_text(encoding="utf-8")) if c["clip"] == clip), None)
    if entry is None:
        raise SystemExit(f"{clip}: không có trong clips.json")
    video = video or out / entry["file"]
    # the people as the clips were made with them: out/assets.json, flow_pack's own list (every Character's description)
    items = json.loads((out / "assets.json").read_text(encoding="utf-8")).get("items") or []
    chars = [it for it in items if it.get("type") == "Character"]
    looks = {it["who"]: (it.get("description") or "")[:420] for it in chars}
    looks.update({_base(it["who"]): v for it in chars for v in [looks[it["who"]]] if _base(it["who"]) not in looks})
    # grey hair that Flow tends to draw black (Cuong); not Ba Suu's "grey-streaked black hair", not a covered head
    cuong_like = {norm(it["who"]) for it in chars
                  if re.search(r"\b(grey|gray|salt-and-pepper)\b(?![^.,;]*\bblack\b)[^.,;]*\bhair\b", it.get("description") or "", re.I)
                  and not re.search(r"\bhair always hidden\b", it.get("description") or "", re.I)}
    plan = ((sb.get("sets") or {}).get("plans") or {})
    report = {"clip": clip, "scenes": []}
    with tempfile.TemporaryDirectory() as tmp:
        for ln in entry["lines"]:
            exp = expect(sb, cid, ln["scene"])
            marks = [str(lm.get("what")) for lm in (plan.get(exp["place"]) or {}).get("landmarks") or []][:10]
            if marks:
                exp["place"] += " (" + ", ".join(dict.fromkeys(marks)) + "; a close shot may show only a corner of it or what lies behind the people)"
            a, d = float(ln["at"]), float(ln["seconds"])
            frames = _frames(video, [a + d * 0.3, a + d * 0.85], Path(tmp))
            got = llm.ask(SYSTEM, brief(exp, looks) + " Look at the frames in order (frame 0, frame 1) and report each.",
                          SCHEMA, role="visual", images=frames, max_tokens=4000)
            faults = [] if exp["insert"] and not exp["people"] and not got.get("frames") else judge(exp, got.get("frames") or [], cuong_like)
            report["scenes"].append({"scene": ln["scene"], "faults": faults, "seen": got.get("frames")})
    report["faults"] = [f"cảnh {s['scene']}: {f}" for s in report["scenes"] for f in s["faults"]]
    return report


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    pid, out = int(argv[0]), Path(argv[1])
    files = dict(a.split("=", 1) for a in argv[argv.index("--file") + 1:] if "=" in a) if "--file" in argv else {}
    clips = [a for a in argv[2:] if not a.startswith("--") and "=" not in a]
    bad = 0
    for c in clips:
        r = check_clip(pid, out, c, Path(files[c]) if c in files else None)
        (out / "clips" / f"{c}.check.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{c}: " + ("ỔN" if not r["faults"] else "LỖI\n  " + "\n  ".join(r["faults"])), flush=True)
        bad += bool(r["faults"])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
