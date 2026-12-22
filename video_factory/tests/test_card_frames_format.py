"""JP #144 (2026-12-22): a chapter card whose full frames came without a see-through layer ended its scene in half a second."""
import shutil
import subprocess

import pytest
from PIL import Image

from app import config
from app.pipeline import motion, render, videocheck


def _card(tmp_path, mixed=True):
    d = tmp_path / "frames"
    d.mkdir()
    for k in range(1, 31):
        full = mixed and 10 <= k <= 20
        Image.new("RGB" if full else "RGBA", (320, 180), (200, 30, 30) if full else (200, 30, 30, 60)).save(d / f"frame_{k:06d}.png")
    img = tmp_path / "p.png"
    Image.new("RGB", (640, 360), (30, 90, 160)).save(img)
    return d, img


def test_frames_are_brought_to_one_format_and_the_scene_keeps_its_length(tmp_path):
    d, img = _card(tmp_path)
    assert motion._one_format(d) == 11 and motion._one_format(d) == 0
    out = tmp_path / "c.mp4"
    render.scene_clip(img, out, 90, "zoom_in", 320, 180, 30, layers=[{"kind": "chapter_wipe", "frames": d, "start": 1, "count": 30, "x": 0, "y": 0}])
    assert render.frames_in(out) == 90


def test_a_scene_cut_short_is_made_again_without_the_card(tmp_path):
    d, img = _card(tmp_path)
    out = tmp_path / "c.mp4"
    render.scene_clip(img, out, 90, "zoom_in", 320, 180, 30, layers=[{"kind": "chapter_wipe", "frames": d, "start": 1, "count": 30, "x": 0, "y": 0}])
    assert render.frames_in(out) == 90


def test_a_film_whose_pictures_end_early_is_held(tmp_path):
    f = tmp_path / "f.mp4"
    subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=6", "-f", "lavfi", "-i", "sine=300:d=12",
                    "-c:v", "libx264", "-c:a", "aac", str(f)], check=True)
    problems, found = videocheck.check(f, 12)
    assert any("hình ngắn hơn" in p for p in problems) and found["picture"] == 6.0
