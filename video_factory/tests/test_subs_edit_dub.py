"""Edited subtitles of a dubbed video are spoken too: the saved dub (made from the old lines) is dropped, so the
next run voices the changed lines again (2026-12-15: #84's "PPT" fix would have kept the old voice)."""
import json
import os
import tempfile

os.environ.setdefault("VF_DATA_DIR", tempfile.mkdtemp(prefix="vf_subsdub_"))

from fastapi.testclient import TestClient  # noqa: E402

from app import db, jobs, main  # noqa: E402


def test_saving_new_lines_drops_the_old_dub(monkeypatch):
    db.init()
    monkeypatch.setattr(jobs, "enqueue", lambda vid: None)
    cid = db.save_channel(None, "Sub", {"content_type": "vietsub", "dub": True})
    vid = db.create_video(cid, "x")
    db.update_video(vid, status="review")
    proj = jobs.project_dir(vid)
    (proj / "dub").mkdir(parents=True)
    (proj / "subs_vi.json").write_text(json.dumps(["làm PPT", "hai"]), encoding="utf-8")
    for f in ("final.mp4", "dub/dub.wav", "dub/spoken.json"):
        (proj / f).write_bytes(b"x")
    (proj / "dub" / "lines").mkdir()
    (proj / "dub" / "lines" / "line_0001.wav").write_bytes(b"x")
    r = TestClient(main.app, base_url="http://127.0.0.1").put(f"/api/videos/{vid}/subs", json={"lines": ["làm slide", "hai"]})
    assert r.status_code == 200, r.text
    assert not (proj / "dub" / "dub.wav").exists() and not (proj / "dub" / "spoken.json").exists()
    assert (proj / "dub" / "lines" / "line_0001.wav").exists()   # unchanged lines keep their voice
