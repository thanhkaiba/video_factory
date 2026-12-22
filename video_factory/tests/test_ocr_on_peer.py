"""A long film's on-screen lines read on another of the owner's machines (2026-12-22: "cho 4090 chạy full luôn")."""
import json

from app import gpu_remote, jobs, peerjob
from app.pipeline import vietsub as v


class Box:
    peer = "4090"

    def __init__(self, code=0, frames=1):
        self.code, self.frames, self.sent, self.dropped = code, frames, [], []

    def blob(self, p):
        return {"blob": "ab" * 32 if p.suffix == ".mp4" else "cd" * 32, "ext": p.suffix}

    def submit(self, kind, spec):
        self.sent.append((kind, spec))
        return "j1"

    def wait(self, jid, on_progress=None, timeout=0):
        on_progress({"status": "running"})
        return {"result": {"code": self.code, "tail": ["ERROR hỏng"]}}

    def fetch(self, jid, name, dest):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("DONE 5\nDONE 40\n" if name == "log.txt" else json.dumps({"W": 1, "H": 1, "frames": [{"time": 0}] * self.frames}), encoding="utf-8")
        return dest

    def drop(self, jid):
        self.dropped.append(jid)


def _use(monkeypatch, box):
    monkeypatch.setattr(peerjob, "find", lambda name="", kind="": {"name": name})
    monkeypatch.setattr(peerjob, "box", lambda name, kind="": box)
    monkeypatch.setattr(v, "_worker", lambda job, work, tick=None: {"here": True})


def test_read_there_with_this_machines_reader(monkeypatch, tmp_path):
    box, ticks = Box(), []
    _use(monkeypatch, box)
    f = tmp_path / "source.mp4"
    f.write_bytes(b"x")
    got = v._ocr({"mode": "ocr", "video": str(f), "every": 0.25}, tmp_path / "w", ticks.append, "4090", lambda m: None)
    from app.pipeline import privacy
    assert json.loads((tmp_path / "w" / "job_ocr.json").read_text(encoding="utf-8"))["every"] == 0.25 and "every" in __import__("inspect").getsource(privacy)
    kind, spec = box.sent[0]
    assert got["frames"] and kind == "cmd" and "vietsub_worker.py" in [x["name"] for x in spec["files"]] and "%" not in spec["script"].replace("%VIDEO%", "%")
    assert spec["fetch"][0] in spec["script"] and box.dropped == ["j1"]
    assert v._ocr({"mode": "ocr", "video": str(f)}, tmp_path, ticks.append) == {"here": True}   # (no other machine asked)


def test_read_here_when_that_machine_cannot(monkeypatch, tmp_path):
    f = tmp_path / "source.mp4"
    f.write_bytes(b"x")
    said = []
    _use(monkeypatch, Box(code=3))
    assert v._ocr({"mode": "ocr", "video": str(f)}, tmp_path, lambda n: None, "4090", said.append) == {"here": True} and "4090" in said[0]
    monkeypatch.setattr(peerjob, "find", lambda *a, **k: (_ for _ in ()).throw(peerjob.PeerError("tắt")))
    assert v._ocr({"mode": "ocr", "video": str(f)}, tmp_path, lambda n: None, "4090", said.append) == {"here": True}


def test_the_machine_is_the_voice_steps():
    assert jobs._voice_peer({"where": {"voice": "peer"}, "where_peer": {"voice": "4090"}}) == "4090"
    assert jobs._voice_peer({"where": {"voice": "local"}, "where_peer": {"voice": "4090"}}) == "" and jobs._voice_peer({}) == ""
