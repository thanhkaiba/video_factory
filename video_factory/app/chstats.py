"""How a channel's videos get made, in numbers, for its overview page: how long a video takes (average, shortest,
longest), how long each step takes, where videos fail most, what the script reviewer keeps pointing at, and the
problems met most often.

Times come from stage_log (db.update_video notes when each step begins and each status is reached); a video made
before that table existed has no step times and is left out of them.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict

from . import config, db

DONE = ("review", "scheduled", "published", "done")
STEP_NAMES = {"research": "Tìm tư liệu", "script": "Viết kịch bản", "voice": "Đọc giọng", "refs": "Ảnh tham khảo", "sheets": "Duyệt ảnh mẫu",
              "images": "Vẽ ảnh", "clips": "Clip AI", "thumbnail": "Thumbnail", "music": "Nhạc nền", "sound": "Âm thanh", "render": "Dựng video", "upload": "Đăng"}


def _spread(xs: list[float]) -> dict | None:
    if not xs:
        return None
    return {"n": len(xs), "avg": round(sum(xs) / len(xs)), "min": round(min(xs)), "max": round(max(xs))}


def _log(vids: list[int]) -> dict[int, list[tuple[str, float]]]:
    out: dict[int, list[tuple[str, float]]] = defaultdict(list)
    if not vids:
        return out
    with db.conn() as c:
        q = f"SELECT video_id, what, ts FROM stage_log WHERE video_id IN ({','.join('?' * len(vids))}) ORDER BY ts"
        for r in c.execute(q, vids):
            out[r["video_id"]].append((r["what"], r["ts"]))
    return out


def _issues(vid: int) -> list[dict]:
    from . import jobs

    try:
        sb = json.loads((jobs.project_dir(vid) / "storyboard.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return list((sb.get("review") or {}).get("issues") or [])


def _kind_of(problem: str) -> str:
    """A reviewer's note sorted into a few plain groups, so the page can say what comes back most."""
    p = problem.lower()
    for name, words in (("Sai sự thật / lịch sử", ("fact", "accura", "histor", "sai sự", "date", "anachron")),
                        ("Nhịp chậm, lặp ý", ("pacing", "repet", "redundan", "slow", "lặp", "drag")),
                        ("Mở đầu chưa cuốn", ("hook", "opening", "intro", "mở đầu")),
                        ("Lời thoại / giọng văn", ("dialog", "tone", "voice", "wording", "awkward", "phrasing", "câu")),
                        ("Mạch truyện, logic", ("logic", "plot", "continu", "consisten", "mạch", "transition")),
                        ("Mô tả cảnh / hình ảnh", ("visual", "image", "scene description", "prompt", "shot")),
                        ("Kết thúc", ("ending", "conclusion", "outro", "kết"))):
        if any(w in p for w in words):
            return name
    return "Khác"


def _earlier(cid: int) -> dict:
    """Videos the channel made on another machine before this one (data/backfill/chstats_<cid>.json, made once from
    that machine's log): their step times, failures, reviewer notes and problems count with this machine's own."""
    try:
        return json.loads((config.DATA / "backfill" / f"chstats_{cid}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def channel(cid: int) -> dict:
    videos = db.list_videos(cid)
    old = _earlier(cid)
    logs = _log([v["id"] for v in videos])
    total, steps, fails = [], defaultdict(list), Counter()
    for v in videos:
        rows = logs.get(v["id"]) or []
        stage_rows = [(w.split(":", 1)[1], t) for w, t in rows if w.startswith("stage:")]
        done_at = next((t for w, t in rows if w.startswith("status:") and w.split(":", 1)[1] in DONE), None)
        if stage_rows and done_at:
            total.append(done_at - stage_rows[0][1])
        ends = [t for _, t in stage_rows[1:]] + [done_at]
        for (name, start), end in zip(stage_rows, ends):
            if end and end > start:
                steps[name].append(end - start)
        for w, t in rows:   # the step a video was in when it failed
            if w == "status:error":
                before = [s for s, st in stage_rows if st <= t]
                fails[before[-1] if before else (v.get("stage") or "?")] += 1
        if v["status"] == "error" and not any(w == "status:error" for w, _ in rows):
            fails[v.get("stage") or "?"] += 1
    for r in old.get("videos") or []:
        if r.get("total"):
            total.append(r["total"])
        for k, sec in (r.get("steps") or {}).items():
            steps[k].append(sec)
        for k in r.get("fails") or []:
            fails[k] += 1
    notes, groups, severity = [], Counter(), Counter()
    for i in old.get("issues") or []:
        prob = str(i.get("problem") or "").strip()
        if prob:
            groups[_kind_of(prob)] += 1
            severity[i.get("severity") or "medium"] += 1
            notes.append({"video": None, "title": i.get("title") or "", "severity": i.get("severity") or "medium", "problem": prob[:240]})
    for v in videos[:60]:
        for i in _issues(v["id"]):
            prob = str(i.get("problem") or "").strip()
            if not prob:
                continue
            groups[_kind_of(prob)] += 1
            severity[i.get("severity") or "medium"] += 1
            notes.append({"video": v["id"], "title": v.get("title") or v.get("topic") or "", "severity": i.get("severity") or "medium", "problem": prob[:240]})
    problems = Counter()
    with db.conn() as c:
        vids = [v["id"] for v in videos]
        if vids:
            for r in c.execute(f"SELECT kind, message FROM incidents WHERE video_id IN ({','.join('?' * len(vids))}) ORDER BY ts DESC LIMIT 400", vids):
                msg = re.sub(r"\d+", "#", str(r["message"] or r["kind"] or ""))[:140]
                problems[msg] += 1
    for msg in old.get("problems") or []:
        problems[re.sub(r"\d+", "#", str(msg))[:140]] += 1
    order = list(STEP_NAMES)
    return {
        "made": len(total), "total": _spread(total), "earlier": {"source": old.get("source"), "videos": len(old.get("videos") or [])} if old else None,
        "steps": [{"step": k, "name": STEP_NAMES.get(k, k), **_spread(v)} for k, v in sorted(steps.items(), key=lambda kv: order.index(kv[0]) if kv[0] in order else 99)],
        "fails": [{"step": k, "name": STEP_NAMES.get(k, k), "n": n} for k, n in fails.most_common(6)],
        "review": {"groups": [{"name": k, "n": n} for k, n in groups.most_common(6)], "severity": dict(severity),
                   "latest": sorted(notes, key=lambda x: {"high": 0, "medium": 1, "low": 2}.get(x["severity"], 1))[:6]},
        "problems": [{"text": k, "n": n} for k, n in problems.most_common(6)],
    }
