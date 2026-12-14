"""The cute text look (thumbnail + Vietsub subtitles drawn as pictures, emoji in colour)."""
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from app import config
from app.pipeline import cutetext, thumbnail, vietsub


def test_emoji_runs():
    assert cutetext.has_emoji("Hu hu 😭") and not cutetext.has_emoji("Tớ đang quay mà!")
    assert cutetext.runs("Suỵt 🤫 nha") == [("Suỵt ", False), ("🤫", True), (" nha", False)]
    assert cutetext.runs("👨‍👩‍👧 ok")[0] == ("👨‍👩‍👧", True)   # a joined family is one emoji
    assert cutetext.runs("đẹp ❤️")[1] == ("❤️", True)


def test_channel_icon_only_where_the_ai_gave_none():
    assert vietsub.with_icon("Tớ đi ị một bãi đây", "🐾") == "Tớ đi ị một bãi đây 🐾"
    assert vietsub.with_icon("Hu hu 😭", "🐾") == "Hu hu 😭"
    assert vietsub.with_icon("Chào", "") == "Chào"


def test_darker_keeps_the_hue():
    assert cutetext.darker("#FF8DB8").startswith("#") and cutetext.darker("#FF8DB8") != "#FF8DB8"


def test_sub_pictures_cover_the_whole_video():
    d = Path(tempfile.mkdtemp())
    try:
        evs = [(0.0, 1.0, "Làm sao đây ta?"), (2.5, 4.0, "Tụi mình là\\NBổn Bổn và Bạo Bạo 😺")]
        lst = vietsub.sub_pictures(d / "subs", evs, {"sub_icon": "🐾", "thumb_color": "#FF8DB8"}, 640, 480, 6.0, (320, 440), 30, 30)
        rows = [ln for ln in lst.read_text(encoding="utf-8").splitlines() if ln.startswith("duration")]
        assert abs(sum(float(r.split()[1]) for r in rows) - 7.0) < 0.01   # to the end of the video and a second past it
        first = Image.open(d / "subs" / "l0000.png")
        assert first.size == (640, 480) and first.getbbox() is not None   # something is drawn
        box = first.getbbox()
        assert box[1] < 440 < box[3]   # centred on the point it was given
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_cute_thumbnail(tmp_path):
    bg = tmp_path / "bg.png"
    Image.new("RGB", (960, 720), (200, 170, 160)).save(bg)
    out = tmp_path / "t.jpg"
    ink = thumbnail.compose(bg, out, ["Hu hu!", "Tớ đang quay mà!"], "Hu hu", "vi", "long", "#FF8DB8", "bottom", "baloo",
                            look={"style": "cute", "outline": "#D63F7A", "icon": "💗"})
    im = Image.open(out)
    assert im.size == (1280, 720) and ink
    assert im.getpixel((640, 650)) != im.getpixel((640, 100))   # text drawn low, the top left clear


def test_burn_cute_with_cover():
    ff = config.find_tool("ffmpeg")
    d = Path(tempfile.mkdtemp())
    try:
        src = d / "src.mp4"
        subprocess.run([ff, "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=768x576:d=3", "-f", "lavfi", "-i", "sine=d=3",
                        "-c:v", "libx264", "-c:a", "aac", "-shortest", str(src)], check=True)
        proj = d / "p"
        proj.mkdir()
        segs = [{"start": 0.5, "end": 1.5, "text": "大家好呀", "x0": 335, "x1": 432}]
        cover = {"box": vietsub.cover_box(segs, (513, 548), 768, 576), "size": [768, 576], "segments": segs}
        cfg = {"language": "vi", "format": "long", "sub_lang": "vi", "sub_style": "cute", "sub_icon": "🐾", "thumb_color": "#FF8DB8"}
        out, dur = vietsub.burn(proj, src, [(0.5, 1.5, "Chào mọi người 😺")], cfg, "Nguồn: 爆爆和笨笨 (Douyin)", cover=cover)
        assert out.exists() and dur > 2.5
        assert (proj / "subs_png" / "l0000.png").exists()
        assert "Chào mọi người" not in (proj / "subs.ass").read_text(encoding="utf-8")   # drawn as a picture, not by libass
        assert "Chào mọi người" in (proj / "subs.srt").read_text(encoding="utf-8")    # the caption file still has it
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_long_line_wraps_inside_the_frame():
    """A line wider than the frame breaks into lines that all fit; the emoji stays on the last word's line."""
    font = cutetext.load_font(None, 50, "")
    long = "Cho mọi người xem nó ngủ thế nào nè hehe 🤫"
    lines = cutetext.wrap([long], font, 400)
    assert len(lines) >= 2 and " ".join(lines) == long
    assert lines[-1].endswith("🤫") and lines[-1].strip() != "🤫"
    assert cutetext.wrap(["Dừng!"], font, 400) == ["Dừng!"]
    im = cutetext.subtitle(long, 480, 360, None, "", 50, "#D63F7A", (240, 320))
    box = im.getbbox()
    assert box[0] > 0 and box[2] < 480   # nothing touches either edge


def test_burn_puts_the_channel_badge_top_right():
    """The channel's badge sits in the top-right corner of a Vietsub video, on every kind of render."""
    ff = config.find_tool("ffmpeg")
    d = Path(tempfile.mkdtemp())
    try:
        src = d / "src.mp4"
        subprocess.run([ff, "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=640x480:d=2", "-f", "lavfi", "-i", "sine=d=2",
                        "-c:v", "libx264", "-c:a", "aac", "-shortest", str(src)], check=True)
        badge = d / "badge.png"
        Image.new("RGBA", (200, 200), (255, 0, 0, 255)).save(badge)
        for style in ("", "cute"):
            proj = d / f"p{style}"
            proj.mkdir()
            cfg = {"language": "vi", "format": "long", "sub_lang": "vi", "sub_style": style, "_watermark": str(badge)}
            out, _ = vietsub.burn(proj, src, [(0.2, 1.5, "Chào")], cfg, "")
            png = proj / "f.png"
            subprocess.run([ff, "-y", "-v", "error", "-ss", "1", "-i", str(out), "-frames:v", "1", str(png)], check=True)
            im = Image.open(png).convert("RGB")
            r, g, b = im.getpixel((im.width - 40, 40))
            assert r > 150 and g < 90, (style, (r, g, b))     # red badge top-right
            assert sum(im.getpixel((40, 40))) < 60             # top-left stays clear for the credit line
    finally:
        shutil.rmtree(d, ignore_errors=True)
