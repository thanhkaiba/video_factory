"""The Bilibili mark burned into a source video (the uploader's name + "bilibili", in a corner): found and blurred out
once, right after the download, so the subtitles, thumbnail and Short all start from a clean picture. YouTube and
Facebook flag another site's logo as a re-upload (the owner, 2026-12-14: "che logo bilibili k YouTube và Facebook
đấm kênh"); the source is named in the description instead.

Found without any model: the mark stays put while the picture moves, so it is the bright, sharp pixels that are bright
in EVERY sampled frame; a corner cluster of those counts only when the "bilibili" wordmark is in it (template match),
so a screen recording's static menus are never blurred."""
from __future__ import annotations

import base64
import io
import json
import subprocess
from pathlib import Path

import numpy as np

from .. import config

W = 960            # frames are looked at this wide
FRAMES = 20
BAND = 0.22        # the top and bottom part of the picture a mark may sit in
MIN_SCORE = 0.5    # template match (normalised correlation of the white strokes)
_TPL = "iVBORw0KGgoAAAANSUhEUgAAAIoAAAA+AQAAAADcp76qAAABhElEQVR4nH1TQU7DMBAc2xXtoWrzgErlCT2ChCBHnsET+EF94AF9Ak/xTwgnOFo9uSjUaO3dGCcUq3V2xzub2V0HaMHL8lMrsYwc6ZVYmwHaidUNkBvzoAdrCp3H0Eb8G4GU5DYO0PZyrjEU06+CqjVILVL+kzqBdGmXQHYahQn0LO4bQVTdfIFlqnID3Loc5TjIYzbOpfN2za6jzaLLeD8wmwsi/G8vFF2WtnQTrECPiht+kKhv4PhKxhfw0Zb0XV1jtRKkevZMKFHdmsXorfuLGGrfEbEpuvNKxFjRi+NpsrMErUXjA49JA1tp1j4HE/EO8CkiayPIyGRXJb1jptpT8ZrK28lbn6BS1CuWKgE2y9bAp4g7YMHQiZL1CDhiRof0l+HG/OKqOpfUaKCVKLSpuxTVyidViLbvAs3VUNcCQQohn7/AUx36jCsuF4s8S52tExEbOLxTqTFGbK3x8xjPuMfcEUSvNt7EGNAwlFOZGLnlKnIdJsonqRIvQXIh6ytCyA+r9XNE0/LOpQAAAABJRU5ErkJggg=="


def _ff() -> str:
    return config.find_tool("ffmpeg")


def _frames(video: Path, w: int, h: int, dur: float) -> np.ndarray:
    hh = max(2, round(h * W / w / 2) * 2)
    out = []
    for i in range(FRAMES):
        t = dur * (0.05 + 0.9 * i / max(1, FRAMES - 1))
        raw = subprocess.run([_ff(), "-v", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1", "-vf", f"scale={W}:{hh}",
                              "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, timeout=120,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        if len(raw) == W * hh:
            out.append(np.frombuffer(raw, np.uint8).reshape(hh, W))
    return np.stack(out).astype(np.float32) if out else np.zeros((0, hh, W), np.float32)


def _blur(a: np.ndarray, k: int) -> np.ndarray:
    """Box blur (k odd) by summed areas."""
    p = k // 2
    s = np.pad(a, ((p + 1, p), (p + 1, p)), mode="edge").cumsum(0).cumsum(1)
    return (s[k:, k:] - s[:-k, k:] - s[k:, :-k] + s[:-k, :-k]) / (k * k)


def _template() -> np.ndarray:
    from PIL import Image

    return np.asarray(Image.open(io.BytesIO(base64.b64decode(_TPL))).convert("L")) > 127


def strokes(frames: np.ndarray) -> np.ndarray:
    """Bright, sharp pixels that are bright in every frame."""
    low, mean = frames.min(0), frames.mean(0)
    return (low > 165) & (mean - _blur(mean, 21) > 14)


def _clusters(mask: np.ndarray, cell: int = 8) -> list[tuple[int, int, int, int]]:
    """Boxes (x0, y0, x1, y1) of the groups of stroke pixels (cells of `cell` px, a small gap bridged)."""
    h, w = mask.shape
    gh, gw = h // cell, w // cell
    grid = mask[: gh * cell, : gw * cell].reshape(gh, cell, gw, cell).sum((1, 3)) >= 3
    near = grid.copy()   # bridge gaps of two cells across, one down (a name and the mark beside it are one group)
    for dx in (1, 2):
        near[:, dx:] |= grid[:, :-dx]
        near[:, :-dx] |= grid[:, dx:]
    near[1:] |= grid[:-1]
    near[:-1] |= grid[1:]
    seen = np.zeros_like(near)
    boxes = []
    for y, x in zip(*np.nonzero(near)):
        if seen[y, x]:
            continue
        stack, cells = [(y, x)], []
        seen[y, x] = True
        while stack:
            cy, cx = stack.pop()
            cells.append((cy, cx))
            for ny in (cy - 1, cy, cy + 1):
                for nx in (cx - 1, cx, cx + 1):
                    if 0 <= ny < gh and 0 <= nx < gw and near[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        stack.append((ny, nx))
        real = [(cy, cx) for cy, cx in cells if grid[cy, cx]]
        if len(real) >= 3:
            ys, xs = [c[0] for c in real], [c[1] for c in real]
            boxes.append((min(xs) * cell, min(ys) * cell, (max(xs) + 1) * cell, (max(ys) + 1) * cell))
    return boxes


def _match(mask: np.ndarray, box: tuple[int, int, int, int], tpl: np.ndarray) -> float:
    """How well the wordmark fits somewhere in the box, at the box's height or a little under."""
    from PIL import Image

    x0, y0, x1, y1 = box
    region = mask[max(0, y0 - 4): y1 + 4, max(0, x0 - 4): x1 + 4].astype(np.float32)
    best = 0.0
    for frac in (0.6, 0.7, 0.8, 0.9, 1.0, 1.1):
        th = max(8, round((y1 - y0) * frac))
        tw = round(tpl.shape[1] * th / tpl.shape[0])
        if th > region.shape[0] or tw > region.shape[1]:
            continue
        t = np.asarray(Image.fromarray(tpl.astype(np.uint8) * 255).resize((tw, th))) > 127
        t = t.astype(np.float32) - t.mean()
        tn = np.sqrt((t * t).sum()) or 1.0
        win = np.lib.stride_tricks.sliding_window_view(region, (th, tw))[::2, ::2]
        wm = win - win.mean(axis=(2, 3), keepdims=True)
        score = (wm * t).sum(axis=(2, 3)) / (np.sqrt((wm * wm).sum(axis=(2, 3))) * tn + 1e-6)
        best = max(best, float(score.max()))
    return best


def find(video: Path, w: int, h: int, dur: float) -> list[dict]:
    """The marks in the video: [{x, y, w, h}] in the video's own pixels (padded), [] when none."""
    frames = _frames(video, w, h, dur)
    if len(frames) < 6:
        return []
    mask = strokes(frames)
    fh, fw = mask.shape
    band = np.zeros_like(mask)
    band[: round(fh * BAND)] = True
    band[round(fh * (1 - BAND)):] = True
    mask &= band
    tpl, k = _template(), w / fw
    out = []
    for x0, y0, x1, y1 in _clusters(mask):
        bw, bh = x1 - x0, y1 - y0
        if bh > fh * 0.16 or bw > fw * 0.55 or (x0 > fw * 0.35 and x1 < fw * 0.65):   # a corner mark, not a band of text
            continue
        if _match(mask, (x0, y0, x1, y1), tpl) < MIN_SCORE:
            continue
        pad = bh * 0.35
        bx0, by0 = max(1, round((x0 - pad) * k)), max(1, round((y0 - pad) * k))
        bx1, by1 = min(w - 2, round((x1 + pad) * k)), min(h - 2, round((y1 + pad) * k))
        out.append({"x": bx0, "y": by0, "w": bx1 - bx0, "h": by1 - by0})
    return out


def apply(proj: Path, src: Path, w: int, h: int, dur: float, log=print) -> bool:
    """Once per video (logos.json): blur the marks out of source.mp4, keeping the original as source_logo.mp4."""
    note = proj / "logos.json"
    if note.exists():
        return False
    boxes = find(src, w, h, dur)
    note.write_text(json.dumps({"boxes": boxes}), encoding="utf-8")
    if not boxes:
        log("Không thấy logo Bilibili trên hình.")
        return False
    keep = proj / "source_logo.mp4"
    src.replace(keep)
    chain = ",".join(f"delogo=x={b['x']}:y={b['y']}:w={b['w']}:h={b['h']}" for b in boxes)
    r = subprocess.run([_ff(), "-y", "-v", "error", "-i", str(keep), "-vf", chain, "-c:v", "libx264", "-crf", "17", "-preset", "veryfast",
                        "-c:a", "copy", "-movflags", "+faststart", str(src)], capture_output=True, text=True, errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0 or not src.exists():
        keep.replace(src)
        note.unlink(missing_ok=True)
        raise RuntimeError("Không che được logo Bilibili: " + (r.stderr or "")[-300:])
    log(f"Đã che {len(boxes)} logo Bilibili trên hình (nguồn chỉ ghi trong phần mô tả).")
    return True
