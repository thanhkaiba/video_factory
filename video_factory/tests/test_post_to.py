"""The owner ticks where a video goes when approving it: YouTube, the Page, or both (owner 2026-12-15: #82 was
already on the Page, only YouTube needed the fixed copy)."""
import os
import tempfile

os.environ.setdefault("VF_DATA_DIR", tempfile.mkdtemp(prefix="vf_postto_"))

import threading  # noqa: E402

from app import db, jobs  # noqa: E402
from app.pipeline import facebook, youtube  # noqa: E402


class Now:   # runs the upload thread at once
    def __init__(self, target, daemon=None):
        self.t = target

    def start(self):
        self.t()


def _setup(monkeypatch, fb_posted=False):
    db.init()
    cid = db.save_channel(None, "Kênh", {"fb_publish": True})
    with db.conn() as c:
        c.execute("update channels set yt_token='tok' where id=?", (cid,))
    vid = db.create_video(cid, "x")
    meta = {"fb": {"video_id": "111"}} if fb_posted else {}
    db.update_video(vid, status="review", title="T", meta=meta)
    (jobs.project_dir(vid)).mkdir(parents=True, exist_ok=True)
    (jobs.project_dir(vid) / "final.mp4").write_bytes(b"x")
    calls = []
    monkeypatch.setattr(threading, "Thread", Now)
    monkeypatch.setattr(facebook, "info", lambda cid: {"connected": True, "page_name": "P"})
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: calls.append("yt") or "YT1")
    monkeypatch.setattr(jobs, "publish_facebook", lambda vid, at=None: calls.append("fb"))
    monkeypatch.setattr(jobs, "_drop_old_uploads", lambda *a: None)
    return vid, calls


def test_youtube_only(monkeypatch):
    vid, calls = _setup(monkeypatch)
    db.update_video(vid, meta={"post_to": {"youtube": True, "facebook": False}})
    jobs.publish(vid)
    assert calls == ["yt"] and db.get_video(vid)["youtube_id"] == "YT1"


def test_both_by_default(monkeypatch):
    vid, calls = _setup(monkeypatch)
    jobs.publish(vid)
    assert calls == ["yt", "fb"]


def test_facebook_only(monkeypatch):
    vid, calls = _setup(monkeypatch)
    db.update_video(vid, meta={"post_to": {"youtube": False, "facebook": True}})
    jobs.publish(vid)
    assert calls == ["fb"]


def test_route_keeps_the_choice_and_refuses_nothing_ticked(monkeypatch):
    from fastapi.testclient import TestClient

    from app import main

    vid, calls = _setup(monkeypatch, fb_posted=True)
    monkeypatch.setattr(jobs, "publish", lambda vid: None)
    c = TestClient(main.app, base_url="http://127.0.0.1")
    assert c.post(f"/api/videos/{vid}/publish", json={"to": {"youtube": False, "facebook": False}}).status_code >= 400
    assert "đã có trên Trang" in c.post(f"/api/videos/{vid}/publish", json={"to": {"youtube": False, "facebook": True}}).text
    r = c.post(f"/api/videos/{vid}/publish", json={"to": {"youtube": True, "facebook": False}})
    assert r.status_code == 200, r.text
    assert db.get_video(vid)["meta"]["post_to"] == {"youtube": True, "facebook": False}


def test_no_teaser_short_for_a_video_that_is_a_short(monkeypatch):
    from app.pipeline import vietsub

    vid, calls = _setup(monkeypatch)
    db.update_video(vid, meta={"post_to": {"youtube": True, "facebook": False}})
    ch = db.get_video(vid)["channel_id"]
    db.save_channel(ch, "Kênh", {"fb_publish": True, "shorts_teaser": True})
    monkeypatch.setattr(jobs, "short_step", lambda vid: calls.append("short"))
    monkeypatch.setattr(vietsub, "probe", lambda p: (720, 1280, 56.0))
    jobs.publish(vid)
    assert calls == ["yt"] and db.get_video(vid)["status"] == "published"
    monkeypatch.setattr(vietsub, "probe", lambda p: (1920, 1080, 600.0))
    db.update_video(vid, status="review")
    jobs.publish(vid)
    assert calls[-1] == "short"


def test_a_channel_that_runs_every_step_by_itself():
    from app import steps

    db.init()
    cid = db.save_channel(None, "Tự chạy", {"steps_auto": True})
    vid = db.create_video(cid, "x")
    steps.begin(vid)
    assert steps.video_auto(vid)
    cid2 = db.save_channel(None, "Dừng", {})
    vid2 = db.create_video(cid2, "y")
    steps.begin(vid2)
    assert not steps.video_auto(vid2)
