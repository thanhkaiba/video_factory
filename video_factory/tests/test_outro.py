"""A channel's Short ending (app/outro.py): built from its clip and its voice, added after a Short only once approved."""
import subprocess
from pathlib import Path

from PIL import Image

from app import config, db, outro


def _clip(f: Path, secs: float, size: str = "720x1280", sound: bool = True) -> Path:
    args = [config.find_tool("ffmpeg"), "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c=red:s={size}:d={secs}"]
    if sound:
        args += ["-f", "lavfi", "-i", f"sine=d={secs}", "-c:a", "aac"]
    subprocess.run(args + ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-shortest", str(f)], check=True)
    return f


def _probe(f: Path) -> tuple[str, float]:
    out = subprocess.run([config.find_tool("ffprobe"), "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height:format=duration",
                          "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout.split()
    return out[0], float(out[-1])


def test_lines_and_style_picture(tmp_path):
    db.init()
    cid = db.save_channel(None, "Tiệm Phim Nhỏ Vietsub", {"content_type": "vietsub", "crawl_series": True, "language": "vi"})
    assert outro.line(cid) == "Đăng ký kênh Tiệm Phim Nhỏ để xem tập tiếp theo nhé!"
    db.save_channel(cid, "Tiệm Phim Nhỏ Vietsub", {**db.get_channel(cid)["config"], "short_outro_text": "Theo dõi kênh nha!"})
    assert outro.line(cid) == "Theo dõi kênh nha!"
    yt = config.DATA / "channels" / str(cid)
    yt.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (200, 200), "purple").save(yt / "avatar.jpg")        # YouTube's letter avatar: nothing to follow
    Image.effect_noise((400, 225), 60).convert("RGB").save(yt / "banner.jpg")
    assert outro.style_picture(cid) == yt / "banner.jpg"
    brand = config.DATA / "brand" / str(cid)
    brand.mkdir(parents=True, exist_ok=True)
    Image.effect_noise((300, 300), 60).convert("RGB").save(brand / "avatar.png")
    assert outro.style_picture(cid) == brand / "avatar.png"                 # the Page's drawn avatar first
    assert outro._tall_base(brand / "avatar.png", tmp_path / "b.png") and Image.open(tmp_path / "b.png").size == (1080, 1920)


def test_built_ending_goes_after_a_short_once_approved(tmp_path):
    db.init()
    cid = db.save_channel(None, "Kênh Thử", {"content_type": "story", "language": "vi", "tts_engine": "dummy"})
    _clip(outro.folder(cid) / "clip.mp4", 3.0, "1280x720")                    # a wide clip: fitted into the tall frame
    end = outro.build(cid)
    size, length = _probe(end)
    assert size == "1080,1920" and length >= 3.0
    short = _clip(tmp_path / "teaser.mp4", 4.0, "1080x1920", sound=False)
    assert outro.append(cid, short) is False and abs(_probe(short)[1] - 4.0) < 0.2   # not approved yet: left alone
    outro.mark(cid, "outro", ok=True)
    assert outro.append(cid, short) is True
    size, total = _probe(short)
    assert size == "1080,1920" and abs(total - (4.0 + length)) < 0.4
    db.save_channel(cid, "Kênh Thử", {**db.get_channel(cid)["config"], "short_outro": False})
    assert outro.ready(cid) is None                                          # switched off: no ending


def test_the_page_approves_and_words(tmp_path):
    from fastapi.testclient import TestClient

    from app import main

    db.init()
    cid = db.save_channel(None, "Sử Vui Vietsub", {"content_type": "vietsub", "language": "vi", "tts_engine": "dummy"})
    c = TestClient(main.app, base_url="http://127.0.0.1")
    o = c.get(f"/api/channels/{cid}/outro").json()
    assert o["line"] == "Đăng ký kênh Sử Vui để xem thêm nhiều video hay nhé!" and not o["ready"] and o["files"] == {}
    o = c.post(f"/api/channels/{cid}/outro/line", json={"text": "Đăng ký Sử Vui nha!"}).json()
    assert o["line"] == "Đăng ký Sử Vui nha!"
    _clip(outro.folder(cid) / "outro.mp4", 2.0, "1080x1920")
    o = c.post(f"/api/channels/{cid}/outro/ok", json={"step": "outro", "ok": True}).json()
    assert o["ready"] and "outro.mp4" in o["files"]
    assert c.get(o["files"]["outro.mp4"]).status_code == 200
    assert c.get(f"/api/channels/{cid}/outro/file/state.json").status_code == 404
    o = c.post(f"/api/channels/{cid}/outro/switch", json={"on": False}).json()
    assert not o["on"] and not o["ready"]


def test_ending_joined_to_the_video_itself(tmp_path, monkeypatch):
    """The wide ending after a landscape video, joined without encoding the video again; none when not approved."""
    import subprocess

    from app import config, db, outro

    ff = config.find_tool("ffmpeg")
    db.init()
    cid = db.save_channel(None, "Kênh nối đuôi", {})
    vid = tmp_path / "final.mp4"
    subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=30:duration=3", "-f", "lavfi", "-i",
                    "sine=frequency=440:sample_rate=48000:duration=3", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(vid)], check=True)
    assert outro.with_ending(cid, vid) == vid   # no ending yet
    f = outro.folder(cid)
    f.mkdir(parents=True, exist_ok=True)
    subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i", "color=red:size=1920x1080:rate=30:duration=2", "-f", "lavfi", "-i",
                    "sine=frequency=880:sample_rate=48000:duration=2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                    str(f / "outro_wide.mp4")], check=True)
    outro.mark(cid, "outro", ok=True)
    out = outro.with_ending(cid, vid)
    assert out.name == "final.end.mp4" and abs(outro._dur(out) - 5.0) < 0.4
    assert outro.with_ending(cid, vid) == out   # made once, kept while neither changes
    db.save_channel(cid, "Kênh nối đuôi", {"short_outro": False})
    assert outro.with_ending(cid, vid) == vid


def test_tag_is_never_doubled():
    from app.pipeline import vietsub

    cfg = {"title_tag": "[Vietsub]"}
    assert vietsub.tagged(cfg, "[Vietsub] [Vietsub] Du Học Sinh - Tập 5") == "[Vietsub] Du Học Sinh - Tập 5"
    assert vietsub.tagged(cfg, "Du Học Sinh") == "[Vietsub] Du Học Sinh"


def test_series_name_ends_the_title():
    from app.pipeline import vietsub
    cfg = {"title_tag": "[Vietsub]"}
    t = vietsub.tagged(cfg, "Bị Chu Nguyên Chương trói xuống núi - Tập 1", "Những năm tháng ta ở Đại Minh")
    assert t == "[Vietsub] Bị Chu Nguyên Chương trói xuống núi - Tập 1 - Những năm tháng ta ở Đại Minh"
    assert vietsub.tagged(cfg, t, "Những năm tháng ta ở Đại Minh") == t          # never twice
    long = vietsub.tagged(cfg, "x" * 120, "Tên bộ")
    assert len(long) <= 100 and long.endswith(" - Tên bộ")
    assert vietsub.tagged(cfg, "Video lẻ", "") == "[Vietsub] Video lẻ"


def test_series_name_only_for_series():
    from app.pipeline import vietsub
    cfg = {"sources": "# 布墨迹_ · Những năm tháng ta ở Đại Minh (phim bộ)\nhttps://www.douyin.com/video/1\n# Lẻ\nhttps://www.douyin.com/video/2"}
    assert vietsub.series_name(cfg, {"url": "https://www.douyin.com/video/1"}) == "Những năm tháng ta ở Đại Minh"
    assert vietsub.series_name(cfg, {"url": "https://www.douyin.com/video/2"}) == ""
