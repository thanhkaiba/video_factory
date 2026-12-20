"""A channel's Short ending: a few seconds asking the viewer to subscribe, in the channel's own look (the owner,
2026-12-15: "Mấy short nên đọc thêm đoạn cuối là hãy đăng ký kênh ... mỗi kênh có 1 style riêng cho việc click nút
subscribe"; "Dùng google flow hết nếu có thể, nếu k thì dùng 4090 dựng từ ảnh google flow").

Made once per channel, each step shown to the owner before the next (data/channels/<cid>/outro/):
 1. picture.png - Google Flow paints it (Nano Banana Edit, 0 credits) from the channel's own art: its Page avatar
    (data/brand) or its YouTube avatar, or its banner when the avatar is only YouTube's letter;
 2. clip.mp4 - Google Flow animates that picture (credits: the owner says yes to the price first); the 4090 when
    Flow cannot;
 3. outro.mp4 - the clip in the Short's 1080 x 1920 frame with the channel's voice saying its line.
Once the owner approves outro.mp4, every YouTube Short of the channel ends with it (append()). Practice (2026-12-15
research): never at the start, short (2-4 s), a reason to subscribe rather than a bare "subscribe", pointing at
YouTube's own button: a Short has nothing to tap in the picture.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path

from . import config, db

STEPS = ("picture", "clip", "outro")
WORD = {"vi": "ĐĂNG KÝ", "en": "SUBSCRIBE", "ja": "チャンネル登録"}


def folder(cid: int) -> Path:
    f = config.DATA / "channels" / str(cid) / "outro"
    f.mkdir(parents=True, exist_ok=True)
    return f


def state(cid: int) -> dict:
    try:
        return json.loads((folder(cid) / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(cid: int, st: dict) -> dict:
    (folder(cid) / "state.json").write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    return st


def mark(cid: int, step: str, **kw) -> dict:
    st = state(cid)
    st[step] = {**st.get(step, {}), **kw, "at": time.time()}
    return _save(cid, st)


def _plain(path: Path) -> bool:
    """YouTube's default avatar (one letter on a flat colour) has almost no colours: nothing of a style to follow."""
    from PIL import Image

    colors = Image.open(path).convert("RGB").resize((64, 64)).getcolors(4096)
    return colors is not None and len(colors) < 60


def style_picture(cid: int) -> Path | None:
    """The channel's own art the picture is painted after: its Page avatar, its YouTube avatar unless that is only a
    letter, else its banner."""
    brand, yt = config.DATA / "brand" / str(cid), config.DATA / "channels" / str(cid)
    for f in (brand / "avatar.png", brand / "fb_avatar.png"):
        if f.exists():
            return f
    av = yt / "avatar.jpg"
    if av.exists() and not _plain(av):
        return av
    for f in (yt / "banner.jpg", brand / "cover.png", brand / "fb_cover.png", av):
        if f.exists():
            return f
    return None


def name_of(cid: int) -> str:
    """The channel's name as viewers see it on YouTube (its own title), without a "Vietsub" tag."""
    import re

    ch = db.get_channel(cid)
    try:
        title = json.loads((config.DATA / "channels" / str(cid) / "youtube.json").read_text(encoding="utf-8")).get("title") or ""
    except (OSError, ValueError):
        title = ""
    return re.sub(r"\s*\bvietsub\b\s*", " ", title or ch["name"], flags=re.I).strip()


def line(cid: int) -> str:
    """What the channel's voice says over the ending: the owner's own words (short_outro_text) or a short ask with a reason."""
    ch = db.get_channel(cid)
    cfg = ch["config"]
    own = str(cfg.get("short_outro_text") or "").strip()
    if own:
        return own
    name, lang = name_of(cid), cfg.get("language") or "vi"
    series = cfg.get("crawl_series") or cfg.get("content_type") in ("story", "book")
    if lang == "en":
        return f"Subscribe to {name} for the next one!"
    return f"Đăng ký kênh {name} để xem " + ("tập tiếp theo nhé!" if series else "thêm nhiều video hay nhé!")


def picture_words(cid: int) -> str:
    ch = db.get_channel(cid)
    cfg = ch["config"]
    word = WORD.get(cfg.get("language") or "vi", "SUBSCRIBE")
    return ("Paint a NEW tall vertical 9:16 picture in exactly the same art style, colours, line work and mood as this "
            f"picture, for the end of a short video of the channel \"{name_of(cid)}\"{_about(cfg)}. In it: the main figure "
            "of this picture (its character, animal or emblem; when it is only a title or a logo, a figure that fits "
            f"the channel's theme) happily presses a big glossy red rounded subscribe button with the word \"{word}\" "
            "on it in bold white letters, a small golden bell ringing beside it; the figure looks out at the viewer with "
            "a warm, inviting smile and points down toward the bottom left corner. Fill the whole tall frame with a "
            "simple background in the channel's colours; keep the lowest fifth of the frame calm and empty. No other "
            "words, letters, logos or watermarks anywhere.")


def _tall_base(src: Path, out: Path) -> Path:
    """The channel's picture in the middle of a 1080 x 1920 frame over a blurred copy of itself: Flow's Edit keeps the
    frame of the picture it is given, and the Short is tall."""
    from PIL import Image, ImageFilter, ImageOps

    im = Image.open(src).convert("RGB")
    bg = ImageOps.fit(im, (1080, 1920), Image.LANCZOS).filter(ImageFilter.GaussianBlur(40))
    fg = ImageOps.contain(im, (1000, 1000), Image.LANCZOS)
    bg.paste(fg, ((1080 - fg.width) // 2, (1920 - fg.height) // 2))
    bg.save(out, "PNG")
    return out


def flow_url(cid: int) -> str:
    """The Flow project the drawing is made in: the channel's own, else the one the other channels draw in."""
    own = str(db.get_channel(cid)["config"].get("flow_url") or "").strip()
    if own:
        return own
    return next((str(c["config"].get("flow_url")).strip() for c in db.list_channels() if c["config"].get("flow_url")), "")


def draw_picture(cid: int, log=lambda m: None) -> Path:
    """Step 1: Google Flow paints the picture (0 credits). It waits for the owner's approval (mark picture ok)."""
    from . import flowdraw

    src = style_picture(cid)
    if src is None:
        raise RuntimeError("Kênh chưa có ảnh đại diện hay ảnh bìa nào để Flow vẽ theo phong cách.")
    url = flow_url(cid)
    if not url:
        raise RuntimeError("Chưa có dự án Google Flow nào (flow_url) để vẽ.")
    f = folder(cid)
    base = _tall_base(src, f / f"outro_base_{cid}.png")
    out = f / "picture.png"
    cfg = {**db.get_channel(cid)["config"], "flow_url": url}
    flowdraw.draw(cid, cfg, picture_words(cid), 1080, 1920, out, refs=[base], log=log)
    mark(cid, "picture", ok=None, made_from=src.name)
    return out


def _voice_cfg(cfg: dict) -> dict:
    """The voice the channel's Shorts already speak in: a dub's VieNeu voice, else its ElevenLabs narrator, else its
    own reading engine."""
    from .pipeline import tts

    dub = str(cfg.get("dub_voice") or "")
    if cfg.get("content_type") == "vietsub" and dub.startswith("vieneu/"):
        return {**cfg, "tts_engine": "vieneu", "tts_voice": dub[len("vieneu/"):]}
    eleven = next((e for e in ("elevenlabs_v4", "elevenlabs_v3", "elevenlabs_flash") if tts._provider(e)), "")
    if eleven and cfg.get("voice_api_narrator"):
        return {**cfg, "tts_engine": eleven, "tts_voice": cfg["voice_api_narrator"]}
    if eleven and cfg.get("content_type") == "audiostory" and cfg.get("tts_voice"):
        return {**cfg, "tts_engine": eleven}
    return cfg


def speak(cid: int, out: Path) -> Path:
    return speak_text(cid, line(cid), out)


def speak_text(cid: int, text: str, out: Path) -> Path:
    from .pipeline import tts

    cfg = db.get_channel(cid)["config"]
    tts.synthesize([(text, out)], _voice_cfg(cfg))
    return out


def _dur(f: Path) -> float:
    from .proc import media_duration

    return float(media_duration(f))


def _has_audio(f: Path) -> bool:
    from .proc import run

    return bool(run([config.find_tool("ffprobe"), "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(f)], timeout=60).strip())


FRAME = "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,fps=30"


def unmark_clip(clip: Path) -> bool:
    """Flow's sparkle taken off every frame of its clip (in place). The mark is white laid over the picture at a fixed
    place and strength through the whole clip, so it is found once (posts.find_mark / _fit, as on pictures) and the
    picture under it brought back on each frame by reverse alpha blending. False when no mark is found."""
    import numpy as np
    from PIL import Image, ImageFilter

    from . import posts
    from .proc import run

    ff = config.find_tool("ffmpeg")
    info = json.loads(run([config.find_tool("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                           "stream=width,height,r_frame_rate", "-of", "json", str(clip)], timeout=60))["streams"][0]
    w, h, fps = int(info["width"]), int(info["height"]), info.get("r_frame_rate") or "24/1"
    raw = subprocess.run([ff, "-v", "error", "-i", str(clip), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=600).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)
    if not len(frames):
        return False
    side = max(120, min(w, h) // 4)
    best = None
    for k in (len(frames) // 6, len(frames) // 2, len(frames) * 5 // 6):   # the mark sits still: the clearest look wins
        im = Image.fromarray(frames[k])
        at = posts.find_mark(im, "small", (w - side, h - side, w, h), .2)
        got = posts._fit(np.asarray(im, np.float32), at, range(24, 120, 4), (.3, .4, .45, .5, .55, .6, .65, .75), 6) if at else None
        if got and (best is None or got[0] < best[0]):
            best = got
    if not best:
        return False
    _, x0, y0, a = best
    ah, aw = a.shape
    pad = 12   # the work is done on the mark's box and a margin round it (the edge fill reads the colours outside)
    X0, Y0, X1, Y1 = max(0, x0 - pad), max(0, y0 - pad), min(w, x0 + aw + pad), min(h, y0 + ah + pad)
    A = np.zeros((Y1 - Y0, X1 - X0), np.float32)
    A[y0 - Y0:y0 - Y0 + ah, x0 - X0:x0 - X0 + aw] = a[:Y1 - y0, :X1 - x0]
    inside = A > 0
    # the outline: the measured map's soft edge never matches a compressed frame exactly (a dark or light rim stays),
    # so it is filled from the colours round it instead (measured 2026-12-15 on Tiệm Phim Nhỏ's clip: clean)
    ring = np.asarray(Image.fromarray((((A > 0) & (A < a.max() * .9)) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))) > 0
    out = clip.with_name(clip.stem + ".clean.mp4")
    enc = subprocess.Popen([ff, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", fps, "-i", "-",
                            "-i", str(clip), "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-preset", "medium", "-crf", "16",
                            "-pix_fmt", "yuv420p", "-c:a", "copy", "-shortest", str(out)], stdin=subprocess.PIPE,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        for fr in frames:
            px = fr.copy()
            box = px[Y0:Y1, X0:X1].astype(np.float32)
            box[inside] = np.clip((box[inside] - 255 * A[inside][:, None]) / (1 - A[inside][:, None]), 0, 255)
            for _ in range(60):   # the outline filled from round it: each pass takes the blurred colours in
                blur = np.asarray(Image.fromarray(box.round().clip(0, 255).astype(np.uint8)).filter(ImageFilter.BoxBlur(2)), np.float32)
                box[ring] = blur[ring]
            px[Y0:Y1, X0:X1] = box.round().clip(0, 255).astype(np.uint8)
            enc.stdin.write(px.tobytes())
    finally:
        enc.stdin.close()
        enc.wait(timeout=600)
    if enc.returncode or not out.exists():
        out.unlink(missing_ok=True)
        raise RuntimeError("Chưa xoá được dấu của Flow trên clip (ffmpeg).")
    out.replace(clip)
    return True


WIDE = "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,fps=30"


def build(cid: int, log=lambda m: None) -> Path:
    """Step 3: the clip in a 1080 x 1920 frame (a wider clip over a blurred copy of itself), the channel's voice saying
    its line from 0.3 s, the clip's own sound under it, as long as the voice needs (the last frame held) and at least
    the clip. It waits for the owner's approval (mark outro ok)."""
    from .proc import run

    f = folder(cid)
    clip = f / "clip.mp4"
    if not clip.exists():
        raise RuntimeError("Chưa có clip (bước 2).")
    if not (state(cid).get("clip") or {}).get("clean"):   # a clip made before the mark was taken off at making
        unmark_clip(clip)
        mark(cid, "clip", clean=True)
    voice = f / "line.wav"   # the take already heard is kept while the words are the same (a rebuild for a new frame)
    if not voice.exists() or (state(cid).get("outro") or {}).get("line") != line(cid):
        speak(cid, voice)
    need = _dur(voice) + 0.9
    have = _dur(clip)
    length = max(have if have <= 6 else 4.0, need)
    hold = max(0.0, length - have)
    sound = "[0:a]volume=0.45,apad[s];[1:a]adelay=300|300,apad[w];[s][w]amix=inputs=2:normalize=0" if _has_audio(clip) else "[1:a]adelay=300|300,apad"
    af = f"{sound},aresample=48000,aformat=channel_layouts=stereo,atrim=0:{length:.2f}[x]"
    out = f / "outro.mp4"
    for name, (W, H) in (("outro.mp4", (1080, 1920)), ("outro_wide.mp4", (1920, 1080))):   # Shorts / the videos themselves
        vf = (f"[0:v]split=2[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=28:3,eq=brightness=-0.15[bg];"
              f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease,setsar=1[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,fps=30,"
              f"tpad=stop_mode=clone:stop_duration={hold:.2f},trim=0:{length:.2f},setpts=PTS-STARTPTS[v]")
        run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(clip), "-i", str(voice), "-filter_complex", f"{vf};{af}",
             "-map", "[v]", "-map", "[x]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(f / name)], timeout=600)
    mark(cid, "outro", ok=None, length=round(length, 2), line=line(cid))
    log(f"Đã dựng đoạn kết {length:.1f} giây.")
    return out


def ready(cid: int, wide: bool = False) -> Path | None:
    """The approved ending (tall for Shorts, wide for the videos themselves), when the channel has one and has not
    switched it off."""
    cfg = (db.get_channel(cid) or {}).get("config") or {}
    if cfg.get("short_outro") is False:
        return None
    st = state(cid).get("outro") or {}
    f = folder(cid) / ("outro_wide.mp4" if wide else "outro.mp4")
    return f if st.get("ok") and f.exists() else None


def append(cid: int, short: Path, log=lambda m: None) -> bool:
    """The channel's approved ending after a Short (in place). False when it has none (the Short is left as it was)."""
    from .proc import run

    end = ready(cid)
    if end is None or not short.exists():
        return False
    tmp = short.with_name(short.stem + ".outro.mp4")
    a0 = "[0:a]aresample=48000,aformat=channel_layouts=stereo[a0]" if _has_audio(short) else \
        f"anullsrc=r=48000:cl=stereo,atrim=0:{_dur(short):.2f}[a0]"
    fc = (f"[0:v]{FRAME}[v0];[1:v]{FRAME}[v1];{a0};[1:a]aresample=48000,aformat=channel_layouts=stereo[a1];"
          "[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]")
    try:
        run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(short), "-i", str(end), "-filter_complex", fc,
             "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(tmp)], timeout=900)
    except Exception as e:  # noqa: BLE001 - the Short goes out without its ending rather than not at all
        tmp.unlink(missing_ok=True)
        log(f"Chưa nối được đoạn kết mời đăng ký ({str(e)[:160]}); Shorts giữ nguyên.")
        return False
    tmp.replace(short)
    log("Đã nối đoạn kết mời đăng ký kênh vào cuối Shorts.")
    return True


def _streams(f: Path) -> dict:
    from .proc import run

    d = json.loads(run([config.find_tool("ffprobe"), "-v", "error", "-show_entries",
                        "stream=codec_type,codec_name,width,height,r_frame_rate,pix_fmt,sample_rate,channels,time_base",
                        "-of", "json", str(f)], timeout=60))
    return {x["codec_type"]: x for x in d.get("streams") or [] if x.get("codec_type") in ("video", "audio")}


def with_ending(cid: int, video: Path, log=lambda m: None) -> Path:
    """The video as it goes up: itself plus the channel's approved ending (owner 2026-12-15: "gắn hết", the videos
    themselves too, not only Shorts), in a file beside it (<name>.end.mp4, made again when either changes). The ending
    is encoded to the video's own size, frame rate and sound, so the long video is joined without being encoded again.
    The video itself when there is no ending or the join fails."""
    from .proc import run

    try:
        st = _streams(video)
        v, a = st.get("video") or {}, st.get("audio") or {}
        w, h = int(v.get("width") or 0), int(v.get("height") or 0)
        end = ready(cid, wide=w > h)
        if end is None or not w:
            return video
        out = video.with_name(video.stem + ".end.mp4")
        if out.exists() and out.stat().st_mtime > max(video.stat().st_mtime, end.stat().st_mtime):
            return out
        if v.get("codec_name") != "h264" or (a and a.get("codec_name") != "aac"):
            raise RuntimeError(f"video {v.get('codec_name')}/{a.get('codec_name')}")
        fps = v.get("r_frame_rate") or "30/1"
        tb = str(v.get("time_base") or "1/15360").split("/")[-1]
        piece = video.with_name(video.stem + ".endpiece.mp4")
        fc = f"[0:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,fps={fps}[v]"
        cmd = [config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(end), "-filter_complex", fc, "-map", "[v]"]
        if a:
            cmd += ["-map", "0:a", "-c:a", "aac", "-b:a", "192k", "-ar", str(a.get("sample_rate") or 48000), "-ac", str(a.get("channels") or 2)]
        else:
            cmd += ["-an"]
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", v.get("pix_fmt") or "yuv420p",
                "-video_track_timescale", tb, str(piece)]
        run(cmd, timeout=600)
        lst = video.with_name(video.stem + ".endlist.txt")
        lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in (video, piece)), encoding="utf-8")
        run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
             "-movflags", "+faststart", str(out)], timeout=1800)
        lst.unlink(missing_ok=True)
        piece.unlink(missing_ok=True)
        if abs(_dur(out) - _dur(video) - _dur(end)) > 1.5:
            raise RuntimeError("độ dài sau khi nối không khớp")
        log("Đã nối đoạn kết mời đăng ký kênh vào cuối video.")
        return out
    except Exception as e:  # noqa: BLE001 - the video goes up without its ending rather than not at all
        for junk in (".end.mp4", ".endpiece.mp4", ".endlist.txt"):
            video.with_name(video.stem + junk).unlink(missing_ok=True)
        log(f"Chưa nối được đoạn kết vào video ({str(e)[:160]}); đăng video như cũ.")
        return video


CLIP_SECS = 5
CREDITS_PER_SEC = 3   # Omni Flash 720p (2026-12-11); the tool approves up to this estimate plus 20 %


def _about(cfg: dict) -> str:
    """What the channel is about, in a few words, for the clip; the part in brackets (models, tight dresses...) left out:
    Tủ Đồ Xinh's "gợi cảm vừa phải (váy ôm...)" got its clip blocked as unsafe, 2026-12-16."""
    text = str(cfg.get("description") or cfg.get("niche") or "").strip()
    first = re.sub(r"\s*\([^)]*\)", "", text.split(".")[0].split(":")[-1]).strip()[:160]
    return f" ({first})" if first else ""


def clip_words(cid: int, ref: str) -> str:
    # outro_motion (channel setting): the owner's own action for the figure, in place of the default tap
    # the channel's own description is left out: Tủ Đồ Xinh's ("người mẫu… gợi cảm vừa phải, váy ôm") got its clip
    # blocked by Flow as "a minor in an unsafe context", 2026-12-16; the name and the art say enough
    cfg = db.get_channel(cid)["config"]
    return (f"@{ref} is the channel's own art: use it only as the reference for the style and the figure, not as the "
            f"first frame; draw a new full-frame scene. Make a {CLIP_SECS}-second vertical 9:16 animated ending for the "
            f"channel \"{name_of(cid)}\" in exactly this art style, colours and line work, with its main figure (its "
            "character, animal or emblem; when it is only a title or a logo, a cute mascot animal or object that fits the "
            "channel; never a child or a young-looking person, nothing suggestive). "
            + (str(cfg.get("outro_motion")).strip().rstrip(".") + ". " if str(cfg.get("outro_motion") or "").strip() else
               "The figure smiles at the viewer and happily taps a big glossy red rounded subscribe button with a white "
               "play-triangle icon on it; the button sinks in and turns grey, a small golden bell beside it rings and swings, "
               "little sparkles pop; then the figure points down toward the bottom left corner. ")
            + "A simple background in the "
            "picture's colours, the camera still. Sound: a soft click, a bell chime, light cheerful music; no speech, no "
            "voice, no words or letters anywhere in the picture.")


def make_clip(cid: int, log=lambda m: None, dry: bool = False) -> Path:
    """Step 2 on Google Flow: the channel's art uploaded, the agent makes the clip from it (credits, capped at the
    estimate + 20 %). The owner said yes to the price first (2026-12-15: "Flow còn credit đấy, tạo video đi")."""
    import os
    import subprocess
    import sys

    from . import flowdraw

    f = folder(cid)
    src = f / "picture.png" if (state(cid).get("picture") or {}).get("ok") else style_picture(cid)
    if src is None or not src.exists():
        raise RuntimeError("Kênh chưa có ảnh nào để Flow làm clip theo.")
    url = flow_url(cid)
    if not url:
        raise RuntimeError("Chưa có dự án Google Flow nào (flow_url).")
    import hashlib

    tall = _tall_base(src, f / "upload.png") if src.name != "picture.png" else src
    ref = f"outro_{cid}_{hashlib.sha1(tall.read_bytes()).hexdigest()[:8]}"   # the same picture: the same upload, reused
    pic = f / f"{ref}.png"
    if not pic.exists():   # its name written into the file: Flow keeps one upload per picture (a copy under a new
        from PIL import Image, PngImagePlugin   # name never reached the "@" menu, 2026-12-15)

        info = PngImagePlugin.PngInfo()
        info.add_text("vf_ref", ref)
        im = Image.open(tall).convert("RGB")   # and in a few corner pixels (Flow seems to match uploads by the picture)
        for k, ch in enumerate(ref.encode()[-8:]):
            im.putpixel((k, 0), (ch, 255 - ch, (ch * 7) % 256))
        im.save(pic, "PNG", pnginfo=info)
    words = f / "clip.txt"
    words.write_text(f"# duration: {CLIP_SECS}\n# aspect: 9:16\n{clip_words(cid, ref)}\n", encoding="utf-8")
    out = f / "clip.new.mp4"
    out.with_suffix(".json").unlink(missing_ok=True)   # an old run's record showed its error for a new failure (2026-12-16)
    args = [str(flowdraw.tool_python()), str(flowdraw.tool_dir() / "animate.py"), url, str(pic), str(words), "--out", str(out),
            "--max-credits", str(CLIP_SECS * CREDITS_PER_SEC)] + (["--dry"] if dry else [])
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    with flowdraw._one:
        p = subprocess.run(args, cwd=str(flowdraw.tool_dir()), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30 * 60,
                           env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0)
    try:
        rec = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rec = {}
    if dry:
        return out
    if p.returncode != 0 or not out.exists():
        said = " ".join(((p.stdout or "")[-500:] + (p.stderr or "")[-300:]).split())
        raise RuntimeError(f"Flow chưa làm được clip: {rec.get('error') or said[-300:]}")
    unmark_clip(out)
    out.replace(f / "clip.mp4")
    mark(cid, "clip", ok=None, by="flow", price=rec.get("price"), clean=True)
    log(f"Flow làm xong clip ({rec.get('price')} credit).")
    return f / "clip.mp4"


_busy: dict[int, str] = {}


def start(cid: int, what: str) -> None:
    """Run a step in the background ("clip" on Flow, "build"), one at a time per channel; the result lands in state."""
    import threading

    if _busy.get(cid):
        raise RuntimeError(f"Đang {_busy[cid]}, đợi xong đã.")
    from . import brand_end

    fn, label = {"clip": (make_clip, "làm clip trên Google Flow"), "build": (build, "dựng đoạn kết"),
                 "logo": (brand_end.make, "dựng đoạn kết logo")}[what]
    _busy[cid] = label

    def go():
        try:
            fn(cid)
            mark(cid, what if what == "clip" else "outro", error="")
        except Exception as e:  # noqa: BLE001 - shown on the page
            mark(cid, "clip" if what == "clip" else "outro", error=str(e)[:300])
        finally:
            _busy.pop(cid, None)

    threading.Thread(target=go, daemon=True).start()


def overview(cid: int) -> dict:
    f = folder(cid)
    cfg = db.get_channel(cid)["config"]
    files = {n: f"/api/channels/{cid}/outro/file/{n}?t={int((f / n).stat().st_mtime)}" for n in ("clip.mp4", "outro.mp4", "outro_wide.mp4") if (f / n).exists()}
    style = style_picture(cid)
    return {"state": state(cid), "files": files, "line": line(cid), "own_line": str(cfg.get("short_outro_text") or ""),
            "on": cfg.get("short_outro") is not False, "busy": _busy.get(cid, ""), "ready": ready(cid) is not None,
            "style": style.name if style else "", "credits": CLIP_SECS * CREDITS_PER_SEC, "secs": CLIP_SECS}
