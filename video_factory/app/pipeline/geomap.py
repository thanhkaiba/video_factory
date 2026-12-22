"""Exact animated maps for the explainer channels (map_route_full), owner 2026-12-19: "bản đồ thì dùng bản đồ
opensource", then "triển hết cho đẹp": D3-geo on Natural Earth's vectors (world-atlas, 10 m coastlines and borders),
the real sea lanes (searoute), the 10 m shaded relief underneath, drawn by HyperFrames (HTML + GSAP) frame by frame:

    0.0-1.4 s  a globe turns from afar and closes in on the region
    1.0-1.7 s  the globe gives way to the flat map of the region (relief, coastlines, borders)
    1.5-3.9 s  the route is drawn along the real sea lane, stop by stop, each named
    3.5-9.0 s  oil flows along it and small ships sail it; the chokepoint pulses; the camera pushes in slowly

The scene's still (the picture on the review page) is the last moment of the same drawing (stills: many in one render).
One map that grows (owner, 2026-12-22): only a video's first map opens from the globe; each later one starts on the view
the last map ended with and the camera flies to its own region, the places already named still on it (continue_maps).
Nothing here may stop a video: motion.py falls back to its own map when this cannot draw.
"""
from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

from . import motion, papermap

FRAMES = 270   # 9 s at motion.FPS
JS = ("gsap/dist/gsap.min.js", "d3-array/dist/d3-array.min.js", "d3-geo/dist/d3-geo.min.js",
      "topojson-client/dist/topojson-client.min.js")
TOPO = {"countries-10m.json": "world-atlas/countries-10m.json", "countries-50m.json": "world-atlas/countries-50m.json"}
RELIEF_TIF = "NE1_HR_LC_SR_W.tif"   # Natural Earth I, 10 m, shaded relief (21600 x 10800)
TILE_DEG = 10


def _mods() -> Path:
    return motion.root() / "node_modules"


def geo_dir() -> Path:
    return motion.root() / "geo"


def ready() -> bool:
    return motion.ready() and all((_mods() / f).exists() for f in (*JS, *TOPO.values()))


# ---------------------------------------------------------------------------------------------- the route
def _unwrap(coords: list[list[float]]) -> list[list[float]]:
    out: list[list[float]] = []
    for lon, lat in coords:
        if out:
            while lon - out[-1][0] > 180:
                lon -= 360
            while lon - out[-1][0] < -180:
                lon += 360
        out.append([lon, lat])
    return out


def sea_leg(a: dict, b: dict) -> list[list[float]]:
    """[lon, lat] along the real sea lanes from a to b (searoute, Eurostat's maritime network); a straight leg where it
    cannot find one. Starts and ends at the stops themselves."""
    pa, pb = [float(a["lon"]), float(a["lat"])], [float(b["lon"]), float(b["lat"])]
    try:
        import searoute as sr

        got = [[float(x), float(y)] for x, y in sr.searoute(pa, pb).geometry["coordinates"]]
        if len(got) >= 2:
            # the network's lanes begin and end at its own nodes, past the stops at times: the line cut at the lane
            # points nearest each stop, so it never runs on beyond a stop and comes back
            def seg(p, k):   # p's distance to the lane's piece k..k+1
                (x1, y1), (x2, y2) = got[k], got[k + 1]
                dx, dy = x2 - x1, y2 - y1
                t = max(0.0, min(1.0, ((p[0] - x1) * dx + (p[1] - y1) * dy) / ((dx * dx + dy * dy) or 1e-12)))
                return (x1 + t * dx - p[0]) ** 2 + (y1 + t * dy - p[1]) ** 2

            a_k = min(range(len(got) - 1), key=lambda k: seg(pa, k))   # the lane from the piece nearest the start...
            b_k = min(range(a_k, len(got) - 1), key=lambda k: seg(pb, k))   # ...to the piece nearest the end
            return _unwrap([pa, *got[a_k + 1:b_k + 1], pb])
    except Exception:  # noqa: BLE001 - a straight leg
        pass
    return _unwrap([pa, pb])


def _toward(name: str) -> bool:
    n = (name or "").strip().lower()
    return n.endswith(("へ", "方面", "向け")) or n.startswith(("to ", "toward", "nach ", "vers ", "do ", "spre ", "towards"))


def legs_of(stops: list[dict], fan: bool | None = None) -> list[tuple[int, int]]:
    """Which stops the lanes join: one after the other, or (a flow that splits: "...へ", "to ...") a chain up to the
    last place the flow passes, then a branch from it to each destination."""
    dest = [i for i, s in enumerate(stops) if _toward(s.get("name", ""))]
    if fan is None:
        fan = len(dest) >= 2
    if not fan:
        return [(i, i + 1) for i in range(len(stops) - 1)]
    if not dest:   # no "...へ": the flow splits at the place the map is about (hot), or gathers into it when it comes first
        hub = next((i for i, s in enumerate(stops) if s.get("hot")), 0)
        if hub == 0:
            return [(k, 0) for k in range(1, len(stops))]
        return [(a, a + 1) for a in range(hub)] + [(hub, k) for k in range(hub + 1, len(stops))]
    chain = [i for i in range(len(stops)) if i not in dest] or [0]
    root = chain[-1]
    return [(a, b) for a, b in zip(chain, chain[1:])] + [(root, i) for i in range(len(stops)) if i not in chain]


def sea_route(stops: list[dict]) -> list[list[float]]:
    """The stops joined one after the other along the sea lanes, as one line."""
    coords: list[list[float]] = []
    for a, b in zip(stops, stops[1:]):
        seg = sea_leg(a, b)
        coords += seg if not coords else seg[1:]
    return _unwrap(coords)


def frame_box(stops: list[dict], route: list[list[float]], w: int, h: int) -> dict:
    """The region shown, in degrees around a central meridian (clon): lon0..lon1 relative to it, lat0..lat1, with room
    for the labels and the title, cut to the frame's shape (equirectangular: degrees are linear)."""
    # the route is one line, unwrapped along itself; each stop is the copy of it nearest the route (unwrapping the
    # stops after the route's end put them a world away: #138's five makers in California, Holland and Tokyo framed
    # 870 degrees wide, the map a small box at the bottom of the frame, 2026-12-20)
    pts = _unwrap(route) if route else []
    mid = sum(p[0] for p in pts) / len(pts) if pts else float(stops[0]["lon"])
    sp = []
    for s in stops:
        lon = float(s["lon"])
        lon += 360 * round((mid - lon) / 360)
        sp.append([lon, float(s["lat"])])
    pts = pts + sp
    if max(p[0] for p in pts) - min(p[0] for p in pts) > 290:
        # round the world: the stops are framed (the shortest arc that holds them all), the lanes run off the edges
        ring = sorted(((float(s["lon"]) % 360), float(s["lat"])) for s in stops)
        gaps = [((ring[(k + 1) % len(ring)][0] - ring[k][0]) % 360 or (360 if len(ring) == 1 else 0), k) for k in range(len(ring))]
        start = ring[(max(gaps)[1] + 1) % len(ring)][0]
        pts = [[start + ((lon - start) % 360), lat] for lon, lat in ring]
    lons, lats = [p[0] for p in pts], [p[1] for p in pts]
    clon = (min(lons) + max(lons)) / 2
    lo0, lo1 = min(lons) - clon, max(lons) - clon
    la0, la1 = min(lats), max(lats)
    sx, sy = max(lo1 - lo0, 4.0), max(la1 - la0, 2.5)
    lo0, lo1 = lo0 - sx * 0.2, lo1 + sx * 0.2
    la0, la1 = la0 - sy * 0.22, la1 + sy * 0.34   # (the title sits at the top)
    want = w / h
    span_x, span_y = lo1 - lo0, la1 - la0
    if span_x / span_y < want:
        extra = span_y * want - span_x
        lo0, lo1 = lo0 - extra / 2, lo1 + extra / 2
    else:
        extra = span_x / want - span_y
        la0, la1 = la0 - extra / 2, la1 + extra / 2
    if la1 - la0 > 168:   # more than the world is tall: the frame is the whole height, as wide as its shape allows
        cx = (lo0 + lo1) / 2
        la0, la1 = -84.0, 84.0
        lo0, lo1 = cx - 84 * want, cx + 84 * want
    if la1 > 84:
        la0, la1 = la0 - (la1 - 84), 84.0
    if la0 < -84:
        la1, la0 = la1 + (-84 - la0), -84.0
    clat = (la0 + la1) / 2
    return {"clon": clon, "clat": clat, "lon0": lo0, "lon1": lo1, "lat0": la0, "lat1": la1}


def screen_points(spec: dict, w: int, h: int) -> list[tuple[float, float, float]]:
    """Where a map's stops (weight 4) and lanes (weight 1) fall on the frame, as shares of it (x, y, weight): the
    puppet host stands in the bottom corner that hides the least (puppet.py)."""
    d = card_data(spec, w, h, log=lambda m: None)
    if not d:
        return []
    b = d["box"]
    sx, sy = (b["lon1"] - b["lon0"]) or 1.0, (b["lat1"] - b["lat0"]) or 1.0

    def at(lon: float, lat: float) -> tuple[float, float]:
        lon -= b["clon"]
        lon -= 360 * round((lon - (b["lon0"] + b["lon1"]) / 2) / 360)
        return (lon - b["lon0"]) / sx, (b["lat1"] - lat) / sy

    out = [(*at(s["lon"], s["lat"]), 4.0) for s in d["stops"]]
    for leg in d["legs"]:
        out += [(*at(lon, lat), 1.0) for lon, lat in leg]
    return out


# ---------------------------------------------------------------------------------------------- the relief
RELIEF_URL = "https://naciscdn.org/naturalearth/10m/raster/NE1_HR_LC_SR_W.zip"   # public domain, ~320 MB


def fetch_relief(log=print) -> bool:
    """The 10 m shaded relief, downloaded once (the 50 m one stands in until then)."""
    if (geo_dir() / RELIEF_TIF).exists() or (geo_dir() / "tiles10m" / "done").exists():
        return True
    import urllib.request
    import zipfile

    try:
        geo_dir().mkdir(parents=True, exist_ok=True)
        tmp = geo_dir() / "relief.zip"
        log("Tải bản đồ nền Natural Earth 10 m (khoảng 320 MB, một lần)...")
        req = urllib.request.Request(RELIEF_URL, headers={"User-Agent": "VideoFactory"})
        with urllib.request.urlopen(req, timeout=1800) as r, open(tmp, "wb") as o:
            shutil.copyfileobj(r, o, 1 << 20)
        with zipfile.ZipFile(tmp) as z:
            name = next(n for n in z.namelist() if n.lower().endswith(".tif"))
            with z.open(name) as src, open(geo_dir() / RELIEF_TIF, "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
        tmp.unlink(missing_ok=True)
        return True
    except Exception as e:  # noqa: BLE001
        log(f"Chưa tải được bản đồ nền 10 m: {str(e)[:160]}")
        return False


def _tiles(log=print) -> Path | None:
    """The 10 m relief cut once into 10-degree JPEG tiles (the whole picture is 0.7 GB in memory); the 50 m one
    (overlays.basemap) when the 10 m is not downloaded."""
    d = geo_dir() / "tiles10m"
    if (d / "done").exists():
        return d
    tif = geo_dir() / RELIEF_TIF
    if not tif.exists():
        return None
    try:
        from PIL import Image

        Image.MAX_IMAGE_PIXELS = None
        log("Bản đồ nền 10 m: cắt ô lần đầu (một lần)...")
        im = Image.open(tif).convert("RGB")
        ppd = im.width / 360
        d.mkdir(parents=True, exist_ok=True)
        for lat in range(90, -90, -TILE_DEG):
            for lon in range(-180, 180, TILE_DEG):
                x0, y0 = round((lon + 180) * ppd), round((90 - lat) * ppd)
                im.crop((x0, y0, x0 + round(TILE_DEG * ppd), y0 + round(TILE_DEG * ppd))).save(d / f"{lat}_{lon}.jpg", quality=90)
        (d / "done").write_text(str(ppd), encoding="utf-8")
        return d
    except Exception as e:  # noqa: BLE001
        log(f"Chưa cắt được bản đồ nền 10 m: {str(e)[:160]}")
        return None


def relief(box: dict, w: int, h: int, log=print):
    """The shaded relief of the box, w x h (None: the map draws without it)."""
    from PIL import Image

    lon_a, lon_b = box["clon"] + box["lon0"], box["clon"] + box["lon1"]
    lat_a, lat_b = box["lat0"], box["lat1"]
    d = _tiles(log)
    if d:
        Image.MAX_IMAGE_PIXELS = None
        ppd = float((d / "done").read_text(encoding="utf-8") or 60)
        ppd = ppd * min(1.0, 2.0 * w / max(1.0, (lon_b - lon_a) * ppd))   # (a wide region: no more pixels than it shows)
        t = round(TILE_DEG * ppd)
        lat_top, lon_left = math.ceil(lat_b / TILE_DEG) * TILE_DEG, math.floor(lon_a / TILE_DEG) * TILE_DEG
        lat_bot, lon_right = math.floor(lat_a / TILE_DEG) * TILE_DEG, math.ceil(lon_b / TILE_DEG) * TILE_DEG
        nx, ny = int((lon_right - lon_left) / TILE_DEG), int((lat_top - lat_bot) / TILE_DEG)
        canvas = Image.new("RGB", (nx * t, ny * t), (12, 22, 38))
        for j in range(ny):
            for i in range(nx):
                lat, lon = lat_top - j * TILE_DEG, lon_left + i * TILE_DEG
                wl = ((lon + 180) % 360) - 180
                f = d / f"{min(90, max(-80, lat))}_{wl}.jpg"
                if f.exists():
                    tile = Image.open(f)
                    canvas.paste(tile if tile.width == t else tile.resize((t, t), Image.LANCZOS), (i * t, j * t))
        x0, y0 = (lon_a - lon_left) * ppd, (lat_top - lat_b) * ppd
        crop = canvas.crop((round(x0), round(y0), round(x0 + (lon_b - lon_a) * ppd), round(y0 + (lat_b - lat_a) * ppd)))
        return crop.resize((w, h), Image.LANCZOS)
    from . import overlays

    f = overlays.basemap(log)
    if not f:
        return None
    if overlays._world["im"] is None:
        Image.MAX_IMAGE_PIXELS = None
        overlays._world["im"] = Image.open(f).convert("RGB")
    world = overlays._world["im"]
    ppd = world.width / 360
    wide = Image.new("RGB", (world.width * 2, world.height))
    wide.paste(world, (0, 0))
    wide.paste(world, (world.width, 0))
    x0 = ((lon_a + 180) % 360) * ppd
    crop = wide.crop((round(x0), round((90 - lat_b) * ppd), round(x0 + (lon_b - lon_a) * ppd), round((90 - lat_a) * ppd)))
    return crop.resize((w, h), Image.LANCZOS)


# ---------------------------------------------------------------------------------------------- the page
CSS = """
.stage { position: absolute; inset: 0; background: #07101d; overflow: hidden; }
.fly { position: absolute; inset: 0; transform-origin: 0 0; }
.far { position: absolute; filter: brightness(.62) saturate(.55) contrast(1.08); }
.places .rglow, .places .rline, .places .rflow { display: none; }
.sig { opacity: 0; fill: #fff3c4; stroke: rgba(255,210,63,.55); stroke-width: .5; }
.was { fill: none; stroke: #ff8b94; stroke-width: calc(var(--u) * 5); stroke-linecap: round; stroke-linejoin: round; }
.old { position: absolute; width: calc(var(--u) * 16); height: calc(var(--u) * 16); margin: calc(var(--u) * -8) 0 0 calc(var(--u) * -8); border-radius: 50%;
  background: rgba(255,226,140,.75); border: calc(var(--u) * 2.5) solid rgba(255,255,255,.85); box-sizing: border-box; }
.olbl { position: absolute; font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 24); color: rgba(255,255,255,.82); white-space: nowrap; opacity: 0;
  text-shadow: 0 0 calc(var(--u) * 6) #000, 0 0 calc(var(--u) * 12) #000; }
.cam { position: absolute; inset: 0; transform-origin: 50% 50%; opacity: 0; }
.relief { position: absolute; inset: 0; width: 100%; height: 100%; filter: brightness(.62) saturate(.55) contrast(1.08); }
.tint { position: absolute; inset: 0; background: linear-gradient(180deg, rgba(8,18,34,.42), rgba(6,12,24,.28)); }
.flat, .globe, .over { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
.coast { fill: none; stroke: rgba(140,205,255,.55); stroke-width: calc(var(--u) * 1.6); filter: url(#glow); }
.border { fill: none; stroke: rgba(255,255,255,.22); stroke-width: calc(var(--u) * 1); stroke-dasharray: calc(var(--u) * 4) calc(var(--u) * 3); }
.hotland { fill: rgba(230,57,70,.22); stroke: rgba(255,120,120,.75); stroke-width: calc(var(--u) * 1.8); opacity: 0; }
.leads { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
.lead { stroke: rgba(255,255,255,.7); stroke-width: calc(var(--u) * 2); opacity: 0; }
.lead.hot { stroke: #ff4d5a; }
.note { position: absolute; padding: calc(var(--u) * 8) calc(var(--u) * 20); border-radius: calc(var(--u) * 40); background: #ffd23f; color: #0a1424;
  font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 34); white-space: nowrap; transform: scale(0);
  box-shadow: 0 calc(var(--u) * 8) calc(var(--u) * 22) rgba(0,0,0,.5); }
.dg { display: inline-block; height: 1.12em; line-height: 1.12em; overflow: hidden; vertical-align: bottom; }
.strip { display: flex; flex-direction: column; }
.strip span { display: block; height: 1.12em; line-height: 1.12em; text-align: center; }
.odo { display: inline-flex; align-items: flex-end; white-space: nowrap; line-height: 1.12em; }
.odo .ch { display: inline-block; height: 1.12em; line-height: 1.12em; }
.rglow { fill: none; stroke: rgba(255,210,63,.45); stroke-width: calc(var(--u) * 16); stroke-linecap: round; stroke-linejoin: round; filter: url(#blur); }
.rline { fill: none; stroke: #ff4d5a; stroke-width: calc(var(--u) * 6); stroke-linecap: round; stroke-linejoin: round; }
.rflow { fill: none; stroke: #ffe08a; stroke-width: calc(var(--u) * 3.2); stroke-linecap: round; opacity: 0; }
.ship { opacity: 0; }
.ship .hull { fill: #e8edf4; stroke: #0a1424; stroke-width: 1.4; }
.ship .deck { fill: #a5372d; }
.ship .pipe { fill: none; stroke: #e8edf4; stroke-width: 1; opacity: .8; }
.ship .brdg { fill: #f8fafc; stroke: #0a1424; stroke-width: 1; }
.ship .wake { fill: url(#wakeg); }
.sphere { fill: url(#ocean); }
.gland { fill: #1d3049; stroke: rgba(150,200,255,.45); stroke-width: .6; }
.grat { fill: none; stroke: rgba(150,190,255,.12); stroke-width: .6; }
.atmo { fill: none; stroke: rgba(110,180,255,.35); }
.stop { position: absolute; width: calc(var(--u) * 24); height: calc(var(--u) * 24); margin: calc(var(--u) * -12) 0 0 calc(var(--u) * -12);
  border-radius: 50%; background: #ffd23f; border: calc(var(--u) * 4) solid #fff; box-shadow: 0 0 calc(var(--u) * 18) rgba(255,210,63,.85); transform: scale(0); }
.stop.hot { background: #e63946; box-shadow: 0 0 calc(var(--u) * 24) rgba(230,57,70,.95); }
.ring { position: absolute; width: calc(var(--u) * 28); height: calc(var(--u) * 28); margin: calc(var(--u) * -14) 0 0 calc(var(--u) * -14);
  border-radius: 50%; border: calc(var(--u) * 4) solid #ff4d5a; opacity: 0; }
.lbl { position: absolute; padding: calc(var(--u) * 6) calc(var(--u) * 16); background: rgba(7,12,22,.9); border: 1px solid rgba(255,255,255,.25);
  border-radius: calc(var(--u) * 8); font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 28); white-space: nowrap; opacity: 0; }
.lbl.hot { border-color: #ff4d5a; color: #ffd23f; }
.vig { position: absolute; inset: 0; background: radial-gradient(ellipse at 50% 52%, rgba(0,0,0,0) 45%, rgba(3,7,14,.78) 100%); pointer-events: none; }
.hdr { position: absolute; left: 4.5%; top: 4.5%; max-width: 64%; display: flex; align-items: stretch; opacity: 0; }
.bar { width: calc(var(--u) * 10); background: #e63946; }
.tbox { padding: calc(var(--u) * 14) calc(var(--u) * 26); background: rgba(7,12,22,.86); border: 1px solid rgba(255,255,255,.12); }
.title { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 46); line-height: 1.15; color: #fff; }
.sub { font-size: calc(var(--u) * 25); color: #ffd23f; margin-top: calc(var(--u) * 6); font-weight: 700; }
.src { position: absolute; left: 3.5%; bottom: 3%; font-size: calc(var(--u) * 20); color: rgba(215,225,240,.75); background: rgba(7,12,22,.72);
  padding: calc(var(--u) * 5) calc(var(--u) * 14); border-radius: calc(var(--u) * 6); }
"""

SCRIPT = r"""
const TOPO = {};
function topo(name) {
  if (!TOPO[name]) { const x = new XMLHttpRequest(); x.open("GET", "assets/" + name, false); x.send(); TOPO[name] = JSON.parse(x.responseText); }
  return TOPO[name];
}
function card(k, d, start, secs, still) {
  const box = document.getElementById("c" + k), q = (s) => box.querySelector(s), qa = (s) => box.querySelectorAll(s);
  const W = d.w, H = d.h, U = Math.min(W, H) / 1080, R = Math.PI / 180, B = d.box;
  const scale = W / ((B.lon1 - B.lon0) * R);
  const flat = d3.geoEquirectangular().rotate([-B.clon, 0]).scale(scale).translate([-scale * B.lon0 * R, scale * B.lat1 * R]);
  const c10 = topo("countries-10m.json");
  if (!TOPO._shapes) TOPO._shapes = {countries: topojson.feature(c10, c10.objects.countries), land: topojson.merge(c10, c10.objects.countries.geometries),
                                     borders: topojson.mesh(c10, c10.objects.countries, (a, b) => a !== b)};
  const {countries, land, borders} = TOPO._shapes;
  const fpath = d3.geoPath(flat);
  q(".coast").setAttribute("d", fpath(land));
  q(".border").setAttribute("d", fpath(borders));
  const hot = (d.hot_countries || []);
  q(".hotland").setAttribute("d", fpath({type: "FeatureCollection", features: countries.features.filter(f => hot.includes(f.properties.name))}));
  const PAPER = d.look === "paper";
  if (PAPER) paperReady(box, d, k, fpath, countries, hot, U, W, H, B);
  const NL = d.legs.length, lines = [], lens = [];
  d.legs.forEach((leg, j) => {
    const rd = fpath({type: "LineString", coordinates: leg}) || "";
    for (const p of qa(".l" + j)) p.setAttribute("d", rd);
    const rl = q(".rline.l" + j), L = rl.getTotalLength() || 1;
    lines.push(rl); lens.push(L);
    for (const p of qa(".rglow.l" + j + ", .rline.l" + j)) { p.style.strokeDasharray = L + " " + L; p.style.strokeDashoffset = still ? 0 : L; if (!still) p.style.opacity = 0; }
  });
  const fls = qa(".rflow"); fls.forEach(fl => fl.style.strokeDasharray = (14 * U) + " " + (34 * U));
  // the stops and their names, placed where they do not cover each other, the route's dots or the title
  // the title, and the subtitles' band at the bottom (#133, 2026-12-20: the subtitle hid オマーン湾's label)
  const taken = [[W * 0.03, H * 0.03, W * 0.66, H * 0.2], [W * 0.08, H * 0.8, W * 0.92, H]];
  // the camera pushes in to 1.07 about the centre: a label must stay inside the frame at the end of the push too
  // (ミナ・アル・ファハル ran off the right edge), so it is kept inside the box that grows to the frame's edge
  // (2026-12-21) the push leans toward the bottleneck (the first hot stop), not the middle of the frame
  const pts = d.stops.map(s => flat([s.lon, s.lat]));
  const PUSH = d.push, OX = W * d.lean[0], OY = H * d.lean[1];   // (reckoned in card_data: the next map starts from this view)
  q(".cam").style.transformOrigin = OX + "px " + OY + "px";
  const ZM = PUSH + 0.01, X0 = OX - (OX - 12 * U) / ZM, X1 = OX + (W - 12 * U - OX) / ZM,
        Y0 = OY - (OY - 12 * U) / ZM, Y1 = OY + (H - 12 * U - OY) / ZM;
  pts.forEach(([x, y]) => taken.push([x - 16 * U, y - 16 * U, x + 16 * U, y + 16 * U]));
  const over = (r) => taken.reduce((n, b) => n + Math.max(0, Math.min(r[2], b[2]) - Math.max(r[0], b[0])) * Math.max(0, Math.min(r[3], b[3]) - Math.max(r[1], b[1])), 0);
  d.stops.forEach((s, i) => {
    const [x, y] = pts[i];
    const dot = q(".stop.s" + i); dot.style.left = x + "px"; dot.style.top = y + "px";
    const ring = q(".ring.s" + i); if (ring) { ring.style.left = x + "px"; ring.style.top = y + "px"; }
    const lb = q(".lbl.s" + i);
    // its size measured when the page has laid it out (a card not on screen yet has none), else reckoned from the letters
    const cjk = /[　-鿿가-힯]/.test(s.name);
    const guess = s.name.length * 28 * U * (cjk ? 1.04 : 0.62) + 34 * U;
    const tw = Math.max(lb.offsetWidth || 0, guess), th = Math.max(lb.offsetHeight || 0, 46 * U);
    const tries = [[x - tw / 2, y + 22 * U], [x - tw / 2, y - 22 * U - th], [x + 22 * U, y - th / 2], [x - 22 * U - tw, y - th / 2],
                   [x + 18 * U, y + 18 * U], [x - tw - 18 * U, y - th - 18 * U], [x - tw / 2, y + 70 * U], [x - tw / 2, y - 70 * U - th]];
    // the first place that covers nothing; when every place covers something, the one that covers least (two stops
    // side by side: one label no longer hides the other whole)
    let at = null, best = 1e18;
    for (const t of tries.concat([[x - tw / 2, y + 120 * U], [x - tw / 2, y - 120 * U - th], [x + 60 * U, y + 50 * U], [x - tw - 60 * U, y + 50 * U]])) {
      const a = [Math.max(X0, Math.min(X1 - tw, t[0])), Math.max(Y0, Math.min(Y1 - th, t[1]))];
      const o = over([a[0], a[1], a[0] + tw, a[1] + th]);
      if (o === 0) { at = a; break; }
      if (o < best) { best = o; at = a; }
    }
    at = [Math.max(X0, Math.min(X1 - tw, at[0])), Math.max(Y0, Math.min(Y1 - th, at[1]))];
    taken.push([at[0], at[1], at[0] + tw, at[1] + th]);
    lb.style.left = at[0] + "px"; lb.style.top = at[1] + "px";
    // a label set away from its dot gets a line to it (a callout), so it is never read as another place's name
    const nx = Math.max(at[0], Math.min(at[0] + tw, x)), ny = Math.max(at[1], Math.min(at[1] + th, y));
    const ld = q(".lead.s" + i);
    if (ld && Math.hypot(nx - x, ny - y) > 34 * U) {
      const k = 14 * U / Math.hypot(nx - x, ny - y);
      ld.setAttribute("x1", x + (nx - x) * k); ld.setAttribute("y1", y + (ny - y) * k); ld.setAttribute("x2", nx); ld.setAttribute("y2", ny);
    } else if (ld) ld.remove();
  });
  const circles = PAPER ? d.stops.map((s, i) => s.hot ? paperCircle(box, pts[i][0], pts[i][1], 34 * U) : null) : [];
  // the places the earlier maps named, still there: a small dot, its name only where it covers nothing
  (d.past || []).forEach((s, i) => {
    const [x, y] = flat([s.lon, s.lat]), dot = q(".old.p" + i), lb = q(".olbl.p" + i);
    dot.style.left = x + "px"; dot.style.top = y + "px";
    const tw = Math.max(lb.offsetWidth || 0, s.name.length * 24 * U * (/[　-鿿가-힯]/.test(s.name) ? 1.04 : 0.62)), th = 34 * U;
    const at = [[x + 14 * U, y - th / 2], [x - tw - 14 * U, y - th / 2], [x - tw / 2, y + 12 * U], [x - tw / 2, y - 12 * U - th]]
      .find(a => a[0] > X0 && a[1] > Y0 && a[0] + tw < X1 && a[1] + th < Y1 && over([a[0], a[1], a[0] + tw, a[1] + th]) === 0);
    if (at) { lb.style.left = at[0] + "px"; lb.style.top = at[1] + "px"; taken.push([at[0], at[1], at[0] + tw, at[1] + th]); } else lb.remove();
  });
  // the route's note (a distance, the days at sea) at the middle of the longest lane, where it covers least
  const nt = q(".note");
  let longest = 0;
  lens.forEach((L, j) => { if (L > lens[longest]) longest = j; });
  if (nt && lines.length) {
    const mid = lines[longest].getPointAtLength(lens[longest] / 2);
    // (measured from the note itself: the odometer's strips hold every digit twice, its text is ten times longer)
    const cjk = /[　-鿿]/.test(d.note);
    const nw = Math.max(nt.offsetWidth || 0, 34 * U * (cjk ? 0.8 : 0.62) * d.note.length + 40 * U), nh = Math.max(nt.offsetHeight || 0, 56 * U);
    let at = null, best = 1e18;
    for (const t of [[mid.x - nw / 2, mid.y - nh - 26 * U], [mid.x - nw / 2, mid.y + 26 * U], [mid.x + 26 * U, mid.y - nh / 2], [mid.x - nw - 26 * U, mid.y - nh / 2],
                     [mid.x - nw / 2, mid.y - nh - 80 * U], [mid.x - nw / 2, mid.y + 80 * U]]) {
      const a = [Math.max(X0, Math.min(X1 - nw, t[0])), Math.max(Y0, Math.min(Y1 - nh, t[1]))];
      const o = over([a[0], a[1], a[0] + nw, a[1] + nh]);
      if (o < best) { best = o; at = a; }
      if (o === 0) break;
    }
    nt.style.left = at[0] + "px"; nt.style.top = at[1] + "px"; nt.style.transformOrigin = (mid.x - at[0]) + "px " + (mid.y - at[1]) + "px";
  }
  const ships = qa(".ship, .sig");
  function sail(t) {   // t: seconds since the ships set out
    ships.forEach((sh, j) => {
      const li = j % NL, rl = lines[li], L = lens[li], per = Math.ceil(ships.length / NL), nth = Math.floor(j / NL);
      // faster than it was (owner 2026-12-20), and in a short scene fast enough to cover a third of its lane
      const v = Math.max(140 * U, 0.35 * L / Math.max(1, secs - 4.6));
      const f = ((t * v / L + nth / per + li * 0.37) % 1 + 1) % 1, a = rl.getPointAtLength(f * L), b = rl.getPointAtLength(Math.min(L, f * L + 2));
      const ang = Math.atan2(b.y - a.y, b.x - a.x) * 180 / Math.PI;
      sh.setAttribute("transform", `translate(${a.x},${a.y}) rotate(${ang}) scale(${(sh.classList.contains("sig") ? 9 : SHIP_SIZE) * U})`);
      sh.style.opacity = f < 0.03 || f > 0.97 ? 0 : 1;
    });
  }
  if (still) {
    q(".cam").style.opacity = 1; q(".hdr").style.opacity = 1; if (q(".globe")) q(".globe").style.opacity = 0;
    qa(".stop").forEach(e => e.style.transform = "scale(1)"); qa(".lbl, .lead, .hotland").forEach(e => e.style.opacity = 1);
    if (nt) { nt.style.transform = "scale(1)"; nt.querySelectorAll(".strip").forEach(s => s.style.transform = "translateY(" + (-5 * +s.dataset.i) + "%)"); }
    qa(".ring").forEach(e => e.style.opacity = 0.5);
    if (PAPER) { paperHot(box, H); qa(".title .c").forEach(e => e.style.opacity = 1); }
    fls.forEach(fl => { fl.style.opacity = 0.9; fl.style.strokeDashoffset = 0; }); sail(2.3);
    return;
  }
  let EARLY = 1.1;
  if (d.from) {
    // from the last map's final view to this one's, in one flight (van Wijk's zoom: out a little, across, and in)
    const F = d.from, px = (lon) => (lon - B.lon0) / (B.lon1 - B.lon0) * W, py = (lat) => (B.lat1 - lat) / (B.lat1 - B.lat0) * H;
    const put = (e, b) => { if (e) { e.style.left = px(b.lon0) + "px"; e.style.top = py(b.lat1) + "px"; e.style.width = (px(b.lon1) - px(b.lon0)) + "px"; e.style.height = (py(b.lat0) - py(b.lat1)) + "px"; } };
    put(q(".far.wide"), F.wide); const ti = q(".tint"); ti.style.right = ti.style.bottom = "auto"; put(ti, F.wide); put(q(".far.last"), F.view);
    q(".was").setAttribute("d", F.legs.map(l => fpath({type: "LineString", coordinates: l}) || "").join(" "));
    const a = [(px(F.at.lon0) + px(F.at.lon1)) / 2, (py(F.at.lat0) + py(F.at.lat1)) / 2, px(F.at.lon1) - px(F.at.lon0)], b = [W / 2, H / 2, W];
    const dx = b[0] - a[0], dy = b[1] - a[1], d2 = dx * dx + dy * dy, d1 = Math.sqrt(d2), rho = 1.15, r2 = rho * rho;
    let S, view;
    if (d1 < 1) { S = Math.abs(Math.log(b[2] / a[2])) / rho; view = (e) => [a[0] + e * dx, a[1] + e * dy, a[2] * Math.pow(b[2] / a[2], e)]; }
    else {
      const b0 = (b[2] * b[2] - a[2] * a[2] + r2 * r2 * d2) / (2 * a[2] * r2 * d1), b1 = (b[2] * b[2] - a[2] * a[2] - r2 * r2 * d2) / (2 * b[2] * r2 * d1);
      const r0 = Math.log(Math.sqrt(b0 * b0 + 1) - b0), r1 = Math.log(Math.sqrt(b1 * b1 + 1) - b1);
      S = (r1 - r0) / rho;
      view = (e) => { const s = e * S, c0 = Math.cosh(r0), u = a[2] / (r2 * d1) * (c0 * Math.tanh(rho * s + r0) - Math.sinh(r0));
                      return [a[0] + u * dx, a[1] + u * dy, a[2] * c0 / Math.cosh(rho * s + r0)]; };
    }
    const dur = Math.max(0.5, Math.min(2.3, 0.5 + 0.75 * Math.abs(S))), fly = q(".fly"), e = {v: 0};
    const thin = (PAPER ? [[".coast", 2.8], [".border", 1.6], [".was", 5]] : [[".coast", 1.6], [".border", 1], [".was", 5]]).map(([c, n]) => [q(c), n]), dots = qa(".old");
    const go = () => {
      const [cx, cy, vw] = view(e.v), s = W / vw;
      fly.style.transform = `translate(${W / 2 - cx * s}px, ${H / 2 - cy * s}px) scale(${s})`;
      thin.forEach(([p, n]) => p.style.strokeWidth = (n * U / s) + "px");
      dots.forEach(p => p.style.transform = `scale(${1 / s})`);
    };
    go();
    tl.set(q(".cam"), {opacity: 1}, start);
    tl.to(e, {v: 1, duration: dur, ease: "power2.inOut", onUpdate: go}, start + 0.1);
    tl.fromTo(q(".was"), {opacity: 0.9}, {opacity: 0, duration: dur, ease: "power1.inOut"}, start + 0.1);
    tl.to(qa(".olbl"), {opacity: 1, duration: 0.4}, start + 0.1 + dur * 0.85);
    EARLY = Math.min(2.0, 2.6 - 0.1 - 0.85 * dur);
  } else if (PAPER) {   // the first map: the whole sheet, then down to the region
    const fly = q(".fly"), e = {s: 0.42};
    fly.style.transformOrigin = "50% 50%";
    const go = () => { fly.style.transform = `scale(${e.s})`; };
    go();
    tl.set(q(".cam"), {opacity: 1}, start);
    tl.to(e, {s: 1, duration: 1.7, ease: "power3.inOut", onUpdate: go}, start + 0.15);
  } else {
  // the globe
  const g50 = topo("countries-50m.json"), gland = topojson.feature(g50, g50.objects.countries);
  const grat = d3.geoGraticule10();
  const gs = q(".globe"), gsph = gs.querySelector(".sphere"), gl = gs.querySelector(".gland"), gg = gs.querySelector(".grat"), ga = gs.querySelector(".atmo");
  const clat = B.clat, clon = B.clon;
  const s0 = H * 0.42, s1 = scale / Math.max(0.35, Math.cos(clat * R)) * 0.92;
  const proxy = {g: 0};
  function globe() {
    const e = proxy.g, sc = s0 * Math.pow(s1 / s0, e);
    const pr = d3.geoOrthographic().rotate([-(clon + 70 * (1 - e)), -(clat - 18 * (1 - e)), 0]).scale(sc).translate([W / 2, H / 2]).clipAngle(90);
    const gp = d3.geoPath(pr);
    gsph.setAttribute("d", gp({type: "Sphere"})); gl.setAttribute("d", gp(gland)); gg.setAttribute("d", gp(grat));
    ga.setAttribute("d", gp({type: "Sphere"})); ga.style.strokeWidth = Math.max(2, 22 * U * (1 - e));
  }
  globe();
  // (owner, 2026-12-21: livelier explainers) the globe lands in 1.4 s, not 2.5: a dark sea with nothing on it was 2-3 s
  // of every map in JP #138. All that follows starts EARLY seconds sooner.
  tl.to(proxy, {g: 1, duration: 2.5 - EARLY, ease: "power2.inOut", onUpdate: globe}, start);
  tl.to(gs, {opacity: 0, duration: 0.7, ease: "power1.in"}, start + 2.1 - EARLY);
  tl.to(q(".cam"), {opacity: 1, duration: 0.7, ease: "power1.out"}, start + 2.1 - EARLY);
  }
  tl.fromTo(q(".cam"), {scale: 1}, {scale: PUSH, duration: secs - 2.2 + EARLY, ease: "power1.inOut"}, start + 2.2 - EARLY);
  // the countries the story is about light up as the globe lands, and pulse once
  if (PAPER) {
    const [rc, y0, y1] = paperHot(box, H), hp = {y: y1};
    rc.setAttribute("y", y1);
    tl.set(q(".hotland"), {opacity: 1}, start);
    tl.to(hp, {y: y0, duration: 0.9, ease: "steps(11)", onUpdate: () => rc.setAttribute("y", hp.y)}, start + 2.5 - EARLY);
    const cs = qa(".title .c");
    tl.set(cs, {opacity: 1, stagger: Math.min(0.06, 1.1 / Math.max(1, cs.length))}, start + 0.6);
    if (q(".sub")) tl.fromTo(q(".sub"), {opacity: 0}, {opacity: 1, duration: 0.25}, start + 1.8);
    // the paper is never quite still: a new lie of the grain five times a second
    for (let i = 0; i * 0.2 < secs; i++) tl.set(q(".grain"), {x: ((i * 37) % 23 - 11) * U, y: ((i * 53) % 19 - 9) * U}, start + i * 0.2);
  } else {
  tl.to(q(".hotland"), {opacity: 1, duration: 0.6, ease: "power1.out"}, start + 2.5 - EARLY);
  tl.to(q(".hotland"), {opacity: 0.55, duration: 0.5, ease: "sine.inOut", yoyo: true, repeat: 3}, start + 3.1 - EARLY);
  }
  tl.to(q(".hdr"), {opacity: 1, duration: 0.5}, start + 0.35);
  // the lanes drawn in the order they come (a branch with its siblings), each stop when its lane reaches it
  const order = d.lane_at, span = 2.4, steps = Math.max(1, Math.max(...order) + 1), each = span / steps;
  const shown = {};
  d.legs.forEach((leg, j) => {
    const t0 = start + 2.6 - EARLY + order[j] * each;
    // (hidden till then: a dash not begun still shows its round end, a red ball when the camera is close)
    qa(".rglow.l" + j + ", .rline.l" + j).forEach(p => tl.set(p, {opacity: 1}, t0));
    qa(".rglow.l" + j + ", .rline.l" + j).forEach(p => tl.to(p, {strokeDashoffset: 0, duration: each, ease: "power1.inOut"}, t0));
    const [a, b] = d.leg_stops[j];
    if (!(a in shown)) shown[a] = t0;
    shown[b] = Math.min(shown[b] ?? 1e9, t0 + each);
  });
  d.stops.forEach((s, i) => {
    const at = shown[i] ?? (start + 2.6 - EARLY);
    tl.to(q(".stop.s" + i), {scale: 1, duration: 0.35, ease: "back.out(2)"}, at);
    tl.to(qa(".lbl.s" + i + ", .lead.s" + i), {opacity: 1, duration: 0.35}, at + 0.1);
    if (circles[i]) { circles[i][0].style.strokeDashoffset = circles[i][1]; tl.to(circles[i][0], {strokeDashoffset: 0, duration: 0.55, ease: "power1.inOut"}, at + 0.35); }
    const ring = PAPER ? null : q(".ring.s" + i);
    if (ring) tl.fromTo(ring, {scale: 0.6, opacity: 0.9}, {scale: 3, opacity: 0, duration: 1.1, immediateRender: false, repeat: Math.ceil((secs - (at - start)) / 1.1), ease: "power1.out"}, at);
  });
  if (nt) {
    const t1 = start + 2.6 - EARLY + span + 0.15;
    if (PAPER) { tl.set(nt, {scale: 1}, t1); tl.from(nt.querySelectorAll(".tile"), {opacity: 0, scale: 1.5, duration: 0.16, stagger: 0.07}, t1); }
    else tl.to(nt, {scale: 1, duration: 0.5, ease: "back.out(2.4)"}, t1);
    nt.querySelectorAll(".strip").forEach((s, n, all) => tl.fromTo(s, {yPercent: 0}, {yPercent: -5 * +s.dataset.i, duration: 1.2 + 0.1 * (all.length - n), ease: "power1.out"}, t1 + 0.1));
  }
  fls.forEach(fl => {
    tl.to(fl, {opacity: 0.9, duration: 0.4}, start + 4.8 - EARLY);
    tl.fromTo(fl, {strokeDashoffset: 0}, {strokeDashoffset: -48 * U * 6, duration: secs - 4.8 + EARLY, ease: "none"}, start + 4.8 - EARLY);
  });
  const sp = {t: 0};
  tl.to(sp, {t: secs - 4.6 + EARLY, duration: secs - 4.6 + EARLY, ease: "none", onUpdate: () => sail(sp.t)}, start + 4.6 - EARLY);
}
"""


def _card_html(k: int, d: dict, u: float = 1.0) -> str:
    paper = d.get("look") == "paper"
    stops = d["stops"]
    leads = "".join(f'<line class="lead s{i}{" hot" if s.get("hot") else ""}"/>' for i, s in enumerate(stops))
    note = f'<div class="note">{motion._odo(d["note"])}</div>' if d.get("note") else ""
    dots = "".join(f'<div class="stop s{i}{" hot" if s.get("hot") else ""}"></div>' + (f'<div class="ring s{i}"></div>' if s.get("hot") else "")
                   + f'<div class="lbl s{i}{" hot" if s.get("hot") else ""}">{motion._esc(s.get("name", ""))}</div>' for i, s in enumerate(stops))
    fig = f'<div class="fig">{motion._esc(d["fig"])}</div>' if paper and d.get("fig") else ""
    hdr = (f'<div class="hdr"><div class="bar"></div><div class="tbox">{fig}<div class="title">{motion._esc(d.get("title", ""))}</div>'
           + (f'<div class="sub">{motion._esc(d.get("subtitle", ""))}</div>' if d.get("subtitle") else "") + "</div></div>") if d.get("title") else ""
    src = f'<div class="src">{motion._esc(d.get("source", ""))}</div>' if d.get("source") else ""
    defs = ('<defs><filter id="glow" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="2.2" result="b"/>'
            '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
            '<filter id="blur" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="6"/></filter>'
            '<linearGradient id="wakeg" x1="1" y1="0" x2="0" y2="0"><stop offset="0%" stop-color="#e6f1ff" stop-opacity=".55"/>'
            '<stop offset="100%" stop-color="#e6f1ff" stop-opacity="0"/></linearGradient>'
            '<radialGradient id="ocean" cx="45%" cy="40%" r="65%"><stop offset="0%" stop-color="#16345a"/><stop offset="100%" stop-color="#060f1e"/></radialGradient></defs>')
    carries = d.get("traffic") or "ships"   # what runs along the lanes: ships, pulses of light (a cable, a power line), nothing
    ships = {"ships": SHIP_SVG, "signal": '<circle class="sig" r="1"/>'}.get(carries, "") * max(3 if carries == "ships" else 6, len(d["legs"]))
    lanes = "".join(f'<path class="rglow l{j}"/>' for j in range(len(d["legs"]))) + "".join(f'<path class="rline l{j}"/>' for j in range(len(d["legs"]))) \
        + "".join(f'<path class="rflow l{j}"/>' for j in range(len(d["legs"])))
    fr = d.get("from")
    last = f'<img class="far last" src="assets/last_{k}.jpg" alt="">' if fr else ""
    near = bool(fr) and fr["view"]["lon1"] - fr["view"]["lon0"] < d["box"]["lon1"] - d["box"]["lon0"]   # (the finer relief on top)
    back = (f'<img class="far wide" src="assets/wide_{k}.jpg" alt="">' + ("" if near else last)) if fr else ""
    was = '<path class="was"/>' if fr else ""
    old = "".join(f'<div class="old p{i}"></div><div class="olbl p{i}">{motion._esc(s["name"])}</div>' for i, s in enumerate(d.get("past") or []))
    globe = "" if fr else f'<svg class="globe">{defs}<path class="atmo"/><path class="sphere"/><path class="grat"/><path class="gland"/></svg>'
    if paper:
        globe = ""
    base = papermap.under(k, u) if paper else ""
    grain = '<div class="grain"></div>' if paper else ""
    hotland = (f'<clipPath id="hot{k}" class="hotclip"><rect/></clipPath><g clip-path="url(#hot{k})"><path class="hotland"/><path class="hotdots" fill="url(#dotp{k})"/></g>' if paper else '<path class="hotland"/>')
    return (f'<div class="stage{" paper" if paper else ""}"><div class="fly"><div class="cam">' + back
            + f'<img class="relief" src="assets/relief_{k}.jpg" alt="">'
            + (last if near else "") + f'<div class="tint"></div><svg class="flat{" places" if carries == "none" else ""}">{defs}{base}{hotland}<path class="coast"/><path class="border"/>'
            f'{was}{lanes}{ships}</svg><svg class="leads">{leads}</svg>{old}{dots}{note}</div></div>{globe}'
            f'<div class="vig"></div>{grain}{hdr}{src}</div>')


# a tanker seen from above (owner 2026-12-20: the arrow-like marker was small and did not read as a ship): its wake, the
# hull with a pointed bow, the red deck with its pipe line, the bridge at the stern
SHIP_SVG = ('<g class="ship">'
            '<path class="wake" d="M -1.02 -0.17 L -3.1 -0.55 L -3.1 0.55 L -1.02 0.17 Z"/>'
            '<path class="hull" vector-effect="non-scaling-stroke" d="M -1 -0.3 L 0.55 -0.3 Q 0.98 -0.26 1.22 0 Q 0.98 0.26 0.55 0.3 L -1 0.3 Q -1.07 0 -1 -0.3 Z"/>'
            '<path class="deck" d="M -0.58 -0.19 L 0.52 -0.19 Q 0.84 -0.16 1.0 0 Q 0.84 0.16 0.52 0.19 L -0.58 0.19 Z"/>'
            '<path class="pipe" vector-effect="non-scaling-stroke" d="M -0.55 0 L 0.9 0"/>'
            '<rect class="brdg" vector-effect="non-scaling-stroke" x="-0.94" y="-0.24" width="0.32" height="0.48" rx="0.04"/>'
            '</g>')
SHIP_SIZE = 30   # half the ship's length in px at 1080 (it was 13)
MAX_FRAMES = 30 * 30   # a map scene longer than 30 s holds its last frame (the ships sail on until then)


def page(cards: list[dict], w: int, h: int, still: bool, frames: int = FRAMES) -> str:
    secs = (1 / motion.FPS) if still else frames / motion.FPS
    total = secs * len(cards)
    u = min(w, h) / 1080
    clips = "\n".join(f'<div id="c{k}" class="clip" data-start="{k * secs:.4f}" data-duration="{secs:.4f}" data-track-index="1" '
                      f'data-layout-allow-overflow data-layout-allow-overlap>{_card_html(k, d, u)}</div>' for k, d in enumerate(cards))
    data = json.dumps([{**d, "w": w, "h": h} for d in cards], ensure_ascii=False)
    scripts = "".join(f'<script src="assets/{Path(f).name}"></script>' for f in JS)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width={w}, height={h}">
{scripts}
<style>
@font-face {{ font-family: VFHead; src: url(assets/fonts/head.ttf); }}
@font-face {{ font-family: VFBody; src: url(assets/fonts/body.ttf); }}
html, body {{ margin: 0; background: #07101d; }}
#root {{ position: relative; width: {w}px; height: {h}px; overflow: hidden; --u: {u:.4f}px; font-family: VFBody, sans-serif; color: #fff; }}
.clip {{ position: absolute; inset: 0; }}
{CSS}
{papermap.CSS if any(d.get("look") == "paper" for d in cards) else ""}
</style></head>
<body>
<div id="root" data-composition-id="geomap" data-start="0" data-duration="{total:.4f}" data-width="{w}" data-height="{h}" data-fps="{motion.FPS}">
{clips}
</div>
<script>
window.__timelines = window.__timelines || {{}};
const tl = gsap.timeline({{ paused: true }});
const SHIP_SIZE = {SHIP_SIZE};
{papermap.SCRIPT if any(d.get("look") == "paper" for d in cards) else ""}
{SCRIPT}
const CARDS = {data};
CARDS.forEach((d, k) => card(k, d, k * {secs:.6f}, {secs:.6f}, {"true" if still else "false"}));
tl.set({{}}, {{}}, {total:.4f});
window.__timelines["geomap"] = tl;
</script>
</body></html>"""


def _beside(lon: float, near: float) -> float:
    return lon + 360 * round((near - lon) / 360)


def _flight(last: dict, box: dict) -> dict:
    """The last map's view told in this map's degrees (relative to its central meridian): `view` its whole box, `at`
    what the camera saw at its end, `wide` the relief to lay under the flight, `legs` its lanes."""
    lb = last["box"]
    off = _beside(lb["clon"], box["clon"]) - box["clon"]
    view = {"lon0": lb["lon0"] + off, "lon1": lb["lon1"] + off, "lat0": lb["lat0"], "lat1": lb["lat1"]}
    sx, sy, (ox, oy), z = view["lon1"] - view["lon0"], view["lat1"] - view["lat0"], last["lean"], last["push"]
    at = {"lon0": view["lon0"] + sx * ox * (1 - 1 / z), "lat1": view["lat1"] - sy * oy * (1 - 1 / z)}
    at["lon1"], at["lat0"] = at["lon0"] + sx / z, at["lat1"] - sy / z
    lo0, lo1 = min(view["lon0"], box["lon0"]), max(view["lon1"], box["lon1"])
    la0, la1 = min(view["lat0"], box["lat0"]), max(view["lat1"], box["lat1"])
    px, py = (lo1 - lo0) * 0.35, (la1 - la0) * 0.35   # (the flight pulls back a little on its way)
    wide = {"lon0": max(lo0 - px, -179.0), "lon1": min(lo1 + px, 179.0), "lat0": max(la0 - py, -88.0), "lat1": min(la1 + py, 88.0)}
    legs = [] if last.get("traffic") == "none" else [[[round(lon + 360 * round((lb["clon"] - lon) / 360) + (box["clon"] + off - lb["clon"]), 3), round(lat, 3)] for lon, lat in leg] for leg in last["legs"]]
    return {"view": view, "at": at, "wide": wide, "legs": legs}


TRAFFIC = ("ships", "signal", "none")
FLY_LON, FLY_ZOOM = 110.0, 90.0   # further round the world, or a bigger change of scale: the globe again


def continue_maps(timeline: list[dict], w: int, h: int) -> int:
    """One map that grows through the video: each map after the first is told the view the last one ended with and the
    places the earlier ones named (from_map, past in its graphic; the storyboard's own is left alone). A map inside a
    planned shot that shows another scene is never seen, so it is no step of the way. Returns how many fly."""
    from . import render

    hidden = {k for a, (b, show) in render.shots_of(timeline).items() for k in range(a, b + 1) if k != show}
    last, past, n = None, [], 0
    for i, tl in enumerate(timeline):
        g = tl.get("graphic")
        if i in hidden or not isinstance(g, dict) or g.get("kind") != "map_route_full":
            continue
        g = {k: v for k, v in g.items() if k not in ("from_map", "past")}
        d = card_data(g, w, h, log=lambda m: None)
        if not d:
            continue
        if last:
            a, b = last["box"], d["box"]
            ratio = (a["lon1"] - a["lon0"]) / max(1e-6, b["lon1"] - b["lon0"])
            if abs(_beside(a["clon"], b["clon"]) - b["clon"]) <= FLY_LON and 1 / FLY_ZOOM <= ratio <= FLY_ZOOM \
                    and max(a["lon1"] - a["lon0"], b["lon1"] - b["lon0"]) < 330:
                g["from_map"] = {k: last[k] for k in ("box", "lean", "push", "legs", "traffic")}
                n += 1
            if past:
                g["past"] = [dict(p) for p in past]
        tl["graphic"] = g
        last = d
        for s in d["stops"]:
            if s["name"] not in {p["name"] for p in past} and not _toward(s["name"]):
                past.append({"name": s["name"], "lat": s["lat"], "lon": s["lon"]})
    return n


def card_data(spec: dict, w: int, h: int, log=print) -> dict | None:
    """What one map needs: its stops, the sea lane, the box, the hot country."""
    stops = []
    for s in (spec or {}).get("stops") or []:
        try:
            lat, lon = float(s["lat"]), float(s["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        if -82 <= lat <= 82 and -180 <= lon <= 180:
            stops.append({"name": str(s.get("name") or "")[:32], "lat": lat, "lon": lon, "hot": bool(s.get("hot"))})
    if len(stops) < 2:
        return None
    pairs = legs_of(stops, spec.get("fan"))
    land = spec.get("land")   # a pipeline or a road: straight over land, not round by sea (True: every leg; a list: those legs)
    legs = [_unwrap([[float(stops[a]["lon"]), float(stops[a]["lat"])], [float(stops[b]["lon"]), float(stops[b]["lat"])]])
            if land is True or (isinstance(land, list) and j in land) else sea_leg(stops[a], stops[b]) for j, (a, b) in enumerate(pairs)]
    lane_at, reach = [], {pairs[0][0] if pairs else 0: 0}
    for a, b in pairs:   # a lane starts when its first stop is reached (branches from one place start together)
        lane_at.append(reach.get(a, 0))
        reach[b] = reach.get(a, 0) + 1
    box = frame_box(stops, [p for leg in legs for p in leg], w, h)
    for s in stops:   # (the stops on the route's side of the meridian)
        while s["lon"] - box["clon"] > 180:
            s["lon"] -= 360
        while s["lon"] - box["clon"] < -180:
            s["lon"] += 360
    # the camera's slow push leans toward the bottleneck (the first hot stop), else the middle
    hot = next((s for s in stops if s["hot"]), None)
    lean = [0.5, 0.5]
    if hot:
        lean = [min(0.7, max(0.3, (hot["lon"] - box["clon"] - box["lon0"]) / (box["lon1"] - box["lon0"]))),
                min(0.7, max(0.3, (box["lat1"] - hot["lat"]) / (box["lat1"] - box["lat0"])))]
    more: dict = {}
    if isinstance(spec.get("from_map"), dict):
        more["from"] = _flight(spec["from_map"], box)
    if spec.get("past"):
        def near(p: dict, s: dict) -> bool:
            return abs(p["lon"] - s["lon"]) < 0.02 * (box["lon1"] - box["lon0"]) and abs(p["lat"] - s["lat"]) < 0.02 * (box["lat1"] - box["lat0"])
        past: list[dict] = []
        for p in spec["past"]:
            p = {"name": str(p["name"])[:32], "lat": float(p["lat"]), "lon": _beside(float(p["lon"]), box["clon"])}
            if box["lon0"] < p["lon"] - box["clon"] < box["lon1"] and box["lat0"] < p["lat"] < box["lat1"] \
                    and not any(near(p, s) or p["name"] == s["name"] for s in stops + past):
                past.append(p)
        more["past"] = past[-8:]
    if spec.get("look") == "paper":
        more.update(look="paper", fig=str(spec.get("fig") or "")[:12])
    return {"push": 1.1 if hot else 1.07, "lean": lean, **more, "traffic": spec["traffic"] if spec.get("traffic") in TRAFFIC else "ships",
            "title": str(spec.get("title") or ""), "subtitle": str(spec.get("subtitle") or ""), "source": str(spec.get("source") or ""),
            "stops": stops, "legs": legs, "leg_stops": pairs, "lane_at": lane_at, "box": box, "hot_countries": country_names(spec.get("hot_countries") or []),
            "note": " ".join(str(spec.get("note") or "").split())[:24]}


ALIASES = {"usa": "United States of America", "us": "United States of America", "united states": "United States of America",
           "america": "United States of America", "uk": "United Kingdom", "britain": "United Kingdom", "great britain": "United Kingdom",
           "south korea": "South Korea", "korea": "South Korea", "north korea": "North Korea", "russia": "Russia",
           "czech republic": "Czechia", "uae": "United Arab Emirates", "drc": "Dem. Rep. Congo", "congo": "Congo",
           "ivory coast": "Côte d'Ivoire", "bosnia": "Bosnia and Herz.", "holland": "Netherlands", "the netherlands": "Netherlands"}


def country_names(names: list) -> list[str]:
    """The countries to light up, as the map file names them (world-atlas: 'United States of America', 'Dem. Rep.
    Congo'): the director's plain English names matched without case, through a few common aliases; unknown ones dropped."""
    known: dict[str, str] = {}
    try:
        topo = json.loads((_mods() / TOPO["countries-10m.json"]).read_text(encoding="utf-8"))
        for g in topo["objects"]["countries"]["geometries"]:
            nm = str((g.get("properties") or {}).get("name") or "")
            if nm:
                known[nm.lower()] = nm
    except (OSError, ValueError, KeyError):
        return [str(x) for x in names][:4]   # (no map file here: the page matches them itself)
    out = []
    for x in names:
        k = " ".join(str(x or "").split()).lower()
        nm = known.get(k) or known.get(ALIASES.get(k, "").lower())
        if nm and nm not in out:
            out.append(nm)
    return out[:4]


def _project(work: Path, lang: str) -> Path:
    p = motion._project(work, "geomap", lang)
    for f in (*JS, *TOPO.values()):
        shutil.copyfile(_mods() / f, p / "assets" / Path(f).name)
    return p


def _render(specs: list[dict], work: Path, w: int, h: int, lang: str, still: bool, log=print, frames: int = FRAMES) -> tuple[Path | None, list[int]]:
    """One HyperFrames render of these maps. Returns the frames folder and which specs came in (in order)."""
    if not ready():
        return None, []
    cards, keep = [], []
    for i, spec in enumerate(specs):
        d = card_data(spec, w, h, log)
        if d:
            cards.append(d)
            keep.append(i)
    if not cards:
        return None, []
    html = page(cards, w, h, still, frames) + f"<!-- {lang} -->"
    proj = work / "geomap"
    n = (1 if still else frames) * len(cards)
    try:   # drawn before (a render resumed): its frames are used again
        if (proj / "index.html").read_text(encoding="utf-8") == html and len(list((proj / "frames").glob("frame_*.png"))) >= n:
            return proj / "frames", keep
    except OSError:
        pass
    proj = _project(work, lang)
    from PIL import Image

    if any(d.get("look") == "paper" for d in cards):
        papermap.dress(proj, w, h, lang)
    for k, d in enumerate(cards):
        if d.get("look") == "paper":   # (printed lines only: no relief is cut for it)
            for name in ("relief", "last", "wide"):
                Image.new("RGB", (8, 8), (233, 229, 218)).save(proj / "assets" / f"{name}_{k}.jpg")
            continue
        im = relief(d["box"], w, h, log)
        (im if im is not None else Image.new("RGB", (w, h), (12, 22, 38))).save(proj / "assets" / f"relief_{k}.jpg", quality=92)
        for name, key in (("last", "view"), ("wide", "wide")) if d.get("from") else ():
            b = {**d["from"][key], "clon": d["box"]["clon"]}
            ratio = (b["lat1"] - b["lat0"]) / max(1e-6, b["lon1"] - b["lon0"])
            iw = w if name == "last" else round(w * 1.5)
            im = relief(b, iw, max(2, round(iw * ratio)), log)
            (im if im is not None else Image.new("RGB", (64, 36), (12, 22, 38))).save(proj / "assets" / f"{name}_{k}.jpg", quality=90)
    (proj / "index.html").write_text(html, encoding="utf-8")
    return motion._run(proj, n, log, timeout=180 + (8 * len(cards) if still else int(n * 1.6))), keep   # (~1 s a frame on the 1660)


def _frames(fdir: Path) -> list[Path]:
    return sorted(fdir.glob("frame_*.png"))


STILLS_PER_RENDER = 20


def _blank(f: Path) -> bool:
    from PIL import Image, ImageStat

    return ImageStat.Stat(Image.open(f).convert("L")).mean[0] < 5


def stills(specs: list[dict], outs: list[Path], w: int, h: int, lang: str, work: Path, log=print) -> int:
    """The maps' last moment as the scenes' pictures, a few renders of up to 20. Returns how many were written.
    The renderer's parallel workers each take their first frame before the relief picture has loaded: that frame comes
    out black (#133, 2026-12-19: 5 of 94 maps, wherever a worker's share began). A black one is drawn again, alone."""
    from PIL import Image

    def render(idx: list[int], tag: str, pad: int = 1) -> list[int]:
        """Draws these maps (the first `pad` frames thrown away); returns those that came out black."""
        black = []
        for a in range(0, len(idx), STILLS_PER_RENDER):
            part = idx[a:a + STILLS_PER_RENDER]
            fdir, keep = _render([specs[i] for i in part[:1] * pad + part], work / f"{tag}{a // STILLS_PER_RENDER}", w, h, lang, True, log)
            if not fdir:
                continue
            got = _frames(fdir)
            for k, j in enumerate(keep):
                if j < pad or k >= len(got):
                    continue
                i = part[j - pad]
                if _blank(got[k]):
                    black.append(i)
                    continue
                outs[i].parent.mkdir(parents=True, exist_ok=True)
                Image.open(got[k]).convert("RGB").save(outs[i])
        return black

    left = render(list(range(len(specs))), "part")
    for r in range(3):
        if not left:
            break
        left = [b for i in left for b in render([i], f"again{r}_{i}_", pad=3)]   # (alone: the worker's first frames padded)
    if left:
        log(f"Bản đồ: {len(left)} bản đồ dựng ra khung đen, chưa dùng được.")
    return sum(1 for i in range(len(specs)) if i not in left and outs[i].exists())


def clip(spec: dict, work: Path, w: int, h: int, fps: int, frames: int, lang: str, out_mp4: Path, log=print) -> bool:
    """The animated map as the scene's clip, as long as the scene: its ships sail on to its end (owner 2026-12-20: a
    9-second drawing held on its last frame stopped them after a short run); past MAX_FRAMES it holds its last frame."""
    from .. import config
    from . import render as _render_mod

    want = max(FRAMES, min(MAX_FRAMES, math.ceil(frames / max(1, fps) * motion.FPS)))
    fdir, keep = _render([spec], work, w, h, lang, False, log, frames=want)
    if not fdir or not keep:
        return False
    got = _frames(fdir)
    pattern = str(fdir / (got[0].name.rsplit("_", 1)[0] + "_%0" + str(len(got[0].stem.rsplit("_", 1)[1])) + "d.png"))
    extra_s = max(0.0, frames / max(1, fps) - want / motion.FPS)
    vf = f"fps={fps},scale={w}:{h}:flags=lanczos" + (f",tpad=stop_mode=clone:stop_duration={extra_s + 0.5:.3f}" if extra_s > 0 else "") + ",format=yuv420p"
    _render_mod.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-framerate", str(motion.FPS), "-i", pattern, "-vf", vf,
                     "-frames:v", str(frames), *_render_mod._venc(16), "-an", str(out_mp4)])
    return out_mp4.exists() and out_mp4.stat().st_size > 0
