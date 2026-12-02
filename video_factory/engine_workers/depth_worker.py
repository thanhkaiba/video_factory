"""2.5D parallax for still pictures: a depth map per picture (Depth Anything V2 Small, Apache 2.0, on the CPU), then
each scene's clip drawn frame by frame with the near parts moving more than the far ones as the camera glides, and
written through FFmpeg.

Run in its own environment (tools/engines/depth/.venv): python depth_worker.py job.json
job: {"items": [{"image", "out", "frames", "motion", "width", "height", "fps"}], "ffmpeg", "venc": [...], "cache"}
Prints "DONE <n>" after each clip and "FAIL <n> <why>" for one it could not make (the app makes that one plainly).
"""

import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

MODEL = "depth-anything/Depth-Anything-V2-Small-hf"
_pipe = {"p": None}


def depth_of(image: Path, cache: Path) -> np.ndarray:
    """0..1, near = 1, cached next to the scenes so a render done again does not compute it twice."""
    f = cache / (image.stem + "_depth.png")
    if f.exists():
        return np.asarray(Image.open(f).convert("L"), dtype=np.float32) / 255.0
    if _pipe["p"] is None:
        from transformers import pipeline

        _pipe["p"] = pipeline("depth-estimation", model=MODEL, device=-1)
    d = np.asarray(_pipe["p"](Image.open(image).convert("RGB"))["depth"].convert("L"), dtype=np.float32)
    d = (d - d.min()) / max(1e-6, d.max() - d.min())
    cache.mkdir(parents=True, exist_ok=True)
    Image.fromarray((d * 255).astype(np.uint8)).save(f)
    return d


def ease(p: float) -> float:
    return (1 - math.cos(math.pi * p)) / 2


# the camera's path for each move: (dx, dy) as a share of the width/height over the clip, and how much it pushes in
PATHS = {
    "zoom_in": (0.0, 0.0, 0.10), "zoom_out": (0.0, 0.0, -0.10), "punch_in": (0.0, 0.0, 0.16),
    "pan_left": (-1.0, 0.0, 0.02), "pan_right": (1.0, 0.0, 0.02), "pan_up": (0.0, -1.0, 0.02), "pan_down": (0.0, 1.0, 0.02),
    "push_tl": (-0.6, -0.6, 0.08), "push_tr": (0.6, -0.6, 0.08), "push_bl": (-0.6, 0.6, 0.08), "push_br": (0.6, 0.6, 0.08),
    "drift_diag": (0.8, 0.8, 0.03),
}


def clip(item: dict, ffmpeg: str, venc: list, cache: Path) -> None:
    import cv2

    W, H, n, fps = int(item["width"]), int(item["height"]), int(item["frames"]), int(item["fps"])
    pad = 1.12  # drawn a little larger than the frame, so the moves never show an edge
    img = Image.open(item["image"]).convert("RGB")
    s = max(W * pad / img.width, H * pad / img.height)
    big = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)
    bw, bh = big.size
    src = np.asarray(big)
    d = depth_of(Path(item["image"]), cache)
    d = cv2.resize(d, (bw, bh), interpolation=cv2.INTER_LINEAR)
    d = cv2.GaussianBlur(d, (0, 0), sigmaX=max(2.0, bw / 300))  # soft edges between near and far: no tearing
    dx, dy, push = PATHS.get(item.get("motion") or "zoom_in", PATHS["zoom_in"])
    travel = 0.035  # how far the camera moves, as a share of the frame
    gx, gy = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    ox, oy = (bw - W) / 2, (bh - H) / 2
    p = subprocess.Popen([ffmpeg, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                          *venc, "-an", item["out"]], stdin=subprocess.PIPE)
    try:
        for k in range(n):
            t = ease(k / max(1, n - 1))
            z = 1 + push * t if push >= 0 else 1 - push * (1 - t)
            cam_x, cam_y = dx * (t - 0.5) * travel * W, dy * (t - 0.5) * travel * H
            # where each output pixel comes from: zoom about the centre, then the camera's move scaled by depth
            sx = ox + W / 2 + (gx - W / 2) / z
            sy = oy + H / 2 + (gy - H / 2) / z
            dd = cv2.remap(d, sx, sy, cv2.INTER_LINEAR)
            near = 0.35 + 0.65 * dd  # far things still move a little: a camera, not a cut-out
            mx = (sx + cam_x * near).astype(np.float32)
            my = (sy + cam_y * near).astype(np.float32)
            # pushing in, the near parts grow faster than the far ones
            if push:
                k_near = 1 + abs(push) * t * 0.6 * (dd - 0.5)
                mx = (ox + W / 2 + (mx - ox - W / 2) / k_near).astype(np.float32)
                my = (oy + H / 2 + (my - oy - H / 2) / k_near).astype(np.float32)
            frame = cv2.remap(src, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            p.stdin.write(frame.tobytes())
        p.stdin.close()
        if p.wait() != 0:
            raise RuntimeError("FFmpeg did not write the clip")
    finally:
        if p.poll() is None:
            p.kill()


def main() -> None:
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    cache = Path(job["cache"])
    for i, item in enumerate(job["items"]):
        try:
            clip(item, job["ffmpeg"], job["venc"], cache)
            print(f"DONE {i}", flush=True)
        except Exception as e:  # noqa: BLE001 - that scene is made plainly by the app
            print(f"FAIL {i} {str(e)[:200]}", flush=True)


if __name__ == "__main__":
    main()
