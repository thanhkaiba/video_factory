"""When and where, drawn over a history video's scenes: a label with the date and the place (top left) and a small
map with a pin (top right). One transparent picture per marked scene, laid over that scene's clip as it renders,
fading in and out. The map is cut from Natural Earth's world relief (public domain), fetched once (~50 MB).

Nothing here may stop a video: a label that cannot be drawn, or a map that could not be fetched, leaves the scene as
it was (a label without a map when only the map is missing).
"""

from __future__ import annotations

import io
import shutil
import threading
import urllib.request
import zipfile
from pathlib import Path

from .. import config

BASE_URL = "https://naciscdn.org/naturalearth/50m/raster/NE1_50M_SR_W.zip"
SPAN = 14.0  # degrees of longitude shown around the pin
_lock = threading.Lock()
_failed = {"at": 0.0}


def _base_file() -> Path:
    return config.TOOLS / "maps" / "world_relief_50m.jpg"


def basemap(log=print) -> Path | None:
    """The world relief picture, fetched the first time a map is wanted (None when it cannot be had now)."""
    import time

    f = _base_file()
    if f.exists():
        return f
    if time.time() - _failed["at"] < 3600:  # failed a moment ago: not again for every scene
        return None
    with _lock:
        if f.exists():
            return f
        try:
            from PIL import Image

            f.parent.mkdir(parents=True, exist_ok=True)
            log("Tải bản đồ nền thế giới (Natural Earth, một lần, khoảng 50 MB)...")
            tmp = f.with_suffix(".zip")
            req = urllib.request.Request(BASE_URL, headers={"User-Agent": "VideoFactory"})
            with urllib.request.urlopen(req, timeout=900) as r, open(tmp, "wb") as o:
                shutil.copyfileobj(r, o)
            with zipfile.ZipFile(tmp) as z:
                name = next(n for n in z.namelist() if n.lower().endswith((".tif", ".tiff")))
                Image.MAX_IMAGE_PIXELS = None
                im = Image.open(io.BytesIO(z.read(name))).convert("RGB")
            im.save(f, "JPEG", quality=88)
            tmp.unlink(missing_ok=True)
            return f
        except Exception as e:  # noqa: BLE001
            _failed["at"] = time.time()
            log(f"Chưa tải được bản đồ nền ({str(e)[:160]}): video có mốc thời gian, không có bản đồ.")
            return None


_world = {"im": None}


def _map_tile(lat: float, lon: float, size: int, log=print):
    """A square of the world around (lat, lon), with a pin in the middle (None without the base map)."""
    from PIL import Image, ImageDraw

    f = basemap(log)
    if not f:
        return None
    if _world["im"] is None:
        Image.MAX_IMAGE_PIXELS = None
        _world["im"] = Image.open(f).convert("RGB")
    w = _world["im"]
    W, H = w.size
    ppd = W / 360.0  # equirectangular: pixels per degree, the same both ways
    half = SPAN / 2 * ppd
    cx, cy = (lon + 180.0) * ppd, (90.0 - lat) * ppd
    box = (int(cx - half), int(cy - half), int(cx + half), int(cy + half))
    tile = w.crop(box).resize((size, size), Image.LANCZOS)
    d = ImageDraw.Draw(tile)
    r = max(6, size // 26)
    c = size // 2
    d.ellipse((c - r * 2, c - r * 2, c + r * 2, c + r * 2), outline=(255, 255, 255), width=max(2, r // 3))
    d.ellipse((c - r, c - r, c + r, c + r), fill=(230, 40, 60), outline=(255, 255, 255), width=max(2, r // 3))
    return tile


def draw(width: int, height: int, mark: dict, lang: str, out: Path, log=print) -> Path | None:
    """One scene's label (and map, when the place has coordinates) as a transparent picture the size of the video."""
    try:
        from PIL import Image, ImageDraw, ImageFont

        from . import fonts

        canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        d = ImageDraw.Draw(canvas)
        pad = int(height * 0.035)
        when, place = str(mark.get("when") or "").strip(), str(mark.get("place") or "").strip()
        bold, _ = fonts.pick(lang, heavy=True)
        reg, _ = fonts.pick(lang)
        big = ImageFont.truetype(str(bold), int(height * 0.052)) if bold else ImageFont.load_default()
        small = ImageFont.truetype(str(reg or bold), int(height * 0.030)) if (reg or bold) else ImageFont.load_default()
        if when or place:
            # the label: the date large, the place under it, on a dark rounded card with a red edge
            lines = [(when, big), (place, small)] if when else [(place, big)]
            lines = [(t, fnt) for t, fnt in lines if t]
            sizes = [d.textbbox((0, 0), t, font=fnt) for t, fnt in lines]
            tw = max(b[2] - b[0] for b in sizes)
            th = sum(b[3] - b[1] for b in sizes) + int(height * 0.012) * (len(lines) - 1)
            x0, y0 = pad, pad
            box = (x0, y0, x0 + tw + pad * 1.4, y0 + th + pad * 1.1)
            d.rounded_rectangle(box, radius=int(height * 0.014), fill=(12, 10, 20, 190))
            d.rectangle((box[0], box[1] + int(height * 0.01), box[0] + max(4, height // 180), box[3] - int(height * 0.01)), fill=(230, 40, 60, 255))
            y = y0 + pad * 0.55
            for (t, fnt), b in zip(lines, sizes):
                d.text((x0 + pad * 0.8, y - b[1]), t, font=fnt, fill=(255, 255, 255, 255) if fnt is big else (225, 220, 235, 255))
                y += (b[3] - b[1]) + int(height * 0.012)
        lat, lon = mark.get("lat"), mark.get("lon")
        if isinstance(lat, (int, float)) and isinstance(lon, (int, float)) and -85 <= lat <= 85 and -180 <= lon <= 180:
            size = int(height * 0.27)
            tile = _map_tile(float(lat), float(lon), size, log)
            if tile is not None:
                mask = Image.new("L", (size, size), 0)
                ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1), radius=size // 10, fill=255)
                x1, y1 = width - pad - size, pad
                d.rounded_rectangle((x1 - 4, y1 - 4, x1 + size + 4, y1 + size + 4), radius=size // 10 + 4, fill=(255, 255, 255, 235))
                canvas.paste(tile, (x1, y1), mask)
        canvas.save(out)
        return out
    except Exception as e:  # noqa: BLE001 - the scene renders without it
        log(f"Bỏ qua nhãn thời gian/bản đồ của một cảnh: {str(e)[:160]}")
        return None


def route_tile(a: tuple[float, float], b: tuple[float, float], width: int, height: int, log=print):
    """The stretch of the world that holds both places (lat, lon) with room around them, as a width x height picture,
    and where the two places fall in it (x, y as shares of the picture). None without the base map."""
    from PIL import Image

    f = basemap(log)
    if not f:
        return None
    if _world["im"] is None:
        Image.MAX_IMAGE_PIXELS = None
        _world["im"] = Image.open(f).convert("RGB")
    w = _world["im"]
    W, H = w.size
    ppd = W / 360.0
    ax, ay = (a[1] + 180.0) * ppd, (90.0 - a[0]) * ppd
    bx, by = (b[1] + 180.0) * ppd, (90.0 - b[0]) * ppd
    ratio = width / height
    # the box: both places inside its middle 56 % each way, at the picture's own shape, never tighter than 3 degrees
    bw = max(abs(ax - bx) / 0.56, abs(ay - by) / 0.56 * ratio, 3.0 * ppd * ratio)
    bh = bw / ratio
    cx, cy = (ax + bx) / 2, (ay + by) / 2
    x0, y0 = cx - bw / 2, min(max(0.0, cy - bh / 2), H - bh)
    if x0 < 0 or x0 + bw > W or bh > H:
        return None   # across the map's edge: no map rather than a wrong one
    tile = w.crop((int(x0), int(y0), int(x0 + bw), int(y0 + bh))).resize((width, height), Image.LANCZOS)
    return tile, ((ax - x0) / bw, (ay - y0) / bh), ((bx - x0) / bw, (by - y0) / bh)


def _dark_grade(tile):
    """Turn Natural Earth relief into a high-contrast dark geopolitical slate map so glowing routes pop."""
    from PIL import Image, ImageEnhance

    im = ImageEnhance.Color(tile.convert("RGB")).enhance(0.28)
    im = ImageEnhance.Contrast(im).enhance(1.35)
    im = ImageEnhance.Brightness(im).enhance(0.42)
    tint = Image.new("RGB", im.size, (14, 28, 48))
    return Image.blend(im, tint, 0.36)


def _grid_fallback(width: int, height: int, x0: float, y0: float, bw: float, bh: float, ppd: float):
    """Clean dark tactical lat/lon graticule when Natural Earth basemap is unavailable offline."""
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (width, height), (11, 19, 32))
    d = ImageDraw.Draw(im)
    step_deg = 10.0 if (bw / ppd) > 35 else 5.0
    lon0, lon1 = x0 / ppd - 180.0, (x0 + bw) / ppd - 180.0
    lat1, lat0 = 90.0 - y0 / ppd, 90.0 - (y0 + bh) / ppd
    lon = int(lon0 // step_deg) * step_deg
    while lon <= lon1:
        px = int(((lon + 180.0) * ppd - x0) / bw * width)
        if 0 <= px < width:
            d.line([(px, 0), (px, height)], fill=(24, 42, 66), width=1)
        lon += step_deg
    lat = int(lat0 // step_deg) * step_deg
    while lat <= lat1:
        py = int(((90.0 - lat) * ppd - y0) / bh * height)
        if 0 <= py < height:
            d.line([(0, py), (width, py)], fill=(24, 42, 66), width=1)
        lat += step_deg
    return im


def multi_route_tile(points: list[tuple[float, float]], width: int, height: int, dark: bool = True, log=print):
    """Full-frame map cropped around 2..6 (lat, lon) stops, with normalized (x, y) positions for each stop.
    Supports wide trans-continental supply-chain routes (East Asia -> Malacca -> Suez -> Europe) and falls
    back cleanly to a dark tactical coordinate grid when the basemap has not been downloaded yet."""
    from PIL import Image

    pts = [(float(lat), float(lon)) for lat, lon in points if -82 <= float(lat) <= 82 and -180 <= float(lon) <= 180]
    if len(pts) < 2:
        return None
    f = basemap(log)
    w_img = None
    if f:
        if _world["im"] is None:
            Image.MAX_IMAGE_PIXELS = None
            _world["im"] = Image.open(f).convert("RGB")
        w_img = _world["im"]
        W, H = w_img.size
    else:
        W, H = 10800, 5400
    ppd = W / 360.0
    xs = [(lon + 180.0) * ppd for _, lon in pts]
    ys = [(90.0 - lat) * ppd for lat, _ in pts]
    min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
    ratio = width / max(1, height)
    # Keep all stops inside the middle 62% with generous breathing room for labels and headline
    bw = max((max_x - min_x) / 0.62, (max_y - min_y) / 0.56 * ratio, 5.0 * ppd * ratio)
    bh = bw / ratio
    if bw > W:
        bw = float(W)
        bh = bw / ratio
    if bh > H:
        bh = float(H)
        bw = bh * ratio
    cx, cy = (min_x + max_x) / 2, (min_y + max_y) / 2
    x0 = min(max(0.0, cx - bw / 2), max(0.0, W - bw))
    y0 = min(max(0.0, cy - bh / 2), max(0.0, H - bh))
    if w_img is not None:
        tile = w_img.crop((int(x0), int(y0), int(x0 + bw), int(y0 + bh))).resize((width, height), Image.LANCZOS)
        if dark:
            tile = _dark_grade(tile)
    else:
        tile = _grid_fallback(width, height, x0, y0, bw, bh, ppd)
    norm = [(max(0.06, min(0.94, (x - x0) / bw)), max(0.14, min(0.88, (y - y0) / bh))) for x, y in zip(xs, ys)]
    return tile, norm
