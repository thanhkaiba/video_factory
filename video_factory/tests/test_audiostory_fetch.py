"""An audio-story channel takes its stories from the sources like a vietsub channel: a queued video with only the post's
link downloads it and keeps its sound as source.mp3 (owner 2026-12-15: Đèn Dầu without hand-made mp3 files)."""
import os
import tempfile

os.environ.setdefault("VF_DATA_DIR", tempfile.mkdtemp(prefix="vf_asfetch_"))

import pytest  # noqa: E402

from app import config, db, jobs  # noqa: E402
from app.pipeline import vietsub  # noqa: E402
from app.proc import run  # noqa: E402


def test_modal_id_of_a_creator_page_link():
    assert vietsub.douyin_id("https://www.douyin.com/user/MS4w?from_tab_name=main&modal_id=7528432307326258489&vid=7511385564949089595") == "7528432307326258489"
    assert vietsub.douyin_id("https://www.douyin.com/user/MS4wLjABAAAApH") is None


def test_a_queued_story_downloads_its_sound(monkeypatch, tmp_path):
    db.init()
    cid = db.save_channel(None, "Truyện", {"content_type": "audiostory"})
    vid = db.create_video(cid, "https://www.douyin.com/video/7600000000000000001")
    db.update_video(vid, meta={"source": {"url": "https://www.douyin.com/video/7600000000000000001", "key": "Douyin:7600000000000000001"}})
    ff = config.find_tool("ffmpeg")

    def fake_download(url, out, tick=lambda n: None, audio=False):
        run([ff, "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=64x64:d=2", "-f", "lavfi", "-i", "sine=f=440:d=2",
             "-shortest", "-c:v", "libx264", "-c:a", "aac", str(out)])
        return {"title": "睡前故事 02", "platform": "Douyin", "id": "7600000000000000001"}

    monkeypatch.setattr(vietsub, "download", fake_download)

    class Stop(Exception):
        pass

    def stage(name, at):
        if name == "transcribe":
            raise Stop   # far enough: the sound is there
    proj = jobs.project_dir(vid)
    with pytest.raises(Stop):
        jobs._run_audiostory(vid, db.get_video(vid), db.get_channel(cid), proj, lambda m: None, stage)
    assert (proj / "source.mp3").stat().st_size > 1000 and not (proj / "source.dl.mp4").exists()
    src = db.get_video(vid)["meta"]["source"]
    assert src["caption"] == "睡前故事 02" and src["key"] == "Douyin:7600000000000000001"


def test_a_story_is_added_by_its_link_alone(monkeypatch):
    from fastapi.testclient import TestClient

    from app import main

    monkeypatch.setattr(jobs, "enqueue", lambda vid: None)
    db.init()
    cid = db.save_channel(None, "Truyện 2", {"content_type": "audiostory"})
    c = TestClient(main.app, base_url="http://127.0.0.1")
    link = "https://www.douyin.com/user/MS4w?modal_id=7600000000000000009"
    r = c.post(f"/api/channels/{cid}/audiostory", data={"url": link, "caption": "chú thích"})
    assert r.status_code == 200, r.text
    src = db.get_video(r.json()["id"])["meta"]["source"]
    assert src["key"] == "Douyin:7600000000000000009" and src["url"] == link and src["caption"] == "chú thích"
    again = c.post(f"/api/channels/{cid}/audiostory", data={"url": link})
    assert again.status_code >= 400 and "đã làm" in again.text
    assert c.post(f"/api/channels/{cid}/audiostory", data={}).status_code >= 400
