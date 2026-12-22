"""Motion graphics for a video's scenes, drawn by HyperFrames (HeyGen, Apache 2.0): HTML and GSAP rendered frame by
frame in a headless Chrome, written as transparent PNG frames, then laid over the scene's clip by FFmpeg (render.py).

Four kinds:
    hook     the opening line, word by word, across the middle of the first scene (instead of the plain subtitle hook)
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

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from .. import config

HF_VERSION = "0.10.8"


def still_rev() -> str:
    """What the map and chart stills are drawn with (render_still_preview and its helpers, and the map's file): a change
    to the animated graphics alone (a tween, the host's board) draws no still again."""
    if not hasattr(still_rev, "v"):
        import hashlib
        import inspect
        import marshal

        h = hashlib.sha256()
        h.update(_case.textures_sig().encode())
        try:
            h.update(Path(__file__).with_name("casegfx.py").read_bytes())   # (a case still is the animation's last frame)
        except OSError:
            h.update(marshal.dumps(_case.markup.__code__))
        try:
            h.update(Path(__file__).with_name("explgfx.py").read_bytes())
        except OSError:
            h.update(marshal.dumps(_expl.markup.__code__))
        for fn in (render_still_preview, _still_data, _prepare_full_spec, _pil_font, _wrap_text, _case_still):
            try:
                h.update(inspect.getsource(fn).encode())
            except (OSError, TypeError):   # (the packed app has no sources: its compiled code)
                h.update(marshal.dumps(fn.__code__))
        try:
            h.update((Path(__file__).with_name("geomap.py")).read_bytes())
        except OSError:
            from . import geomap

            h.update(marshal.dumps(geomap.stills.__code__))
        still_rev.v = h.hexdigest()[:12]
    return still_rev.v


def code_rev() -> str:
    """What the graphics are drawn with (this file and the map's): a rendered scene with a graphic is made again when
    they change, not taken from the last render (#133, 2026-12-20: fixed labels would have come back as they were)."""
    if not hasattr(code_rev, "v"):
        import hashlib

        import importlib
        import marshal

        h = hashlib.sha256()
        for f in ("motion.py", "geomap.py", "casegfx.py", "explgfx.py", "papermap.py"):
            try:
                h.update((Path(__file__).with_name(f)).read_bytes())
                continue
            except OSError:
                pass
            # the packed app (the release the other machines run) has no source files: its compiled code stands in
            # (2026-12-20: the 4090 hashed nothing, so its fixed maps came back from the last render unchanged)
            try:
                mod = importlib.import_module(f"{__package__}.{f[:-3]}")
                h.update(marshal.dumps(mod.__loader__.get_code(mod.__name__)))
            except Exception:  # noqa: BLE001 - the app's build, last
                from .. import updater

                h.update(str(updater.version()).encode())
        h.update(_case.textures_sig().encode())   # (a new board surface draws the boards again)
        code_rev.v = h.hexdigest()[:12]
    return code_rev.v
GSAP_VERSION = "3.15.1"
FPS = 30
FRAMES = {"hook": 102, "chapter": 126, "name": 114, "mark": 168, "fact": 96, "route": 174,
          "map_route_full": 225, "chart_bar": 195, "flow_chain": 210, "split_compare": 195,
          "chapter_wipe": 108, "chapter_shutter": 114, "chapter_agenda": 126,
          "stat_big": 150, "before_after": 180, "donut": 180, "unit_grid": 165, "line_chart": 210}
# a chapter's way in (a channel's chapter_styles, taken in turn): owner 2026-12-21, after Japanese explainers - one card
# for every chapter felt the same. rule = the card over the picture; wipe = a colour panel sweeps the frame; shutter = two
# dark halves close on the title and open; agenda = the video's map, the chapters so far ticked, this one lit.
CHAPTER_KINDS = {"rule": "chapter", "wipe": "chapter_wipe", "shutter": "chapter_shutter", "agenda": "chapter_agenda"}
AGENDA_HEAD = {"ja": "この動画の地図", "en": "WHERE WE ARE", "vi": "CHÚNG TA ĐANG Ở ĐÂY", "de": "WO WIR STEHEN", "pl": "GDZIE JESTEŚMY",
               "ro": "UNDE AM AJUNS", "fr": "OÙ EN SOMMES-NOUS", "es": "DÓNDE ESTAMOS"}
def _step_no(idx: int) -> str:
    """A stage's number on a flow chain, in no language and in every font: 1, 2, 3 (it said "STEP 01" in English on
    JP #133, 2026-12-20)."""
    return str(idx + 1)


FULL_KINDS = ("map_route_full", "chart_bar", "flow_chain", "split_compare", "stat_big", "before_after", "donut", "unit_grid", "line_chart")
# the data cards of 2026-12-21 (owner: "cách hiện số liệu, anim hiện biểu đồ, trôi số"): one key number rolled up big
# (stat_big), a price or count before and after with its change (before_after), shares of a whole (donut), "6 in 10"
# as ten squares (unit_grid) and a line drawn through the years (line_chart). Numbers roll in like an odometer (_odo):
# digit strips moved by transforms only, so every frame the renderer seeks to is exact.
DATA_KINDS = ("stat_big", "before_after", "donut", "unit_grid", "line_chart")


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
           "fr": "Chapitre {n}", "de": "Kapitel {n}", "it": "Capitolo {n}", "pl": "Rozdział {n}", "ro": "Capitolul {n}", "id": "Bab {n}", "th": "บทที่ {n}", "ru": "Глава {n}"}


def chapter_label(lang: str, n: int) -> str:
    return CHAPTER.get((lang or "en").split("-")[0], "{n}").format(n=n)


def _even(x: float) -> int:
    return max(2, int(round(x / 2)) * 2)


# ---------------------------------------------------------------- the cards
# Each kind: where its box sits in the video frame (x, y, w, h as shares of the frame), its CSS, one card's markup,
# and the tweens of one card (`q(sel)` finds inside that card, `t` is when it starts). Sizes are in `u`: a pixel of
# a 1080 p picture, whatever the frame.
# the opening line sits across the middle, not the top: the date card and the map inset of the first scene take the top
# corners at the same moment (RO #136, 2026-12-20: the title was cut by the map and ran over the date)
BOX = {"hook": (0.0, 0.33, 1.0, 0.34), "chapter": (0.03, 0.28, 0.68, 0.44), "name": (0.035, 0.555, 0.5, 0.17), "mark": (0.0, 0.0, 1.0, 0.40),
       "fact": (0.035, 0.60, 0.62, 0.20), "route": (0.50, 0.07, 0.465, 0.56),
       "map_route_full": (0.0, 0.0, 1.0, 1.0), "chart_bar": (0.0, 0.0, 1.0, 1.0),
       "flow_chain": (0.0, 0.0, 1.0, 1.0), "split_compare": (0.0, 0.0, 1.0, 1.0),
       "chapter_wipe": (0.0, 0.0, 1.0, 1.0), "chapter_shutter": (0.0, 0.0, 1.0, 1.0), "chapter_agenda": (0.0, 0.0, 1.0, 1.0),
       "stat_big": (0.0, 0.0, 1.0, 1.0), "before_after": (0.0, 0.0, 1.0, 1.0), "donut": (0.0, 0.0, 1.0, 1.0),
       "unit_grid": (0.0, 0.0, 1.0, 1.0), "line_chart": (0.0, 0.0, 1.0, 1.0)}
ROUTE_MAP = (0.9, 0.82)   # the map inside the route card's box (shares of the box): the tile is cut to this shape

CSS = {
    "stat_big": """
.stage { position: absolute; inset: 0; background-image: linear-gradient(rgba(255,255,255,.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.035) 1px, transparent 1px), radial-gradient(circle at 30% 20%, #142238 0%, #09101c 75%);
  background-size: calc(var(--u) * 72) calc(var(--u) * 72), calc(var(--u) * 72) calc(var(--u) * 72), 100% 100%; }
.dhdr { position: absolute; left: 6%; right: 6%; top: 7%; }
.dtitle { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 56); line-height: 1.15; color: #fff; opacity: 0; }
.dsub { font-size: calc(var(--u) * 28); color: #ffd23f; margin-top: calc(var(--u) * 10); font-weight: 700; opacity: 0; }
.drule { height: calc(var(--u) * 5); width: calc(var(--u) * 220); background: linear-gradient(90deg, #e63946, #ffd23f); margin-top: calc(var(--u) * 18); transform-origin: 0 50%; }
.msrc { position: absolute; left: 5%; bottom: 4%; font-size: calc(var(--u) * 21); color: rgba(205,218,236,.7); }
.dg { display: inline-block; height: 1.12em; line-height: 1.12em; overflow: hidden; vertical-align: bottom; }
.strip { display: flex; flex-direction: column; }
.strip span { display: block; height: 1.12em; line-height: 1.12em; text-align: center; }
.odo { display: inline-flex; align-items: flex-end; white-space: nowrap; line-height: 1.12em; }
.odo .ch { display: inline-block; height: 1.12em; line-height: 1.12em; }
.sbwrap { position: absolute; left: 4%; right: 4%; top: 24%; bottom: 14%; display: flex; flex-direction: column; align-items: center; justify-content: center; }
.sbnum { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 230); color: #ffd23f; text-shadow: 0 calc(var(--u) * 10) calc(var(--u) * 40) rgba(0,0,0,.6); opacity: 0; }
.sbnum .aff { font-size: .42em; color: #fff; margin: 0 .08em; align-self: flex-end; padding-bottom: .12em; }
.sbline { height: calc(var(--u) * 8); width: 46%; margin-top: calc(var(--u) * 14); background: linear-gradient(90deg, #e63946, #ffd23f); transform-origin: 50% 50%; }
.sblabel { font-family: VFHead, sans-serif; font-weight: 800; font-size: calc(var(--u) * 46); color: #e8eef7; margin-top: calc(var(--u) * 26); text-align: center; opacity: 0; }""",
    "before_after": """
.stage { position: absolute; inset: 0; background-image: linear-gradient(rgba(255,255,255,.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.035) 1px, transparent 1px), radial-gradient(circle at 30% 20%, #142238 0%, #09101c 75%);
  background-size: calc(var(--u) * 72) calc(var(--u) * 72), calc(var(--u) * 72) calc(var(--u) * 72), 100% 100%; }
.dhdr { position: absolute; left: 6%; right: 6%; top: 7%; }
.dtitle { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 56); line-height: 1.15; color: #fff; opacity: 0; }
.dsub { font-size: calc(var(--u) * 28); color: #ffd23f; margin-top: calc(var(--u) * 10); font-weight: 700; opacity: 0; }
.drule { height: calc(var(--u) * 5); width: calc(var(--u) * 220); background: linear-gradient(90deg, #e63946, #ffd23f); margin-top: calc(var(--u) * 18); transform-origin: 0 50%; }
.msrc { position: absolute; left: 5%; bottom: 4%; font-size: calc(var(--u) * 21); color: rgba(205,218,236,.7); }
.dg { display: inline-block; height: 1.12em; line-height: 1.12em; overflow: hidden; vertical-align: bottom; }
.strip { display: flex; flex-direction: column; }
.strip span { display: block; height: 1.12em; line-height: 1.12em; text-align: center; }
.odo { display: inline-flex; align-items: flex-end; white-space: nowrap; line-height: 1.12em; }
.odo .ch { display: inline-block; height: 1.12em; line-height: 1.12em; }
.bawrap { position: absolute; left: 5%; right: 5%; top: 30%; bottom: 16%; display: flex; align-items: center; justify-content: center; gap: calc(var(--u) * 30); }
.bacard { flex: 1; max-width: 40%; padding: calc(var(--u) * 34) calc(var(--u) * 30); border-radius: calc(var(--u) * 24); text-align: center; opacity: 0; position: relative;
  background: rgba(16,28,46,.92); border: calc(var(--u) * 3) solid rgba(160,174,192,.45); }
.bacard.after { background: rgba(46,16,24,.94); border-color: #ff4d5a; box-shadow: 0 0 calc(var(--u) * 34) rgba(230,57,70,.4); }
.balbl { font-family: VFHead, sans-serif; font-weight: 800; font-size: calc(var(--u) * 36); color: #cdd9ea; }
.baval { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 104); color: #fff; margin-top: calc(var(--u) * 14); position: relative; display: inline-block; }
.bacard.after .baval { color: #ffd23f; }
.strike { position: absolute; left: -4%; right: -4%; top: 52%; height: calc(var(--u) * 9); background: #e63946; transform: rotate(-8deg) scaleX(0); transform-origin: 0 50%; border-radius: calc(var(--u) * 5); }
.baarr { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 110); color: #ffd23f; opacity: 0; }
.babadge { position: absolute; right: calc(var(--u) * -26); top: calc(var(--u) * -34); padding: calc(var(--u) * 10) calc(var(--u) * 22); border-radius: calc(var(--u) * 40);
  background: #e63946; color: #fff; font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 44); transform: scale(0); box-shadow: 0 calc(var(--u) * 8) calc(var(--u) * 20) rgba(0,0,0,.45); }""",
    "donut": """
.stage { position: absolute; inset: 0; background-image: linear-gradient(rgba(255,255,255,.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.035) 1px, transparent 1px), radial-gradient(circle at 30% 20%, #142238 0%, #09101c 75%);
  background-size: calc(var(--u) * 72) calc(var(--u) * 72), calc(var(--u) * 72) calc(var(--u) * 72), 100% 100%; }
.dhdr { position: absolute; left: 6%; right: 6%; top: 7%; }
.dtitle { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 56); line-height: 1.15; color: #fff; opacity: 0; }
.dsub { font-size: calc(var(--u) * 28); color: #ffd23f; margin-top: calc(var(--u) * 10); font-weight: 700; opacity: 0; }
.drule { height: calc(var(--u) * 5); width: calc(var(--u) * 220); background: linear-gradient(90deg, #e63946, #ffd23f); margin-top: calc(var(--u) * 18); transform-origin: 0 50%; }
.msrc { position: absolute; left: 5%; bottom: 4%; font-size: calc(var(--u) * 21); color: rgba(205,218,236,.7); }
.dg { display: inline-block; height: 1.12em; line-height: 1.12em; overflow: hidden; vertical-align: bottom; }
.strip { display: flex; flex-direction: column; }
.strip span { display: block; height: 1.12em; line-height: 1.12em; text-align: center; }
.odo { display: inline-flex; align-items: flex-end; white-space: nowrap; line-height: 1.12em; }
.odo .ch { display: inline-block; height: 1.12em; line-height: 1.12em; }
.dnwrap { position: absolute; left: 6%; right: 6%; top: 25%; bottom: 10%; display: flex; align-items: center; justify-content: center; gap: 6%; }
.dnbox { position: relative; height: 100%; aspect-ratio: 1 / 1; opacity: 0; }
.dnbox svg { width: 100%; height: 100%; transform: rotate(-90deg); }
.seg { fill: none; stroke-width: 6.2; }
.dnc { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; }
.dnval { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 96); color: #ffd23f; }
.dnlbl { font-family: VFHead, sans-serif; font-weight: 800; font-size: calc(var(--u) * 32); color: #e8eef7; margin-top: calc(var(--u) * 6); max-width: 70%; text-align: center; }
.dnleg { display: flex; flex-direction: column; gap: calc(var(--u) * 22); max-width: 42%; }
.dnrow { display: flex; align-items: center; gap: calc(var(--u) * 16); font-family: VFHead, sans-serif; font-weight: 800; font-size: calc(var(--u) * 38); color: #e8eef7; opacity: 0; }
.dnrow i { flex: none; width: calc(var(--u) * 30); height: calc(var(--u) * 30); border-radius: calc(var(--u) * 7); }
.dnrow b { color: #fff; font-weight: 900; margin-left: auto; padding-left: calc(var(--u) * 18); white-space: nowrap; }""",
    "unit_grid": """
.stage { position: absolute; inset: 0; background-image: linear-gradient(rgba(255,255,255,.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.035) 1px, transparent 1px), radial-gradient(circle at 30% 20%, #142238 0%, #09101c 75%);
  background-size: calc(var(--u) * 72) calc(var(--u) * 72), calc(var(--u) * 72) calc(var(--u) * 72), 100% 100%; }
.dhdr { position: absolute; left: 6%; right: 6%; top: 7%; }
.dtitle { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 56); line-height: 1.15; color: #fff; opacity: 0; }
.dsub { font-size: calc(var(--u) * 28); color: #ffd23f; margin-top: calc(var(--u) * 10); font-weight: 700; opacity: 0; }
.drule { height: calc(var(--u) * 5); width: calc(var(--u) * 220); background: linear-gradient(90deg, #e63946, #ffd23f); margin-top: calc(var(--u) * 18); transform-origin: 0 50%; }
.msrc { position: absolute; left: 5%; bottom: 4%; font-size: calc(var(--u) * 21); color: rgba(205,218,236,.7); }
.dg { display: inline-block; height: 1.12em; line-height: 1.12em; overflow: hidden; vertical-align: bottom; }
.strip { display: flex; flex-direction: column; }
.strip span { display: block; height: 1.12em; line-height: 1.12em; text-align: center; }
.odo { display: inline-flex; align-items: flex-end; white-space: nowrap; line-height: 1.12em; }
.odo .ch { display: inline-block; height: 1.12em; line-height: 1.12em; }
.ugwrap { position: absolute; left: 6%; right: 6%; top: 27%; bottom: 10%; display: flex; align-items: center; justify-content: center; gap: 6%; }
.ug { display: grid; grid-template-columns: repeat(5, calc(var(--u) * 118)); gap: calc(var(--u) * 22); }
.ug i { display: block; width: calc(var(--u) * 118); height: calc(var(--u) * 118); border-radius: calc(var(--u) * 22); background: rgba(255,255,255,.12);
  border: calc(var(--u) * 3) solid rgba(255,255,255,.18); opacity: 0; position: relative; }
.ug i::after { content: ""; position: absolute; left: 34%; top: 16%; width: 32%; height: 32%; border-radius: 50%; background: rgba(255,255,255,.22); }
.ug i::before { content: ""; position: absolute; left: 22%; bottom: 12%; width: 56%; height: 34%; border-radius: 40% 40% 12% 12%; background: rgba(255,255,255,.22); }
.ugtxt { display: flex; flex-direction: column; align-items: flex-start; max-width: 40%; }
.ugval { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 150); color: #ffd23f; }
.uglbl { font-family: VFHead, sans-serif; font-weight: 800; font-size: calc(var(--u) * 40); color: #e8eef7; margin-top: calc(var(--u) * 10); opacity: 0; }""",
    "line_chart": """
.stage { position: absolute; inset: 0; background-image: linear-gradient(rgba(255,255,255,.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.035) 1px, transparent 1px), radial-gradient(circle at 30% 20%, #142238 0%, #09101c 75%);
  background-size: calc(var(--u) * 72) calc(var(--u) * 72), calc(var(--u) * 72) calc(var(--u) * 72), 100% 100%; }
.dhdr { position: absolute; left: 6%; right: 6%; top: 7%; }
.dtitle { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 56); line-height: 1.15; color: #fff; opacity: 0; }
.dsub { font-size: calc(var(--u) * 28); color: #ffd23f; margin-top: calc(var(--u) * 10); font-weight: 700; opacity: 0; }
.drule { height: calc(var(--u) * 5); width: calc(var(--u) * 220); background: linear-gradient(90deg, #e63946, #ffd23f); margin-top: calc(var(--u) * 18); transform-origin: 0 50%; }
.msrc { position: absolute; left: 5%; bottom: 4%; font-size: calc(var(--u) * 21); color: rgba(205,218,236,.7); }
.dg { display: inline-block; height: 1.12em; line-height: 1.12em; overflow: hidden; vertical-align: bottom; }
.strip { display: flex; flex-direction: column; }
.strip span { display: block; height: 1.12em; line-height: 1.12em; text-align: center; }
.odo { display: inline-flex; align-items: flex-end; white-space: nowrap; line-height: 1.12em; }
.odo .ch { display: inline-block; height: 1.12em; line-height: 1.12em; }
.lcbox { position: absolute; left: 8%; right: 9%; top: 27%; bottom: 17%; }
.lcbox svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
.lcaxis { position: absolute; left: 0; right: 0; bottom: 0; height: calc(var(--u) * 3); background: rgba(255,255,255,.3); transform-origin: 0 50%; }
.lcline { fill: none; stroke: #4fd1c5; stroke-width: 3.2; stroke-linecap: round; stroke-linejoin: round; vector-effect: non-scaling-stroke; }
.lcarea { stroke: none; }
.lcdot { position: absolute; width: calc(var(--u) * 22); height: calc(var(--u) * 22); margin: calc(var(--u) * -11) 0 0 calc(var(--u) * -11); border-radius: 50%;
  background: #4fd1c5; border: calc(var(--u) * 4) solid #fff; transform: scale(0); }
.lcdot.hot { background: #e63946; width: calc(var(--u) * 30); height: calc(var(--u) * 30); margin: calc(var(--u) * -15) 0 0 calc(var(--u) * -15); }
.lcx { position: absolute; bottom: calc(var(--u) * -54); transform: translateX(-50%); font-family: VFHead, sans-serif; font-weight: 800; font-size: calc(var(--u) * 28); color: #cdd9ea; white-space: nowrap; opacity: 0; }
.lcv { position: absolute; transform: translate(-50%, -100%); margin-top: calc(var(--u) * -22); padding: calc(var(--u) * 6) calc(var(--u) * 16); border-radius: calc(var(--u) * 10);
  background: rgba(7,12,22,.9); border: calc(var(--u) * 2) solid rgba(255,255,255,.25); font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 36); color: #fff; white-space: nowrap; opacity: 0; }
.lcv.hot { border-color: #ff4d5a; color: #ffd23f; }""",
    "chapter_wipe": """
.wr, .wy { position: absolute; inset: 0; }
.wr { background: #e63946; } .wy { background: #ffd23f; }
.wtxt { position: absolute; left: 8%; right: 8%; top: 26%; color: #111; opacity: 0; }
.wnum { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 150); line-height: 1; color: transparent; -webkit-text-stroke: calc(var(--u) * 4) #111; }
.wlabel { font-weight: 700; letter-spacing: .3em; font-size: calc(var(--u) * 32); margin: calc(var(--u) * 6) 0 calc(var(--u) * 14); }
.wtitle { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 92); line-height: 1.1; }""",
    "chapter_shutter": """
.sh-t, .sh-b { position: absolute; left: 0; right: 0; height: 50.5%; background: #0b0f1a; }
.sh-t { top: 0; } .sh-b { bottom: 0; }
.sline { position: absolute; left: 10%; right: 10%; top: 50%; height: calc(var(--u) * 6); margin-top: calc(var(--u) * -3); background: linear-gradient(90deg, #e63946, #ffd23f); }
.slabel { position: absolute; left: 0; right: 0; top: 36%; text-align: center; color: #ffd23f; font-weight: 700; letter-spacing: .3em; font-size: calc(var(--u) * 34); opacity: 0; }
.stitle { position: absolute; left: 6%; right: 6%; top: 54%; text-align: center; font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 86); line-height: 1.1; opacity: 0; }""",
    "chapter_agenda": """
.ag { position: absolute; left: 0; top: 0; bottom: 0; width: 50%; padding: 6% 3% 0 5%; box-sizing: border-box; background: rgba(8,10,20,.93);
  border-right: calc(var(--u) * 6) solid #ffd23f; }
.aghead { color: #ffd23f; font-weight: 700; letter-spacing: .2em; font-size: calc(var(--u) * 32); margin-bottom: calc(var(--u) * 24); }
.agi { display: flex; align-items: center; gap: calc(var(--u) * 16); font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 40); line-height: 1.2;
  color: rgba(255,255,255,.42); margin: calc(var(--u) * 12) 0; opacity: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; transform-origin: 0 50%; }
.agi b { flex: none; min-width: calc(var(--u) * 58); padding: calc(var(--u) * 4) calc(var(--u) * 8); border-radius: calc(var(--u) * 8); background: rgba(255,255,255,.16); color: #fff; text-align: center; font-size: calc(var(--u) * 30); }
.agi.done b { background: #2a9d8f; } .agi.now { color: #fff; } .agi.now b { background: #e63946; }""",
    "hook": """
.hook { position: absolute; left: 6%; right: 6%; top: 0; bottom: 0; display: flex; flex-wrap: wrap; justify-content: center; align-content: center; gap: calc(var(--u) * 10) calc(var(--u) * 12);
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
    "map_route_full": """
.stage { position: absolute; inset: 0; background: #09111e; overflow: hidden; }
.mbg { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; transform-origin: 50% 50%; }
.mvig { position: absolute; inset: 0; background: radial-gradient(ellipse at 50% 52%, rgba(9,17,30,.08) 38%, rgba(5,10,18,.82) 100%); }
.mhdr { position: absolute; left: 4.5%; top: 4.5%; max-width: 68%; display: flex; align-items: stretch; }
.mbar { width: calc(var(--u) * 10); background: #e63946; transform-origin: 50% 0; }
.mtitlebox { padding: calc(var(--u) * 14) calc(var(--u) * 26); background: rgba(7,12,22,.86); border: 1px solid rgba(255,255,255,.12); }
.mtitle { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 46); line-height: 1.15; color: #fff; }
.msub { font-size: calc(var(--u) * 25); color: #ffd23f; margin-top: calc(var(--u) * 6); font-weight: 700; }
.msvg { position: absolute; inset: 0; width: 100%; height: 100%; }
.mseg-glow { fill: none; stroke: rgba(255,210,63,.5); stroke-width: 1.5; stroke-linecap: round; stroke-dasharray: 100; stroke-dashoffset: 100; }
.mseg { fill: none; stroke: #ff4d5a; stroke-width: 0.72; stroke-linecap: round; stroke-dasharray: 100; stroke-dashoffset: 100; }
.mstop { position: absolute; width: calc(var(--u) * 24); height: calc(var(--u) * 24); margin: calc(var(--u) * -12) 0 0 calc(var(--u) * -12);
  border-radius: 50%; background: #ffd23f; border: calc(var(--u) * 4) solid #fff; box-shadow: 0 0 calc(var(--u) * 18) rgba(255,210,63,.85); transform: scale(0); }
.mstop.hot { background: #e63946; box-shadow: 0 0 calc(var(--u) * 22) rgba(230,57,70,.95); }
.mring { position: absolute; width: calc(var(--u) * 28); height: calc(var(--u) * 28); margin: calc(var(--u) * -14) 0 0 calc(var(--u) * -14);
  border-radius: 50%; border: calc(var(--u) * 4) solid #ff4d5a; opacity: 0; }
.mlbl { position: absolute; padding: calc(var(--u) * 6) calc(var(--u) * 16); background: rgba(7,12,22,.9); border: 1px solid rgba(255,255,255,.22);
  border-radius: calc(var(--u) * 8); font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 26); white-space: nowrap; opacity: 0; transform: translate(-50%, 0); }
.mlbl.hot { border-color: #ff4d5a; color: #ffd23f; }
.msrc { position: absolute; left: 3.5%; bottom: 3%; font-size: calc(var(--u) * 20); color: rgba(215,225,240,.72); background: rgba(7,12,22,.72); padding: calc(var(--u) * 5) calc(var(--u) * 14); border-radius: calc(var(--u) * 6); }""",
    "chart_bar": """
.stage { position: absolute; inset: 0; background: radial-gradient(circle at 18% 18%, #142238 0%, #09101c 75%);
  background-image: linear-gradient(rgba(255,255,255,.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.035) 1px, transparent 1px), radial-gradient(circle at 18% 18%, #142238 0%, #09101c 75%);
  background-size: calc(var(--u) * 72) calc(var(--u) * 72), calc(var(--u) * 72) calc(var(--u) * 72), 100% 100%; }
.chdr { position: absolute; left: 6%; right: 6%; top: 7%; }
.ctitle { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 56); line-height: 1.15; color: #fff; opacity: 0; }
.csub { font-size: calc(var(--u) * 28); color: #ffd23f; margin-top: calc(var(--u) * 10); font-weight: 700; opacity: 0; }
.crule { height: calc(var(--u) * 5); width: calc(var(--u) * 220); background: linear-gradient(90deg, #e63946, #ffd23f); margin-top: calc(var(--u) * 18); transform-origin: 0 50%; }
.crows { position: absolute; left: 6%; right: 6%; top: 28%; bottom: 20%; display: flex; flex-direction: column; justify-content: center; gap: calc(var(--u) * 26); }
.crow { display: grid; grid-template-columns: minmax(0, 32%) minmax(0, 1fr) max-content; transform-origin: 0 50%; align-items: center; gap: calc(var(--u) * 18); opacity: 0; }
.clbl { font-family: VFHead, sans-serif; font-weight: 800; font-size: calc(var(--u) * 34); line-height: 1.12; text-align: right; color: #e8eef7;
  overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow-wrap: anywhere; }   /* a long name in two lines, never cut to … (#138, 2026-12-20) */
.ctrack { height: calc(var(--u) * 50); background: rgba(255,255,255,.08); border-radius: calc(var(--u) * 10); overflow: hidden; position: relative; }
.cfill { height: 100%; border-radius: calc(var(--u) * 10); background: linear-gradient(90deg, #2b6cb0, #4fd1c5); transform-origin: 0 50%; }
.cfill.hot { background: linear-gradient(90deg, #e63946, #ffd23f); box-shadow: 0 0 calc(var(--u) * 24) rgba(255,210,63,.45); }
.cval { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 44); color: #fff; white-space: nowrap; transform-origin: 0 50%; }   /* 最大180万バレル never breaks into バ / レル (#133, 2026-12-20) */
.cval.hot { color: #ffd23f; }
.dg { display: inline-block; height: 1.12em; line-height: 1.12em; overflow: hidden; vertical-align: bottom; }
.strip { display: flex; flex-direction: column; }
.strip span { display: block; height: 1.12em; line-height: 1.12em; text-align: center; }
.odo { display: inline-flex; align-items: flex-end; white-space: nowrap; line-height: 1.12em; }
.odo .ch { display: inline-block; height: 1.12em; line-height: 1.12em; }
.msrc { position: absolute; left: 5%; bottom: 4%; font-size: calc(var(--u) * 21); color: rgba(205,218,236,.7); }""",
    "flow_chain": """
.stage { position: absolute; inset: 0; background: radial-gradient(circle at 50% 25%, #16243b 0%, #080f1a 78%); }
.fhdr { position: absolute; left: 5%; right: 5%; top: 7%; text-align: center; }
.ftitle { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 54); color: #fff; opacity: 0; }
.fsub { font-size: calc(var(--u) * 27); color: #ffd23f; margin-top: calc(var(--u) * 10); font-weight: 700; opacity: 0; }
.ftrack { position: absolute; left: 3.5%; right: 3.5%; top: 29%; bottom: 24%; display: flex; align-items: stretch; justify-content: center; gap: calc(var(--u) * 12); }
.fnode { flex: 1; padding: calc(var(--u) * 26) calc(var(--u) * 22); border-radius: calc(var(--u) * 20); text-align: center;
  background: rgba(16,28,46,.92); border: calc(var(--u) * 3) solid rgba(110,160,220,.38); box-shadow: 0 calc(var(--u) * 14) calc(var(--u) * 34) rgba(0,0,0,.45);
  display: flex; flex-direction: column; justify-content: center; opacity: 0; }
.fnode.hot { background: rgba(46,16,24,.94); border-color: #ff4d5a; box-shadow: 0 0 calc(var(--u) * 34) rgba(230,57,70,.42); }
.fnum { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 40); color: #4fd1c5; letter-spacing: .12em; }
.fnode.hot .fnum { color: #ffd23f; }
.fstage { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 46); line-height: 1.18; color: #fff; margin-top: calc(var(--u) * 10); }
.fdet { font-size: calc(var(--u) * 32); line-height: 1.3; color: #cdd9ea; margin-top: calc(var(--u) * 12); }
.fmet { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 48); line-height: 1.15; color: #ffd23f; margin-top: calc(var(--u) * 22); }
.ftrack.n5 .fstage { font-size: calc(var(--u) * 36); } .ftrack.n5 .fdet { font-size: calc(var(--u) * 27); } .ftrack.n5 .fmet { font-size: calc(var(--u) * 38); }
.ftrack.n5 { top: 32%; bottom: 29%; }
.ftrack.n5 .fnode { padding: calc(var(--u) * 20) calc(var(--u) * 12); }
.fmet, .fstage { word-break: keep-all; overflow-wrap: anywhere; }
.farr { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 44); color: #ffd23f; flex: 0 0 auto; align-self: center; opacity: 0; }
.msrc { position: absolute; left: 5%; bottom: 4%; font-size: calc(var(--u) * 21); color: rgba(205,218,236,.7); }""",
    "split_compare": """
.stage { position: absolute; inset: 0; background: #09101c; }
.shdr { position: absolute; left: 5%; right: 5%; top: 6.5%; text-align: center; }
.stitle { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 52); color: #fff; opacity: 0; }
.scols { position: absolute; left: 5%; right: 5%; top: 21%; bottom: 20%; display: grid; grid-template-columns: 1fr calc(var(--u) * 6) 1fr; gap: calc(var(--u) * 34); align-items: stretch; }
.sdiv { background: linear-gradient(180deg, transparent, #ffd23f, transparent); transform-origin: 50% 0; }
.scard { padding: calc(var(--u) * 38) calc(var(--u) * 36); border-radius: calc(var(--u) * 22); background: rgba(18,32,52,.9);
  border: calc(var(--u) * 3) solid rgba(79,209,197,.45); display: flex; flex-direction: column; justify-content: center; opacity: 0; }
.scard.warn { background: rgba(44,16,24,.9); border-color: rgba(255,77,90,.75); }
.shead { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 46); color: #4fd1c5; }
.scard.warn .shead { color: #ff6b78; }
.smet { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 88); line-height: 1.08; color: #fff; margin: calc(var(--u) * 22) 0 calc(var(--u) * 26); }
.scard.warn .smet { color: #ffd23f; }
.spts { display: flex; flex-direction: column; gap: calc(var(--u) * 18); }
.spt { font-size: calc(var(--u) * 38); line-height: 1.3; color: #e2ebf7; padding-left: calc(var(--u) * 22); border-left: calc(var(--u) * 5) solid #4fd1c5; opacity: 0; }
.scard.warn .spt { border-left-color: #ff4d5a; }
.msrc { position: absolute; left: 5%; bottom: 4%; font-size: calc(var(--u) * 21); color: rgba(205,218,236,.7); }
.sbg { display: none; }
/* face to face: the frame split on a slant, each side its own colour, a VS slammed between */
.sv1 .sbg { display: block; position: absolute; inset: 0; }
.sv1 .sbg.l { background: linear-gradient(135deg, #0e2a3a, #0a1622); clip-path: polygon(0 0, 58% 0, 42% 100%, 0 100%); }
.sv1 .sbg.r { background: linear-gradient(135deg, #3a0e18, #1c0a10); clip-path: polygon(58% 0, 100% 0, 100% 100%, 42% 100%); }
.sv1 .scard { background: transparent; border: none; }
.sv1 .scols { grid-template-columns: 1fr calc(var(--u) * 190) 1fr; gap: calc(var(--u) * 20); }
.sv1 .sdiv { opacity: 0; }
.sv1 .svs { position: absolute; left: 50%; top: 52%; width: calc(var(--u) * 150); height: calc(var(--u) * 150); margin: calc(var(--u) * -75) 0 0 calc(var(--u) * -75);
  border-radius: 50%; background: #ffd23f; color: #111; display: flex; align-items: center; justify-content: center; font-family: VFHead, sans-serif;
  font-weight: 900; font-size: calc(var(--u) * 64); box-shadow: 0 0 calc(var(--u) * 50) rgba(255,210,63,.6); opacity: 0; z-index: 3; }
/* one over the other: two wide bands, the figure big on the left of each */
.sv2 .scols { grid-template-columns: 1fr; grid-template-rows: 1fr calc(var(--u) * 6) 1fr; gap: calc(var(--u) * 22); top: 19%; bottom: 9%; }
.sv2 .sdiv { background: linear-gradient(90deg, transparent, #ffd23f, transparent); transform-origin: 0 50%; }
.sv2 .scard { display: grid; grid-template-columns: 42% 1fr; grid-template-rows: auto 1fr; column-gap: calc(var(--u) * 36); align-content: center; padding: calc(var(--u) * 26) calc(var(--u) * 44); }
.sv2 .shead { grid-column: 1; grid-row: 1; } .sv2 .smet { grid-column: 1; grid-row: 2; margin: calc(var(--u) * 8) 0 0; }
.sv2 .spts { grid-column: 2; grid-row: 1 / span 2; justify-content: center; }""",
}


def _odo(text: str) -> str:
    """A number that rolls in like an odometer: each digit a strip 0-9 twice over, moved (by the timeline) to its digit
    after one full turn; every other character (comma, dot, unit, sign) stands still."""
    out = []
    for c in str(text or ""):
        if c.isdigit():
            idx = 10 + int(c)
            out.append('<span class="dg"><span class="strip" data-i="%d">%s</span></span>' % (idx, "".join(f"<span>{n % 10}</span>" for n in range(20))))
        else:
            out.append(f'<span class="ch">{_esc(c)}</span>' if c.strip() else '<span class="ch">&nbsp;</span>')
    return '<span class="odo">' + "".join(out) + "</span>"


def _split_num(display: str) -> tuple[str, str, str]:
    """'約250万円' -> ('約', '250', '万円'): the part that rolls and what stands around it."""
    m = re.match(r"^(.*?)([+\-−]?\d[\d,.]*)(.*)$", str(display or ""))
    return (m.group(1), m.group(2), m.group(3)) if m else (str(display or ""), "", "")


def _dhdr(v: dict) -> str:
    return (f'<div class="dhdr"><div class="dtitle">{_esc(v.get("title", ""))}</div>'
            + (f'<div class="dsub">{_esc(v.get("subtitle", ""))}</div>' if v.get("subtitle") else "") + '<div class="drule"></div></div>')


def _dsrc(v: dict) -> str:
    return f'<div class="msrc">{_esc(v.get("source", ""))}</div>' if v.get("source") else ""


DONUT_COLOURS = ("#4fd1c5", "#2b6cb0", "#a0aec0", "#805ad5")


def _line_points(items: list[dict]) -> tuple[list[tuple[float, float]], float, float]:
    """The points of a line chart in a 0-100 box (x across, y down), and the value range drawn. The axis starts at 0
    unless the values sit far from it (then a little under the lowest), so a change is never drawn bigger than it is."""
    vals = [float(it.get("value") or 0) for it in items]
    lo_v, hi_v = min(vals), max(vals)
    lo = 0.0 if lo_v >= 0 and (hi_v - lo_v) >= 0.35 * hi_v else lo_v - (hi_v - lo_v) * 0.25
    hi = hi_v + (hi_v - lo) * 0.12 or 1.0
    n = len(vals)
    pts = [(4 + 92 * k / max(1, n - 1), 100 - 100 * (val - lo) / ((hi - lo) or 1.0)) for k, val in enumerate(vals)]
    return pts, lo, hi


def _markup(kind: str, k: int, v: dict) -> str:
    if kind in _case.FRAMES:
        return _case.markup(kind, v, _odo)
    if kind in _expl.FRAMES:
        return _expl.markup(kind, v)
    if kind in DATA_KINDS:
        items = [it for it in (v.get("items") or []) if isinstance(it, dict)]
        if kind == "stat_big":
            it = items[0] if items else {"display": "", "label": ""}
            pre, num, suf = _split_num(it.get("display") or "")
            big = (f'<span class="odo">' + (f'<span class="aff">{_esc(pre)}</span>' if pre else "") + "</span>"
                   + (_odo(num) if num else "") + (f'<span class="odo"><span class="aff">{_esc(suf)}</span></span>' if suf else ""))
            return (f'<div class="stage">{_dhdr(v)}<div class="sbwrap"><div class="sbnum odo">{big}</div><div class="sbline"></div>'
                    f'<div class="sblabel">{_esc(it.get("label", ""))}</div></div>{_dsrc(v)}</div>')
        if kind == "before_after":
            a, b = (items + [{}, {}])[:2]
            badge = str(v.get("badge") or "")
            pre, num, suf = _split_num(b.get("display") or "")
            return (f'<div class="stage">{_dhdr(v)}<div class="bawrap">'
                    f'<div class="bacard before"><div class="balbl">{_esc(a.get("label", ""))}</div><div class="baval">{_esc(a.get("display", ""))}<div class="strike"></div></div></div>'
                    f'<div class="baarr">→</div>'
                    f'<div class="bacard after"><div class="balbl">{_esc(b.get("label", ""))}</div><div class="baval">{_esc(pre)}{_odo(num) if num else ""}{_esc(suf)}</div>'
                    + (f'<div class="babadge">{_esc(badge)}</div>' if badge else "") + f'</div></div>{_dsrc(v)}</div>')
        if kind == "donut":
            total = sum(float(it.get("value") or 0) for it in items)
            scale = 100.0 / total if total > 100 else 1.0
            start, segs, rows, k_col = 0.0, [], [], 0
            key = next((it for it in items if it.get("highlight")), items[0] if items else {})
            for it in items:
                share = float(it.get("value") or 0) * scale
                if it is key:
                    col = "#e63946"
                else:
                    col = DONUT_COLOURS[k_col % len(DONUT_COLOURS)]
                    k_col += 1
                segs.append(f'<circle class="seg" cx="21" cy="21" r="15.9155" stroke="{col}" stroke-dasharray="0 100" stroke-dashoffset="{-start:.3f}" data-len="{share:.3f}"></circle>')
                rows.append(f'<div class="dnrow"><i style="background:{col}"></i>{_esc(it.get("label", ""))}<b>{_esc(it.get("display", ""))}</b></div>')
                start += share
            pre, num, suf = _split_num(key.get("display") or "")
            return (f'<div class="stage">{_dhdr(v)}<div class="dnwrap"><div class="dnbox"><svg viewBox="0 0 42 42">'
                    f'<circle cx="21" cy="21" r="15.9155" fill="none" stroke="rgba(255,255,255,.1)" stroke-width="6.2"></circle>{"".join(segs)}</svg>'
                    f'<div class="dnc"><div class="dnval">{_esc(pre)}{_odo(num) if num else ""}{_esc(suf)}</div><div class="dnlbl">{_esc(key.get("label", ""))}</div></div></div>'
                    f'<div class="dnleg">{"".join(rows)}</div></div>{_dsrc(v)}</div>')
        if kind == "unit_grid":
            it = items[0] if items else {}
            on = int(v.get("on") or 0)
            pre, num, suf = _split_num(it.get("display") or "")
            cells = "".join(f'<i class="{"on" if n < on else ""}"></i>' for n in range(10))
            return (f'<div class="stage">{_dhdr(v)}<div class="ugwrap"><div class="ug">{cells}</div><div class="ugtxt">'
                    f'<div class="ugval">{_esc(pre)}{_odo(num) if num else ""}{_esc(suf)}</div><div class="uglbl">{_esc(it.get("label", ""))}</div></div></div>{_dsrc(v)}</div>')
        if kind == "line_chart":
            pts, _, _ = _line_points(items)
            path = "M " + " L ".join(f"{x:.2f} {y:.2f}" for x, y in pts)
            area = path + f" L {pts[-1][0]:.2f} 100 L {pts[0][0]:.2f} 100 Z"
            parts = []
            for n, ((x, y), it) in enumerate(zip(pts, items)):
                hot = " hot" if it.get("highlight") else ""
                parts.append(f'<div class="lcdot{hot}" style="left:{x:.2f}%; top:{y:.2f}%"></div>'
                             f'<div class="lcx" style="left:{x:.2f}%">{_esc(it.get("label", ""))}</div>')
                if hot or n == len(items) - 1:
                    shown = _odo(str(it.get("display") or "")) if n == len(items) - 1 else _esc(it.get("display", ""))
                    parts.append(f'<div class="lcv{hot}" style="left:{x:.2f}%; top:{y:.2f}%" data-n="{n}">{shown}</div>')
            return (f'<div class="stage">{_dhdr(v)}<div class="lcbox"><svg viewBox="0 0 100 100" preserveAspectRatio="none">'
                    f'<defs><linearGradient id="lcg{k}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4fd1c5" stop-opacity=".35"/><stop offset="1" stop-color="#4fd1c5" stop-opacity="0"/></linearGradient>'
                    f'<clipPath id="lcc{k}"><rect class="lcclip" x="-2" y="-20" width="0" height="140"></rect></clipPath></defs>'
                    f'<g clip-path="url(#lcc{k})"><path class="lcarea" fill="url(#lcg{k})" d="{area}"></path><path class="lcline" d="{path}"></path></g></svg>'
                    f'<div class="lcaxis"></div>{"".join(parts)}</div>{_dsrc(v)}</div>')
    if kind == "chapter_wipe":
        return (f'<div class="wr"></div><div class="wy"></div><div class="wtxt"><div class="wnum">{_esc(v.get("num", ""))}</div>'
                f'<div class="wlabel">{_esc(v.get("label", ""))}</div><div class="wtitle">{_esc(v.get("title", ""))}</div></div>')
    if kind == "chapter_shutter":
        return (f'<div class="sh-t"></div><div class="sh-b"></div><div class="sline"></div>'
                f'<div class="slabel">{_esc(v.get("label", ""))}</div><div class="stitle">{_esc(v.get("title", ""))}</div>')
    if kind == "chapter_agenda":
        items, pos = list(v.get("items") or []), int(v.get("pos") or 0)
        lo = max(0, min(pos - 4, len(items) - 8))   # at most 8 lines, this chapter among them
        rows = "".join(f'<div class="agi {"done" if n < pos else "now" if n == pos else ""}"><b>{"✓" if n < pos else n}</b>{_esc(t)}</div>'
                       for n, t in enumerate(items[lo:lo + 8], start=lo + 1))
        return f'<div class="ag"><div class="aghead">{_esc(v.get("head", ""))}</div>{rows}</div>'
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
    if kind == "map_route_full":
        stops = [s for s in v.get("stops") or [] if isinstance(s, dict)]
        paths = []
        for s1, s2 in zip(stops, stops[1:]):
            ax, ay = float(s1.get("x", 0.3)), float(s1.get("y", 0.5))
            bx, by = float(s2.get("x", 0.7)), float(s2.get("y", 0.5))
            mx, my, dx, dy = (ax + bx) / 2, (ay + by) / 2, bx - ax, by - ay
            cx, cy = mx - dy * 0.18, my + dx * 0.18
            d_attr = f"M {ax * 100:.2f} {ay * 100:.2f} Q {cx * 100:.2f} {cy * 100:.2f} {bx * 100:.2f} {by * 100:.2f}"
            paths.append(f'<path class="mseg-glow" pathLength="100" d="{d_attr}"/><path class="mseg" pathLength="100" d="{d_attr}"/>')
        dots, rings, lbls = [], [], []
        for idx, st in enumerate(stops):
            sx, sy = float(st.get("x", 0.5)), float(st.get("y", 0.5))
            hot = " hot" if st.get("hot") else ""
            dots.append(f'<div class="mstop{hot}" style="left:{sx * 100:.2f}%; top:{sy * 100:.2f}%"></div>')
            if st.get("hot"):
                rings.append(f'<div class="mring" style="left:{sx * 100:.2f}%; top:{sy * 100:.2f}%"></div>')
            below = sy < 0.52 or (idx % 2 == 1 and sy < 0.78)
            lx = min(0.88, max(0.12, sx))
            lbls.append(f'<div class="mlbl{hot}" style="left:{lx * 100:.2f}%; top:calc({sy * 100:.2f}% {"+" if below else "-"} var(--u) * {24 if below else 66})">{_esc(st.get("name", ""))}</div>')
        hdr = (f'<div class="mhdr"><div class="mbar"></div><div class="mtitlebox"><div class="mtitle">{_esc(v.get("title", ""))}</div>'
               + (f'<div class="msub">{_esc(v.get("subtitle", ""))}</div>' if v.get("subtitle") else "") + "</div></div>") if v.get("title") else ""
        src = f'<div class="msrc">{_esc(v.get("source", ""))}</div>' if v.get("source") else ""
        return (f'<div class="stage"><img class="mbg" src="{_esc(v.get("tile", ""))}" alt=""><div class="mvig"></div>'
                f'<svg class="msvg" viewBox="0 0 100 100" preserveAspectRatio="none">{"".join(paths)}</svg>'
                f'{"".join(rings)}{"".join(dots)}{"".join(lbls)}{hdr}{src}</div>')
    if kind == "chart_bar":
        items = [it for it in (v.get("items") or [])[:6] if isinstance(it, dict)]
        mx = max((float(it.get("value") or 0) for it in items), default=1.0) or 1.0
        rows = []
        for it in items:
            pct = max(4.0, min(100.0, float(it.get("value") or 0) / mx * 100.0))
            hot = " hot" if it.get("highlight") else ""
            rows.append(
                f'<div class="crow{hot}"><div class="clbl">{_esc(it.get("label", ""))}</div>'
                f'<div class="ctrack"><div class="cfill{hot}" style="width:{pct:.1f}%"></div></div>'
                f'<div class="cval{hot}">{_odo(str(it.get("display") or it.get("value") or ""))}</div></div>'
            )
        src = f'<div class="msrc">{_esc(v.get("source", ""))}</div>' if v.get("source") else ""
        return (f'<div class="stage"><div class="chdr"><div class="ctitle">{_esc(v.get("title", ""))}</div>'
                + (f'<div class="csub">{_esc(v.get("subtitle", ""))}</div>' if v.get("subtitle") else "")
                + f'<div class="crule"></div></div><div class="crows">{"".join(rows)}</div>{src}</div>')
    if kind == "flow_chain":
        steps = [st for st in (v.get("steps") or [])[:5] if isinstance(st, dict)]
        parts = []
        for idx, st in enumerate(steps):
            hot = " hot" if st.get("hot") else ""
            parts.append(
                f'<div class="fnode{hot}"><div><div class="fnum">{_step_no(idx)}</div>'
                f'<div class="fstage">{_esc(st.get("stage", ""))}</div>'
                f'<div class="fdet">{_esc(st.get("detail", ""))}</div></div>'
                + (f'<div class="fmet">{_esc(st.get("metric", ""))}</div>' if st.get("metric") else "") + "</div>"
            )
            if idx + 1 < len(steps):
                parts.append('<div class="farr">→</div>')
        src = f'<div class="msrc">{_esc(v.get("source", ""))}</div>' if v.get("source") else ""
        return (f'<div class="stage"><div class="fhdr"><div class="ftitle">{_esc(v.get("title", ""))}</div>'
                + (f'<div class="fsub">{_esc(v.get("subtitle", ""))}</div>' if v.get("subtitle") else "")
                + f'</div><div class="ftrack n{len(steps)}">{"".join(parts)}</div>{src}</div>')
    if kind == "split_compare":
        def col(side: dict, warn: bool) -> str:
            pts = "".join(f'<div class="spt">{_esc(p)}</div>' for p in (side.get("points") or [])[:4])
            return (f'<div class="scard{" warn" if warn else ""}"><div class="shead">{_esc(side.get("heading", ""))}</div>'
                    f'<div class="smet">{_esc(side.get("metric", ""))}</div><div class="spts">{pts}</div></div>')
        left, right = v.get("left") or {}, v.get("right") or {}
        src = f'<div class="msrc">{_esc(v.get("source", ""))}</div>' if v.get("source") else ""
        # three looks taken by the title (owner, 2026-12-21: JP #138 had 14 comparisons in one look): side by side,
        # face to face (a diagonal split and a VS), one over the other
        look = int(hashlib.sha1(str(v.get("title") or "").encode("utf-8")).hexdigest()[:4], 16) % 3
        vs = '<div class="svs">VS</div>' if look == 1 else ""
        return (f'<div class="stage sv{look}"><div class="sbg l"></div><div class="sbg r"></div><div class="shdr"><div class="stitle">{_esc(v.get("title", ""))}</div></div>'
                f'<div class="scols">{col(left, str(left.get("tone")) == "warn")}<div class="sdiv"></div>{col(right, str(right.get("tone") or "warn") == "warn")}</div>{vs}{src}</div>')
    when, where = v.get("when") or "", v.get("where") or ""
    label = (f'<div class="label"><div class="lbar"></div><div class="lbox">{f"<div class=when>{_esc(when)}</div>" if when else ""}'
             f'{f"<div class=where>{_esc(where)}</div>" if where else ""}</div></div>') if (when or where) else ""
    m = (f'<div class="map"><img class="tile" src="{_esc(v["tile"])}" alt=""><div class="ring r1"></div><div class="ring r2"></div><div class="pin"></div></div>'
         if v.get("tile") else "")
    return label + m


# one card's tweens; `q` and `t` are given by the page's script
TWEENS = {
    "stat_big": """
tl.fromTo(q(".dtitle"), { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, t + 0.1);
tl.fromTo(q(".dsub"), { opacity: 0, y: 18 }, { opacity: 1, y: 0, duration: 0.45, ease: "power2.out" }, t + 0.3);
tl.fromTo(q(".drule"), { scaleX: 0 }, { scaleX: 1, duration: 0.6, ease: "power3.inOut" }, t + 0.35);
tl.fromTo(q(".sbnum"), { opacity: 0, scale: 0.82 }, { opacity: 1, scale: 1, duration: 0.6, ease: "back.out(1.6)" }, t + 0.35);
q(".sbnum .strip").forEach((s, n, all) => tl.fromTo(s, { yPercent: 0 }, { yPercent: -5 * +s.dataset.i, duration: 1.3 + 0.12 * (all.length - n), ease: "power1.out" }, t + 0.45));
tl.fromTo(q(".sbnum"), { scale: 1.1 }, { scale: 1, duration: 0.5, ease: "back.out(3)", immediateRender: false }, t + 2.05);
tl.fromTo(q(".sbline"), { scaleX: 0 }, { scaleX: 1, duration: 0.6, ease: "power3.inOut" }, t + 2.1);
tl.fromTo(q(".sblabel"), { opacity: 0, y: 20 }, { opacity: 1, y: 0, duration: 0.5, ease: "power2.out" }, t + 2.3);""",
    "before_after": """
tl.fromTo(q(".dtitle"), { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, t + 0.1);
tl.fromTo(q(".dsub"), { opacity: 0, y: 18 }, { opacity: 1, y: 0, duration: 0.45, ease: "power2.out" }, t + 0.3);
tl.fromTo(q(".drule"), { scaleX: 0 }, { scaleX: 1, duration: 0.6, ease: "power3.inOut" }, t + 0.35);
tl.fromTo(q(".bacard.before"), { opacity: 0, x: -40 }, { opacity: 1, x: 0, duration: 0.55, ease: "power3.out" }, t + 0.4);
tl.fromTo(q(".strike"), { scaleX: 0 }, { scaleX: 1, duration: 0.45, ease: "power2.inOut" }, t + 1.2);
tl.fromTo(q(".baarr"), { opacity: 0, x: -30 }, { opacity: 1, x: 0, duration: 0.45, ease: "power3.out" }, t + 1.5);
tl.fromTo(q(".bacard.after"), { opacity: 0, x: 40, scale: 0.95 }, { opacity: 1, x: 0, scale: 1, duration: 0.6, ease: "back.out(1.5)" }, t + 1.75);
q(".bacard.after .strip").forEach((s, n, all) => tl.fromTo(s, { yPercent: 0 }, { yPercent: -5 * +s.dataset.i, duration: 1.3 + 0.12 * (all.length - n), ease: "power1.out" }, t + 1.85));
tl.fromTo(q(".babadge"), { scale: 0, rotation: -12 }, { scale: 1, rotation: 0, duration: 0.55, ease: "back.out(2.6)" }, t + 3.4);""",
    "donut": """
tl.fromTo(q(".dtitle"), { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, t + 0.1);
tl.fromTo(q(".dsub"), { opacity: 0, y: 18 }, { opacity: 1, y: 0, duration: 0.45, ease: "power2.out" }, t + 0.3);
tl.fromTo(q(".drule"), { scaleX: 0 }, { scaleX: 1, duration: 0.6, ease: "power3.inOut" }, t + 0.35);
tl.fromTo(q(".dnbox"), { opacity: 0, scale: 0.85 }, { opacity: 1, scale: 1, duration: 0.6, ease: "back.out(1.5)" }, t + 0.35);
q(".seg").forEach((s, n) => tl.fromTo(s, { attr: { "stroke-dasharray": "0 100" } }, { attr: { "stroke-dasharray": (+s.dataset.len) + " " + (100 - s.dataset.len) }, duration: 0.9, ease: "power2.out" }, t + 0.6 + 0.4 * n));
q(".dnc .strip").forEach((s, n, all) => tl.fromTo(s, { yPercent: 0 }, { yPercent: -5 * +s.dataset.i, duration: 1.3 + 0.12 * (all.length - n), ease: "power1.out" }, t + 0.7));
tl.fromTo(q(".dnrow"), { opacity: 0, x: 30 }, { opacity: 1, x: 0, duration: 0.4, ease: "power2.out", stagger: 0.3 }, t + 0.9);""",
    "unit_grid": """
tl.fromTo(q(".dtitle"), { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, t + 0.1);
tl.fromTo(q(".dsub"), { opacity: 0, y: 18 }, { opacity: 1, y: 0, duration: 0.45, ease: "power2.out" }, t + 0.3);
tl.fromTo(q(".drule"), { scaleX: 0 }, { scaleX: 1, duration: 0.6, ease: "power3.inOut" }, t + 0.35);
tl.fromTo(q(".ug i"), { opacity: 0, scale: 0.6 }, { opacity: 1, scale: 1, duration: 0.35, ease: "back.out(2)", stagger: 0.05 }, t + 0.4);
tl.to(q(".ug i.on"), { backgroundColor: "#e63946", borderColor: "#ffd23f", duration: 0.3, ease: "power1.out", stagger: 0.16 }, t + 1.2);
tl.fromTo(q(".ug i.on"), { scale: 1.15 }, { scale: 1, duration: 0.4, ease: "back.out(3)", stagger: 0.16, immediateRender: false }, t + 1.2);
q(".ugtxt .strip").forEach((s, n, all) => tl.fromTo(s, { yPercent: 0 }, { yPercent: -5 * +s.dataset.i, duration: 1.3 + 0.12 * (all.length - n), ease: "power1.out" }, t + 1.2));
tl.fromTo(q(".uglbl"), { opacity: 0, y: 18 }, { opacity: 1, y: 0, duration: 0.45, ease: "power2.out" }, t + 2.6);""",
    "line_chart": """
tl.fromTo(q(".dtitle"), { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, t + 0.1);
tl.fromTo(q(".dsub"), { opacity: 0, y: 18 }, { opacity: 1, y: 0, duration: 0.45, ease: "power2.out" }, t + 0.3);
tl.fromTo(q(".drule"), { scaleX: 0 }, { scaleX: 1, duration: 0.6, ease: "power3.inOut" }, t + 0.35);
tl.fromTo(q(".lcaxis"), { scaleX: 0 }, { scaleX: 1, duration: 0.5, ease: "power2.out" }, t + 0.35);
tl.fromTo(q(".lcclip"), { attr: { width: 0 } }, { attr: { width: 104 }, duration: 2.4 * 104 / 92, ease: "none" }, t + 0.6 - 2.4 * 6 / 92);
const dots = q(".lcdot"), xs = q(".lcx"), nd = Math.max(1, dots.length - 1);
dots.forEach((d, n) => tl.to(d, { scale: 1, duration: 0.3, ease: "back.out(2.5)" }, t + 0.6 + 2.4 * n / nd));
xs.forEach((x, n) => tl.to(x, { opacity: 1, duration: 0.3 }, t + 0.6 + 2.4 * n / nd));
q(".lcv").forEach((l) => tl.fromTo(l, { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: 0.4, ease: "back.out(2)" }, t + 0.75 + 2.4 * (+l.dataset.n) / nd));
q(".lcv .strip").forEach((s, n, all) => tl.fromTo(s, { yPercent: 0 }, { yPercent: -5 * +s.dataset.i, duration: 1.3 + 0.12 * (all.length - n), ease: "power1.out" }, t + 2.9));""",
    "hook": """
tl.fromTo(q("span"), { opacity: 0, y: 40, scale: 1.25 }, { opacity: 1, y: 0, scale: 1, duration: 0.32, ease: "back.out(2.2)", stagger: 0.11 }, t + 0.1);
tl.to(q("span"), { opacity: 0, y: -24, duration: 0.3, ease: "power2.in", stagger: 0.02 }, t + 2.95);""",
    "chapter_wipe": """
tl.fromTo(q(".wr, .wy"), { xPercent: -101 }, { xPercent: 0, duration: 0.45, ease: "power3.out", stagger: 0.08 }, t);
tl.fromTo(q(".wtxt"), { opacity: 0, y: 40 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, t + 0.5);
tl.fromTo(q(".wnum"), { scale: 1.6 }, { scale: 1, duration: 0.6, ease: "back.out(1.8)", transformOrigin: "0 50%" }, t + 0.5);
tl.to(q(".wtxt"), { opacity: 0, y: -30, duration: 0.35, ease: "power2.in" }, t + 2.7);
tl.to(q(".wy, .wr"), { xPercent: 101, duration: 0.45, ease: "power3.in", stagger: 0.1 }, t + 2.85);""",
    "chapter_shutter": """
tl.fromTo(q(".sh-t"), { yPercent: -101 }, { yPercent: 0, duration: 0.45, ease: "power3.out" }, t);
tl.fromTo(q(".sh-b"), { yPercent: 101 }, { yPercent: 0, duration: 0.45, ease: "power3.out" }, t);
tl.fromTo(q(".sline"), { scaleX: 0 }, { scaleX: 1, duration: 0.55, ease: "power3.inOut" }, t + 0.4);
tl.fromTo(q(".slabel"), { opacity: 0, y: -16 }, { opacity: 1, y: 0, duration: 0.4, ease: "power2.out" }, t + 0.55);
tl.fromTo(q(".stitle"), { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.55, ease: "power3.out" }, t + 0.65);
tl.to(q(".slabel, .stitle"), { opacity: 0, duration: 0.3, ease: "power2.in" }, t + 2.9);
tl.to(q(".sline"), { scaleX: 0, duration: 0.3, ease: "power2.in" }, t + 2.95);
tl.to(q(".sh-t"), { yPercent: -101, duration: 0.45, ease: "power3.in" }, t + 3.1);
tl.to(q(".sh-b"), { yPercent: 101, duration: 0.45, ease: "power3.in" }, t + 3.1);""",
    "chapter_agenda": """
tl.fromTo(q(".ag"), { xPercent: -101 }, { xPercent: 0, duration: 0.5, ease: "power3.out" }, t);
tl.fromTo(q(".agi"), { opacity: 0, x: -24 }, { opacity: 1, x: 0, duration: 0.35, ease: "power2.out", stagger: 0.09 }, t + 0.45);
tl.fromTo(q(".agi.now"), { scale: 1 }, { scale: 1.08, duration: 0.45, ease: "back.out(2.5)" }, t + 1.4);
tl.to(q(".ag"), { xPercent: -101, duration: 0.45, ease: "power3.in" }, t + 3.6);""",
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
    "map_route_full": """
tl.fromTo(q(".mbg"), { scale: 1.12 }, { scale: 1.0, duration: 7.4, ease: "power1.out" }, t);
tl.fromTo(q(".mbar"), { scaleY: 0 }, { scaleY: 1, duration: 0.4, ease: "power3.out" }, t + 0.1);
tl.fromTo(q(".mtitlebox"), { opacity: 0, x: -30 }, { opacity: 1, x: 0, duration: 0.55, ease: "power3.out" }, t + 0.25);
tl.to(q(".mstop"), { scale: 1, duration: 0.42, ease: "back.out(2.4)", stagger: 0.55 }, t + 0.65);
tl.to(q(".mlbl"), { opacity: 1, y: 0, duration: 0.4, stagger: 0.55 }, t + 0.8);
tl.to(q(".mseg-glow, .mseg"), { strokeDashoffset: 0, duration: 1.6, ease: "power2.inOut", stagger: 0.55 }, t + 0.95);
if (q(".mring").length) {
  for (const at of [2.2, 3.6, 5.0]) tl.fromTo(q(".mring"), { scale: 1, opacity: 0.95 }, { scale: 4.0, opacity: 0, duration: 1.1, ease: "power1.out", immediateRender: false }, t + at);
}""",
    "chart_bar": """
tl.fromTo(q(".ctitle"), { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, t + 0.1);
tl.fromTo(q(".csub"), { opacity: 0, y: 18 }, { opacity: 1, y: 0, duration: 0.45, ease: "power2.out" }, t + 0.3);
tl.fromTo(q(".crule"), { scaleX: 0 }, { scaleX: 1, duration: 0.6, ease: "power3.inOut" }, t + 0.35);
tl.fromTo(q(".crow"), { opacity: 0, y: 22 }, { opacity: 1, y: 0, duration: 0.5, ease: "back.out(1.8)", stagger: 0.24 }, t + 0.55);
tl.fromTo(q(".cfill"), { scaleX: 0 }, { scaleX: 1, duration: 1.15, ease: "back.out(1.25)", stagger: 0.24 }, t + 0.7);
tl.fromTo(q(".cval"), { scale: 0.6 }, { scale: 1, duration: 0.5, ease: "back.out(2.2)", stagger: 0.24 }, t + 1.2);
q(".crow").forEach((r, n) => r.querySelectorAll(".strip").forEach((s, m, all) => tl.fromTo(s, { yPercent: 0 }, { yPercent: -5 * +s.dataset.i, duration: 1.1 + 0.1 * (all.length - m), ease: "power1.out" }, t + 0.7 + 0.24 * n)));
if (q(".cfill.hot").length) tl.to(q(".crow:not(.hot)"), { opacity: 0.42, duration: 0.5, ease: "power1.inOut" }, t + 3.2);""",
    "flow_chain": """
tl.fromTo(q(".ftitle"), { opacity: 0, y: 22 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, t + 0.1);
tl.fromTo(q(".fsub"), { opacity: 0, y: 16 }, { opacity: 1, y: 0, duration: 0.45, ease: "power2.out" }, t + 0.28);
tl.fromTo(q(".fnode"), { opacity: 0, y: 36, scale: 0.94 }, { opacity: 1, y: 0, scale: 1, duration: 0.55, ease: "back.out(1.4)", stagger: 0.45 }, t + 0.5);
tl.fromTo(q(".farr"), { opacity: 0, x: -16 }, { opacity: 1, x: 0, duration: 0.35, ease: "power2.out", stagger: 0.45 }, t + 0.85);""",
    "split_compare": """
tl.fromTo(q(".stitle"), { opacity: 0, y: 22 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, t + 0.1);
const sv = q(".stage")[0].classList, cards = q(".scard");
if (sv.contains("sv1")) {
  tl.fromTo(q(".sbg.l"), { xPercent: -100 }, { xPercent: 0, duration: 0.55, ease: "power3.out" }, t);
  tl.fromTo(q(".sbg.r"), { xPercent: 100 }, { xPercent: 0, duration: 0.55, ease: "power3.out" }, t);
  tl.fromTo(cards[0], { opacity: 0, x: -120 }, { opacity: 1, x: 0, duration: 0.6, ease: "power3.out" }, t + 0.45);
  tl.fromTo(cards[1], { opacity: 0, x: 120 }, { opacity: 1, x: 0, duration: 0.6, ease: "power3.out" }, t + 1.25);
  tl.fromTo(q(".svs"), { opacity: 0, scale: 3, rotation: -30 }, { opacity: 1, scale: 1, rotation: 0, duration: 0.35, ease: "power4.in" }, t + 1.0);
  tl.to(q(".svs"), { scale: 1.12, duration: 0.5, yoyo: true, repeat: 5, ease: "sine.inOut" }, t + 1.5);
} else if (sv.contains("sv2")) {
  tl.fromTo(q(".sdiv"), { scaleX: 0 }, { scaleX: 1, duration: 0.65, ease: "power3.inOut" }, t + 0.3);
  tl.fromTo(cards[0], { opacity: 0, x: 160 }, { opacity: 1, x: 0, duration: 0.6, ease: "power3.out" }, t + 0.4);
  tl.fromTo(cards[1], { opacity: 0, x: -160 }, { opacity: 1, x: 0, duration: 0.6, ease: "power3.out" }, t + 0.9);
} else {
  tl.fromTo(q(".sdiv"), { scaleY: 0 }, { scaleY: 1, duration: 0.65, ease: "power3.inOut" }, t + 0.3);
  tl.fromTo(cards, { opacity: 0, y: 34, scale: 0.95 }, { opacity: 1, y: 0, scale: 1, duration: 0.6, ease: "back.out(1.6)", stagger: 0.35 }, t + 0.45);
}
tl.fromTo(q(".smet"), { scale: 1.25 }, { scale: 1, duration: 0.5, ease: "back.out(2)", stagger: 0.4, transformOrigin: "0 50%" }, t + 0.7);
tl.fromTo(q(".spt"), { opacity: 0, x: -20 }, { opacity: 1, x: 0, duration: 0.4, ease: "power2.out", stagger: 0.18 }, t + 1.3);""",
}


# the true-crime kinds (casegfx.py): the investigation board, documents, timelines, phones, statements, case folders
from . import casegfx as _case   # noqa: E402

FRAMES.update(_case.FRAMES)
CSS.update(_case.CSS)
TWEENS.update(_case.TWEENS)
BOX.update({k: (0.0, 0.0, 1.0, 1.0) for k in _case.FRAMES})
FULL_KINDS = FULL_KINDS + _case.KINDS
CHAPTER_KINDS["file"] = "chapter_file"
# the explainers' cutaway and papers on a desk (explgfx.py)
from . import explgfx as _expl   # noqa: E402

FRAMES.update(_expl.FRAMES)
CSS.update(_expl.CSS)
TWEENS.update(_expl.TWEENS)
BOX.update({k: (0.0, 0.0, 1.0, 1.0) for k in _expl.FRAMES})
FULL_KINDS = FULL_KINDS + _expl.KINDS
CASE_STAMP = _case.FILE_STAMP


def _page(kind: str, fw: int, fh: int, cards: list[dict], hold: bool = False) -> tuple[str, tuple[int, int, int, int]]:
    """One composition: every card of this kind, one after the other, in a transparent box of the frame. Returns the
    HTML and where the box goes in the video frame (x, y, w, h). `hold`: only the last moment of one card, three frames
    long (a still costs seconds instead of the whole animation)."""
    paper = any(c.get("look") == "paper" for c in cards)
    from . import papermap

    bx, by, bw, bh = BOX[kind]
    x, y, w, h = int(round(bx * fw / 2)) * 2, int(round(by * fh / 2)) * 2, _even(bw * fw), _even(bh * fh)
    u = min(fw, fh) / 1080
    secs = FRAMES[kind] / FPS
    total = secs * len(cards)
    shown = 3 / FPS if hold else total
    draw = (lambda k, v: papermap.headed(papermap.recolour(_markup(kind, k, v)), str(v.get("fig") or ""))) if paper else (lambda k, v: _markup(kind, k, v))
    clips = "\n".join(f'<div id="c{k}" class="clip" data-start="{k * secs:.4f}" data-duration="{min(secs, shown):.4f}" data-track-index="1" '
                      f'data-layout-allow-overflow data-layout-allow-overlap>{draw(k, v)}</div>' for k, v in enumerate(cards))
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
{papermap.CHART_CSS if paper else ""}
</style></head>
<body>
<div id="root" data-composition-id="{kind}" data-start="0" data-duration="{shown:.4f}" data-width="{w}" data-height="{h}" data-fps="{FPS}">
{clips}
</div>
<script>
window.__timelines = window.__timelines || {{}};
const tl = gsap.timeline({{ paused: true }});
for (let k = 0; k < {len(cards)}; k++) {{
  const box = document.getElementById("c" + k), t = k * {secs:.4f};
  const q = (sel) => box.querySelectorAll(sel);
  {papermap.recolour(TWEENS[kind]) if paper else TWEENS[kind]}
}}
tl.set({{}}, {{}}, {total:.4f});
{"tl.progress(1); const held = gsap.timeline({ paused: true }); held.set({}, {}, " + f"{shown:.4f}" + ");" if hold else ""}
window.__timelines["{kind}"] = {"held" if hold else "tl"};
</script>
</body></html>"""
    return html, (x, y, w, h)


# ---------------------------------------------------------------- rendering
def _project(work: Path, kind: str, lang: str, paper: bool = False) -> Path:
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
    _case.copy_textures(kind, p / "assets")
    if paper:
        from . import papermap

        papermap.dress(p, 1280, 720, lang)
    return p


def frame_pattern(fdir: Path) -> str:
    """FFmpeg's name pattern for the frames the renderer wrote: frame_0001.png once, frame_000001.png since its update
    (every animated chart of JP #133 fell back to a still, 2026-12-19, with frame_%04d)."""
    first = min(Path(fdir).glob("frame_*.png"), default=None)
    digits = len(first.stem.split("_")[-1]) if first else 4
    return f"frame_%0{digits}d.png"


def _run(project: Path, n_frames: int, log, timeout: int | None = None) -> Path | None:
    out = project / "frames"
    cmd = [str(node()), str(cli()), "render", "--output", "frames", "--format", "png-sequence", "--fps", str(FPS), "--quiet", "--no-wait"]
    try:
        p = subprocess.run(cmd, cwd=project, env=env(), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout or 120 + n_frames // 4, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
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


def _one_format(frames: Path) -> int:
    """Every frame of a card with its see-through layer. The renderer writes a frame that covers the whole picture without
    one (RGB, not RGBA); FFmpeg starts its filters over when the format changes and the scene's own picture is gone by
    then: the clip ended there, half a second long, with no error (JP #144, 2026-12-22: two chapter openings cut to
    nothing, the pictures 27 s ahead of the voice from there on). Returns how many were written again."""
    from PIL import Image

    n = 0
    for f in sorted(Path(frames).glob("frame_*.png")):
        with Image.open(f) as im:
            if im.mode == "RGBA":
                continue
            im = im.convert("RGBA")
        im.save(f, compress_level=1)
        n += 1
    return n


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
                proj = _project(work, kind, lang, any(c.get("look") == "paper" for c in cards))
                for k, j in enumerate(mine):
                    if j.get("tile"):
                        shutil.copyfile(j["tile"], proj / "assets" / f"tile_{k}.png")
                (proj / "index.html").write_text(html, encoding="utf-8")
                frames = _run(proj, n, log)
            if frames:
                _one_format(frames)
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


# ---------------------------------------------------------------- full-frame explainer scenes (map / chart / supply chain / split)
def _pil_font(lang: str, px: int, heavy: bool = False):
    from PIL import ImageFont

    from . import fonts

    p, _ = fonts.pick(lang, heavy=heavy)
    if p and Path(p).exists():
        try:
            return ImageFont.truetype(str(p), max(10, int(px)))
        except OSError:
            pass
    return ImageFont.load_default()


def _wrap_text(draw, text: str, font, max_w: float, max_lines: int = 3) -> list[str]:
    """Word/character wrap that works for both space-separated languages (de/fr/en/vi) and CJK (ja/zh)."""
    text = " ".join(str(text or "").split())
    if not text:
        return []
    if draw.textlength(text, font=font) <= max_w:
        return [text]
    use_chars = " " not in text or sum(1 for c in text if ord(c) > 0x2E80) > len(text) * 0.35
    tokens = list(text) if use_chars else text.split(" ")
    joiner = "" if use_chars else " "
    lines, cur = [], ""
    for tok in tokens:
        cand = f"{cur}{joiner}{tok}" if cur else tok
        if cur and draw.textlength(cand, font=font) > max_w:
            lines.append(cur)
            if len(lines) >= max_lines:
                return lines
            cur = tok
        else:
            cur = cand
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return lines


def _prepare_full_spec(spec: dict, width: int, height: int, tile_out: Path | None, log=print) -> tuple[str, dict, Path | None]:
    """Normalize a scene's `graphic` spec into (kind, vars_dict, tile_path)."""
    kind = str((spec or {}).get("kind") or "")
    if kind not in FULL_KINDS:
        return "", {}, None
    v = dict(spec)
    tile_path = None
    if kind == "map_route_full":
        from . import overlays

        raw_stops = [s for s in (v.get("stops") or []) if isinstance(s, dict)]
        pts = []
        valid = []
        for s in raw_stops:
            try:
                lat, lon = float(s["lat"]), float(s["lon"])
            except (KeyError, TypeError, ValueError):
                continue
            if -82 <= lat <= 82 and -180 <= lon <= 180:
                pts.append((lat, lon))
                valid.append(s)
        got = overlays.multi_route_tile(pts, width, height, dark=True, log=log) if len(pts) >= 2 else None
        if not got:
            return "", {}, None
        tile_img, norm = got
        if tile_out is not None:
            tile_out.parent.mkdir(parents=True, exist_ok=True)
            tile_img.save(tile_out)
            tile_path = tile_out
        v["stops"] = [{"name": str(s.get("name") or "")[:32], "x": nx, "y": ny, "hot": bool(s.get("hot"))}
                      for s, (nx, ny) in zip(valid, norm)]
        v["_tile_im"] = tile_img
    items = [it for it in (v.get("items") or []) if isinstance(it, dict)]
    if kind == "before_after" and len(items) >= 2 and not v.get("badge"):
        a, b = float(items[0].get("value") or 0), float(items[1].get("value") or 0)
        if a > 0 and abs(b - a) / a >= 0.01:   # the change, as a share of the first value
            pct = (b - a) / a * 100
            v["badge"] = f"{'+' if pct > 0 else '−'}{abs(pct):.0f}%" if abs(pct) >= 10 else f"{'+' if pct > 0 else '−'}{abs(pct):.1f}%"
    if kind == "unit_grid" and items:
        val = float(items[0].get("value") or 0)
        v["on"] = max(0, min(10, round(val * 10 if val <= 1 else val if val <= 10 else val / 10)))
    return kind, v, tile_path


def render_still_preview(spec: dict, out_png: Path, width: int = 1280, height: int = 720, lang: str = "ja", log=print) -> Path | None:
    """Render a crisp editorial 16:9 infographic PNG for a `graphic` spec (for review UI and non-HyperFrames fallback)."""
    from PIL import Image, ImageDraw

    if str((spec or {}).get("kind")) == "map_route_full":   # the last moment of the animated map (geomap.py)
        from . import geomap

        try:
            if geomap.ready() and geomap.stills([spec], [out_png], width, height, lang, out_png.parent / f"_geo_{out_png.stem}", log):
                shutil.rmtree(out_png.parent / f"_geo_{out_png.stem}", ignore_errors=True)
                return out_png
        except Exception as e:  # noqa: BLE001 - the plain map below
            log(f"Bản đồ chưa dựng được ({str(e)[:160]}): dùng bản đồ thường.")
    kind, v, _ = _prepare_full_spec(spec, width, height, None, log=log)
    if not kind:
        return None
    if kind in _case.KINDS + _expl.KINDS:   # (no Pillow drawing of these: the last frame of the animation itself)
        return _case_still(kind, v, out_png, width, height, lang, log)
    if v.get("look") == "paper" and _case_still(kind, v, out_png, width, height, lang, log):   # (Pillow knows only the dark look)
        return out_png
    u = min(width, height) / 1080.0
    out_png.parent.mkdir(parents=True, exist_ok=True)
    if kind == "map_route_full":
        im = v.pop("_tile_im").convert("RGBA")
        d = ImageDraw.Draw(im)
        stops = v.get("stops") or []
        for s1, s2 in zip(stops, stops[1:]):
            ax, ay = s1["x"] * width, s1["y"] * height
            bx, by = s2["x"] * width, s2["y"] * height
            mx, my, dx, dy = (ax + bx) / 2, (ay + by) / 2, bx - ax, by - ay
            cx, cy = mx - dy * 0.18, my + dx * 0.18
            pts = [((1 - t) ** 2 * ax + 2 * (1 - t) * t * cx + t ** 2 * bx,
                    (1 - t) ** 2 * ay + 2 * (1 - t) * t * cy + t ** 2 * by) for t in [k / 36 for k in range(37)]]
            d.line(pts, fill=(255, 210, 63, 140), width=max(4, int(11 * u)))
            d.line(pts, fill=(255, 77, 90, 255), width=max(3, int(6 * u)))
        f_lbl = _pil_font(lang, 26 * u, heavy=True)
        for idx, st in enumerate(stops):
            sx, sy = int(st["x"] * width), int(st["y"] * height)
            r = max(7, int(12 * u))
            if st.get("hot"):
                d.ellipse((sx - r * 2, sy - r * 2, sx + r * 2, sy + r * 2), outline=(255, 77, 90, 200), width=max(2, int(4 * u)))
            fill = (230, 57, 70, 255) if st.get("hot") else (255, 210, 63, 255)
            d.ellipse((sx - r, sy - r, sx + r, sy + r), fill=fill, outline=(255, 255, 255, 255), width=max(2, int(3 * u)))
            nm = st.get("name") or ""
            if nm:
                tw = d.textlength(nm, font=f_lbl)
                pad = int(10 * u)
                below = st["y"] < 0.52 or (idx % 2 == 1 and st["y"] < 0.78)
                ly = sy + int(22 * u) if below else sy - int(58 * u)
                lx = int(min(width - tw - pad * 2 - 12, max(12, sx - tw / 2 - pad)))
                d.rounded_rectangle((lx, ly, lx + tw + pad * 2, ly + int(38 * u)), radius=int(8 * u),
                                    fill=(7, 12, 22, 225), outline=(255, 77, 90, 255) if st.get("hot") else (255, 255, 255, 100), width=2)
                d.text((lx + pad, ly + int(5 * u)), nm, font=f_lbl, fill=(255, 210, 63, 255) if st.get("hot") else (255, 255, 255, 255))
        if v.get("title"):
            f_t, f_s = _pil_font(lang, 42 * u, heavy=True), _pil_font(lang, 24 * u, heavy=False)
            tlines = _wrap_text(d, v["title"], f_t, width * 0.62, 2)
            box_w = min(int(width * 0.68), max(int(max(d.textlength(ln, font=f_t) for ln in tlines) + 56 * u), int(width * 0.32)))
            box_h = int((len(tlines) * 50 + (34 if v.get("subtitle") else 0) + 28) * u)
            x0, y0 = int(width * 0.045), int(height * 0.045)
            d.rectangle((x0, y0, x0 + box_w, y0 + box_h), fill=(7, 12, 22, 224))
            d.rectangle((x0, y0, x0 + int(10 * u), y0 + box_h), fill=(230, 57, 70, 255))
            cy = y0 + int(14 * u)
            for ln in tlines:
                d.text((x0 + int(24 * u), cy), ln, font=f_t, fill=(255, 255, 255, 255))
                cy += int(50 * u)
            if v.get("subtitle"):
                d.text((x0 + int(24 * u), cy), str(v["subtitle"])[:60], font=f_s, fill=(255, 210, 63, 255))
    else:
        im = Image.new("RGB", (width, height), (9, 16, 28))
        d = ImageDraw.Draw(im, "RGBA")   # blended (Pillow blends only onto RGB): the faint grid stays faint, not opaque white
        step = max(24, int(72 * u))
        for gx in range(0, width, step):
            d.line([(gx, 0), (gx, height)], fill=(255, 255, 255, 11), width=1)
        for gy in range(0, height, step):
            d.line([(0, gy), (width, gy)], fill=(255, 255, 255, 11), width=1)
        f_title, f_sub = _pil_font(lang, 50 * u, heavy=True), _pil_font(lang, 26 * u, heavy=False)
        if kind == "chart_bar":
            d.text((int(width * 0.06), int(height * 0.07)), str(v.get("title") or "")[:55], font=f_title, fill=(255, 255, 255, 255))
            if v.get("subtitle"):
                d.text((int(width * 0.06), int(height * 0.145)), str(v["subtitle"])[:70], font=f_sub, fill=(255, 210, 63, 255))
            d.rectangle((int(width * 0.06), int(height * 0.20), int(width * 0.06 + 200 * u), int(height * 0.20 + 5 * u)), fill=(230, 57, 70, 255))
            items = [it for it in (v.get("items") or [])[:6] if isinstance(it, dict)]
            mx = max((float(it.get("value") or 0) for it in items), default=1.0) or 1.0
            f_lbl, f_val = _pil_font(lang, 38 * u, heavy=True), _pil_font(lang, 44 * u, heavy=True)
            row_h = int((height * 0.58) / max(1, len(items)))
            bar_x, bar_w = int(width * 0.34), int(width * 0.46)
            for idx, it in enumerate(items):
                ry = int(height * 0.28 + idx * row_h)
                bh = min(int(48 * u), max(int(26 * u), int(row_h * 0.56)))
                lbl = str(it.get("label") or "")[:24]
                lw = d.textlength(lbl, font=f_lbl)
                d.text((bar_x - lw - int(22 * u), ry + int(6 * u)), lbl, font=f_lbl, fill=(232, 238, 247, 255))
                d.rounded_rectangle((bar_x, ry, bar_x + bar_w, ry + bh), radius=int(10 * u), fill=(34, 46, 64, 255))   # (an alpha fill is drawn opaque white here)
                fw = max(int(24 * u), int(bar_w * min(1.0, float(it.get("value") or 0) / mx)))
                col = (255, 210, 63, 255) if it.get("highlight") else (79, 209, 197, 255)
                d.rounded_rectangle((bar_x, ry, bar_x + fw, ry + bh), radius=int(10 * u), fill=col)
                val_s = str(it.get("display") or it.get("value") or "")[:18]
                room, fv, px = int(width * 0.95) - (bar_x + bar_w + int(22 * u)), f_val, 44 * u
                while px > 18 * u and d.textlength(val_s, font=fv) > room:   # a long value shrinks, never runs off the frame
                    px *= 0.92
                    fv = _pil_font(lang, px, heavy=True)
                d.text((bar_x + bar_w + int(22 * u), ry + int(4 * u)), val_s, font=fv, fill=col if it.get("highlight") else (255, 255, 255, 255))
        elif kind == "flow_chain":
            t_txt = str(v.get("title") or "")[:55]
            d.text(((width - d.textlength(t_txt, font=f_title)) / 2, int(height * 0.07)), t_txt, font=f_title, fill=(255, 255, 255, 255))
            if v.get("subtitle"):
                s_txt = str(v["subtitle"])[:70]
                d.text(((width - d.textlength(s_txt, font=f_sub)) / 2, int(height * 0.145)), s_txt, font=f_sub, fill=(255, 210, 63, 255))
            steps = [st for st in (v.get("steps") or [])[:5] if isinstance(st, dict)]
            n = max(1, len(steps))
            margin, gap = int(width * 0.045), int(38 * u)
            card_w = int((width - 2 * margin - gap * (n - 1)) / n)
            cy0, cy1 = int(height * 0.29), int(height * 0.79)
            # big type, the whole block centred in its card (owner, 2026-12-20: small text over an empty middle)
            f_num, f_st, f_det, f_met = _pil_font(lang, 36 * u, True), _pil_font(lang, 44 * u, True), _pil_font(lang, 30 * u, False), _pil_font(lang, 46 * u, True)
            for idx, st in enumerate(steps):
                cx0 = margin + idx * (card_w + gap)
                hot = bool(st.get("hot"))
                d.rounded_rectangle((cx0, cy0, cx0 + card_w, cy1), radius=int(18 * u),
                                    fill=(46, 16, 24, 240) if hot else (16, 28, 46, 235),
                                    outline=(255, 77, 90, 255) if hot else (110, 160, 220, 120), width=max(2, int(3 * u)))
                pad = int(18 * u)
                st_lines = _wrap_text(d, st.get("stage") or "", f_st, card_w - 2 * pad, 2)
                det_lines = _wrap_text(d, st.get("detail") or "", f_det, card_w - 2 * pad, 3)
                met = str(st.get("metric") or "")[:18]
                block = [(_step_no(idx), f_num, (255, 210, 63, 255) if hot else (79, 209, 197, 255), int(50 * u))]
                block += [(ln, f_st, (255, 255, 255, 255), int(54 * u)) for ln in st_lines]
                if det_lines:
                    block.append(("", f_det, None, int(10 * u)))
                block += [(ln, f_det, (205, 217, 234, 255), int(40 * u)) for ln in det_lines]
                if met:
                    block.append(("", f_met, None, int(16 * u)))
                    block.append((met, f_met, (255, 210, 63, 255), int(56 * u)))
                yy = (cy0 + cy1) // 2 - sum(b[3] for b in block) // 2
                for txt, fnt, col, step in block:
                    if txt:
                        size = fnt.size
                        while d.textlength(txt, font=fnt) > card_w - 2 * pad and size > 18 * u:   # smaller, never cut
                            size -= 2 * u
                            fnt = _pil_font(lang, size, True)
                        d.text((cx0 + (card_w - d.textlength(txt, font=fnt)) / 2, yy), txt, font=fnt, fill=col)
                    yy += step
                if idx + 1 < n:
                    ax0, ay = cx0 + card_w + int(6 * u), (cy0 + cy1) // 2
                    d.line([(ax0, ay), (ax0 + gap - int(14 * u), ay)], fill=(255, 210, 63, 255), width=max(3, int(5 * u)))
                    tip = ax0 + gap - int(10 * u)
                    d.polygon([(tip, ay), (tip - int(12 * u), ay - int(8 * u)), (tip - int(12 * u), ay + int(8 * u))], fill=(255, 210, 63, 255))
        elif kind in DATA_KINDS:
            _still_data(d, kind, v, width, height, u, lang)
        elif kind == "split_compare":
            t_txt = str(v.get("title") or "")[:55]
            d.text(((width - d.textlength(t_txt, font=f_title)) / 2, int(height * 0.065)), t_txt, font=f_title, fill=(255, 255, 255, 255))
            d.rectangle((width // 2 - int(3 * u), int(height * 0.22), width // 2 + int(3 * u), int(height * 0.80)), fill=(255, 210, 63, 220))
            f_h, f_m, f_p = _pil_font(lang, 44 * u, True), _pil_font(lang, 84 * u, True), _pil_font(lang, 36 * u, False)
            for side, x0, x1, default_warn in ((v.get("left") or {}, int(width * 0.05), width // 2 - int(28 * u), False),
                                               (v.get("right") or {}, width // 2 + int(28 * u), int(width * 0.95), True)):
                warn = (str(side.get("tone")) == "warn") if side.get("tone") else default_warn
                accent = (255, 77, 90, 255) if warn else (79, 209, 197, 255)
                y0, y1 = int(height * 0.22), int(height * 0.80)
                d.rounded_rectangle((x0, y0, x1, y1), radius=int(20 * u),
                                    fill=(44, 16, 24, 235) if warn else (18, 32, 52, 235), outline=accent, width=max(2, int(3 * u)))
                px = x0 + int(40 * u)
                pts = [_wrap_text(d, str(pt), f_p, (x1 - x0) - int(110 * u), 2) for pt in (side.get("points") or [])[:4]]
                pts = [ls for ls in pts if ls]
                hgt = int(60 * u) + int(110 * u) + sum(len(ls) * int(48 * u) + int(16 * u) for ls in pts)
                yy = (y0 + y1) // 2 - hgt // 2   # the block centred in its card
                d.text((px, yy), str(side.get("heading") or "")[:30], font=f_h, fill=accent)
                yy += int(60 * u)
                d.text((px, yy), str(side.get("metric") or "")[:20], font=f_m, fill=(255, 210, 63, 255) if warn else (255, 255, 255, 255))
                yy += int(110 * u)
                for lines in pts:
                    d.rectangle((px, yy + int(6 * u), px + int(6 * u), yy + len(lines) * int(48 * u) - int(4 * u)), fill=accent)
                    for ln in lines:
                        d.text((px + int(22 * u), yy), ln, font=f_p, fill=(226, 235, 247, 255))
                        yy += int(48 * u)
                    yy += int(16 * u)
    if v.get("source"):
        f_src = _pil_font(lang, 20 * u, False)
        src_s = str(v["source"])[:70]
        sw = d.textlength(src_s, font=f_src)
        # bottom-left: the channel's badge stands in the bottom-right corner (render.py) and hid the source's end
        d.text((int(width * 0.04), height - int(height * 0.055)), src_s, font=f_src, fill=(205, 218, 236, 185))
    im.convert("RGB").save(out_png, "PNG")
    return out_png


def _still_data(d, kind: str, v: dict, width: int, height: int, u: float, lang: str) -> None:
    """The last moment of a data card (stat_big, before_after, donut, unit_grid, line_chart), drawn with Pillow: the
    review page's picture, and the clip when HyperFrames cannot run."""
    import math

    yel, red, teal, white, soft = (255, 210, 63, 255), (230, 57, 70, 255), (79, 209, 197, 255), (255, 255, 255, 255), (232, 238, 247, 255)
    f_title, f_sub = _pil_font(lang, 50 * u, True), _pil_font(lang, 26 * u, False)
    d.text((int(width * 0.06), int(height * 0.07)), str(v.get("title") or "")[:40], font=f_title, fill=white)
    if v.get("subtitle"):
        d.text((int(width * 0.06), int(height * 0.145)), str(v["subtitle"])[:60], font=f_sub, fill=yel)
    d.rectangle((int(width * 0.06), int(height * 0.20), int(width * 0.06 + 200 * u), int(height * 0.20 + 5 * u)), fill=red)
    items = [it for it in (v.get("items") or []) if isinstance(it, dict)]

    def centred(txt, font, cx, y, fill):
        d.text((cx - d.textlength(txt, font=font) / 2, y), txt, font=font, fill=fill)

    def fit(txt, px, max_w, heavy=True):
        f = _pil_font(lang, px, heavy)
        while d.textlength(txt, font=f) > max_w and px > 20 * u:
            px -= 4 * u
            f = _pil_font(lang, px, heavy)
        return f
    if kind == "stat_big" and items:
        it = items[0]
        txt = str(it.get("display") or "")
        f = fit(txt, 210 * u, width * 0.86)
        centred(txt, f, width / 2, height * 0.34, yel)
        lw = width * 0.23
        d.rectangle((width / 2 - lw, height * 0.66, width / 2 + lw, height * 0.66 + 8 * u), fill=red)
        centred(str(it.get("label") or "")[:30], _pil_font(lang, 46 * u, True), width / 2, height * 0.70, soft)
    elif kind == "before_after" and len(items) >= 2:
        cw, chh, y0 = width * 0.36, height * 0.36, height * 0.36
        for n, (it, x0) in enumerate(((items[0], width * 0.06), (items[1], width * 0.58))):
            after = n == 1
            d.rounded_rectangle((x0, y0, x0 + cw, y0 + chh), radius=int(24 * u), fill=(46, 16, 24, 255) if after else (16, 28, 46, 255),
                                outline=(255, 77, 90, 255) if after else (110, 122, 140, 255), width=max(2, int(3 * u)))
            centred(str(it.get("label") or "")[:16], _pil_font(lang, 36 * u, True), x0 + cw / 2, y0 + chh * 0.16, (205, 217, 234, 255))
            txt = str(it.get("display") or "")
            f = fit(txt, 104 * u, cw * 0.86)
            tw = d.textlength(txt, font=f)
            ty = y0 + chh * 0.42
            d.text((x0 + (cw - tw) / 2, ty), txt, font=f, fill=yel if after else white)
            if not after:
                d.line([(x0 + (cw - tw) / 2 - 8 * u, ty + 80 * u), (x0 + (cw + tw) / 2 + 8 * u, ty + 40 * u)], fill=red, width=max(4, int(9 * u)))
        centred("→", _pil_font(lang, 110 * u, True), width / 2, y0 + chh * 0.2, yel)
        if v.get("badge"):
            fb = _pil_font(lang, 44 * u, True)
            bw = d.textlength(str(v["badge"]), font=fb) + 44 * u
            bx, by = width * 0.58 + cw - bw * 0.6, y0 - 34 * u
            d.rounded_rectangle((bx, by, bx + bw, by + 68 * u), radius=int(34 * u), fill=red)
            d.text((bx + 22 * u, by + 6 * u), str(v["badge"]), font=fb, fill=white)
    elif kind == "donut" and items:
        total = sum(float(it.get("value") or 0) for it in items)
        scale = 100.0 / total if total > 100 else 1.0
        key = next((it for it in items if it.get("highlight")), items[0])
        r = height * 0.30
        cx, cy = width * 0.30, height * 0.60
        box = (cx - r, cy - r, cx + r, cy + r)
        ring = max(8, int(r * 0.30))
        d.ellipse(box, outline=(40, 52, 70, 255), width=ring)
        start, k_col, rows = -90.0, 0, []
        for it in items:
            share = float(it.get("value") or 0) * scale
            if it is key:
                col = red
            else:
                h = DONUT_COLOURS[k_col % len(DONUT_COLOURS)].lstrip("#")
                col = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (255,)
                k_col += 1
            if share > 0:
                d.arc(box, start, start + share * 3.6, fill=col, width=ring)
            rows.append((col, it))
            start += share * 3.6
        txt = str(key.get("display") or "")
        centred(txt, fit(txt, 96 * u, r * 1.2), cx, cy - 78 * u, yel)
        centred(str(key.get("label") or "")[:14], _pil_font(lang, 32 * u, True), cx, cy + 46 * u, soft)
        f_l = _pil_font(lang, 38 * u, True)
        ly = cy - len(rows) * 34 * u
        for col, it in rows:
            d.rounded_rectangle((width * 0.58, ly + 8 * u, width * 0.58 + 30 * u, ly + 38 * u), radius=int(7 * u), fill=col)
            d.text((width * 0.58 + 48 * u, ly), str(it.get("label") or "")[:16], font=f_l, fill=soft)
            d.text((width * 0.86, ly), str(it.get("display") or "")[:10], font=f_l, fill=white)
            ly += 68 * u
    elif kind == "unit_grid" and items:
        on = int(v.get("on") or 0)
        sq, gap = 118 * u, 22 * u
        gx, gy = width * 0.14, height * 0.62 - sq - gap / 2
        for n in range(10):
            x, y = gx + (n % 5) * (sq + gap), gy + (n // 5) * (sq + gap)
            hit = n < on
            d.rounded_rectangle((x, y, x + sq, y + sq), radius=int(22 * u), fill=red if hit else (44, 54, 70, 255),
                                outline=yel if hit else (70, 80, 96, 255), width=max(2, int(3 * u)))
            hd = (255, 255, 255, 110)
            d.ellipse((x + sq * 0.34, y + sq * 0.16, x + sq * 0.66, y + sq * 0.48), fill=hd)
            d.rounded_rectangle((x + sq * 0.22, y + sq * 0.54, x + sq * 0.78, y + sq * 0.88), radius=int(sq * 0.18), fill=hd)
        tx = gx + 5 * (sq + gap) + width * 0.04
        txt = str(items[0].get("display") or "")
        d.text((tx, gy - 10 * u), txt, font=fit(txt, 150 * u, width - tx - width * 0.04), fill=yel)
        d.text((tx, gy + 196 * u), str(items[0].get("label") or "")[:18], font=_pil_font(lang, 40 * u, True), fill=soft)
    elif kind == "line_chart" and len(items) >= 2:
        pts, _, _ = _line_points(items)
        bx0, bx1, by0, by1 = width * 0.08, width * 0.91, height * 0.27, height * 0.83
        xy = [(bx0 + (bx1 - bx0) * x / 100, by0 + (by1 - by0) * y / 100) for x, y in pts]
        d.polygon(xy + [(xy[-1][0], by1), (xy[0][0], by1)], fill=(79, 209, 197, 60))
        d.line([(bx0, by1), (bx1, by1)], fill=(110, 120, 135, 255), width=max(2, int(3 * u)))
        d.line(xy, fill=teal, width=max(3, int(5 * u)), joint="curve")
        f_x, f_v = _pil_font(lang, 28 * u, True), _pil_font(lang, 36 * u, True)
        for n, ((x, y), it) in enumerate(zip(xy, items)):
            hot = bool(it.get("highlight"))
            rr = (15 if hot else 11) * u
            d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=red if hot else teal, outline=white, width=max(2, int(4 * u)))
            centred(str(it.get("label") or "")[:10], f_x, x, by1 + 14 * u, (205, 217, 234, 255))
            if hot or n == len(items) - 1:
                txt = str(it.get("display") or "")[:10]
                tw = d.textlength(txt, font=f_v)
                lx = min(width - tw - 40 * u, max(10, x - tw / 2 - 16 * u))
                d.rounded_rectangle((lx, y - 82 * u, lx + tw + 32 * u, y - 26 * u), radius=int(10 * u), fill=(7, 12, 22, 255),
                                    outline=(255, 77, 90, 255) if hot else (90, 100, 115, 255), width=2)
                d.text((lx + 16 * u, y - 78 * u), txt, font=f_v, fill=yel if hot else white)


# the puppet host's room (owner, 2026-12-20): the graphic stands on a board, smaller, at the left; he stands at the right
# of it and points (puppet.py). The board springs up into place (a lesson from Remotion's spring()).
def _case_still(kind: str, v: dict, out_png: Path, width: int, height: int, lang: str, log=print) -> Path | None:
    if not ready():
        return None
    from PIL import Image

    work = out_png.parent / f"_case_{out_png.stem}"
    try:
        paper = v.get("look") == "paper"
        html, _ = _page(kind, width, height, [v], hold=paper)
        proj = _project(work, kind, lang, paper)
        (proj / "index.html").write_text(html, encoding="utf-8")
        fdir = _run(proj, 3 if paper else FRAMES[kind], log)
        last = max(fdir.glob("frame_*.png"), default=None) if fdir else None
        if not last:
            return None
        out_png.parent.mkdir(parents=True, exist_ok=True)
        Image.open(last).convert("RGB").resize((width, height), Image.LANCZOS).save(out_png)
        return out_png
    finally:
        shutil.rmtree(work, ignore_errors=True)


BOARD = 0.82
HOST_ROOM = """
#root { background: radial-gradient(circle at 38% 30%, #1c2b44 0%, #0a111e 62%, #05080f 100%) !important; }
#root::before, #root::after { content: ""; position: absolute; bottom: 0; width: calc(var(--u) * 16); height: 16%;
  background: linear-gradient(90deg, #6f7b89, #c3ccd6 45%, #6f7b89); border-radius: calc(var(--u) * 4); }
#root::before { left: 13%; } #root::after { left: 70%; }
.clip { border-radius: calc(var(--u) * 26); overflow: hidden; z-index: 1;
  box-shadow: 0 0 0 calc(var(--u) * 12) #c8d1dc, 0 0 0 calc(var(--u) * 15) #7d8896, 0 calc(var(--u) * 40) calc(var(--u) * 80) rgba(0,0,0,.65); }"""
BOARD_JS = """
gsap.set(".clip", { transformOrigin: "0% 0%", x: {x}, y: {y}, scale: {s} });
tl.from(".clip", { y: "+={dy}", opacity: 0, duration: 0.7, ease: "back.out(1.7)" }, 0);"""


def render_full_scene(spec: dict, work: Path, width: int, height: int, fps: int, frames: int, lang: str, out_mp4: Path, log=print,
                      room: bool = False) -> bool:
    """Render a full-screen 16:9 explainer clip (map_route_full | chart_bar | flow_chain | split_compare) into `out_mp4`.
    Uses HyperFrames + GSAP when installed, else crisp Pillow editorial graphics with smooth FFmpeg zoom."""
    from . import render as _render

    work.mkdir(parents=True, exist_ok=True)
    if str((spec or {}).get("kind")) == "map_route_full":   # the exact animated map (geomap.py): globe, sea lanes, ships
        from . import geomap

        try:
            if geomap.ready() and geomap.clip(spec, work, width, height, fps, frames, lang, out_mp4, log):
                return True
        except Exception as e:  # noqa: BLE001 - the plain map below
            log(f"Bản đồ động chưa dựng được ({str(e)[:160]}): dùng bản đồ thường.")
    tile_out = work / "tile.png"
    kind, v, tile_path = _prepare_full_spec(spec, width, height, tile_out, log=log)
    if not kind:
        return False
    v.pop("_tile_im", None)
    if ready():
        try:
            card = {**v, **({"tile": "assets/tile_0.png"} if tile_path else {})}
            html, _ = _page(kind, width, height, [card])
            if room:   # the puppet host stands at the right (puppet.py): the graphic on its board keeps clear of him
                from . import papermap

                html = html.replace("</style>", HOST_ROOM + (papermap.ROOM if card.get("look") == "paper" else "") + "\n</style>", 1)
                js = (BOARD_JS.replace("{x}", str(round(width * 0.025))).replace("{y}", str(round(height * 0.04)))
                      .replace("{s}", str(BOARD)).replace("{dy}", str(round(height * 0.08))))
                html = html.replace("tl.set({}, {},", js + "\ntl.set({}, {},", 1)
            html += f"<!-- {json.dumps(spec, ensure_ascii=False, sort_keys=True)} {lang} -->"
            proj = work / kind
            n_anim = FRAMES[kind]
            fdir = None
            try:
                if (proj / "index.html").read_text(encoding="utf-8") == html and len(list((proj / "frames").glob("frame_*.png"))) >= n_anim:
                    fdir = proj / "frames"
            except OSError:
                pass
            if not fdir:
                proj = _project(work, kind, lang, card.get("look") == "paper")
                if tile_path and tile_path.exists():
                    shutil.copyfile(tile_path, proj / "assets" / "tile_0.png")
                (proj / "index.html").write_text(html, encoding="utf-8")
                fdir = _run(proj, n_anim, log)
            if fdir:
                extra_s = max(0.0, frames / max(1, fps) - n_anim / FPS)
                vf = f"fps={fps},scale={width}:{height}:flags=lanczos" + (f",tpad=stop_mode=clone:stop_duration={extra_s + 0.5:.3f}" if extra_s > 0 else "") + ",format=yuv420p"
                _render.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-framerate", str(FPS),
                             "-i", str(fdir / frame_pattern(fdir)), "-vf", vf, "-frames:v", str(frames),
                             *_render._venc(16), "-an", str(out_mp4)])
                return out_mp4.exists() and out_mp4.stat().st_size > 0
        except Exception as e:  # noqa: BLE001 - fall back to Pillow + FFmpeg zoom below
            log(f"Đồ hoạ động {kind} lỗi ({str(e)[:120]}): dùng bản đồ hoạ tĩnh nét + zoom mượt.")
    still = work / "preview.png"
    if not render_still_preview(spec, still, width, height, lang, log=log):
        return False
    _render.scene_clip(still, out_mp4, frames, "zoom_in", width, height, fps, zoom=0.05)
    return out_mp4.exists() and out_mp4.stat().st_size > 0
