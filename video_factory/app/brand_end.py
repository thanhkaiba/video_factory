"""A channel's logo ending (owner 2026-12-20): "outro mấy kênh dạng như Ba Lan, Đức, Roman thì làm ngầu tí, dạng logo
hiện và tên kênh và nhạc thôi; kênh Nhật thì cuối video cảm ơn và cũng logo và tên kênh và background tự vẽ hiện ra".

Made once per channel into its ending folder (outro.py: outro.mp4 for Shorts, outro_wide.mp4 for the videos), drawn
by HyperFrames on this machine (no GPU, no credits) and waiting for the owner's approval like any other ending:
  - the background: the channel's own drawn one (outro/bg.png) when it has one, else its YouTube banner, darkened,
    slowly pushing in, dust drifting;
  - the logo (the channel's YouTube avatar) lands with a low hit, a ring flashes out from it, a light sweeps across;
  - the channel's name comes letter by letter, a thin line grows under it;
  - the sound: a cinematic sting made here (a rising whoosh, the hit, a dark chord that rings out);
  - with a puppet host (channel config "puppet"): he thanks the viewer in the channel's voice, cheering beside the
    logo, his beak moving with the words, a quiet chord under them.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from . import config, db, outro

FPS = 30
SECS = 6.0   # without a voice
THANKS = {"ja": "ご視聴ありがとうございました。チャンネル登録もよろしくお願いします。",
          "vi": "Cảm ơn bạn đã xem. Đăng ký kênh để xem thêm nhé!",
          "en": "Thanks for watching. Subscribe for the next one!"}


def logo(cid: int) -> Path | None:
    for f in (config.DATA / "brand" / str(cid) / "youtube_avatar.jpg", config.DATA / "channels" / str(cid) / "avatar.jpg"):
        if f.is_file():
            return f
    return None


def background(cid: int) -> Path | None:
    for f in (outro.folder(cid) / "bg.png", config.DATA / "brand" / str(cid) / "youtube_cover.jpg",
              config.DATA / "channels" / str(cid) / "banner.jpg"):
        if f.is_file():
            return f
    return None


def thanks(cid: int) -> str:
    cfg = db.get_channel(cid)["config"]
    return str(cfg.get("short_outro_text") or "").strip() or THANKS.get(cfg.get("language") or "vi", "")


def _root_hz(cid: int) -> float:
    """Each channel its own key (A, C, D or F minor), the same every time."""
    return (55.0, 65.41, 73.42, 87.31)[cid % 4]


def sting(out: Path, secs: float, root: float, hit: float = 1.0, quiet: bool = False) -> Path:
    """The ending's sound: a rising whoosh into a low hit at `hit` seconds and a dark minor chord ringing out (only the
    chord, softly, under a voice when `quiet`)."""
    from .pipeline.render import run

    ff = config.find_tool("ffmpeg")
    r = root
    chord = "+".join(f"{a}*sin(2*PI*{f:.3f}*t)*(1+0.25*sin(2*PI*{0.21 + 0.07 * k:.2f}*t))"
                     for k, (f, a) in enumerate(((r, 0.5), (r * 1.5, 0.32), (r * 2, 0.34), (r * 2.378, 0.26), (r * 3, 0.18), (r * 4, 0.08))))
    pad_in = 0.0 if quiet else hit
    pad = (f"aevalsrc='({chord})*0.22':s=48000:d={secs:.2f},afade=t=in:st={pad_in:.2f}:d={0.9 if quiet else 0.35},"
           f"afade=t=out:st={secs - 1.6:.2f}:d=1.5,lowpass=f=1800,aecho=0.8:0.7:90|170|260:0.35|0.25|0.15,adelay=0|0")
    if quiet:
        fc = f"{pad},volume=0.5,aformat=channel_layouts=stereo[x]"
    else:
        boom = (f"aevalsrc='(0.9*sin(2*PI*(36+44*exp(-t*7))*t)+0.25*sin(2*PI*(72+60*exp(-t*9))*t))*exp(-t*1.5)':s=48000:d={secs - hit:.2f},"
                f"adelay={int(hit * 1000)}|{int(hit * 1000)}")
        whoosh = (f"anoisesrc=c=pink:a=0.6:d={hit + 0.25:.2f}:r=48000,highpass=f=300,lowpass=f=5000,"
                  f"afade=t=in:st=0:d={hit:.2f}:curve=exp,afade=t=out:st={hit:.2f}:d=0.2,volume=0.5")
        shimmer = (f"aevalsrc='(0.12*sin(2*PI*{r * 8:.2f}*t)+0.08*sin(2*PI*{r * 12:.2f}*t))*exp(-t*1.2)':s=48000:d={secs - hit:.2f},"
                   f"adelay={int(hit * 1000) + 40}|{int(hit * 1000) + 40},aecho=0.8:0.6:120|240:0.4|0.25")
        fc = (f"{pad}[p];{boom}[b];{whoosh}[w];{shimmer}[s];[p][b][w][s]amix=inputs=4:normalize=0,"
              f"atrim=0:{secs:.2f},afade=t=out:st={secs - 0.6:.2f}:d=0.6,aformat=channel_layouts=stereo[x]")
    raw = out.with_suffix(".raw.wav")
    run([ff, "-y", "-v", "error", "-filter_complex", fc, "-map", "[x]", "-ar", "48000", str(raw)], timeout=300)
    run([ff, "-y", "-v", "error", "-i", str(raw), "-af", f"loudnorm=I={-24 if quiet else -16}:TP=-1.5:LRA=11,aresample=48000",
         "-ar", "48000", str(out)], timeout=300)
    raw.unlink(missing_ok=True)
    return out


CSS = """
#root { background: #000; overflow: hidden; }
.bg { position: absolute; inset: -4%; background-size: cover; background-position: center; filter: blur(var(--blur)) brightness(var(--bright)) saturate(.9); opacity: 0; }
.shade { position: absolute; inset: 0; background: radial-gradient(ellipse at 50% 45%, rgba(0,0,0,var(--shade)) 0%, rgba(0,0,0,.35) 55%, rgba(0,0,0,.85) 100%); }
.dust { position: absolute; width: calc(var(--u) * 4); height: calc(var(--u) * 4); border-radius: 50%; background: #ffe9c2; opacity: 0; filter: blur(1px); }
.mark { position: absolute; left: 50%; top: var(--ly); width: var(--ls); height: var(--ls); margin-left: calc(var(--ls) / -2); margin-top: calc(var(--ls) / -2); opacity: 0; }
.logo { position: absolute; inset: 0; border-radius: 50%; overflow: hidden; box-shadow: 0 0 calc(var(--u) * 60) rgba(0,0,0,.8), 0 0 0 calc(var(--u) * 5) var(--accent); }
.logo img { width: 100%; height: 100%; object-fit: cover; display: block; }
.sweep { position: absolute; top: -20%; left: -60%; width: 40%; height: 140%; transform: rotate(18deg);
  background: linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,255,255,.55) 50%, rgba(255,255,255,0) 100%); mix-blend-mode: screen; }
.ring { position: absolute; inset: 0; border-radius: 50%; border: calc(var(--u) * 4) solid var(--accent); opacity: 0; }
.flash { position: absolute; inset: 0; background: radial-gradient(circle at 50% var(--ly), rgba(255,240,220,.55), rgba(255,240,220,0) 40%); opacity: 0; }
.name { position: absolute; left: 0; right: 0; top: var(--ny); text-align: center; font-family: VFHead, sans-serif; font-size: var(--nf);
  color: #f6f1e8; letter-spacing: .08em; white-space: nowrap; text-shadow: 0 calc(var(--u) * 4) calc(var(--u) * 24) rgba(0,0,0,.9); }
.name span { display: inline-block; opacity: 0; }
.line { position: absolute; left: 50%; top: var(--liney); width: var(--lw); height: calc(var(--u) * 4); margin-left: calc(var(--lw) / -2);
  background: linear-gradient(90deg, rgba(0,0,0,0), var(--accent), rgba(0,0,0,0)); transform: scaleX(0); }
.sub { position: absolute; left: 6%; right: 6%; top: var(--sy); text-align: center; font-family: VFBody, sans-serif; font-size: var(--sf);
  color: #e9e2d4; opacity: 0; text-shadow: 0 2px 12px rgba(0,0,0,.9); }
.black { position: absolute; inset: 0; background: #000; opacity: 0; }
"""


def page(name: str, sub: str, w: int, h: int, secs: float, hit: float, accent: str, host: bool, own_bg: bool = False) -> str:
    """The ending as one HyperFrames page (assets/logo.jpg, assets/bg.jpg beside it). A banner behind it is blurred
    into light and colour (its own words would stand behind the channel's name); a background drawn for it (own_bg) is not."""
    from .pipeline import motion

    u = min(w, h) / 1080
    tall = h > w
    shift = 0 if (tall or not host) else -0.12   # (beside the host the logo and name move left of him)
    ls = (470 if tall else 400) * u
    ly = h * (0.36 if tall else 0.37)
    wide_chars = sum(1.18 if ord(c) > 0x2E80 else 0.62 for c in name)   # (CJK letters are a full em, with the spacing)
    nf = min((112 if tall else 108) * u, w * (0.86 if tall or not host else 0.62) / max(1.0, wide_chars))
    v = {"--u": f"{u:.4f}px", "--ls": f"{ls:.1f}px", "--ly": f"{ly:.1f}px", "--ny": f"{ly + ls / 2 + 52 * u:.1f}px",
         "--nf": f"{nf:.1f}px", "--liney": f"{ly + ls / 2 + 52 * u + nf * 1.35:.1f}px", "--lw": f"{min(w * 0.6, 900 * u):.1f}px",
         "--sy": f"{ly + ls / 2 + 52 * u + nf * 1.35 + 34 * u:.1f}px", "--sf": f"{(44 if tall else 40) * u:.1f}px",
         "--accent": accent, "--blur": f"{(3 if own_bg else 34) * u:.1f}px", "--bright": ".9" if own_bg else ".36", "--shade": ".05" if own_bg else ".25"}
    style = ";".join(f"{k}:{x}" for k, x in v.items())
    letters = "".join(f"<span>{motion._esc(c) if c != ' ' else '&nbsp;'}</span>" for c in name)
    dust = "".join(f'<div class="dust d{k}"></div>' for k in range(18))
    return f"""<!doctype html>
<html><head><meta charset="UTF-8"><meta name="viewport" content="width={w}, height={h}">
<script src="assets/gsap.min.js"></script>
<style>
@font-face {{ font-family: VFHead; src: url(assets/fonts/head.ttf); }}
@font-face {{ font-family: VFBody; src: url(assets/fonts/body.ttf); }}
html, body {{ margin: 0; background: #000; }}
#root {{ position: relative; width: {w}px; height: {h}px; {style} }}
{CSS}
</style></head><body>
<div id="root" data-composition-id="brandend" data-start="0" data-duration="{secs:.4f}" data-width="{w}" data-height="{h}" data-fps="{FPS}">
<div class="bg" style="background-image:url(assets/bg.jpg)"></div><div class="shade"></div>{dust}
<div class="flash"></div>
<div class="stage" style="position:absolute;inset:0;transform:translateX({shift * 100:.0f}%)">
<div class="mark"><div class="logo"><img src="assets/logo.jpg" alt=""><div class="sweep"></div></div><div class="ring"></div></div>
<div class="name">{letters}</div><div class="line"></div>{f'<div class="sub">{motion._esc(sub)}</div>' if sub else ''}
</div>
<div class="black"></div>
</div>
<script>
window.__timelines = window.__timelines || {{}};
const tl = gsap.timeline({{ paused: true }});
const S = {secs:.3f}, HIT = {hit:.3f}, W = {w}, H = {h};
tl.to(".bg", {{opacity: 1, duration: 0.8, ease: "power1.out"}}, 0);
tl.fromTo(".bg", {{scale: 1.0}}, {{scale: 1.08, duration: S, ease: "none"}}, 0);
document.querySelectorAll(".dust").forEach((d, k) => {{
  const r = (n) => {{ const x = Math.sin(k * 127.1 + n * 311.7) * 43758.5453; return x - Math.floor(x); }};
  gsap.set(d, {{left: (r(1) * 100) + "%", top: (r(2) * 100) + "%", scale: 0.5 + r(3) * 1.4}});
  tl.to(d, {{opacity: 0.25 + r(4) * 0.45, duration: 1.2}}, 0.3 + r(5));
  tl.to(d, {{y: -(40 + r(6) * 120), x: (r(7) - 0.5) * 80, duration: S, ease: "none"}}, 0);
}});
tl.fromTo(".mark", {{opacity: 0, scale: 1.35, filter: "blur(18px)"}}, {{opacity: 1, scale: 1, filter: "blur(0px)", duration: 0.55, ease: "power3.out"}}, HIT - 0.35);
tl.fromTo(".flash", {{opacity: 0}}, {{opacity: 1, duration: 0.08}}, HIT);
tl.to(".flash", {{opacity: 0, duration: 0.9, ease: "power2.out"}}, HIT + 0.08);
tl.fromTo(".ring", {{opacity: 0.9, scale: 1}}, {{opacity: 0, scale: 1.9, duration: 1.1, ease: "power2.out"}}, HIT);
tl.fromTo(".mark", {{y: 0}}, {{y: -6, duration: 0.12, yoyo: true, repeat: 1}}, HIT);
const L = document.querySelectorAll(".name span");
L.forEach((s, k) => tl.fromTo(s, {{opacity: 0, y: 18, filter: "blur(8px)"}}, {{opacity: 1, y: 0, filter: "blur(0px)", duration: 0.45, ease: "power2.out"}},
  HIT + 0.35 + k * Math.min(0.06, 0.9 / Math.max(1, L.length))));
tl.fromTo(".name", {{letterSpacing: "0.32em"}}, {{letterSpacing: "0.08em", duration: 1.6, ease: "power3.out"}}, HIT + 0.3);
tl.to(".line", {{scaleX: 1, duration: 0.9, ease: "power3.inOut"}}, HIT + 0.9);
if (document.querySelector(".sub")) tl.fromTo(".sub", {{opacity: 0, y: 10}}, {{opacity: 1, y: 0, duration: 0.6}}, HIT + 1.2);
tl.fromTo(".sweep", {{left: "-60%"}}, {{left: "130%", duration: 0.9, ease: "power2.inOut"}}, HIT + 1.5);
tl.to(".mark", {{scale: 1.03, duration: S - HIT - 1.4, ease: "none"}}, HIT + 0.6);
tl.to(".black", {{opacity: 1, duration: 0.6, ease: "power1.in"}}, S - 0.6);
tl.set({{}}, {{}}, S);
window.__timelines["brandend"] = tl;
</script></body></html>"""


def _accent(cid: int) -> str:
    """The ring and line in a colour taken from the logo (its strongest one), gold when it has none."""
    from PIL import Image

    f = logo(cid)
    try:
        im = Image.open(f).convert("RGB").resize((48, 48))
        best, score = (212, 175, 90), 0.0
        for r, g, b in im.getdata():
            mx, mn = max(r, g, b), min(r, g, b)
            s = (mx - mn) * (mx / 255)
            if s > score:
                best, score = (r, g, b), s
        return "#%02x%02x%02x" % best if score > 60 else "#d4af5a"
    except Exception:  # noqa: BLE001
        return "#d4af5a"


def make(cid: int, log=lambda m: None) -> Path:
    """The channel's logo ending, both frames (outro.mp4 tall, outro_wide.mp4 wide), waiting for the owner."""
    from PIL import Image

    from .pipeline import motion, puppet
    from .pipeline.render import run

    ch = db.get_channel(cid)
    cfg = ch["config"]
    lang = cfg.get("language") or "vi"
    mark_f, bg_f = logo(cid), background(cid)
    if not mark_f:
        raise RuntimeError("Kênh chưa có ảnh đại diện (logo) để làm đoạn kết.")
    if not motion.ready():
        raise RuntimeError("Máy này chưa cài HyperFrames (đồ hoạ chuyển động).")
    f = outro.folder(cid)
    work = config.DATA / "cache" / "brandend" / str(cid)
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    name = outro.name_of(cid)
    host = puppet.files(str(cfg.get("puppet") or ""))
    voice, hit, secs = None, 1.0, SECS
    if host:
        voice = outro.speak_text(cid, thanks(cid), work / "thanks.wav")
        hit = 0.6
        secs = max(SECS, round(0.9 + outro._dur(voice) + 1.6, 2))
    sound = sting(work / "sound.wav", secs, _root_hz(cid), hit, quiet=bool(voice))
    if voice:   # the thanks from 0.9 s over the quiet chord
        mixed = work / "mix.wav"
        run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(sound), "-i", str(voice), "-filter_complex",
             "[1:a]aresample=48000,aformat=channel_layouts=stereo,adelay=900|900,apad[v];[0:a][v]amix=inputs=2:normalize=0:duration=first,"
             "loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000[x]",
             "-map", "[x]", "-ar", "48000", str(mixed)], timeout=300)
        sound = mixed
    accent = _accent(cid)
    n = int(round(secs * FPS))
    for out_name, (W, H) in (("outro_wide.mp4", (1920, 1080)), ("outro.mp4", (1080, 1920))):
        proj = motion._project(work, f"page_{W}x{H}", lang)
        Image.open(mark_f).convert("RGB").save(proj / "assets" / "logo.jpg", quality=95)
        if bg_f:
            Image.open(bg_f).convert("RGB").save(proj / "assets" / "bg.jpg", quality=92)
        sub = thanks(cid).split("。")[0] + ("。" if lang == "ja" else "") if host else ""
        (proj / "index.html").write_text(page(name, sub, W, H, secs, hit, accent, bool(host) and W > H, bg_f is not None and bg_f.name == "bg.png"), encoding="utf-8")
        fdir = motion._run(proj, n, log, timeout=240 + n * 2)
        if not fdir:
            raise RuntimeError("Chưa dựng được hình đoạn kết (HyperFrames).")
        pattern = str(fdir / motion.frame_pattern(fdir))
        inputs = ["-framerate", str(FPS), "-i", pattern]
        fc = "[0:v]format=yuv420p[v]"
        if host:   # the host cheers beside the logo, his beak with the words
            rig = puppet.Rig(host, round(H * (puppet.HEIGHT * (1.25 if W > H else 0.9))))
            env = puppet.envelope(voice, FPS, n, 0.9)
            cw, chh = puppet.frames(rig, "cheer", env, FPS, True, cid, work / f"pup_{W}")
            x = W - cw - round(W * (0.08 if W > H else 0.04))
            y = round(H * puppet.FEET) - chh
            inputs += ["-framerate", str(FPS), "-i", str(work / f"pup_{W}" / "p_%05d.png")]
            fc = f"[0:v][1:v]overlay={x}:{y}:eof_action=pass:format=auto,format=yuv420p[v]"
        k = len(inputs) // 4
        run([config.find_tool("ffmpeg"), "-y", "-v", "error", *inputs, "-i", str(sound), "-filter_complex", fc,
             "-map", "[v]", "-map", f"{k}:a", "-frames:v", str(n), "-c:v", "libx264", "-preset", "medium", "-crf", "18",
             "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest",
             "-movflags", "+faststart", str(f / out_name)], timeout=900)
    outro.mark(cid, "outro", ok=None, length=round(secs, 2), line=thanks(cid) if host else "", kind="logo")
    shutil.rmtree(work, ignore_errors=True)
    log(f"Đã dựng đoạn kết logo {secs:.1f} giây.")
    return f / "outro.mp4"
