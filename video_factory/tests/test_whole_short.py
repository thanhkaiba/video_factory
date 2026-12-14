import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from app import config, jobs


def _video(d: Path, secs: int) -> Path:
    src = d / "final.mp4"
    subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c=red:s=640x480:d={secs}", "-f", "lavfi", "-i", f"sine=d={secs}",
                    "-c:v", "libx264", "-c:a", "aac", "-shortest", str(src)], check=True)
    return src


def test_a_vietsub_clip_is_its_own_short():
    """A Vietsub clip becomes the Short whole; other channels and clips past 3 minutes are cut as before."""
    d = Path(tempfile.mkdtemp())
    try:
        _video(d, 30)
        assert 29 < jobs._whole_short(d, {"content_type": "vietsub", "shorts_seconds": 20}) < 31
        assert jobs._whole_short(d, {"shorts_seconds": 40}) == 0           # other channels: the AI cuts a stretch, as before
        _video(d, 200)
        assert jobs._whole_short(d, {"content_type": "vietsub"}) == 0      # past YouTube's 3 minutes: not a Short
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_whole_vertical_keeps_all_of_it():
    d = Path(tempfile.mkdtemp())
    try:
        src = _video(d, 4)
        cfg = {"language": "vi", "thumb_color": "#FF8DB8", "thumb_icon": "💗", "sub_icon": "🐾", "channel_name": "Trà Sen Vietsub"}
        jobs._whole_vertical(d, cfg, src, "Mèo con nghe kể chuyện", "teaser.mp4")
        out = d / "teaser.mp4"
        probe = subprocess.run([config.find_tool("ffprobe"), "-v", "error", "-show_entries", "stream=width,height:format=duration", "-of", "csv=p=0", str(out)],
                               capture_output=True, text=True).stdout.split()
        assert probe[0] == "1080,1920" and abs(float(probe[-1]) - 4) < 0.3
        png = d / "f.png"
        subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-ss", "2", "-i", str(out), "-frames:v", "1", str(png)], check=True)
        im = Image.open(png).convert("RGB")
        r, g, b = im.getpixel((540, 960))
        assert r > 180 and g < 80                                           # the picture fills the middle
        assert Image.open(d / "short_overlay.png").getbbox()[1] < 700       # the title sits above it
    finally:
        shutil.rmtree(d, ignore_errors=True)
