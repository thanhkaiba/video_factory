"""The owner's own footage as the pictures of a story channel (Tâm Sự Đêm Khuya, owner 2026-12-13).

A channel lists folders of its own videos (finish.footage_dirs). scan() makes them a library of short flat clips the
editor can cut to, each with what an AI saw in it:
  - a plain video (phone, action cam, a flat export from DJI Studio) is sampled as it is;
  - a 360 camera's raw file (DJI Osmo 360 .OSV: two fisheye streams, ~195 degrees each) is looked at one lens at a
    time (no stitching seam), three ways per lens (left, ahead, right), through ffmpeg's v360 filter;
  - every STEP seconds a frame of each view goes on a contact sheet; the visual AI says which views are usable and
    what they show; only the best views of each moment are cut, CLIP seconds each, steadied by vid.stab when the
    camera moved (raw 360 files have no gyro stabilisation).
The library lives in data/footage/<channel>/library.json with its clips next to it; a file scanned once is not
scanned again (key: path + size).
"""
from __future__ import annotations

import json
import subprocess
import threading
import time
from pathlib import Path

from PIL import Image, ImageDraw

from . import config, llm

STEP = 30.0        # seconds between two looks at a source video
CLIP = 7.0         # seconds a library clip lasts
W, H = 1920, 1080
FISH = "v360=input=fisheye:ih_fov=195:iv_fov=195:output=flat:h_fov=90:v_fov=56:yaw={yaw}:pitch={pitch}:w={w}:h={h}:interp=lanczos"
VIEWS_360 = [(lens, yaw) for lens in (0, 1) for yaw in (-38, 0, 38)]
VIDEO_EXT = (".mp4", ".mov", ".mkv", ".m4v", ".osv", ".insv", ".avi")
PER_SHEET = 4      # moments per AI look (each with its views)
_lock = threading.Lock()

VIEW_SCHEMA = {
    "type": "object",
    "properties": {"views": {"type": "array", "items": {"type": "object", "properties": {
        "id": {"type": "string"}, "usable": {"type": "boolean"}, "score": {"type": "integer"},
        "what": {"type": "string"}, "place": {"type": "string"}, "mood": {"type": "string"},
        "people": {"type": "string", "enum": ["none", "far", "near", "faces"]}, "night": {"type": "boolean"}},
        "required": ["id", "usable", "score", "what", "place", "mood", "people", "night"], "additionalProperties": False}}},
    "required": ["views"], "additionalProperties": False,
}


def folder(cid: int) -> Path:
    d = config.DATA / "footage" / str(cid)
    (d / "clips").mkdir(parents=True, exist_ok=True)
    return d


def load(cid: int) -> dict:
    f = folder(cid) / "library.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"files": {}, "clips": []}


def _save(cid: int, lib: dict) -> None:
    f = folder(cid) / "library.json"
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(lib, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(f)


def dirs(cfg: dict) -> list[Path]:
    return [Path(x.strip().strip('"')) for x in str(cfg.get("footage_dirs") or "").splitlines() if x.strip() and Path(x.strip().strip('"')).exists()]


def _ff() -> str:
    return config.find_tool("ffmpeg")


def probe(src: Path) -> dict:
    """{"kind": "dual_fisheye" | "flat", "dur", "w", "h"} of a source video."""
    p = subprocess.run([config.find_tool("ffprobe"), "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration", "-of", "json", str(src)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    d = json.loads(p.stdout or "{}")
    vids = [s for s in d.get("streams") or [] if s.get("codec_type") == "video" and int(s.get("width") or 0) >= 640]
    dur = float((d.get("format") or {}).get("duration") or 0)
    if len(vids) >= 2 and vids[0]["width"] == vids[0]["height"] and vids[1]["width"] == vids[1]["height"]:
        return {"kind": "dual_fisheye", "dur": dur, "w": vids[0]["width"], "h": vids[0]["height"]}
    if vids:
        return {"kind": "flat", "dur": dur, "w": vids[0]["width"], "h": vids[0]["height"]}
    return {"kind": "", "dur": dur, "w": 0, "h": 0}


def _vf(view: tuple[int, int] | None, w: int, h: int) -> str:
    if view is None:   # a flat video: filled to 16:9
        return f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
    return FISH.format(yaw=view[1], pitch=-10, w=w, h=h)


def _frames(src: Path, t: float, views: list, out: Path) -> list[Path]:
    """One small frame of each view at t (one decode)."""
    args, files = [_ff(), "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(src)], []
    for k, view in enumerate(views):
        f = out / f"v{k}.jpg"
        args += ["-map", f"0:v:{view[0] if view else 0}", "-frames:v", "1", "-vf", _vf(view, 480, 270), "-q:v", "4", str(f)]
        files.append(f)
    subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True)
    return files


def _sheet(cells: list[tuple[str, Path]], out: Path) -> Path:
    cols = 3
    rows = (len(cells) + cols - 1) // cols
    g = Image.new("RGB", (480 * cols, 270 * rows), "black")
    d = ImageDraw.Draw(g)
    for k, (label, f) in enumerate(cells):
        x, y = (k % cols) * 480, (k // cols) * 270
        try:
            g.paste(Image.open(f).convert("RGB").resize((480, 270)), (x, y))
        except OSError:
            pass
        d.rectangle([x, y, x + 64, y + 26], fill="black")
        d.text((x + 6, y + 6), label, fill="yellow")
    g.save(out, quality=82)
    return out


def _look(sheet: Path, ids: list[str]) -> dict[str, dict]:
    res = llm.ask(
        "You catalogue a video maker's own footage for a channel of late-night first-person stories read over city-night "
        "pictures (Hà Nội). Each labelled cell of the image is one camera view. For every id say: usable (a clean, "
        "watchable 16:9 shot: no black fisheye border, not mostly blur, not the camera's own stick or the filmer's body "
        "filling the frame, not a near-black frame), score 1-10 (how good and evocative a story picture it is), what (one "
        "short Vietnamese sentence of what is seen), place (2-4 Vietnamese words: phố đi bộ, ven hồ, bàn ăn, ban công...), "
        "mood (2-3 Vietnamese words), people (none / far / near / faces = a recognisable face close up), night.",
        "Views: " + ", ".join(ids), VIEW_SCHEMA, role="visual", images=[sheet], max_tokens=8000)
    return {str(v.get("id")): v for v in res.get("views") or []}


def _cut(src: Path, t: float, view, out: Path, steady: bool) -> bool:
    vf = _vf(view, W, H)
    if steady:   # two passes of vid.stab: the raw 360 file carries no stabilisation
        trf = out.with_suffix(".trf")
        subprocess.run([_ff(), "-v", "error", "-y", "-ss", f"{t:.2f}", "-t", f"{CLIP}", "-i", str(src), "-map", f"0:v:{view[0] if view else 0}",
                        "-vf", f"{_vf(view, 960, 540)},vidstabdetect=shakiness=6:result='{trf.name}'", "-f", "null", "-"], cwd=out.parent, capture_output=True)
        vf += f",vidstabtransform=input='{trf.name}':smoothing=20:zoom=4,unsharp=5:5:0.6"
    p = subprocess.run([_ff(), "-v", "error", "-y", "-ss", f"{t:.2f}", "-t", f"{CLIP}", "-i", str(src), "-map", f"0:v:{view[0] if view else 0}",
                        "-vf", vf + ",fps=25,format=yuv420p", "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "19", out.name],
                       cwd=out.parent, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out.with_suffix(".trf").unlink(missing_ok=True)
    return p.returncode == 0 and out.exists() and out.stat().st_size > 10_000


def _moving(frames: list[Path]) -> bool:
    """Did the camera move between the first and last look (a walk), from two small grey frames?"""
    try:
        import numpy as np

        a, b = (np.asarray(Image.open(f).convert("L").resize((96, 54)), dtype=np.float32) for f in frames[:2])
        return float(np.abs(a - b).mean()) > 18
    except Exception:  # noqa: BLE001
        return True


def scan(cid: int, cfg: dict, log=print, tick=lambda f: None, keep: int = 2, min_score: int = 6) -> dict:
    """Add the channel's not-yet-scanned source videos to its library. Returns {"files", "clips", "added"}."""
    with _lock:
        lib = load(cid)
        sources = [f for d in dirs(cfg) for f in sorted(d.rglob("*")) if f.is_file() and f.suffix.lower() in VIDEO_EXT and not f.name.startswith("._")]
        todo = [f for f in sources if f"{f}|{f.stat().st_size}" not in lib["files"]]
        log(f"Thư viện cảnh: {len(sources)} video nguồn, {len(todo)} video chưa quét.")
        work = folder(cid) / "_work"
        work.mkdir(exist_ok=True)
        added = 0
        for n, src in enumerate(todo):
            info = probe(src)
            if not info["kind"] or info["dur"] < CLIP + 1:
                lib["files"][f"{src}|{src.stat().st_size}"] = {"skipped": True, "at": time.time()}
                continue
            views = VIEWS_360 if info["kind"] == "dual_fisheye" else [None]
            moments = [t for t in _times(info["dur"])]
            log(f"Quét {src.name} ({info['dur'] / 60:.1f} phút, {'360' if views[0] else 'phẳng'}): {len(moments)} thời điểm.")
            for a in range(0, len(moments), PER_SHEET):
                cells, meta = [], {}
                for t in moments[a:a + PER_SHEET]:
                    sub = work / f"t{int(t)}"
                    sub.mkdir(exist_ok=True)
                    fr = _frames(src, t, views, sub)
                    (sub / "_end").mkdir(exist_ok=True)
                    later = _frames(src, t + CLIP - 1, views[:1], sub / "_end")   # the same view later: did the camera move?
                    for k, f in enumerate(fr):
                        vid_ = f"{int(t)}-{k}"
                        cells.append((vid_, f))
                        meta[vid_] = (t, views[k], _moving([fr[0]] + later))
                if not cells:
                    continue
                try:
                    seen = _look(_sheet(cells, work / "sheet.jpg"), [c[0] for c in cells])
                except Exception as e:  # noqa: BLE001 - one look failing leaves those moments out, the scan goes on
                    log(f"AI chưa xem được một tấm ({str(e)[:120]}), bỏ qua.")
                    continue
                for t in sorted({m[0] for m in meta.values()}):
                    best = sorted((v for k, v in seen.items() if k in meta and meta[k][0] == t and v.get("usable") and int(v.get("score") or 0) >= min_score),
                                  key=lambda v: -int(v.get("score") or 0))[:keep]
                    for v in best:
                        t0, view, moving = meta[v["id"]]
                        name = f"{src.stem}_{int(t0):05d}_{v['id'].split('-')[1]}.mp4"
                        if _cut(src, t0, view, folder(cid) / "clips" / name, steady=moving):
                            lib["clips"].append({"id": Path(name).stem, "file": f"clips/{name}", "src": str(src), "t": t0, "dur": CLIP,
                                                 "view": list(view) if view else None, "what": v["what"], "place": v["place"], "mood": v["mood"],
                                                 "people": v["people"], "night": bool(v["night"]), "score": int(v["score"]), "moving": moving})
                            added += 1
                _save(cid, lib)
                tick((n + min(1.0, (a + PER_SHEET) / max(1, len(moments)))) / max(1, len(todo)))
            lib["files"][f"{src}|{src.stat().st_size}"] = {"at": time.time(), "kind": info["kind"], "dur": info["dur"]}
            _save(cid, lib)
        log(f"Thư viện cảnh có {len(lib['clips'])} đoạn (thêm {added}).")
        return {"files": len(lib["files"]), "clips": len(lib["clips"]), "added": added}


def _times(dur: float) -> list[float]:
    t, out = 3.0, []
    while t + CLIP + 1 < dur:
        out.append(round(t, 1))
        t += STEP
    return out


MATCH_SCHEMA = {
    "type": "object",
    "properties": {"scenes": {"type": "array", "items": {"type": "object", "properties": {"i": {"type": "integer"}, "clips": {"type": "array", "items": {"type": "string"}}},
                                                       "required": ["i", "clips"], "additionalProperties": False}}},
    "required": ["scenes"], "additionalProperties": False,
}


def _pick(scenes: list[dict], need: list[int], lib: list[dict], log) -> dict[int, list[str]]:
    """The AI editor's choice of library clips for each scene, `need[i]` clips each, in batches; checked and filled."""
    listing = "\n".join(f"{c['id']} | {c['place']} | {c['mood']} | người: {c['people']} | {'đêm' if c['night'] else 'ngày'} | {c['what']}" for c in lib)
    ids = {c["id"] for c in lib}
    out: dict[int, list[str]] = {}
    recent: list[str] = []
    for a in range(0, len(scenes), 40):
        block = list(range(a, min(len(scenes), a + 40)))
        ask = "\n".join(f"{i} (cần {need[i]} đoạn): {str(scenes[i].get('narration') or '')[:220]}" for i in block)
        try:
            res = llm.ask(
                "You edit a late-night first-person story video whose pictures are the author's own footage. For every "
                "numbered scene of the narration pick exactly the asked number of clip ids from the library: pictures whose "
                "place and mood carry the words (a meal for memories of friends, the lake for loneliness, crowds for the city), "
                "never literal mismatches (no daylight for a night scene unless it is a memory). Vary places; never reuse a "
                "clip within 12 scenes; a close face only where the story is about people. Return every scene.",
                f"LIBRARY (id | place | mood | people | time | what)\n{listing}\n\nRecently used (avoid): {', '.join(recent[-30:])}\n\nSCENES\n{ask}",
                MATCH_SCHEMA, role="visual", max_tokens=12000)
            for row in res.get("scenes") or []:
                i = int(row.get("i", -1))
                if i in block:
                    out[i] = [x for x in row.get("clips") or [] if x in ids][: need[i]]
        except llm.QuotaError:
            raise
        except Exception as e:  # noqa: BLE001 - the filler below still gives every scene pictures
            log(f"AI chưa chọn được cảnh cho cảnh {block[0]}-{block[-1]} ({str(e)[:120]}): chọn theo điểm.")
        for i in block:
            out.setdefault(i, [])
            recent += out[i]
    # fill: the best-scored clips not used lately
    order = sorted(lib, key=lambda c: -int(c.get("score") or 0))
    k = 0
    for i in range(len(scenes)):
        while len(out[i]) < need[i]:
            c = order[k % len(order)]["id"]
            k += 1
            if c not in out[i]:
                out[i].append(c)
    return out


def assign(cid: int, scenes: list[dict], secs: list[float], clip_out, still_out, log=print) -> dict[int, list[str]]:
    """Each scene's picture from the channel's footage: library clips joined to `secs[i]` seconds into clip_out(i)
    (the render cuts it to the scene), and its first frame as the scene's still still_out(i) (so nothing is drawn)."""
    lib = [c for c in load(cid)["clips"] if (folder(cid) / c["file"]).exists()]
    if not lib:
        raise RuntimeError("Thư viện cảnh của kênh còn trống: thêm thư mục video ở Thiết lập kênh (Video tự quay) rồi bấm Quét thư viện cảnh.")
    by_id = {c["id"]: c for c in lib}
    need = [max(1, int((s + CLIP - 1.5) // CLIP)) for s in secs]
    picks = _pick(scenes, need, lib, log)
    for i, ids in picks.items():
        out = clip_out(i)
        if out.exists() and still_out(i).exists() and scenes[i].get("footage") == ids:
            continue
        files = [folder(cid) / by_id[x]["file"] for x in ids]
        args = [_ff(), "-v", "error", "-y"]
        for f in files:
            args += ["-i", str(f)]
        graph = "".join(f"[{k}:v]" for k in range(len(files))) + f"concat=n={len(files)}:v=1:a=0[v]"
        subprocess.run(args + ["-filter_complex", graph, "-map", "[v]", "-t", f"{secs[i]:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                               "-pix_fmt", "yuv420p", str(out)], capture_output=True)
        subprocess.run([_ff(), "-v", "error", "-y", "-ss", "0.5", "-i", str(out), "-frames:v", "1", str(still_out(i))], capture_output=True)
        scenes[i]["footage"] = ids
    log(f"Đã chọn cảnh từ thư viện cho {len(picks)} cảnh.")
    return picks


def thumb_frame(cid: int, ids: list[str], out: Path) -> None:
    """The thumbnail's background: a frame of the best-scored clip the video uses."""
    lib = {c["id"]: c for c in load(cid)["clips"]}
    best = max((lib[x] for x in ids if x in lib), key=lambda c: int(c.get("score") or 0), default=None)
    if best:
        subprocess.run([_ff(), "-v", "error", "-y", "-ss", f"{best['dur'] / 2:.2f}", "-i", str(folder(cid) / best["file"]), "-frames:v", "1", str(out)], capture_output=True)
