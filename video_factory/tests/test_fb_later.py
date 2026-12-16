import time

from app import db, jobs
from app.pipeline import fb_guard


import pytest


@pytest.fixture(autouse=True)
def _db():
    db.init()
    for v in db.list_videos():   # held posts other tests left behind would be posted by retry_facebook here
        if v["meta"].get("fb_later"):
            db.update_video(v["id"], meta={k: x for k, x in v["meta"].items() if k != "fb_later"})


def test_page_limit_waits_then_posts(monkeypatch, tmp_path):
    cid = db.save_channel(None, "FB later", {})
    vid = db.create_video(cid, "[Vietsub] Một video")
    db.update_video(vid, status="published")
    (jobs.project_dir(vid)).mkdir(parents=True, exist_ok=True)
    (jobs.project_dir(vid) / "final.mp4").write_bytes(b"x")
    monkeypatch.setattr(jobs.vietsub, "probe", lambda f: (1920, 1080, 60.0))
    monkeypatch.setattr(jobs, "_going_up", lambda vid, f, most=0: f)
    until = time.time() + 3600

    def refuse(*a, **k):
        raise fb_guard.Refused("Chưa làm: đã đủ 4 lượt đăng bài/video trong 24 giờ trên Trang này. Làm lại sau 14:07 16/12.", until)
    monkeypatch.setattr(jobs.facebook, "upload", refuse)
    jobs.publish_facebook(vid)
    m = db.get_video(vid)["meta"]
    assert m["fb_later"] == until and "tự đăng" in m["fb_error"]
    assert jobs.retry_facebook() == 0                          # not yet
    monkeypatch.setattr(jobs.facebook, "upload", lambda *a, **k: {"video_id": "9", "url": "u", "at": time.time()})
    db.update_video(vid, meta={**m, "fb_later": time.time() - 1})
    assert jobs.retry_facebook() == 1
    m = db.get_video(vid)["meta"]
    assert m["fb"]["video_id"] == "9" and "fb_later" not in m and "fb_error" not in m
