"""Bilibili's corner mark is found (static white strokes that hold the wordmark) and a static menu is not; the next
queued subtitle videos download their sources while one is being made."""
import numpy as np

from tests import isolate  # noqa: E402

isolate.data("vf_delogo_test_")

from app import config, db, jobs  # noqa: E402
from app.pipeline import delogo  # noqa: E402


def _frames(paste):
    rng = np.random.default_rng(1)
    out = []
    for _ in range(12):
        f = rng.uniform(20, 150, (540, 960)).astype(np.float32)   # a moving picture: nothing stays bright
        paste(f)
        out.append(f)
    return np.stack(out)


def _found(frames):
    mask = delogo.strokes(frames)
    return [b for b in delogo._clusters(mask) if delogo._match(mask, b, delogo._template()) >= delogo.MIN_SCORE]


def test_the_bilibili_mark_is_found_in_its_corner():
    t = delogo._template()

    def paste(f):
        f[20:20 + t.shape[0], 800:800 + t.shape[1]][t] = 240
    boxes = _found(_frames(paste))
    assert len(boxes) == 1
    x0, y0, x1, y1 = boxes[0]
    assert 780 <= x0 <= 810 and x1 >= 930 and y0 <= 24


def test_static_menu_text_is_left_alone():
    def paste(f):
        for i in range(8):   # a row of short white words, like a menu bar
            f[20:34, 40 + i * 40: 70 + i * 40] = 240
            f[24:30, 44 + i * 40: 66 + i * 40] = 60
    assert _found(_frames(paste)) == []


def test_next_sources_download_ahead(monkeypatch):
    db.init()
    cid = db.save_channel(None, "Sub thử", {"content_type": "vietsub"})
    ids = []
    for n in range(3):
        vid = db.create_video(cid, f"v{n}")
        db.update_video(vid, meta={"source": {"url": f"https://www.bilibili.com/video/BV{n}"}})
        ids.append(vid)
    got = []

    def fake(url, out, tick=lambda n: None):
        got.append(url)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"x")
        return {"title": "t" + url[-1], "platform": "BiliBili", "id": url[-3:]}
    monkeypatch.setattr(jobs.vietsub, "download", fake)
    import threading
    jobs._prefetch_sources(ids[0])
    for t in threading.enumerate():
        if t.name == f"prefetch-{ids[0]}":
            t.join(10)
    assert got == ["https://www.bilibili.com/video/BV1", "https://www.bilibili.com/video/BV2"]
    for vid in ids[1:]:
        assert (config.PROJECTS / str(vid) / "source.mp4").exists()
        assert db.get_video(vid)["meta"]["source"]["key"].startswith("BiliBili:")


def test_screen_text_is_not_taken_for_subtitles():
    # #77: a spreadsheet read off a screen recording - 37 s of text in a 258 s video, the speech never heard
    from app.pipeline import vietsub

    sheet = [{"start": i * 4.0, "end": i * 4.0 + 0.6, "text": "x"} for i in range(60)]
    speech = [{"start": i * 2.0, "end": i * 2.0 + 1.8, "text": "y"} for i in range(120)]
    assert vietsub.doubt_hardsub(sheet, 258)
    assert vietsub.prefer_speech(sheet, speech)
    # real subtitles: on screen most of the time, never second-guessed
    subs = [{"start": i * 2.0, "end": i * 2.0 + 1.7, "text": "z"} for i in range(120)]
    assert not vietsub.doubt_hardsub(subs, 245)
    # a music video with few lines and hardly any speech keeps its subtitles
    assert not vietsub.prefer_speech(sheet[:20], speech[:5])
