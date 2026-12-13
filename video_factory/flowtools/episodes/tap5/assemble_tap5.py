"""Put Tập 5 together (owner 2026-12-12: "thực hiện gen video, nhớ lưu 1 bản cho DaVinci").

Scene order from clips.json (Flow clips; H3 shots for the narrated groups Flow did not make) and stills.json (pictures
with a slow push-in). Every piece is made the same shape (1280x720, 24 fps, AAC 48 kHz stereo, its own sound only:
Flow's voices and ambience, H3's ambience lowered), the ElevenLabs narration is laid at each line's own time.

    python assemble_tap5.py            ->  flow_tap5/final/
        seg/NNN_<id>.mp4      the pieces, as cut (their own sound, no narration)
        narr/<scene>.wav      the narration lines, loudness-matched
        Tap5_RomVang.mp4      the episode: pieces + narration, loudness -14 LUFS
        Tap5_RomVang.srt      subtitles (every line, digits kept)
        Tap5_RomVang.fcpxml   DaVinci Resolve timeline: V1 pieces with their sound, A2 narration (File > Import > Timeline)
Nothing in clips/, h3/ or stills/ is changed.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

sys.stdout.reconfigure(encoding="utf-8")
L = Path("D:/VideoFactory/flow_tap5")
OUT = L / "final"; SEG = OUT / "seg"; NARR = OUT / "narr"
SCRATCH = Path("C:/Users/tient/AppData/Local/Temp/claude/s/485671230881/scratchpad/rentjob")
FPS = 24
H3_GAIN = 0.3
H3V2 = json.loads((L / "h3v2" / "plan.json").read_text(encoding="utf-8")) if (L / "h3v2" / "plan.json").exists() else []
# what Whisper heard of the narration in a clip's own sound (flow_narr_scan.py): Flow read the narrator's line itself on
# s003/s004 and it played twice, once in Flow's voice and once in ElevenLabs' (owner 2026-12-12) - those spans are muted
SCAN = {r["clip"]: r for r in json.loads((L / "final" / "flow_narr_scan.json").read_text(encoding="utf-8"))} if (L / "final" / "flow_narr_scan.json").exists() else {}
ECHO = 0.5   # share of the narration's word pairs heard in the clip that makes it an echo   # H3's own sound is ambience it made up: kept low under the narration
NARR_LUFS = -16


def run(args: list[str]) -> None:
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *args], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-800:])


def frames(sec: float) -> int:
    return max(1, round(sec * FPS))


def pieces() -> list[dict]:
    clips = json.loads((L / "clips.json").read_text(encoding="utf-8"))
    stills = json.loads((L / "stills.json").read_text(encoding="utf-8"))
    out = []
    for c in clips:
        k = c["clip"]; n = int(k[1:])
        narr = [{"wav": l["wav"], "at": l["at"], "scene": l["scene"]} for l in c["lines"] if l["who"] == "narrator"]
        subs = [{"at": l["at"], "dur": l["seconds"], "text": l["text"]} for l in c["lines"]]
        base = {"id": k, "scene": n, "dur": float(c["trim"]), "narr": narr, "subs": subs}
        shots = [(float(a), float(b)) for _, a, b in re.findall(r"Shot (\d) \(([\d.]+)-([\d.]+)s\)", (L / "prompts" / f"{k}.txt").read_text(encoding="utf-8"))]
        redo = [j for j in H3V2 if j["clip"] == k]
        if redo and all((L / "h3v2" / f"{j['id']}.mp4").exists() for j in redo):
            parts, at = [], 0.0
            for j in sorted(redo, key=lambda j: j["shot"]):
                part = {"file": L / "h3v2" / f"{j['id']}.mp4", "dur": float(j["secs"]), "gain": H3_GAIN}
                if j.get("audio"):   # an H3 shot drawn to the Flow clip's own sound: that sound, as recorded, under it
                    part.update(gain=1.0, asrc=L / "clips" / f"{k}.mp4", ass=at)
                parts.append(part); at += float(j["secs"])
            out.append(dict(base, kind="h3v2", parts=parts))
            continue
        if (L / "clips" / f"{k}.mp4").exists():   # the whole clip plays: a cut at the planned line length cut Flow's
            whole = dur_of(L / "clips" / f"{k}.mp4")   # own slower speech (s055 "...Mình thấy", owner 2026-12-13)
            out.append(dict(base, dur=whole, kind="flow", parts=[{"file": L / "clips" / f"{k}.mp4", "dur": whole, "gain": 1.0}]))
            continue
        h = sorted((L / "h3").glob(f"h{n}_[0-9]_h3.mp4"))
        if not h and (L / "h3" / f"{k}_h3.mp4").exists():
            h = [L / "h3" / f"{k}_h3.mp4"]
        if h:
            parts = [{"file": f, "dur": (b - a) if i < len(shots) else 0, "gain": H3_GAIN} for i, (f, (a, b)) in enumerate(zip(h, shots or [(0, c["trim"])]))]
            out.append(dict(base, kind="h3", parts=parts)); continue
        pics = sorted(SCRATCH.glob(f"{k}_[0-9].png"))   # s124, s144: never filmed: their drawn start pictures
        if pics:
            out.append(dict(base, kind="still", parts=[{"image": p, "dur": b - a} for p, (a, b) in zip(pics, shots)])); continue
        if any(s["still"] == k for s in stills):   # a still being filmed on Flow (s066): its picture until then
            continue
        raise SystemExit(f"{k}: không có video, H3 hay ảnh nào")
    done = {p["id"] for p in out}
    for s in stills:
        k = s["still"]
        if k in done:
            continue
        sub = {"narr": [{"wav": s["wav"], "at": 0.0, "scene": s["scene"]}], "subs": [{"at": 0.0, "dur": float(s["seconds"]), "text": s["text"]}]}
        if (L / "clips" / f"{k}.mp4").exists():   # a still the owner had filmed on Flow after all (s013)
            whole = max(float(s["seconds"]), dur_of(L / "clips" / f"{k}.mp4"))
            out.append(dict(sub, id=k, scene=s["scene"], dur=whole, kind="flow",
                            parts=[{"file": L / "clips" / f"{k}.mp4", "dur": whole, "gain": 1.0}])); continue
        img = next(p for p in (SCRATCH / f"{k}.png" if k == "s148" else None, L / "stills" / f"{k}.png", L / "stills_h3" / f"{k}.k4090.png") if p and p.exists())
        out.append({"id": k, "scene": s["scene"], "dur": float(s["seconds"]), "kind": "still", "parts": [{"image": img, "dur": float(s["seconds"])}],
                    "narr": [{"wav": s["wav"], "at": 0.0, "scene": s["scene"]}], "subs": [{"at": 0.0, "dur": float(s["seconds"]), "text": s["text"]}]})
    out.sort(key=lambda p: p["scene"])
    return out


def make_seg(i: int, p: dict) -> Path:
    dst = SEG / f"{i:03d}_{p['id']}{'_h3v2' if p['kind'] == 'h3v2' else ''}.mp4"
    if dst.exists():
        return dst
    tmp = []
    for j, part in enumerate(p["parts"]):
        t = SEG / f"_tmp_{i:03d}_{j}.mp4"; n = frames(part["dur"])
        if "image" in part:   # a slow push-in, 1.0 -> 1.06, centred
            run(["-loop", "1", "-i", str(part["image"]), "-f", "lavfi", "-t", f"{n / FPS:.4f}", "-i", "anullsrc=r=48000:cl=stereo", "-filter_complex",
                 f"[0]scale=2560:1440:force_original_aspect_ratio=increase,crop=2560:1440,zoompan=z='1+0.06*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s=1280x720:fps={FPS},setsar=1,format=yuv420p[v]",
                 "-map", "[v]", "-map", "1:a", "-frames:v", str(n), "-t", f"{n / FPS:.4f}", "-c:v", "libx264", "-crf", "17", "-preset", "medium",
                 "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(t)])
        else:
            asrc = ["-ss", f"{part['ass']:.3f}", "-i", str(part["asrc"])] if part.get("asrc") else []
            run(["-i", str(part["file"]), *asrc, "-filter_complex",
                 f"[0:v]scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps={FPS},setsar=1,format=yuv420p,tpad=stop_mode=clone:stop_duration=20[v];"
                 f"[{1 if asrc else 0}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={part['gain']},apad[a]",
                 "-map", "[v]", "-map", "[a]", "-frames:v", str(n), "-t", f"{n / FPS:.4f}", "-c:v", "libx264", "-crf", "17", "-preset", "medium",
                 "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(t)])
        tmp.append(t)
    if len(tmp) == 1:
        tmp[0].replace(dst)
    else:
        lst = SEG / f"_tmp_{i:03d}.txt"; lst.write_text("".join(f"file '{t.as_posix()}'\n" for t in tmp), encoding="utf-8")
        run(["-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(dst)])
        for t in tmp: t.unlink()
        lst.unlink()
    return dst


def narr_wav(w: str) -> Path:
    dst = NARR / Path(w).name
    if not dst.exists():   # one measured gain per line (the app's render.level_line): loudnorm cannot lift a line under 3 s
        sys.path.insert(0, "E:/Kaicode/video_factory/video_factory")
        from app.pipeline import render
        render.level_line(Path(w), dst, lufs=NARR_LUFS)
    return dst


def dur_of(f: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)], capture_output=True, text=True)
    return float(r.stdout.strip())


def ts(sec: float) -> str:
    ms = int(round(sec * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def main() -> None:
    SEG.mkdir(parents=True, exist_ok=True); NARR.mkdir(exist_ok=True)
    ps = pieces()
    for p in ps:   # a piece lasts until its narration is read: a longer line ran on over the next clip's own sound
        need = max((nl["at"] + dur_of(narr_wav(nl["wav"])) + 0.15 for nl in p["narr"]), default=0.0)
        have = sum(x["dur"] for x in p["parts"])
        if need > have:   # the last picture holds (tpad clones the last frame)
            p["parts"][-1]["dur"] += need - have; p["dur"] = need
    print(len(ps), "đoạn,", round(sum(p["dur"] for p in ps), 1), "giây", flush=True)
    t = 0.0; timeline = []
    for i, p in enumerate(ps):
        f = make_seg(i, p)
        n = frames(sum(x["dur"] for x in p["parts"]))
        got = dur_of(f)
        if abs(got - n / FPS) > 0.1:
            raise SystemExit(f"{f.name}: dài {got:.2f} s, phải là {n / FPS:.2f} s")
        timeline.append({"p": p, "file": f, "start": t, "frames": n})
        t += n / FPS
        if i % 10 == 0:
            print(f"{i}/{len(ps)} {p['id']}", flush=True)
    total = t
    # narration lines at their times (each piece was made long enough for its own lines)
    lines = []
    for e in timeline:
        for nl in e["p"]["narr"]:
            lines.append({"file": narr_wav(nl["wav"]), "at": e["start"] + nl["at"]})
    for l in lines:
        l["dur"] = dur_of(l["file"])
    # the picture with its own sound, then the narration over it
    lst = OUT / "_seg.txt"; lst.write_text("".join(f"file '{e['file'].as_posix()}'\n" for e in timeline), encoding="utf-8")
    run(["-f", "concat", "-safe", "0", "-i", str(lst), "-an", "-c", "copy", str(OUT / "_video.mp4")])
    import wave
    import numpy as np
    own = np.zeros((int((total + 30) * 48000), 2), np.float32)
    for e in timeline:
        tmp = OUT / "_seg_a.wav"
        run(["-i", str(e["file"]), "-vn", "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", str(tmp)])
        with wave.open(str(tmp)) as w:
            a = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, 2).astype(np.float32) / 32768
        tmp.unlink()
        n = int(round(e["frames"] / FPS * 48000))
        a = np.concatenate([a[:n], np.zeros((max(0, n - len(a)), 2), np.float32)])
        r = SCAN.get(e["p"]["id"])
        if e["p"]["kind"] == "flow" and r and r.get("max_share", 0) >= ECHO:
            for h in r["heard"]:   # the narration Flow spoke itself: out, with 50 ms fades
                s0, s1 = max(0, int((h["a"] - 0.15) * 48000)), min(n, int((h["b"] + 0.15) * 48000))
                f = min(2400, max(1, (s1 - s0) // 4))
                g = np.ones(n, np.float32); g[s0:s1] = 0
                g[max(0, s0 - f):s0] = np.linspace(1, 0, s0 - max(0, s0 - f)); g[s1:min(n, s1 + f)] = np.linspace(0, 1, min(n, s1 + f) - s1)
                a *= g[:, None]
            print(f"{e['p']['id']}: lời dẫn Flow tự đọc đã tắt ({len(r['heard'])} đoạn)", flush=True)
        s = int(round(e["start"] * 48000)); own[s:s + n] += a[: len(own) - s]
    own = own[: int(total * 48000) + 1]
    with wave.open(str(OUT / "_clipsound.wav"), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000)
        w.writeframes((np.clip(own, -1, 1) * 32767).astype(np.int16).tobytes())
    run(["-i", str(OUT / "_video.mp4"), "-i", str(OUT / "_clipsound.wav"), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
         str(OUT / "_picture.mp4")])
    track = np.zeros((int((total + 30) * 48000), 2), np.float32)
    for l in lines:
        with wave.open(str(l["file"])) as w:
            a = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, 2).astype(np.float32) / 32768
        s = int(round(l["at"] * 48000)); track[s:s + len(a)] += a[: len(track) - s]
    track = track[: int(total * 48000) + 1]
    with wave.open(str(OUT / "Tap5_narration.wav"), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000)
        w.writeframes((np.clip(track, -1, 1) * 32767).astype(np.int16).tobytes())
    run(["-i", str(OUT / "_picture.mp4"), "-i", str(OUT / "Tap5_narration.wav"), "-filter_complex",
         "[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[p];[1:a]aformat=sample_fmts=fltp:channel_layouts=stereo[n];"
         "[p][n]amerge=inputs=2,pan=stereo|c0=c0+c2|c1=c1+c3,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]",
         "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(OUT / "Tap5_RomVang.mp4")])
    # subtitles
    subs = []
    for e in timeline:
        for s in e["p"]["subs"]:
            subs.append((e["start"] + s["at"], e["start"] + s["at"] + s["dur"], s["text"]))
    subs.sort()
    (OUT / "Tap5_RomVang.srt").write_text("".join(f"{i + 1}\n{ts(a)} --> {ts(min(b, subs[i + 1][0]) if i + 1 < len(subs) else b)}\n{tx}\n\n"
                                                  for i, (a, b, tx) in enumerate(subs)), encoding="utf-8")
    fcpxml(timeline, lines, total)
    # what the sound pass (music, rings) needs: where each scene starts and how long it is
    sc = []
    for e in timeline:
        p = e["p"]
        sc.append({"id": p["id"], "kind": p["kind"], "start": e["start"], "dur": e["frames"] / FPS, "scene": p["scene"],
                   "subs": [{"at": e["start"] + s["at"], "dur": s["dur"]} for s in p["subs"]]})
    (OUT / "timeline.json").write_text(json.dumps({"total": total, "pieces": sc,
        "narration": [{"at": l["at"], "dur": l["dur"]} for l in lines]}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("XONG", OUT / "Tap5_RomVang.mp4", f"{total:.1f} s", flush=True)


def fcpxml(timeline: list[dict], lines: list[dict], total: float) -> None:
    def rt(sec: float) -> str:   # whole frames
        return f"{frames(sec) if sec > 0 else 0}/{FPS}s"
    res = ['<format id="r1" name="FFVideoFormat720p24" frameDuration="1/24s" width="1280" height="720"/>']
    clips = []
    for i, e in enumerate(timeline):
        aid = f"v{i}"; d = f"{e['frames']}/{FPS}s"
        res.append(f'<asset id="{aid}" name="{escape(e["file"].stem)}" src="{e["file"].resolve().as_uri()}" start="0s" duration="{d}" hasVideo="1" hasAudio="1" format="r1" audioSources="1" audioChannels="2" audioRate="48000"/>')
        conn = []
        for j, l in enumerate(lines):
            if e["start"] <= l["at"] < e["start"] + e["frames"] / FPS:
                nid = f"n{j}"
                res.append(f'<asset id="{nid}" name="{escape(l["file"].stem)}" src="{l["file"].resolve().as_uri()}" start="0s" duration="{rt(l["dur"])}" hasAudio="1" audioSources="1" audioChannels="2" audioRate="48000"/>')
                conn.append(f'<asset-clip ref="{nid}" lane="-1" offset="{rt(l["at"] - e["start"])}" name="narr {escape(l["file"].stem)}" duration="{rt(l["dur"])}" start="0s" role="dialogue"/>')
        clips.append(f'<asset-clip ref="{aid}" offset="{rt(e["start"])}" name="{escape(e["p"]["id"])}" duration="{d}" start="0s" format="r1" tcFormat="NDF">{"".join(conn)}</asset-clip>')
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n<fcpxml version="1.9">\n<resources>\n' + "\n".join(res) + "\n</resources>\n"
           '<library><event name="Rom Vang Tap 5"><project name="Tap5_RomVang">'
           f'<sequence format="r1" duration="{frames(total)}/{FPS}s" tcStart="0s" tcFormat="NDF" audioLayout="stereo" audioRate="48k"><spine>'
           + "".join(clips) + "</spine></sequence></project></event></library>\n</fcpxml>\n")
    (OUT / "Tap5_RomVang.fcpxml").write_text(xml, encoding="utf-8")


if __name__ == "__main__":
    main()
