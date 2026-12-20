"""A video rendered on another of the owner's machines (app/peerrender.py): what is sent, rebuilt there, brought back."""
import hashlib
import shutil
import time
from pathlib import Path

import pytest

from app import config, peerjob, peerrender, proc
from app.pipeline import render


class FakeBox:
    """The lender's job API, in this process (no HTTP)."""
    base, headers = "http://lender", {}

    def __init__(self, store):
        self.store, self.sent = store, []

    def missing(self, shas):
        return [x for x in shas if not peerjob.has_blob(x)]

    def blob(self, path, sha="", known_missing=False):
        data = Path(path).read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        if not peerjob.has_blob(sha):
            peerjob.put_blob(sha, [data])
            self.sent.append(Path(path).name)
        return {"blob": sha, "ext": Path(path).suffix.lower()}

    def submit(self, kind, spec):
        self.submits = getattr(self, "submits", 0) + 1
        return self.store.submit(kind, spec, "me")["id"]

    def by_key(self, key):
        j = self.store.by_key(key, "me")
        return j["id"] if j else None

    def wait(self, jid, cb=None, timeout=0):
        for _ in range(6000):
            v = self.store.view(jid)
            if cb:
                cb(v)
            if v["status"] == "done":
                return v
            if v["status"] == "error":
                raise RuntimeError(v["error"])
            time.sleep(0.05)
        raise AssertionError("never ended")

    def fetch(self, jid, name, dest):
        shutil.copyfile(self.store.file(jid, name), dest)
        return Path(dest)

    def drop(self, jid):
        self.store.drop(jid)


@pytest.fixture()
def world(tmp_path, monkeypatch):
    data = tmp_path / "data"
    (data / "fonts").mkdir(parents=True)
    (data / "fonts" / "A.ttf").write_bytes(b"font")
    monkeypatch.setattr(config, "DATA", data)
    monkeypatch.setattr(config, "PROJECTS", data / "projects")
    proj = data / "projects" / "133"
    (proj / "images").mkdir(parents=True)
    (proj / "audio").mkdir()
    (proj / "images" / "001.png").write_bytes(b"pic")
    for i in range(3):
        (proj / "audio" / f"{i:03d}.wav").write_bytes(f"voice{i}".encode())
    (proj / "subs.ass").write_text("subs", encoding="utf-8")
    elsewhere = tmp_path / "music" / "bed.mp3"
    elsewhere.parent.mkdir()
    elsewhere.write_bytes(b"music")
    store = peerjob.Store()
    box = FakeBox(store)
    monkeypatch.setattr(peerjob, "box", lambda name, kind="": box)
    parts = {"motion": True, "maps": True, "relief": True, "sea": True, "depth": False}
    monkeypatch.setattr(peerjob, "render_parts", lambda: dict(parts))
    monkeypatch.setattr(peerjob, "find", lambda name, kind="": {"name": name, "can": dict(parts)})
    monkeypatch.setattr(peerrender, "_me", lambda: "me1660")
    monkeypatch.setattr(peerrender, "_fetch_big", lambda b, jid, name, dest, log: b.fetch(jid, name, dest))
    monkeypatch.setattr(proc, "media_duration", lambda p: 12.5)
    return proj, elsewhere, box


def test_the_lender_renders_the_same_scenes_and_the_video_comes_back(world, monkeypatch):
    proj, music, box = world
    seen = {}

    def fake_assemble(project, scenes, w, h, subs, mus, log, tick, fx=None):
        seen.update(project=project, scenes=scenes, size=(w, h), subs=subs, music=mus, fx=fx)
        for sc in scenes:   # every path the render reads is there, with the borrower's bytes
            assert Path(sc["image"]).read_bytes() == b"pic"
            assert Path(sc["audio"]).read_bytes().startswith(b"voice")
        assert Path(mus).read_bytes() == b"music"
        assert (Path(project) / "subs.ass").read_text(encoding="utf-8") == "subs"
        tick(0.5)
        (Path(project) / "final.mp4").write_bytes(b"VIDEO")
        return Path(project) / "final.mp4"

    monkeypatch.setattr(render, "assemble", fake_assemble)
    tl = [{"image": str(proj / "images" / "001.png"), "audio": str(proj / "audio" / f"{i:03d}.wav"), "dur": 4.0,
           "hold": 0, "cards": [{"kind": "stat", "text": "a/b"}]} for i in range(3)]
    out = peerrender.render_remote("DESKTOP-P2R8703", proj, tl, 1920, 1080, True, music, {"look": "warm", "secret": 1}, log=lambda m: None)
    assert out == proj / "final.mp4" and out.read_bytes() == b"VIDEO"
    assert seen["size"] == (1920, 1080) and seen["subs"] is True
    assert "secret" not in seen["fx"] and seen["fx"]["look"] == "warm"
    assert Path(seen["project"]).name == "peer_me1660_133"
    assert seen["scenes"][0]["cards"] == [{"kind": "stat", "text": "a/b"}]   # text with a slash is not a path
    assert box.sent.count("001.png") == 1   # a picture held through three scenes goes once


def test_a_second_render_sends_nothing_already_there(world, monkeypatch):
    proj, music, box = world
    monkeypatch.setattr(render, "assemble", lambda project, *a, **k: (Path(project) / "final.mp4").write_bytes(b"V") and Path(project) / "final.mp4")
    tl = [{"image": str(proj / "images" / "001.png"), "audio": str(proj / "audio" / "000.wav"), "dur": 4.0}]
    peerrender.render_remote("x", proj, tl, 1280, 720, False, None, {}, log=lambda m: None)
    n = len(box.sent)
    peerrender.render_remote("x", proj, tl, 1280, 720, False, None, {}, log=lambda m: None)
    assert len(box.sent) == n


def test_a_bad_path_from_the_borrower_is_refused(world):
    with pytest.raises(peerjob.JobError):
        peerrender.plan({"project": "p", "timeline": [{}], "files": [{"rel": "../../x", "blob": "0" * 64}]})
    with pytest.raises(peerjob.JobError):
        peerrender.plan({"project": "../p", "timeline": [{}]})


def test_the_render_machine_is_the_steps_or_the_videos(monkeypatch):
    from app import jobs

    assert jobs._render_peer("peer:DESKTOP-P2R8703", {}, {}) == "DESKTOP-P2R8703"
    assert jobs._render_peer("local", {"render_peer": "DESKTOP-P2R8703"}, {}) == "DESKTOP-P2R8703"
    assert jobs._render_peer("local", {}, {"render_peer": "B"}) == "B"
    assert jobs._render_peer("", {}, {}) == ""


def test_a_lender_without_this_machines_map_engine_is_refused(world, monkeypatch):
    proj, music, box = world
    monkeypatch.setattr(peerjob, "find", lambda name, kind="": {"name": name, "can": {"motion": True, "maps": False}})
    with pytest.raises(peerjob.PeerError, match="bản đồ"):
        peerrender.render_remote("x", proj, [{"image": str(proj / "images" / "001.png"), "dur": 1}], 1280, 720, False, None, {}, log=lambda m: None)
    monkeypatch.setattr(peerjob, "find", lambda name, kind="": {"name": name, "can": {"voxcpm": True}})
    with pytest.raises(peerjob.PeerError, match="bản cũ"):
        peerrender.render_remote("x", proj, [{"image": str(proj / "images" / "001.png"), "dur": 1}], 1280, 720, False, None, {}, log=lambda m: None)


def test_the_hash_of_an_unchanged_file_is_not_read_again(world, monkeypatch):
    proj, music, box = world
    from app import gpu_remote

    calls = []
    real = gpu_remote.sha256_file
    monkeypatch.setattr(gpu_remote, "sha256_file", lambda p: calls.append(p) or real(p))
    f = proj / "images" / "001.png"
    a = peerrender._sha(f)
    b = peerrender._sha(f)
    assert a == b and len(calls) == 1


def test_a_channel_keeps_its_peer_machines_when_saved(tmp_path, monkeypatch):
    from app import db

    assert "where_peer" in db.CHANNEL_DEFAULTS and "render_peer" in db.CHANNEL_DEFAULTS


def test_a_render_sent_again_joins_the_job_the_lender_already_has(world, monkeypatch):
    """A restart (or a stopped run queued again) sends the same render: it follows the job already on the lender,
    queued, rendering or done, instead of a second job behind it."""
    import threading

    proj, music, box = world
    go, calls = threading.Event(), []

    def slow(project, *a, **k):
        calls.append(1)
        go.wait(10)
        (Path(project) / "final.mp4").write_bytes(b"V")
        return Path(project) / "final.mp4"

    monkeypatch.setattr(render, "assemble", slow)
    tl = [{"image": str(proj / "images" / "001.png"), "audio": str(proj / "audio" / "000.wav"), "dur": 4.0}]
    first = threading.Thread(target=lambda: peerrender.render_remote("x", proj, tl, 1280, 720, False, None, {}, log=lambda m: None))
    first.start()
    for _ in range(200):
        if calls:
            break
        time.sleep(0.02)
    said = []
    second = threading.Thread(target=lambda: peerrender.render_remote("x", proj, tl, 1280, 720, False, None, {}, log=said.append))
    second.start()
    time.sleep(0.3)
    go.set()
    first.join(10); second.join(10)
    assert box.submits == 1 and len(calls) == 1
    assert any("không gửi lại" in m for m in said)


def test_a_video_already_brought_back_is_not_sent_again(world, monkeypatch):
    """After a restart the render step runs again for a video already back here and waiting for its check: the same
    inputs give the same video, nothing goes to the lender."""
    proj, music, box = world
    made = []
    monkeypatch.setattr(render, "assemble", lambda project, *a, **k: made.append(1) or (Path(project) / "final.mp4").write_bytes(b"V" * 2000) and Path(project) / "final.mp4")
    tl = [{"image": str(proj / "images" / "001.png"), "audio": str(proj / "audio" / "000.wav"), "dur": 4.0}]
    peerrender.render_remote("x", proj, tl, 1280, 720, False, None, {}, log=lambda m: None)
    said = []
    out = peerrender.render_remote("x", proj, tl, 1280, 720, False, None, {}, log=said.append)
    assert out.read_bytes() == b"V" * 2000 and box.submits == 1 and len(made) == 1
    assert any("dùng lại" in m for m in said)
    (proj / "audio" / "000.wav").write_bytes(b"new voice")   # a changed input: rendered again
    peerrender.render_remote("x", proj, tl, 1280, 720, False, None, {}, log=lambda m: None)
    assert box.submits == 2


def test_a_job_given_up_whose_drop_failed_is_never_joined(world, monkeypatch):
    """#133 (2026-12-20): cancelled while the lender uploaded, the DELETE timed out, the next send followed the old job."""
    proj, music, box = world
    monkeypatch.setattr(render, "assemble", lambda project, *a, **k: (Path(project) / "final.mp4").write_bytes(b"V" * 2000) and Path(project) / "final.mp4")
    monkeypatch.setattr(box, "drop", lambda jid: None)   # the drop never gets through
    tl = [{"image": str(proj / "images" / "001.png"), "audio": str(proj / "audio" / "000.wav"), "dur": 4.0}]
    peerrender.render_remote("x", proj, tl, 1280, 720, False, None, {}, log=lambda m: None)
    (proj / "final.key").unlink()   # (the video is wanted again)
    said = []
    peerrender.render_remote("x", proj, tl, 1280, 720, False, None, {}, log=said.append)
    assert box.submits == 2 and not any("không gửi lại" in m for m in said)


def test_depth_here_only_matters_to_a_video_that_asks_for_it(world, monkeypatch):
    # 2026-12-21: installing 2.5D on the 1660 stopped every render sent to the 4090, parallax or not
    proj, music, box = world
    monkeypatch.setattr(peerjob, "render_parts", lambda: {"motion": True, "maps": True, "relief": True, "sea": True, "depth": True})
    monkeypatch.setattr(render, "assemble", lambda project, *a, **k: (Path(project) / "final.mp4").write_bytes(b"V") and Path(project) / "final.mp4")
    tl = [{"image": str(proj / "images" / "001.png"), "audio": str(proj / "audio" / "000.wav"), "dur": 4.0}]
    assert peerrender.render_remote("x", proj, tl, 1280, 720, False, None, {}, log=lambda m: None) == proj / "final.mp4"
    with pytest.raises(peerjob.PeerError, match="2.5D"):
        peerrender.render_remote("x", proj, tl, 1280, 720, False, None, {"parallax": True, "look": "x"}, log=lambda m: None)
