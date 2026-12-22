"""Two more full-screen graphics for the explainer channels (owner, 2026-12-22, after the ways the big explainer channels
present things: "oke áp hết"), drawn by the same HyperFrames + GSAP renderer as motion.py:

    cross_section  the ground and the sea cut open: a coast (station, beach, seabed, the deep), a strait between two
                   shores, or layers underground, with the cable, pipe, tunnel or well that runs through - and where it
                   is broken
    collage        what several sources say, as papers laid on a desk one after the other, the key words ringed with a
                   marker. The words are the narration's own summary under the source's name, never a made-up clipping:
                   no logos, no mastheads, no quotation marks

Kept here (motion.py registers them): CSS, markup and tweens per kind; every visible word comes from the scene's spec, in
the channel's language. Nothing here may stop a video (motion.py's rules).
"""
from __future__ import annotations

import html

from . import casegfx

KINDS = ("cross_section", "collage")
FRAMES = {"cross_section": 300, "collage": 270}
casegfx.TEXTURES["collage"] = ("desk", "paper")   # (its photographed desk and paper)

SECTIONS = ("coast", "strait", "ground")
LINES = ("cable", "pipe", "tunnel", "well", "none")
# where a part can be named: the point it is about, and the label's own place (left, top), on a 1920 x 1080 frame; only
# underground is the left used: elsewhere a label stands centred on its point, inside the frame
ANCHORS = {
    "coast": {"station": ((240, 372), (70, 590)), "beach": ((610, 462), (400, 800)), "surface": ((1130, 470), (930, 290)),
              "seabed": ((1230, 712), (1010, 920)), "deep": ((1740, 838), (1500, 590))},
    "strait": {"left": ((190, 380), (70, 560)), "right": ((1730, 380), (1480, 560)), "surface": ((960, 440), (770, 270)),
               "seabed": ((960, 760), (770, 590)), "under": ((960, 850), (770, 940))},
    "ground": {"surface": ((960, 330), (1180, 268)), "upper": ((960, 440), (1180, 400)), "middle": ((960, 600), (1180, 560)),
               "lower": ((960, 760), (1180, 720)), "deep": ((960, 930), (1180, 885))},
}
PROFILE = {
    "coast": "M0 400 L420 400 C560 404 690 460 800 486 C960 530 1060 620 1180 690 C1330 780 1560 850 1920 858",
    "strait": "M0 380 L330 380 C430 392 480 470 540 530 C640 650 700 760 820 760 L1100 760 C1220 760 1280 650 1380 530 C1440 470 1490 392 1590 380 L1920 380",
    "ground": "M0 330 L1920 330",
}
SEA = {"coast": 470, "strait": 440, "ground": None}
RUN = {   # the line's way through the section
    ("coast", ""): "M240 400 L240 440 C240 470 300 474 380 474 C560 474 680 520 800 552 C930 588 1060 660 1180 690 C1330 780 1560 850 1920 858",
    ("strait", ""): "M190 380 L190 420 C330 440 420 480 540 560 C640 660 700 760 820 760 L1100 760 C1220 760 1280 660 1380 560 C1500 480 1590 440 1730 420 L1730 380",
    ("strait", "tunnel"): "M190 380 C420 470 560 850 860 850 L1060 850 C1360 850 1500 470 1730 380",
    ("ground", ""): "M960 330 L960 930",
    ("ground", "tunnel"): "M0 600 L1920 600",
}


def _e(s) -> str:
    return html.escape(str(s or ""), quote=True)


def _t(x, n: int) -> str:
    return " ".join(str(x or "").split())[:n]


def clean(g: dict) -> dict | None:
    """One of these graphics from the director, made safe to draw, or None."""
    kind = str(g.get("kind") or "")
    base = {"kind": kind, "title": _t(g.get("title"), 60), "subtitle": _t(g.get("subtitle"), 80), "source": _t(g.get("source"), 72)}
    if not base["title"]:
        return None
    if kind == "cross_section":
        sec = str(g.get("section") or "")
        if sec not in SECTIONS:
            return None
        parts, used = [], set()
        for p in g.get("parts") or []:
            at = str((p or {}).get("at") or "") if isinstance(p, dict) else ""
            if at in ANCHORS[sec] and at not in used and _t(p.get("label"), 24):
                used.add(at)
                parts.append({"at": at, "label": _t(p.get("label"), 24), "display": _t(p.get("display"), 14), "hot": bool(p.get("hot"))})
        if len(parts) < 2:
            return None
        line = str(g.get("line") or "none")
        return {**base, "section": sec, "line": line if line in LINES else "none", "broken": bool(g.get("broken")), "parts": parts[:5]}
    if kind == "collage":
        pieces = []
        for p in g.get("pieces") or []:
            if isinstance(p, dict) and _t(p.get("who"), 30) and _t(p.get("text"), 60):
                text, mark = _t(p.get("text"), 60), _t(p.get("mark"), 18)
                pieces.append({"who": _t(p.get("who"), 30), "date": _t(p.get("date"), 20), "text": text, "mark": mark if mark and mark in text else ""})
        return {**base, "pieces": pieces[:4]} if len(pieces) >= 2 else None
    return None


def texts(g: dict) -> list[str]:
    """The words a translation changes, in order (after title, subtitle, source)."""
    if g.get("kind") == "cross_section":
        return [str(p.get(k) or "") for p in g.get("parts") or [] for k in ("label", "display")]
    return [str(p.get(k) or "") for p in g.get("pieces") or [] for k in ("who", "date", "text", "mark")]


def put_texts(g: dict, it) -> None:
    keys, rows = (("label", "display"), g.get("parts") or []) if g.get("kind") == "cross_section" else (("who", "date", "text", "mark"), g.get("pieces") or [])
    for p in rows:
        for k in keys:
            new = next(it)
            p[k] = new if new or not p.get(k) else p[k]
        if "mark" in p and p["mark"] not in p["text"]:
            p["mark"] = ""


def _hdr(v: dict) -> str:
    return (f'<div class="xh"><div class="xt">{_e(v.get("title"))}</div>' + (f'<div class="xs">{_e(v.get("subtitle"))}</div>' if v.get("subtitle") else "") + "</div>")


def _src(v: dict) -> str:
    return f'<div class="xsrc">{_e(v.get("source"))}</div>' if v.get("source") else ""


HEAD_CSS = """
.xh { position: absolute; left: 4.5%; top: 5%; max-width: 74%; padding-left: calc(var(--u) * 24); border-left: calc(var(--u) * 10) solid #e63946; opacity: 0; z-index: 5; }
.xt { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 54); line-height: 1.15; color: #fff; text-shadow: 0 calc(var(--u) * 3) calc(var(--u) * 12) rgba(0,0,0,.7); }
.xs { font-size: calc(var(--u) * 28); color: #ffd23f; margin-top: calc(var(--u) * 6); font-weight: 700; text-shadow: 0 calc(var(--u) * 2) calc(var(--u) * 8) rgba(0,0,0,.8); }
.xsrc { position: absolute; left: 3.5%; bottom: 3%; font-size: calc(var(--u) * 20); color: rgba(225,232,244,.8); background: rgba(7,12,22,.72);
  padding: calc(var(--u) * 5) calc(var(--u) * 14); border-radius: calc(var(--u) * 6); z-index: 5; }"""


# ------------------------------------------------------------------ the ground and the sea, cut open
def _section(v: dict) -> str:
    sec, line = v.get("section") if v.get("section") in SECTIONS else "coast", str(v.get("line") or "none")
    prof, sea = PROFILE[sec], SEA[sec]
    ground = prof + " L1920 1080 L0 1080 Z"
    strata = "".join(f'<path class="st" d="{prof}" transform="translate(0 {dy})"/>' for dy in ((90, 190, 300, 420) if sec != "ground" else (150, 310, 470, 640)))
    water = ""
    if sea:
        wave = f"M-240 {sea} " + " ".join(f"q30 -9 60 0 t60 0" for _ in range(20))
        water = (f'<g class="water"><rect x="0" y="{sea}" width="1920" height="{1080 - sea}" fill="url(#xsea)"/>'
                 f'<path class="wave" d="{wave}"/></g>')
    run = RUN.get((sec, line)) or RUN[(sec, "")]
    if sec == "ground" and line in ("cable", "none"):
        run = RUN[("ground", "tunnel")]
    lines = ""
    if line != "none":
        lines = (f'<path class="run rg {line}" d="{run}" pathLength="100"/><path class="run rc {line}" d="{run}" pathLength="100"/>'
                 f'<path class="run rf" d="{run}" pathLength="100"/>')
    things = ""
    if sec == "coast":
        things = ('<g class="thing"><rect x="150" y="318" width="180" height="82" rx="3" fill="#c9d1da"/><rect x="150" y="318" width="180" height="12" fill="#98a3b0"/>'
                  '<rect x="172" y="346" width="26" height="16" fill="#33465e"/><rect x="214" y="346" width="26" height="16" fill="#33465e"/><rect x="282" y="350" width="28" height="50" fill="#55657a"/></g>'
                  + "".join(f'<path class="thing" d="M{x} 400 l0 -26 m-22 0 l22 -46 l22 46 z" fill="#2f5a48" stroke="#2f5a48" stroke-width="7"/>' for x in (50, 98, 382)))
    elif sec == "strait":
        things = "".join(f'<path class="thing" d="M{x} 380 l0 -26 m-22 0 l22 -46 l22 46 z" fill="#2f5a48" stroke="#2f5a48" stroke-width="7"/>' for x in (60, 270, 1650, 1840))
    brk = ""
    if v.get("broken") and line != "none":
        bx, by = {"coast": (1480, 832), "strait": (960, 850 if line == "tunnel" else 760), "ground": (960, 760 if line in ("pipe", "well") else 600)}[sec]
        brk = (f'<g class="brk" transform="translate({bx} {by})"><circle r="64" class="bh"/><circle r="34" class="bc"/><path d="M-17 -17 L17 17 M17 -17 L-17 17" class="bx"/></g>')
    leads, labels = [], []
    for k, p in enumerate(v.get("parts") or []):
        (ax, ay), (lx, ly) = ANCHORS[sec][p["at"]]
        wide = sum(z * (1.02 if ord(c) > 0x2E80 else 0.62) for s, z in ((p.get("label"), 44), (p.get("display"), 54)) for c in str(s or "")) + 48 + (16 if p.get("display") else 0)
        if sec != "ground":
            lx = max(40, min(1880 - wide, ax - wide / 2))
        ex, ey = max(lx + 16, min(lx + wide - 16, ax)), ly if ly > ay else ly + 72
        if sec == "ground":
            ex, ey = lx, ly + 45
        leads.append(f'<path class="ld k{k}{" hot" if p.get("hot") else ""}" d="M{ax} {ay} L{ex} {ey}" pathLength="100"/><circle class="pt k{k}{" hot" if p.get("hot") else ""}" cx="{ax}" cy="{ay}" r="11"/>')
        labels.append(f'<div class="lb k{k}{" hot" if p.get("hot") else ""}" style="left:{lx / 19.2:.2f}%;top:{ly / 10.8:.2f}%"><span>{_e(p.get("label"))}</span>'
                      + (f'<b>{_e(p.get("display"))}</b>' if p.get("display") else "") + "</div>")
    defs = ('<defs><linearGradient id="xsky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0b1830"/><stop offset=".5" stop-color="#29507c"/><stop offset="1" stop-color="#7fa3bd"/></linearGradient>'
            '<linearGradient id="xsea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2f86ad"/><stop offset=".45" stop-color="#124a73"/><stop offset="1" stop-color="#071f3c"/></linearGradient>'
            '<linearGradient id="xgr" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#b79f78"/><stop offset=".18" stop-color="#86694a"/><stop offset=".6" stop-color="#4a382b"/><stop offset="1" stop-color="#241b17"/></linearGradient></defs>')
    return (f'<div class="xcam"><svg class="xsv" viewBox="0 0 1920 1080" preserveAspectRatio="none">{defs}<rect width="1920" height="{(sea or 330) + 60}" fill="url(#xsky)"/>{water}'
            f'<g class="gr"><path d="{ground}" fill="url(#xgr)"/><clipPath id="xgc"><path d="{ground}"/></clipPath><g clip-path="url(#xgc)">{strata}</g><path class="edge" d="{prof}"/></g>{things}{lines}{brk}{"".join(leads)}</svg>'
            f'{"".join(labels)}</div><div class="xshade"></div>{_hdr(v)}{_src(v)}')


SECTION_CSS = HEAD_CSS + """
.xcam { position: absolute; inset: 0; background: #0b1830; transform-origin: 55% 62%; }
.xsv { position: absolute; inset: 0; width: 100%; height: 100%; }
.xshade { position: absolute; inset: 0; background: linear-gradient(180deg, rgba(4,9,18,.72) 0, rgba(4,9,18,0) 26%), radial-gradient(ellipse at 50% 55%, rgba(0,0,0,0) 55%, rgba(3,7,14,.6) 100%); }
.wave { fill: none; stroke: rgba(220,243,255,.75); stroke-width: 5; }
.st { fill: none; stroke: rgba(20,12,8,.35); stroke-width: 26; }
.edge { fill: none; stroke: #e6d3a8; stroke-width: 7; }
.run { fill: none; stroke-linecap: round; stroke-linejoin: round; }
.rg { stroke: rgba(255,210,63,.32); stroke-width: 34; }
.rc { stroke: #12161d; stroke-width: 17; }
.rc.pipe, .rc.well { stroke: #c3ccd6; stroke-width: 22; }
.rc.tunnel { stroke: #10151e; stroke-width: 46; } .rg.tunnel { stroke: #aeb8c4; stroke-width: 60; }
.rf { stroke: #ffd23f; stroke-width: 7; stroke-dasharray: 1.2 3.2; opacity: 0; }
.bh { fill: rgba(230,57,70,.35); } .bc { fill: #e63946; stroke: #fff; stroke-width: 5; } .bx { stroke: #fff; stroke-width: 9; stroke-linecap: round; fill: none; }
.brk { opacity: 0; }
.ld { fill: none; stroke: rgba(255,255,255,.9); stroke-width: 4; stroke-dasharray: 100 100; stroke-dashoffset: 100; } .ld.hot { stroke: #ff5a67; }
.pt { fill: #fff; stroke: #0a1424; stroke-width: 4; opacity: 0; } .pt.hot { fill: #e63946; stroke: #fff; }
.lb { position: absolute; display: flex; align-items: baseline; gap: calc(var(--u) * 16); padding: calc(var(--u) * 10) calc(var(--u) * 22); background: rgba(7,12,22,.92);
  border: calc(var(--u) * 2) solid rgba(255,255,255,.35); border-radius: calc(var(--u) * 10); white-space: nowrap; opacity: 0; font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 44); }
.lb b { color: #ffd23f; font-size: calc(var(--u) * 54); } .lb.hot { border-color: #ff4d5a; } .lb.hot span { color: #ffd23f; }"""

SECTION_JS = """
const N = q(".lb").length, broken = q(".brk").length > 0;
tl.fromTo(q(".xcam"), { scale: 1.12 }, { scale: 1, duration: 1.6, ease: "power2.out" }, t);
tl.to(q(".xcam"), { scale: 1.06, duration: 8, ease: "sine.inOut" }, t + 1.8);
tl.fromTo(q(".gr"), { y: 760 }, { y: 0, duration: 1.0, ease: "power3.out" }, t + 0.05);
tl.fromTo(q(".water"), { y: 640 }, { y: 0, duration: 1.1, ease: "power2.out" }, t + 0.3);
tl.fromTo(q(".wave"), { x: 0 }, { x: 240, duration: 10, ease: "none" }, t);
tl.fromTo(q(".thing"), { opacity: 0, y: -34 }, { opacity: 1, y: 0, duration: 0.45, ease: "back.out(1.8)", stagger: 0.08 }, t + 0.8);
tl.to(q(".xh"), { opacity: 1, duration: 0.5 }, t + 0.35);
q(".rg, .rc").forEach((p) => { p.style.strokeDasharray = "100 100"; tl.fromTo(p, { strokeDashoffset: 100 }, { strokeDashoffset: 0, duration: 1.7, ease: "power1.inOut" }, t + 1.2); });
tl.to(q(".rf"), { opacity: 0.95, duration: 0.4 }, t + 2.8);
tl.fromTo(q(".rf"), { strokeDashoffset: 0 }, { strokeDashoffset: -35.2, duration: 7.2, ease: "none" }, t + 2.8);
for (let n = 0; n < N; n++) {
  const at = t + 1.5 + n * Math.min(0.75, 3.6 / N);
  tl.fromTo(q(".pt.k" + n), { opacity: 0, attr: { r: 2 } }, { opacity: 1, attr: { r: 11 }, duration: 0.3, ease: "back.out(2)" }, at);
  tl.to(q(".ld.k" + n), { strokeDashoffset: 0, duration: 0.35, ease: "power2.out" }, at + 0.1);
  tl.fromTo(q(".lb.k" + n), { opacity: 0, y: 16 }, { opacity: 1, y: 0, duration: 0.35, ease: "power2.out" }, at + 0.3);
}
if (broken) {
  const at = t + 5.2;
  tl.to(q(".brk"), { opacity: 1, duration: 0.15 }, at);
  tl.fromTo(q(".bc, .bx"), { scale: 2.4 }, { scale: 1, duration: 0.35, ease: "power4.in" }, at);
  tl.fromTo(q(".bh"), { attr: { r: 30 }, opacity: 0.9 }, { attr: { r: 110 }, opacity: 0, duration: 1.1, repeat: 3, ease: "power1.out" }, at + 0.35);
  tl.to(q(".rf"), { opacity: 0, duration: 0.25 }, at);
}"""


# ------------------------------------------------------------------ the papers on the desk
PAPERS = {2: [(4, 26, 45), (51, 46, 45)], 3: [(3.5, 22, 45), (51.5, 27, 45), (25, 61, 50)], 4: [(3.5, 21, 45), (51.5, 24, 45), (4.5, 58, 45), (51, 61, 45)]}   # left, top, width (%)


def _collage(v: dict) -> str:
    pieces = (v.get("pieces") or [])[:4]
    slots = PAPERS[max(2, min(4, len(pieces)))]
    out = []
    for k, (p, (x, y, w)) in enumerate(zip(pieces, slots)):
        text, mark = _e(p.get("text")), _e(p.get("mark"))
        if mark and mark in text:
            ring = ('<svg class="rng" viewBox="0 0 200 80" preserveAspectRatio="none"><path '
                    'd="M22 46 C14 18 70 6 118 8 C170 10 194 26 190 44 C186 66 126 76 78 72 C34 69 10 56 16 36 C22 18 66 9 112 13"/></svg>')
            text = text.replace(mark, f'<span class="mk">{mark}{ring}</span>', 1)
        r = (-3.2, 2.4, -1.4, 2.0)[k]
        size = 60 if len(p.get("text") or "") <= 22 else 52 if len(p.get("text") or "") <= 36 else 44
        ja = ' lang="ja"' if any("\u3040" <= c <= "\u30ff" for c in p.get("text") or "") else ""   # (lines break between phrases)
        out.append(f'<div class="pp k{k}" style="left:{x}%;top:{y}%;width:{w}%;--r:{r}deg"><div class="tape"></div><div class="who"><span>{_e(p.get("who"))}</span><i>{_e(p.get("date"))}</i></div>'
                   f'<div class="ptx"{ja} style="--fs:{size}">{text}</div></div>')
    desk = " tex" if casegfx.texture("desk") else ""
    return f'<div class="cdesk{desk}"></div><div class="cw">{"".join(out)}</div><div class="cshade"></div>{_hdr(v)}{_src(v)}'


COLLAGE_CSS = HEAD_CSS + """
.cdesk { position: absolute; inset: 0; background: radial-gradient(ellipse at 50% 30%, #5b3a22 0%, #2a170b 70%, #140a04 100%); }
.cdesk.tex { background: url(assets/desk.jpg) center / cover no-repeat; filter: brightness(.72); }
.cshade { position: absolute; inset: 0; background: linear-gradient(180deg, rgba(6,4,3,.78) 0, rgba(6,4,3,0) 24%); }
.cw { position: absolute; inset: 0; }
.pp { position: absolute; box-sizing: border-box; padding: calc(var(--u) * 34) calc(var(--u) * 40) calc(var(--u) * 42); background: #f4eedf url(assets/paper.jpg) center / cover no-repeat; color: #1d1b18;
  box-shadow: 0 calc(var(--u) * 26) calc(var(--u) * 50) rgba(0,0,0,.6); transform: rotate(var(--r)); }
.tape { position: absolute; left: 50%; top: calc(var(--u) * -20); width: calc(var(--u) * 150); height: calc(var(--u) * 42); margin-left: calc(var(--u) * -75); background: rgba(255,236,160,.72); transform: rotate(-2deg); }
.who { display: flex; justify-content: space-between; align-items: baseline; gap: calc(var(--u) * 20); border-bottom: calc(var(--u) * 4) solid #1d1b18; padding-bottom: calc(var(--u) * 10); margin-bottom: calc(var(--u) * 20);
  font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 36); }
.who i { font-style: normal; font-size: calc(var(--u) * 32); color: #8a1f24; white-space: nowrap; }
.ptx { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * var(--fs)); line-height: 1.42; word-break: auto-phrase; }
.mk { position: relative; display: inline-block; white-space: nowrap; }
.rng { position: absolute; left: -9%; top: -14%; width: 118%; height: 128%; overflow: visible; }
.rng path { fill: none; stroke: #d6202c; stroke-width: 6; vector-effect: non-scaling-stroke; stroke-linecap: round; opacity: .9; }
.rng { clip-path: inset(-30% 130% -30% -30%); }"""

COLLAGE_JS = """
const ps = q(".pp"), n = ps.length, gap = Math.min(1.9, 5.2 / n);
tl.fromTo(q(".cdesk"), { opacity: 0 }, { opacity: 1, duration: 0.4 }, t);
tl.to(q(".xh"), { opacity: 1, duration: 0.5 }, t + 0.25);
tl.fromTo(q(".cw"), { scale: 1 }, { scale: 1.05, duration: 8.6, ease: "sine.inOut", transformOrigin: "50% 60%" }, t + 0.3);
ps.forEach((p, k) => {
  const at = t + 0.5 + k * gap, r = parseFloat(getComputedStyle(p).getPropertyValue("--r"));
  tl.fromTo(p, { opacity: 0, x: k % 2 ? 700 : -700, y: 260, rotation: r + (k % 2 ? 16 : -16), scale: 1.15 }, { opacity: 1, x: 0, y: 0, rotation: r, scale: 1, duration: 0.65, ease: "power3.out" }, at);
  const ring = p.querySelector(".rng");   // (drawn from left to right: a dash cannot follow a stroke that does not scale)
  if (ring) tl.fromTo(ring, { clipPath: "inset(-30% 130% -30% -30%)" }, { clipPath: "inset(-30% -30% -30% -30%)", duration: 0.6, ease: "power1.inOut" }, at + 0.95);
});"""

CSS = {"cross_section": SECTION_CSS, "collage": COLLAGE_CSS}
TWEENS = {"cross_section": SECTION_JS, "collage": COLLAGE_JS}


def markup(kind: str, v: dict) -> str:
    return _section(v) if kind == "cross_section" else _collage(v)


HELP = (
    "- `cross_section`: the ground or the sea cut open, where the story is about something under the surface (a cable "
    "or pipe leaving a coast, a tunnel or strait, a mine, a well, ground layers). `section`: coast | strait | ground; "
    "`line`: what runs through it (cable | pipe | tunnel | well | none); `broken`=true only when this scene says it was "
    "cut or damaged. `parts` (2-5): `at` - for coast: station, beach, surface, seabed, deep; for strait: left, right, "
    "surface, seabed, under; for ground: surface, upper, middle, lower, deep -, `label` its name, `display` a depth or "
    "size ONLY when the narration gives it, else '', `hot` the key one. It is a diagram, not to scale.\n"
    "- `collage`: papers laid on a desk, where a scene draws on 2-4 reports, announcements or articles. `pieces`: `who` "
    "(the source as the narration names it), `date`, `text` (its point in your own short words, at most 24 Japanese/"
    "Chinese characters or 9 words - a summary, never presented as a quotation), `mark` (the 1-3 key words of `text`, "
    "copied exactly, ringed with a marker).\n")
SCHEMA = {
    "section": {"type": "string", "enum": [*SECTIONS, ""]}, "line": {"type": "string", "enum": [*LINES, ""]}, "broken": {"type": "boolean"},
    "parts": {"type": "array", "items": {"type": "object", "properties": {
        "at": {"type": "string"}, "label": {"type": "string"}, "display": {"type": "string"}, "hot": {"type": "boolean"}},
        "required": ["at", "label", "display", "hot"], "additionalProperties": False}},
    "pieces": {"type": "array", "items": {"type": "object", "properties": {
        "who": {"type": "string"}, "date": {"type": "string"}, "text": {"type": "string"}, "mark": {"type": "string"}},
        "required": ["who", "date", "text", "mark"], "additionalProperties": False}},
}
