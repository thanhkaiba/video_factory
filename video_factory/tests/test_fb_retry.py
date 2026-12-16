"""A Facebook hiccup ("There was a problem with uploading your video. Please try again.", mã 2) is tried again by
itself, a few times; a refused token or a rejected video is not (#111, 2026-12-16)."""
import pytest

from app import db, jobs


@pytest.fixture(autouse=True)
def _db():
    db.init()


def test_transient():
    assert jobs.fb_transient(RuntimeError("There was a problem with uploading your video. Please try again. (mã 2)"))
    assert jobs.fb_transient(RuntimeError("Read timed out"))
    assert jobs.fb_transient(RuntimeError("HTTP 503 Service Unavailable"))


def test_not_transient():
    assert not jobs.fb_transient(RuntimeError("Error validating access token: Session has expired (mã 190)"))
    assert not jobs.fb_transient(RuntimeError("(#200) The user hasn't authorized the application to perform this action, permission"))
    assert not jobs.fb_transient(RuntimeError("Video bị chặn vì vi phạm bản quyền"))


def test_guard_refusal_inside_the_graph_call_is_held(monkeypatch):
    import time
    from app import db
    from app.pipeline import facebook, fb_guard
    cid = db.save_channel(None, "FB held", {})
    vid = db.create_video(cid, "[Vietsub] Một video")
    db.update_video(vid, status="published")
    jobs.project_dir(vid).mkdir(parents=True, exist_ok=True)
    (jobs.project_dir(vid) / "final.mp4").write_bytes(b"x")
    monkeypatch.setattr(jobs.vietsub, "probe", lambda f: (1920, 1080, 60.0))
    monkeypatch.setattr(jobs, "_going_up", lambda vid, f, most=0: f)
    until = time.time() + 3600

    def refuse(*a, **k):
        raise facebook._held(fb_guard.Refused("Chưa làm: đã đủ 4 lượt", until))
    monkeypatch.setattr(jobs.facebook, "upload", refuse)
    jobs.publish_facebook(vid)
    assert db.get_video(vid)["meta"]["fb_later"] == until


def test_hiccup_is_tried_again_later(monkeypatch):
    import time
    from app import db
    cid = db.save_channel(None, "FB hiccup", {})
    vid = db.create_video(cid, "[Vietsub] Hai")
    db.update_video(vid, status="published")
    jobs.project_dir(vid).mkdir(parents=True, exist_ok=True)
    (jobs.project_dir(vid) / "final.mp4").write_bytes(b"x")
    monkeypatch.setattr(jobs.vietsub, "probe", lambda f: (1920, 1080, 60.0))
    monkeypatch.setattr(jobs, "_going_up", lambda vid, f, most=0: f)

    def boom(*a, **k):
        raise RuntimeError("There was a problem with uploading your video. Please try again. (mã 2)")
    monkeypatch.setattr(jobs.facebook, "upload", boom)
    for n in range(1, jobs.FB_RETRIES + 1):
        jobs.publish_facebook(vid)
        m = db.get_video(vid)["meta"]
        assert m["fb_tries"] == n and m["fb_later"] > time.time()
    jobs.publish_facebook(vid)   # out of tries: an error for the owner
    m = db.get_video(vid)["meta"]
    assert m["fb_later"] and "Please try again" in m["fb_error"]
