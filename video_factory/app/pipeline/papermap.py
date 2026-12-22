"""The paper look of the explainers' maps (channel setting `map_look`: "paper"). The owner, 2026-12-22, sent a Reel of one
paper map under a travelling camera: "kiểu Vox này cũng hay, áp dụng cho kênh tiếng Nhật thì tốt".

What makes it: ONE printed map (hatched land, ruled sea, water lines along the coast), black ink and ONE colour; the
place the story is about is inked in from below; names are typed on yellow strips, the title on a torn note, figures cut
out letter by letter; what matters gets a circle drawn by hand; the paper never lies quite still.

Only the clothes of geomap.py's map: its box, lanes, stops, flight and timing are used as they are. This module gives the
CSS laid over geomap.CSS, the elements added to a card, and the script that fills and moves them."""
from __future__ import annotations

from pathlib import Path

INK, PAPER, NOTE, SPOT = "#1b1a18", "#e9e5da", "#f6f2e7", "#eeb01f"
# faces for the title (a book face) and the hand-written words, the first that is on this machine; else the video's own
FACES = {"ja": {"book": ("yumindb.ttf", "BIZ-UDMinchoM.ttc"), "hand": ("UDDigiKyokashoN-B.ttc", "UDDigiKyokashoN-R.ttc")},
         "": {"book": ("georgiab.ttf", "timesbd.ttf"), "hand": ("segoeprb.ttf", "comicbd.ttf")}}

CSS = f"""
@font-face {{ font-family: VFBook; src: url(assets/fonts/book.ttf); }}
@font-face {{ font-family: VFHand; src: url(assets/fonts/hand.ttf); }}
.paper.stage {{ background: {PAPER} url(assets/paper.jpg) 50% 50% / cover; }}
.paper .relief, .paper .far, .paper .tint, .paper .vig, .paper .globe, .paper .rflow, .paper .ring, .paper .bar {{ display: none; }}
.paper .w {{ fill: none; stroke-linejoin: round; }}
.paper .wi {{ stroke: rgba(27,26,24,.5); }}
.paper .wp {{ stroke: {PAPER}; }}
.paper .landp {{ fill: {PAPER}; }}
.paper .gr {{ fill: none; stroke: rgba(27,26,24,.42); stroke-width: calc(var(--u) * 1.3); stroke-dasharray: calc(var(--u) * 12) calc(var(--u) * 9); }}
.paper .coast {{ stroke: {INK}; stroke-width: calc(var(--u) * 2.8); stroke-linejoin: round; filter: none; }}
.paper .border {{ stroke: rgba(27,26,24,.6); stroke-width: calc(var(--u) * 1.6); stroke-dasharray: calc(var(--u) * 9) calc(var(--u) * 6); }}
.paper .hotland {{ fill: {SPOT}; stroke: {INK}; stroke-width: calc(var(--u) * 3.4); }}
.paper .rglow {{ stroke: {PAPER}; stroke-width: calc(var(--u) * 13); filter: none; }}
.paper .rline {{ stroke: {INK}; stroke-width: calc(var(--u) * 5); }}
.paper .was {{ stroke: {INK}; }}
.paper .sig {{ fill: {SPOT}; stroke: {INK}; stroke-width: .35; }}
.paper .ship .hull {{ fill: #fffdf6; stroke: {INK}; stroke-width: 2.4; }}
.paper .ship .deck {{ fill: #77736a; }}
.paper .ship .pipe {{ stroke: {INK}; }}
.paper .ship .brdg {{ fill: {SPOT}; stroke: {INK}; }}
.paper .ship .wake {{ fill: rgba(27,26,24,.14); }}
.paper .stop {{ width: calc(var(--u) * 18); height: calc(var(--u) * 18); margin: calc(var(--u) * -9) 0 0 calc(var(--u) * -9); background: {INK}; border: calc(var(--u) * 3) solid {NOTE}; box-shadow: none; }}
.paper .stop.hot {{ background: {INK}; box-shadow: none; }}
.paper .circ {{ fill: none; stroke: {INK}; stroke-width: calc(var(--u) * 4.5); stroke-linecap: round; }}
.paper .old {{ background: {INK}; border: none; width: calc(var(--u) * 10); height: calc(var(--u) * 10); margin: calc(var(--u) * -5) 0 0 calc(var(--u) * -5); opacity: .6; }}
.paper .olbl {{ font-family: VFBook, serif; color: rgba(27,26,24,.75); text-shadow: 0 0 calc(var(--u) * 5) {PAPER}, 0 0 calc(var(--u) * 5) {PAPER}, 0 0 calc(var(--u) * 9) {PAPER}; letter-spacing: .1em; }}
.paper .lead {{ stroke: {INK}; }}
.paper .lead.hot {{ stroke: {INK}; }}
.paper .lbl {{ padding: calc(var(--u) * 5) calc(var(--u) * 14); background: {SPOT}; color: {INK}; border: none; border-radius: 0; font-family: VFBody, sans-serif; font-size: calc(var(--u) * 30);
  letter-spacing: .06em; box-shadow: 0 0 0 calc(var(--u) * 3) {NOTE}, 0 calc(var(--u) * 5) calc(var(--u) * 7) rgba(27,26,24,.35); }}
.paper .lbl.hot {{ background: {INK}; color: {SPOT}; }}
.paper .hdr {{ left: 3.6%; top: 4.2%; max-width: 60%; filter: drop-shadow(0 calc(var(--u) * 7) calc(var(--u) * 9) rgba(27,26,24,.34)); }}
.paper .tbox {{ position: relative; background: {NOTE} url(assets/paper.jpg) 20% 30% / 180%; border: none; padding: calc(var(--u) * 34) calc(var(--u) * 44) calc(var(--u) * 26) calc(var(--u) * 34); transform: rotate(-.6deg); }}
.paper .title {{ font-family: VFBook, serif; font-weight: 700; font-size: calc(var(--u) * 56); color: {INK}; line-height: 1.22; }}
.paper .title .c {{ opacity: 0; }}
.paper .sub {{ font-family: VFHand, VFBody, sans-serif; font-size: calc(var(--u) * 36); color: {INK}; margin-top: calc(var(--u) * 8); transform: rotate(-1.4deg); transform-origin: 0 50%; }}
.paper .sub span {{ background: linear-gradient(transparent 62%, rgba(238,176,31,.85) 62%, rgba(238,176,31,.85) 92%, transparent 92%); }}
.paper .fig {{ position: absolute; left: 0; top: calc(var(--u) * -6); background: {SPOT}; color: {INK}; font-size: calc(var(--u) * 21); font-weight: 700; padding: calc(var(--u) * 3) calc(var(--u) * 12); letter-spacing: .12em; }}
.paper .src {{ background: {NOTE}; color: rgba(27,26,24,.82); border-radius: 0; }}
.paper .note {{ background: none; box-shadow: none; padding: 0; display: flex; gap: calc(var(--u) * 3); font-size: calc(var(--u) * 58); filter: drop-shadow(0 calc(var(--u) * 5) calc(var(--u) * 5) rgba(27,26,24,.4)); }}
.paper .tile {{ display: inline-block; padding: calc(var(--u) * 2) calc(var(--u) * 9); line-height: 1.25; font-family: VFHead, sans-serif; }}
.paper .tile.b {{ font-family: VFBook, serif; }}
.paper .grain {{ position: absolute; inset: -4%; background: url(assets/paper.jpg) 50% 50% / cover; mix-blend-mode: multiply; opacity: .34; }}
"""


def defs(k: int, u: float) -> str:
    """The printed patterns: ruled sea, hatched land, the dots of the one colour."""
    return (f'<defs><pattern id="seap{k}" width="{64 * u:.2f}" height="{13 * u:.2f}" patternUnits="userSpaceOnUse">'
            f'<path d="M0 {6 * u:.2f} Q {16 * u:.2f} {3.4 * u:.2f} {32 * u:.2f} {6 * u:.2f} T {64 * u:.2f} {6 * u:.2f}" fill="none" stroke="{INK}" stroke-opacity=".34" stroke-width="{1.15 * u:.2f}"/></pattern>'
            f'<pattern id="landp{k}" width="{17 * u:.2f}" height="{17 * u:.2f}" patternUnits="userSpaceOnUse" patternTransform="rotate(-62)">'
            f'<path d="M0 {8 * u:.2f} H {17 * u:.2f}" stroke="{INK}" stroke-opacity=".26" stroke-width="{1.2 * u:.2f}"/></pattern>'
            f'<pattern id="dotp{k}" width="{7 * u:.2f}" height="{7 * u:.2f}" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<circle cx="{3.5 * u:.2f}" cy="{3.5 * u:.2f}" r="{1.5 * u:.2f}" fill="{INK}" fill-opacity=".34"/></pattern></defs>')


def under(k: int, u: float) -> str:
    """What lies under the coastline: the sea, three water lines along every shore, the land."""
    water = "".join(f'<path class="w wi" stroke-width="{a * u:.2f}"/><path class="w wp" stroke-width="{(a - 2.2) * u:.2f}"/>' for a in (54, 35, 18))
    return (defs(k, u) + f'<rect class="sea" fill="url(#seap{k})" x="-400%" y="-400%" width="900%" height="900%"/>{water}<path class="landp"/><path class="landh" fill="url(#landp{k})"/><path class="gr"/>')


# called by geomap's card(): `ready` as soon as the shapes are there, `play` where the timeline is built
SCRIPT = r"""
function paperReady(box, d, k, fpath, land, hotShape, U, W, H, B) {
  const q = (s) => box.querySelector(s), qa = (s) => box.querySelectorAll(s);
  // the land as filled ground: a speck of an island wound the wrong way round means "all the world but it" to d3 and
  // covered the whole sea with land
  if (!TOPO._ground) TOPO._ground = {type: "MultiPolygon", coordinates: land.features.flatMap(f => f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.coordinates)
    .filter(p => d3.geoArea({type: "Polygon", coordinates: p}) < 6)};
  const shape = fpath(TOPO._ground);
  qa(".w, .landp, .landh").forEach(p => p.setAttribute("d", shape));
  const span = B.lon1 - B.lon0, step = [1, 2, 5, 10, 15, 30].find(s => span / s <= 9) || 30;
  q(".gr").setAttribute("d", fpath(d3.geoGraticule().step([step, step]).extent([[-180, -85], [180, 85.1]])()));
  const dots = q(".hotdots"); dots.setAttribute("d", q(".hotland").getAttribute("d") || "");
  // the title typed letter by letter, the figure cut out of papers
  const ti = q(".title"); if (ti) ti.innerHTML = [...ti.textContent].map(c => `<span class="c">${c === " " ? "&nbsp;" : c}</span>`).join("");
  const sb = q(".sub"); if (sb) sb.innerHTML = `<span>${sb.innerHTML}</span>`;
  const nt = q(".note");
  if (nt) {
    const kinds = [["#1b1a18", "#eeb01f"], ["#f6f2e7", "#1b1a18"], ["#1b1a18", "#f6f2e7"], ["#eeb01f", "#1b1a18"], ["#f6f2e7", "#1b1a18"]];
    nt.innerHTML = [...d.note].map((c, i) => { const [bg, fg] = kinds[(i * 2 + d.note.length) % 5], r = ((i * 37) % 9 - 4) * 0.9, y = ((i * 53) % 7 - 3) * U;
      return c === " " ? `<span style="width:${10 * U}px"></span>` : `<span class="tile ${i % 3 === 1 ? "b" : ""}" style="background:${bg};color:${fg};transform:rotate(${r}deg) translateY(${y}px)">${c}</span>`; }).join("");
  }
}
// a circle drawn by hand round a place: not quite closed, not quite round
function paperCircle(box, x, y, r) {
  const pts = [];
  for (let i = 0; i <= 26; i++) { const a = -2.2 + i / 26 * 6.75, m = 1 + 0.05 * Math.sin(a * 2.3) - 0.012 * i / 4; pts.push([x + Math.cos(a) * r * 1.22 * m, y + Math.sin(a) * r * m]); }
  const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
  p.setAttribute("class", "circ"); 
  p.setAttribute("d", pts.slice(1, -1).reduce((o, a, i) => { const b = pts[i + 2]; return o + ` Q ${a[0]} ${a[1]} ${(a[0] + b[0]) / 2} ${(a[1] + b[1]) / 2}`; }, `M ${pts[0][0]} ${pts[0][1]}`));
  box.querySelector(".leads").append(p);
  const L = p.getTotalLength(); p.style.strokeDasharray = L + " " + L; return [p, L];
}
function paperHot(box, H) {   // the ground's colour, inked in from below: the clip's rectangle and its ends
  const r = box.querySelector(".hotclip rect"), W = H * 16 / 9; let b = {y: 0, height: H, x: 0, width: 0};
  try { b = box.querySelector(".hotland").getBBox(); } catch (e) {}
  // a country that fills the frame is only tinted: a wall of colour hid the map it stands on
  const seen = Math.max(0, Math.min(W, b.x + b.width) - Math.max(0, b.x)) * Math.max(0, Math.min(H, b.y + b.height) - Math.max(0, b.y));
  if (seen > 0.42 * W * H) box.querySelector(".hotland").style.fillOpacity = 0.42;
  const y0 = Math.max(-H, b.y - 6), y1 = Math.min(2 * H, b.y + b.height + 6);
  r.setAttribute("x", b.x - 10); r.setAttribute("width", b.width + 20); r.setAttribute("y", y0); r.setAttribute("height", y1 - y0);
  return [r, y0, y1];
}
"""


# ---------------------------------------------------------------------------------- the charts, cards and pictures
_NOTE = (f"background: {NOTE} url(assets/paper.jpg) 20% 30% / 180%; color: {INK}; "
         "box-shadow: 0 calc(var(--u) * 6) calc(var(--u) * 14) rgba(27,26,24,.34);")
_HATCH = (f"repeating-linear-gradient(-58deg, rgba(27,26,24,.62) 0, rgba(27,26,24,.62) calc(var(--u) * 2.2), {NOTE} calc(var(--u) * 2.2), {NOTE} calc(var(--u) * 11))")
_DOTS = f"radial-gradient(circle, rgba(27,26,24,.36) 24%, transparent 27%) 0 0 / calc(var(--u) * 8) calc(var(--u) * 8), {SPOT}"
_MARKER = "linear-gradient(transparent 58%, rgba(238,176,31,.88) 58%, rgba(238,176,31,.88) 92%, transparent 92%)"

CHART_CSS = f"""
@font-face {{ font-family: VFBook; src: url(assets/fonts/book.ttf); }}
@font-face {{ font-family: VFHand; src: url(assets/fonts/hand.ttf); }}
#root {{ color: {INK}; }}
/* the sheet: squared paper */
.stage, .tlbg, .cdesk, .cdesk.tex, .xcam {{ background: linear-gradient(rgba(27,26,24,.085) 1px, transparent 1px) 0 0 / 100% calc(var(--u) * 54), linear-gradient(90deg, rgba(27,26,24,.085) 1px, transparent 1px) 0 0 / calc(var(--u) * 54) 100%,
  {PAPER} url(assets/paper.jpg) 50% 50% / cover; filter: none; }}
/* the title on its note, a number on a yellow strip */
.dhdr, .chdr, .fhdr, .thdr, .shdr, .xh {{ left: 3.6%; right: auto; top: 4.2%; max-width: 72%; text-align: left; border: none; {_NOTE}
  padding: calc(var(--u) * 32) calc(var(--u) * 44) calc(var(--u) * 24) calc(var(--u) * 34); transform: rotate(-.6deg); z-index: 5; }}
.dtitle, .ctitle, .ftitle, .ttl, .xt, .shdr .stitle {{ font-family: VFBook, serif; font-weight: 700; font-size: calc(var(--u) * 54); line-height: 1.22; color: {INK}; text-shadow: none; }}
.dsub, .csub, .fsub, .xs {{ display: table; font-family: VFHand, VFBody, sans-serif; font-weight: 700; font-size: calc(var(--u) * 35); color: {INK}; background: {_MARKER}; text-shadow: none; margin-top: calc(var(--u) * 8); }}
.drule, .crule, .xshade, .cshade {{ display: none; }}
.fig {{ position: absolute; left: 0; top: calc(var(--u) * -6); background: {SPOT}; color: {INK}; font-size: calc(var(--u) * 21); font-weight: 700; padding: calc(var(--u) * 3) calc(var(--u) * 12); letter-spacing: .12em; }}
.msrc, .xsrc {{ background: {NOTE}; color: rgba(27,26,24,.82); padding: calc(var(--u) * 5) calc(var(--u) * 14); border-radius: 0; left: 3.6%; }}
/* one big figure, cut out digit by digit */
.sbnum {{ color: {INK}; text-shadow: none; gap: calc(var(--u) * 8); filter: drop-shadow(0 calc(var(--u) * 8) calc(var(--u) * 8) rgba(27,26,24,.36)); }}
.sbnum .dg, .sbnum .ch {{ padding: 0 .07em; margin: 0 .025em; background: {INK}; color: {NOTE}; transform: rotate(-2deg); }}
.sbnum .odo > :nth-child(3n+2) {{ background: {SPOT}; color: {INK}; transform: rotate(1.6deg) translateY(-2%); }}
.sbnum .odo > :nth-child(3n) {{ background: {NOTE}; color: {INK}; font-family: VFBook, serif; transform: rotate(-.8deg) translateY(2%); }}
.sbnum .aff {{ color: {INK}; background: none !important; transform: none !important; }}
.sbline {{ background: {SPOT}; height: calc(var(--u) * 14); transform-origin: 0 50%; border-radius: calc(var(--u) * 7); }}
.sblabel {{ font-family: VFBook, serif; color: {INK}; }}
/* before and after */
.bacard, .bacard.after {{ border: none; border-radius: 0; {_NOTE} transform: rotate(-.8deg); }}
.bacard.after {{ background: {SPOT}; }}
.balbl {{ color: {INK}; }} .baval, .bacard.after .baval {{ color: {INK}; font-family: VFBook, serif; }}
.strike {{ background: {INK}; }} .baarr {{ color: {INK}; }}
.babadge {{ background: {INK}; color: {SPOT}; border-radius: 0; box-shadow: none; }}
/* the ring */
.dnbox svg {{ filter: drop-shadow(0 calc(var(--u) * 5) calc(var(--u) * 6) rgba(27,26,24,.3)); }}
.dnval {{ color: {INK}; font-family: VFBook, serif; }} .dnlbl, .dnrow, .dnrow b {{ color: {INK}; }}
.dnrow i {{ border: calc(var(--u) * 2.5) solid {INK}; border-radius: 0; }}
/* so many in ten */
.ug i {{ background: {NOTE}; border: calc(var(--u) * 3) solid {INK}; border-radius: 0; }}
.ug i::after, .ug i::before {{ background: rgba(27,26,24,.55); }}
.ugval {{ color: {INK}; font-family: VFBook, serif; }} .uglbl {{ color: {INK}; }}
/* the line */
.lcline {{ stroke: {INK}; stroke-width: 5; }} .lcarea {{ fill: {SPOT}; opacity: .55; }} .lcaxis {{ background: {INK}; }}
.lcdot {{ background: {NOTE}; border-color: {INK}; }} .lcdot.hot {{ background: {SPOT}; }}
.lcx {{ color: {INK}; }}
.lcv {{ background: {NOTE}; color: {INK}; border: calc(var(--u) * 3) solid {INK}; border-radius: 0; }} .lcv.hot {{ background: {INK}; color: {SPOT}; border-color: {INK}; }}
/* the bars: hatched, the one that matters inked in the colour */
.clbl {{ color: {INK}; }} .ctrack {{ background: none; border-radius: 0; border-bottom: calc(var(--u) * 2) dashed rgba(27,26,24,.45); overflow: visible; height: calc(var(--u) * 54); }}
.cfill {{ box-sizing: border-box; border: calc(var(--u) * 3.4) solid {INK}; border-radius: 0; background: {_HATCH}; }}
.cfill.hot {{ background: {_DOTS}; box-shadow: none; }}
.cval {{ color: {INK}; font-family: VFBook, serif; }} .cval.hot {{ color: {INK}; background: {_MARKER}; }}
/* two sides */
.scard, .scard.warn {{ border: none; border-radius: 0; {_NOTE} transform: rotate(-.7deg); }}
.scard.warn {{ background: {SPOT}; transform: rotate(.7deg); }}
.shead, .scard.warn .shead {{ color: {INK}; }} .smet, .scard.warn .smet {{ color: {INK}; font-family: VFBook, serif; }}
.spt, .scard.warn .spt {{ color: {INK}; border-left-color: {INK}; }}
.sdiv, .sv2 .sdiv {{ background: {INK}; opacity: .5; }}
.sv1 .sbg.l {{ background: {_HATCH}; opacity: .22; }} .sv1 .sbg.r {{ background: {SPOT}; opacity: .5; }}
.sv1 .scard, .sv1 .scard.warn {{ {_NOTE} }}
.sv1 .svs {{ background: {INK}; color: {SPOT}; box-shadow: none; }}
/* the chain */
.fnode, .fnode.hot {{ border: none; border-radius: 0; {_NOTE} }} .fnode.hot {{ background: {SPOT}; }}
.fnum, .fnode.hot .fnum {{ color: {INK}; font-family: VFHand, sans-serif; }} .fstage, .fdet {{ color: {INK}; }} .fmet {{ color: {INK}; font-family: VFBook, serif; }} .farr {{ color: {INK}; }}
/* the years */
.axis {{ background: rgba(27,26,24,.3); }} .fill {{ background: {INK}; }}
.dot {{ background: {NOTE}; border-color: {INK}; }} .ev.now .dot {{ background: {SPOT}; border-color: {INK}; box-shadow: none; }}
.dt, .ev.now .dt {{ color: {INK}; font-family: VFBook, serif; }} .ev.now .dt {{ display: inline-block; background: {_MARKER}; }} .tt, .ev.now .tt {{ color: {INK}; }}
.cnum, .clab {{ color: {INK}; }}
/* the ground cut open */
.wave {{ stroke: rgba(27,26,24,.6); }} .st {{ stroke: rgba(27,26,24,.13); }} .edge {{ stroke: {INK}; }}
.rg {{ stroke: rgba(238,176,31,.55); }} .rc {{ stroke: {INK}; }} .rc.pipe, .rc.well {{ stroke: #77736a; }} .rf {{ stroke: {SPOT}; }}
.bh {{ fill: rgba(238,176,31,.5); }} .bc {{ fill: {INK}; stroke: {NOTE}; }}
.ld, .ld.hot {{ stroke: {INK}; }} .pt {{ fill: {NOTE}; stroke: {INK}; }} .pt.hot {{ fill: {SPOT}; stroke: {INK}; }}
.lb {{ background: {SPOT}; color: {INK}; border: calc(var(--u) * 3) solid {NOTE}; border-radius: 0; box-shadow: 0 calc(var(--u) * 5) calc(var(--u) * 8) rgba(27,26,24,.35); }} .lb b {{ color: {INK}; }}
.lb.hot {{ background: {INK}; border-color: {NOTE}; }} .lb.hot span, .lb.hot b {{ color: {SPOT}; }}
/* the papers */
.pp {{ box-shadow: 0 calc(var(--u) * 12) calc(var(--u) * 26) rgba(27,26,24,.4); }} .tape {{ background: rgba(238,176,31,.8); }}
.pp .who {{ font-family: VFBook, serif; }} .who i {{ color: {INK}; background: {_MARKER}; }} .rng path {{ stroke: {INK}; }}
/* the chapters */
.wr {{ background: {INK}; }} .wy {{ background: {SPOT}; }} .wtxt {{ color: {INK}; }} .wnum {{ -webkit-text-stroke-color: {INK}; }} .wtitle {{ font-family: VFBook, serif; }}
.sh-t, .sh-b {{ background: {PAPER} url(assets/paper.jpg) 50% 50% / cover; }} .sline {{ background: {INK}; }}
.slabel {{ color: {INK}; }} .sline ~ .stitle {{ color: {INK}; font-family: VFBook, serif; }}
.ag {{ background: {PAPER} url(assets/paper.jpg) 50% 50% / cover; border-right-color: {INK}; }} .aghead {{ color: {INK}; }}
.agi {{ color: rgba(27,26,24,.5); }} .agi b {{ background: rgba(27,26,24,.2); color: {INK}; border-radius: 0; }} .agi.done b {{ background: {INK}; color: {NOTE}; }}
.agi.now {{ color: {INK}; }} .agi.now b {{ background: {SPOT}; color: {INK}; }}
/* words over a picture */
.hook span {{ background: {NOTE}; color: {INK}; border-radius: 0; -webkit-text-stroke: 0; text-shadow: none; }} .hook span.hot {{ background: {SPOT}; color: {INK}; }}
.fbar, .tag .bar {{ background: {INK}; }} .fbox, .plate {{ background: {NOTE}; }} .ftxt, .plate .who {{ color: {INK}; }} .ftxt b {{ color: {INK}; background: {_MARKER}; }} .plate .line {{ background: {SPOT}; }}
"""
# the puppet host's side of the frame: the chart is a sheet pinned to a grey board
ROOM = f"""
#root {{ background: #b9b1a0 url(assets/paper.jpg) 50% 50% / cover !important; background-blend-mode: multiply !important; }}
#root::before, #root::after {{ background: {INK} !important; }}
.clip {{ border-radius: 0 !important; box-shadow: 0 0 0 calc(var(--u) * 5) {INK}, 0 calc(var(--u) * 26) calc(var(--u) * 50) rgba(27,26,24,.5) !important; }}"""

# colours written into the drawings themselves (motion.py, explgfx.py) -> this look's
_SWAP = {"opacity: 0.42": "opacity: 0.74", "#e63946": SPOT, "#4fd1c5": "#2b2a27", "#2b6cb0": "#7d786d", "#a0aec0": "#b5ae9e", "#805ad5": "#d8d1c0", "rgba(255,255,255,.1)": "rgba(27,26,24,.14)", "#ffd23f": INK,
         "#0b1830": "#efeadd", "#29507c": "#e9e4d6", "#7fa3bd": "#e3ddcd", "#2f86ad": "#d5d0c1", "#124a73": "#c4beae", "#071f3c": "#aca695",
         "#b79f78": "#f2ecdc", "#86694a": "#e2dac5", "#4a382b": "#cdc4ad", "#241b17": "#b3aa93",
         "#c9d1da": NOTE, "#98a3b0": INK, "#33465e": INK, "#55657a": SPOT, "#2f5a48": "#3b3a36"}


def rev() -> str:
    """What this look is drawn with: a still in it is drawn again when it changes."""
    import hashlib

    return hashlib.sha256((CSS + SCRIPT + CHART_CSS + ROOM + repr(sorted(_SWAP.items()))).encode()).hexdigest()[:12]


def recolour(html: str) -> str:
    import re

    return re.sub("|".join(re.escape(k) for k in _SWAP), lambda m: _SWAP[m[0]], html)


def headed(card: str, fig: str) -> str:
    """A card's markup with its number on the title's note."""
    import html
    import re

    return re.sub(r'(<div class="(?:dhdr|chdr|fhdr|thdr|shdr|xh)">)', lambda m: f'{m[1]}<div class="fig">{html.escape(fig)}</div>', card, count=1) if fig else card


FIG = {"ja": "図 {:02d}", "zh": "图 {:02d}", "ko": "그림 {:02d}", "de": "ABB. {:02d}", "pl": "RYS. {:02d}", "vi": "HÌNH {:02d}"}


def mark(scenes: list[dict], on: bool, lang: str) -> int:
    """Every map and chart of a video told to wear this look, numbered in the order they come (or told to take it off).
    Asked again wherever they are drawn: a graphic planned anew has lost it. Returns how many wear it."""
    n = 0
    for sc in scenes:
        g = sc.get("graphic")
        if not isinstance(g, dict):
            continue
        if on:
            n += 1
            g.update(look="paper", fig=FIG.get(lang, "FIG. {:02d}").format(n))
        else:
            g.pop("look", None)
            g.pop("fig", None)
    return n


def printed(src: Path, folder: Path) -> Path:
    """A picture as an old newspaper would print it: ink on this paper, so a drawn scene belongs to the same sheet as
    the maps. Kept beside the video (made again when the picture changes)."""
    from PIL import Image, ImageOps

    src = Path(src)
    out = Path(folder) / f"{src.stem}.jpg"
    if out.exists() and out.stat().st_mtime >= src.stat().st_mtime:
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    g = ImageOps.autocontrast(Image.open(src).convert("L"), cutoff=1)
    ImageOps.colorize(g, INK, NOTE, mid="#8d877a").save(out, quality=94)
    return out


def print_pictures(timeline: list[dict], folder: Path) -> int:
    n = 0
    for tl in timeline:
        if tl.get("graphic") or tl.get("clip"):
            continue
        for k in ("image", "image_b"):
            if tl.get(k) and Path(tl[k]).exists():
                tl[k] = str(printed(Path(tl[k]), folder)) if isinstance(tl[k], str) else printed(Path(tl[k]), folder)
                n += 1
    return n


def texture(w: int, h: int, out: Path) -> None:
    """A sheet of printed paper: fibres, a few soft stains, two folds, a little darker toward the edges."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(7)
    a = np.zeros((h, w), np.float32)
    for size, amp in ((1, 3.2), (3, 3.0), (60, 2.6), (260, 3.0)):
        n = rng.normal(0, 1, (max(2, h // size), max(2, w // size))).astype(np.float32)
        im = Image.fromarray(n).resize((w, h), Image.BICUBIC)
        a += amp * np.asarray(im)
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    for c, along, other in ((0.34, x, w), (0.67, x, w), (0.5, y, h)):   # folds: a dark hair beside a light one
        t = along - c * other
        a += -7 * np.exp(-(t / 1.6) ** 2) + 5 * np.exp(-((t - 4) / 3.0) ** 2)
    r = np.sqrt(((x - w / 2) / (w / 2)) ** 2 + ((y - h / 2) / (h / 2)) ** 2)
    a -= 9 * np.clip(r - 0.75, 0, 1) ** 1.5
    base = np.array([233, 229, 218], np.float32)
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.clip(base + a[..., None] * np.array([1, 1, 1.08], np.float32), 0, 255).astype(np.uint8)).save(out, quality=90)


def dress(project: Path, w: int, h: int, lang: str) -> None:
    """The look's own files put into a map's project."""
    import shutil

    texture(w, h, project / "assets" / "paper.jpg")
    fonts = project / "assets" / "fonts"
    for name, files in (FACES.get(lang) or FACES[""]).items():
        src = next((p for f in files if (p := Path("C:/Windows/Fonts") / f).exists()), None)
        src = src or fonts / ("head.ttf" if name == "book" else "body.ttf")
        if src.exists():   # (of a .ttc collection the browser takes the first face)
            shutil.copyfile(src, fonts / f"{name}.ttf")
