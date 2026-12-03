"""Motion graphics for a video's scenes, drawn by HyperFrames (HeyGen, Apache 2.0): HTML and GSAP rendered frame by
frame in a headless Chrome, written as transparent PNG frames, then laid over the scene's clip by FFmpeg (render.py).

Four kinds:
    hook     the opening line, word by word, at the top of the first scene (instead of the plain subtitle hook)
    chapter  a chapter's number and title, where the chapter begins
    name     a person's name, the first time they are on screen
    mark     a history video's date and place, and a map that closes in on a pin

Speed: starting the browser costs ~9 s and every captured pixel costs time, so each kind is ONE render: all its cards
one after the other on a single timeline, in a frame only as large as the card (FFmpeg puts it in its place), written
as a PNG sequence (no video encoding); each card is then a run of those frames.

Everything runs in its own folder (tools/engines/motion): a portable Node.js, the hyperframes CLI and GSAP from npm, and
the Chrome the CLI downloads. Telemetry and update checks are off. Nothing here may stop a video: a kind that cannot be
drawn leaves those scenes as they were (the plain map card, the subtitle hook, no card).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from .. import config

HF_VERSION = "0.10.8"
GSAP_VERSION = "3.15.1"
FPS = 30
FRAMES = {"hook": 102, "chapter": 126, "name": 114, "mark": 168, "fact": 96, "route": 174}   # 3.4 s, 4.2 s, 3.8 s, 5.6 s, 3.2 s, 5.8 s


def root() -> Path:
    return config.TOOLS / "engines" / "motion"


def node() -> Path:
    return root() / "node" / ("node.exe" if config.IS_WINDOWS else "bin/node")


def cli() -> Path:
    return root() / "node_modules" / "hyperframes" / "bin" / "hyperframes.mjs"


def ready() -> bool:
    return node().exists() and cli().exists() and (root() / "node_modules" / "gsap" / "dist" / "gsap.min.js").exists()


def env() -> dict:
    e = dict(os.environ)
    e.update(HYPERFRAMES_NO_TELEMETRY="1", DO_NOT_TRACK="1", HYPERFRAMES_NO_UPDATE_CHECK="1", HYPERFRAMES_SKIP_SKILLS="1",
             HYPERFRAMES_NO_AUTO_INSTALL="1", HYPERFRAMES_CACHE_DIR=str(root() / "cache"), HYPERFRAMES_AGENT="1")
    # the CLI looks for FFmpeg and FFprobe on PATH: the app's own build (tools/ffmpeg) is usually not there
    dirs = [str(node().parent)]
    for tool in ("ffmpeg", "ffprobe"):
        found = config.find_tool(tool)
        if found and str(Path(found).parent) not in dirs:
            dirs.append(str(Path(found).parent))
    e["PATH"] = os.pathsep.join([*dirs, e.get("PATH", "")])
    return e


def _install_later(log) -> None:
    try:
        from ..setup import system, tasks

        if not any(t["key"] == "motion" and t["status"] == "running" for t in tasks.all_tasks()):
            system.run_installer("motion")
            log("Chưa có đồ hoạ chuyển động (HyperFrames) trên máy: đang cài nền, video sau sẽ dùng.")
    except Exception:  # noqa: BLE001
        pass


def _esc(s) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


CHAPTER = {"vi": "Chương {n}", "en": "Chapter {n}", "ja": "第{n}章", "zh": "第{n}章", "ko": "제{n}장", "es": "Capítulo {n}", "pt": "Capítulo {n}",
           "fr": "Chapitre {n}", "de": "Kapitel {n}", "it": "Capitolo {n}", "id": "Bab {n}", "th": "บทที่ {n}", "ru": "Глава {n}"}


def chapter_label(lang: str, n: int) -> str:
    return CHAPTER.get((lang or "en").split("-")[0], "{n}").format(n=n)


def _even(x: float) -> int:
    return max(2, int(round(x / 2)) * 2)


# ---------------------------------------------------------------- the cards
# Each kind: where its box sits in the video frame (x, y, w, h as shares of the frame), its CSS, one card's markup,
# and the tweens of one card (`q(sel)` finds inside that card, `t` is when it starts). Sizes are in `u`: a pixel of
# a 1080 p picture, whatever the frame.
BOX = {"hook": (0.0, 0.04, 1.0, 0.30), "chapter": (0.03, 0.28, 0.68, 0.44), "name": (0.035, 0.555, 0.5, 0.17), "mark": (0.0, 0.0, 1.0, 0.40),
       "fact": (0.035, 0.60, 0.62, 0.20), "route": (0.50, 0.07, 0.465, 0.56)}
ROUTE_MAP = (0.9, 0.82)   # the map inside the route card's box (shares of the box): the tile is cut to this shape

CSS = {
    "hook": """
.hook { position: absolute; left: 6%; right: 6%; top: 12%; display: flex; flex-wrap: wrap; justify-content: center; gap: calc(var(--u) * 10) calc(var(--u) * 12);
  font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 78); line-height: 1.12; text-align: center; text-transform: uppercase; }
/* each word on its own dark plate: readable over any picture, a yellow wall included */
.hook span { display: inline-block; opacity: 0; padding: 0 calc(var(--u) * 14); border-radius: calc(var(--u) * 10); background: rgba(10,8,18,.78);
  -webkit-text-stroke: calc(var(--u) * 2) rgba(0,0,0,.55); paint-order: stroke fill; text-shadow: 0 calc(var(--u) * 3) calc(var(--u) * 10) rgba(0,0,0,.6); }
.hook span.hot { color: #ffd23f; }""",
    "chapter": """
.shade { position: absolute; inset: 0; background: radial-gradient(closest-side ellipse at 42% 50%, rgba(5,4,12,.68) 0%, rgba(5,4,12,.4) 55%, rgba(5,4,12,0) 100%); opacity: 0; }
.card { position: absolute; left: 6%; top: 22%; width: 88%; }
.num { font-weight: 700; letter-spacing: .32em; text-transform: uppercase; font-size: calc(var(--u) * 30); color: #ffd23f; }
.rule { height: calc(var(--u) * 5); width: 100%; margin: calc(var(--u) * 16) 0 calc(var(--u) * 20); background: linear-gradient(90deg, #e63946, #ffd23f); transform-origin: 0 50%; }
.title { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 84); line-height: 1.05; text-shadow: 0 calc(var(--u) * 4) calc(var(--u) * 18) rgba(0,0,0,.7); }
.mask { overflow: hidden; padding-bottom: calc(var(--u) * 10); }
.steps { display: flex; gap: calc(var(--u) * 10); margin-top: calc(var(--u) * 22); }
.steps i { display: block; width: calc(var(--u) * 46); height: calc(var(--u) * 7); border-radius: calc(var(--u) * 4); background: rgba(255,255,255,.28); opacity: 0; }
.steps i.done { background: #ffd23f; } .steps i.now { background: #e63946; }""",
    "name": """
.tag { position: absolute; left: 2%; top: 22%; display: flex; align-items: stretch; }
.bar { width: calc(var(--u) * 10); background: #e63946; transform-origin: 50% 100%; }
.plate { padding: calc(var(--u) * 12) calc(var(--u) * 26) calc(var(--u) * 14); background: rgba(8,6,16,.78); clip-path: inset(0 100% 0 0); }
.who { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 46); line-height: 1.1; white-space: nowrap; }
.line { height: calc(var(--u) * 3); margin-top: calc(var(--u) * 8); background: #ffd23f; transform-origin: 0 50%; }""",
    "fact": """
.fact { position: absolute; left: 2%; top: 20%; display: flex; align-items: stretch; }
.fbar { width: calc(var(--u) * 12); background: #ffd23f; transform-origin: 50% 100%; }
.fbox { padding: calc(var(--u) * 10) calc(var(--u) * 30) calc(var(--u) * 14); background: rgba(8,6,16,.8); clip-path: inset(0 100% 0 0); }
.ftxt { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 66); line-height: 1.08; white-space: nowrap; color: #fff; }
.ftxt b { color: #ffd23f; font-weight: 900; }""",
    "route": """
.rmap { position: absolute; left: 5%; top: 6%; width: 90%; height: 82%; border-radius: calc(var(--u) * 22); overflow: hidden; opacity: 0;
  border: calc(var(--u) * 5) solid rgba(255,255,255,.92); box-shadow: 0 calc(var(--u) * 12) calc(var(--u) * 34) rgba(0,0,0,.6); background: #1b2430; }
.rmap img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; filter: saturate(.75) brightness(.82); }
.rmap svg { position: absolute; inset: 0; width: 100%; height: 100%; }
.rline { fill: none; stroke: #e63946; stroke-width: 1.3; stroke-linecap: round; stroke-dasharray: 100; stroke-dashoffset: 100; }
.rglow { fill: none; stroke: rgba(255,255,255,.85); stroke-width: 2.3; stroke-linecap: round; stroke-dasharray: 100; stroke-dashoffset: 100; }
.rdot { position: absolute; width: calc(var(--u) * 22); height: calc(var(--u) * 22); margin: calc(var(--u) * -11) 0 0 calc(var(--u) * -11); border-radius: 50%;
  background: #ffd23f; border: calc(var(--u) * 4) solid #fff; box-shadow: 0 calc(var(--u) * 3) calc(var(--u) * 8) rgba(0,0,0,.6); transform: scale(0); }
.rdot.to { background: #e63946; }
.rname { position: absolute; padding: calc(var(--u) * 5) calc(var(--u) * 14); background: rgba(8,6,16,.82); border-radius: calc(var(--u) * 8); white-space: nowrap;
  font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 28); opacity: 0; transform: translate(-50%, 0); }""",
    "mark": """
.label { position: absolute; left: 3.5%; top: 10%; display: flex; }
.lbar { width: calc(var(--u) * 8); background: #e63946; transform-origin: 50% 0; }
.lbox { padding: calc(var(--u) * 14) calc(var(--u) * 28); background: rgba(10,8,20,.76); clip-path: inset(0 100% 0 0); }
.when { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 58); line-height: 1.05; white-space: nowrap; }
.where { font-size: calc(var(--u) * 30); color: #e1dcef; margin-top: calc(var(--u) * 6); white-space: nowrap; }
.map { position: absolute; right: 3.5%; top: 10%; width: calc(var(--u) * 300); height: calc(var(--u) * 300); border-radius: calc(var(--u) * 26);
  border: calc(var(--u) * 5) solid rgba(255,255,255,.92); overflow: hidden; box-shadow: 0 calc(var(--u) * 10) calc(var(--u) * 30) rgba(0,0,0,.55); opacity: 0; }
.map img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
.pin { position: absolute; left: 50%; top: 50%; width: calc(var(--u) * 28); height: calc(var(--u) * 28); margin: calc(var(--u) * -14) 0 0 calc(var(--u) * -14);
  border-radius: 50%; background: #e63946; border: calc(var(--u) * 4) solid #fff; box-shadow: 0 calc(var(--u) * 3) calc(var(--u) * 8) rgba(0,0,0,.6); }
.ring { position: absolute; left: 50%; top: 50%; width: calc(var(--u) * 28); height: calc(var(--u) * 28); margin: calc(var(--u) * -14) 0 0 calc(var(--u) * -14);
  border-radius: 50%; border: calc(var(--u) * 4) solid #ffd23f; opacity: 0; }""",
}


def _markup(kind: str, k: int, v: dict) -> str:
    if kind == "hook":
        words = str(v.get("text") or "").split()[:14]
        return '<div class="hook">' + "".join(f'<span class="{"hot" if i == len(words) - 1 else ""}">{_esc(w)}</span>' for i, w in enumerate(words)) + "</div>"
    if kind == "chapter":
        pos, of = int(v.get("pos") or 0), int(v.get("of") or 0)
        steps = ('<div class="steps">' + "".join(f'<i class="{"done" if n < pos else "now" if n == pos else ""}"></i>' for n in range(1, of + 1)) + "</div>") if of and pos else ""
        return (f'<div class="shade"></div><div class="card"><div class="mask"><div class="num">{_esc(v.get("label", ""))}</div></div>'
                f'<div class="rule"></div><div class="mask"><div class="title">{_esc(v.get("title", ""))}</div></div>{steps}</div>')
    if kind == "name":
        return f'<div class="tag"><div class="bar"></div><div class="plate"><div class="who">{_esc(v.get("name", ""))}</div><div class="line"></div></div></div>'
    if kind == "fact":
        words = str(v.get("text") or "").split()
        hot = next((i for i, w in enumerate(words) if any(c.isdigit() for c in w)), 0)   # the number is the point
        return ('<div class="fact"><div class="fbar"></div><div class="fbox"><div class="ftxt">'
                + " ".join(f"<b>{_esc(w)}</b>" if i == hot else _esc(w) for i, w in enumerate(words)) + "</div></div></div>")
    if kind == "route":
        (ax, ay), (bx, by) = v.get("a") or (0.3, 0.5), v.get("b") or (0.7, 0.5)
        # a gentle arc between the two places (the control point off the middle, across the line), drawn in a 0-100 box
        mx, my, dx, dy = (ax + bx) / 2, (ay + by) / 2, bx - ax, by - ay
        cx, cy = mx - dy * 0.22, my + dx * 0.22
        path = f"M {ax * 100:.2f} {ay * 100:.2f} Q {cx * 100:.2f} {cy * 100:.2f} {bx * 100:.2f} {by * 100:.2f}"

        def name(text, x, y, cls):
            below = y < 0.5   # the label on the side with more room
            return (f'<div class="rname {cls}" style="left:{min(0.86, max(0.14, x)) * 100:.2f}%; top:calc({y * 100:.2f}% {"+" if below else "-"} var(--u) * {22 if below else 62})">'
                    f"{_esc(text)}</div>") if text else ""
        return (f'<div class="rmap"><img src="{_esc(v.get("tile", ""))}" alt="">'
                f'<svg viewBox="0 0 100 100" preserveAspectRatio="none"><path class="rglow" pathLength="100" d="{path}"/><path class="rline" pathLength="100" d="{path}"/></svg>'
                f'<div class="rdot from" style="left:{ax * 100:.2f}%; top:{ay * 100:.2f}%"></div><div class="rdot to" style="left:{bx * 100:.2f}%; top:{by * 100:.2f}%"></div>'
                + name(v.get("from"), ax, ay, "from") + name(v.get("to"), bx, by, "to") + "</div>")
    when, where = v.get("when") or "", v.get("where") or ""
    label = (f'<div class="label"><div class="lbar"></div><div class="lbox">{f"<div class=when>{_esc(when)}</div>" if when else ""}'
             f'{f"<div class=where>{_esc(where)}</div>" if where else ""}</div></div>') if (when or where) else ""
    m = (f'<div class="map"><img class="tile" src="{_esc(v["tile"])}" alt=""><div class="ring r1"></div><div class="ring r2"></div><div class="pin"></div></div>'
         if v.get("tile") else "")
    return label + m


# one card's tweens; `q` and `t` are given by the page's script
TWEENS = {
    "hook": """
tl.fromTo(q("span"), { opacity: 0, y: 40, scale: 1.25 }, { opacity: 1, y: 0, scale: 1, duration: 0.32, ease: "back.out(2.2)", stagger: 0.11 }, t + 0.1);
tl.to(q("span"), { opacity: 0, y: -24, duration: 0.3, ease: "power2.in", stagger: 0.02 }, t + 2.95);""",
    "chapter": """
tl.to(q(".shade"), { opacity: 1, duration: 0.5, ease: "power1.out" }, t);
tl.fromTo(q(".rule"), { scaleX: 0 }, { scaleX: 1, duration: 0.7, ease: "power3.inOut" }, t + 0.15);
tl.fromTo(q(".num"), { yPercent: 110 }, { yPercent: 0, duration: 0.55, ease: "power3.out" }, t + 0.3);
tl.fromTo(q(".title"), { yPercent: 105, opacity: 0 }, { yPercent: 0, opacity: 1, duration: 0.75, ease: "power4.out" }, t + 0.45);
if (q(".steps i").length) {
  tl.to(q(".steps i"), { opacity: 1, duration: 0.3, stagger: 0.05, ease: "power1.out" }, t + 0.9);
  tl.fromTo(q(".steps i.now"), { scaleX: 0.2 }, { scaleX: 1, duration: 0.5, ease: "back.out(2)", transformOrigin: "0 50%" }, t + 1.2);
  tl.to(q(".steps i"), { opacity: 0, duration: 0.3 }, t + 3.4);
}
tl.to(q(".num, .title"), { yPercent: -110, opacity: 0, duration: 0.45, ease: "power2.in", stagger: 0.05 }, t + 3.45);
tl.to(q(".rule"), { scaleX: 0, transformOrigin: "100% 50%", duration: 0.45, ease: "power2.in" }, t + 3.5);
tl.to(q(".shade"), { opacity: 0, duration: 0.5 }, t + 3.6);""",
    "name": """
tl.fromTo(q(".bar"), { scaleY: 0 }, { scaleY: 1, duration: 0.35, ease: "power3.out" }, t + 0.1);
tl.to(q(".plate"), { clipPath: "inset(0 0% 0 0)", duration: 0.6, ease: "power3.out" }, t + 0.3);
tl.fromTo(q(".who"), { x: -30, opacity: 0 }, { x: 0, opacity: 1, duration: 0.5, ease: "power3.out" }, t + 0.45);
tl.fromTo(q(".line"), { scaleX: 0 }, { scaleX: 1, duration: 0.5, ease: "power2.out" }, t + 0.7);
tl.to(q(".plate"), { clipPath: "inset(0 100% 0 0)", duration: 0.45, ease: "power2.in" }, t + 3.1);
tl.to(q(".bar"), { scaleY: 0, duration: 0.3, ease: "power2.in" }, t + 3.35);""",
    "fact": """
tl.fromTo(q(".fbar"), { scaleY: 0 }, { scaleY: 1, duration: 0.3, ease: "power3.out" }, t + 0.05);
tl.to(q(".fbox"), { clipPath: "inset(0 0% 0 0)", duration: 0.5, ease: "power3.out" }, t + 0.2);
tl.fromTo(q(".ftxt"), { x: -34, opacity: 0 }, { x: 0, opacity: 1, duration: 0.45, ease: "power3.out" }, t + 0.3);
tl.fromTo(q(".ftxt b"), { scale: 1.35 }, { scale: 1, duration: 0.5, ease: "back.out(2.4)", transformOrigin: "0 60%" }, t + 0.45);
tl.to(q(".fbox"), { clipPath: "inset(0 100% 0 0)", duration: 0.4, ease: "power2.in" }, t + 2.55);
tl.to(q(".fbar"), { scaleY: 0, duration: 0.25, ease: "power2.in" }, t + 2.8);""",
    "route": """
tl.fromTo(q(".rmap"), { opacity: 0, scale: 0.9 }, { opacity: 1, scale: 1, duration: 0.55, ease: "back.out(1.5)" }, t + 0.1);
tl.fromTo(q(".rmap img"), { scale: 1.18 }, { scale: 1, duration: 4.6, ease: "power1.out" }, t + 0.1);
tl.to(q(".rdot.from"), { scale: 1, duration: 0.4, ease: "back.out(2.5)" }, t + 0.6);
tl.to(q(".rname.from"), { opacity: 1, duration: 0.35 }, t + 0.75);
tl.to(q(".rglow, .rline"), { strokeDashoffset: 0, duration: 2.3, ease: "power2.inOut" }, t + 1.1);
tl.to(q(".rdot.to"), { scale: 1, duration: 0.45, ease: "back.out(2.5)" }, t + 3.25);
tl.to(q(".rname.to"), { opacity: 1, duration: 0.35 }, t + 3.4);
tl.to(q(".rmap"), { opacity: 0, scale: 0.94, duration: 0.45, ease: "power2.in" }, t + 5.25);""",
    "mark": """
if (q(".lbox").length) {
  tl.fromTo(q(".lbar"), { scaleY: 0 }, { scaleY: 1, duration: 0.35, ease: "power3.out" }, t + 0.15);
  tl.to(q(".lbox"), { clipPath: "inset(0 0% 0 0)", duration: 0.65, ease: "power3.out" }, t + 0.3);
  tl.fromTo(q(".when"), { y: 26, opacity: 0 }, { y: 0, opacity: 1, duration: 0.5, ease: "power3.out" }, t + 0.45);
  tl.fromTo(q(".where"), { y: 18, opacity: 0 }, { y: 0, opacity: 1, duration: 0.5, ease: "power3.out" }, t + 0.62);
  tl.to(q(".lbox"), { clipPath: "inset(0 100% 0 0)", duration: 0.45, ease: "power2.in" }, t + 5.0);
  tl.to(q(".lbar"), { scaleY: 0, duration: 0.3, ease: "power2.in" }, t + 5.25);
}
if (q(".map").length) {
  tl.fromTo(q(".map"), { opacity: 0, scale: 0.85 }, { opacity: 1, scale: 1, duration: 0.55, ease: "back.out(1.6)" }, t + 0.35);
  tl.fromTo(q(".tile"), { scale: 2.1 }, { scale: 1, duration: 2.2, ease: "power2.inOut" }, t + 0.35);
  tl.fromTo(q(".pin"), { y: -160, opacity: 0 }, { y: 0, opacity: 1, duration: 0.55, ease: "bounce.out" }, t + 2.0);
  for (const [c, at] of [[".r1", 2.5], [".r2", 3.1], [".r1", 3.7]]) tl.fromTo(q(c), { scale: 1, opacity: 0.9 }, { scale: 4.2, opacity: 0, duration: 1.0, ease: "power1.out", immediateRender: false }, t + at);
  tl.to(q(".map"), { opacity: 0, scale: 0.92, duration: 0.45, ease: "power2.in" }, t + 5.05);
}""",
}


def _page(kind: str, fw: int, fh: int, cards: list[dict]) -> tuple[str, tuple[int, int, int, int]]:
    """One composition: every card of this kind, one after the other, in a transparent box of the frame. Returns the
    HTML and where the box goes in the video frame (x, y, w, h)."""
    bx, by, bw, bh = BOX[kind]
    x, y, w, h = _even(bx * fw), _even(by * fh), _even(bw * fw), _even(bh * fh)
    u = min(fw, fh) / 1080
    secs = FRAMES[kind] / FPS
    total = secs * len(cards)
    clips = "\n".join(f'<div id="c{k}" class="clip" data-start="{k * secs:.4f}" data-duration="{secs:.4f}" data-track-index="1" '
                      f'data-layout-allow-overflow data-layout-allow-overlap>{_markup(kind, k, v)}</div>' for k, v in enumerate(cards))
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width={w}, height={h}">
<script src="assets/gsap.min.js"></script>
<style>
@font-face {{ font-family: VFHead; src: url(assets/fonts/head.ttf); }}
@font-face {{ font-family: VFBody; src: url(assets/fonts/body.ttf); }}
html, body {{ margin: 0; background: transparent; }}
#root {{ position: relative; width: {w}px; height: {h}px; overflow: hidden; background: transparent; --u: {u:.4f}px; font-family: VFBody, sans-serif; color: #fff; }}
.clip {{ position: absolute; inset: 0; }}
{CSS[kind]}
</style></head>
<body>
<div id="root" data-composition-id="{kind}" data-start="0" data-duration="{total:.4f}" data-width="{w}" data-height="{h}" data-fps="{FPS}">
{clips}
</div>
<script>
window.__timelines = window.__timelines || {{}};
const tl = gsap.timeline({{ paused: true }});
for (let k = 0; k < {len(cards)}; k++) {{
  const box = document.getElementById("c" + k), t = k * {secs:.4f};
  const q = (sel) => box.querySelectorAll(sel);
  {TWEENS[kind]}
}}
tl.set({{}}, {{}}, {total:.4f});
window.__timelines["{kind}"] = tl;
</script>
</body></html>"""
    return html, (x, y, w, h)


# ---------------------------------------------------------------- rendering
def _project(work: Path, kind: str, lang: str) -> Path:
    from . import fonts

    p = work / kind
    shutil.rmtree(p, ignore_errors=True)  # (a kind whose cards did not change is not made again: see make)
    (p / "assets" / "fonts").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root() / "node_modules" / "gsap" / "dist" / "gsap.min.js", p / "assets" / "gsap.min.js")
    heavy, _ = fonts.pick(lang, heavy=True)
    light, _ = fonts.pick(lang)
    for src, name in ((heavy or light, "head.ttf"), (light or heavy, "body.ttf")):
        if src and Path(src).exists():
            shutil.copyfile(src, p / "assets" / "fonts" / name)
    return p


def _run(project: Path, n_frames: int, log) -> Path | None:
    out = project / "frames"
    cmd = [str(node()), str(cli()), "render", "--output", "frames", "--format", "png-sequence", "--fps", str(FPS), "--quiet", "--no-wait"]
    try:
        p = subprocess.run(cmd, cwd=project, env=env(), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=120 + n_frames // 4, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if p.returncode != 0:
            log(f"Đồ hoạ chuyển động ({project.name}) chưa dựng được: {(p.stderr or p.stdout)[-300:].strip()}")
            return None
    except subprocess.TimeoutExpired:
        log(f"Đồ hoạ chuyển động ({project.name}) quá lâu, bỏ qua lần này.")
        return None
    got = len(list(out.glob("frame_*.png"))) if out.exists() else 0
    if got < n_frames:
        log(f"Đồ hoạ chuyển động ({project.name}) thiếu khung hình ({got}/{n_frames}), bỏ qua.")
        return None
    return out


def make(jobs: list[dict], work: Path, width: int, height: int, lang: str, log=print) -> dict[int, list[dict]]:
    """jobs: [{"scene": i, "kind": hook|chapter|name|mark, "vars": {...}, "tile": Path | None}].
    Returns {scene: [{"frames": dir, "start": first frame number, "count": n, "x", "y"}, ...]} for what came out."""
    if not jobs:
        return {}
    if not ready():
        _install_later(log)
        return {}
    work.mkdir(parents=True, exist_ok=True)
    out: dict[int, list[dict]] = {}
    for kind in FRAMES:
        mine = [j for j in jobs if j["kind"] == kind]
        if not mine:
            continue
        try:
            if kind == "route":
                mine = [j for j in mine if j.get("tile")]   # a journey without its map is not shown
                if not mine:
                    continue
            cards = [{**j["vars"], **({"tile": f"assets/tile_{k}.png"} if j.get("tile") else {})} for k, j in enumerate(mine)]
            html, (x, y, w, h) = _page(kind, width, height, cards)
            html += f"<!-- {json.dumps([j.get('key') for j in mine])} {lang} -->"   # the maps' places: a new place, a new render
            proj, frames = work / kind, None
            n = FRAMES[kind] * len(cards)
            try:   # the same cards drawn before (a render resumed after a restart): their frames are used again
                if (proj / "index.html").read_text(encoding="utf-8") == html and len(list((proj / "frames").glob("frame_*.png"))) >= n:
                    frames = proj / "frames"
            except OSError:
                pass
            if not frames:
                proj = _project(work, kind, lang)
                for k, j in enumerate(mine):
                    if j.get("tile"):
                        shutil.copyfile(j["tile"], proj / "assets" / f"tile_{k}.png")
                (proj / "index.html").write_text(html, encoding="utf-8")
                frames = _run(proj, n, log)
            if frames:
                for k, j in enumerate(mine):
                    out.setdefault(j["scene"], []).append({"kind": kind, "frames": frames, "start": k * FRAMES[kind] + 1, "count": FRAMES[kind], "x": x, "y": y})
        except Exception as e:  # noqa: BLE001 - this kind is left out, the video goes on
            log(f"Bỏ qua đồ hoạ chuyển động loại {kind}: {str(e)[:200]}")
    n = sum(len(v) for v in out.values())
    if n:
        log(f"Đồ hoạ chuyển động: {n} đoạn (câu mở đầu, thẻ chương, tên nhân vật, mốc thời gian, số liệu, hành trình).")
    return out


def self_test(log=print) -> None:
    """After installing: one chapter card, or the install is reported as failed."""
    d = config.DATA / "tmp" / "motion_test"
    shutil.rmtree(d, ignore_errors=True)
    got = make([{"scene": 0, "kind": "chapter", "vars": {"label": "Chapter 1", "title": "Test"}}], d, 640, 360, "en", log)
    if not got:
        raise RuntimeError("Đã cài nhưng chưa dựng được đoạn thử.")
    log("Đồ hoạ chuyển động (HyperFrames): chạy được.")
