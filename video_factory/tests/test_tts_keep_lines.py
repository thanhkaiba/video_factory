"""A retry of the dub keeps the Edge lines already read (#68, 2026-12-14: one line failed, the retry asked all 99 again
from a throttled service); a line whose text or voice changed is read again."""
import sys
import types

sys.path.insert(0, "engine_workers")
import vietsub_worker as w  # noqa: E402

calls = []


class Fake:
    def __init__(self, text, voice, **k):
        self.text = text

    async def save(self, path):
        calls.append(self.text)
        with open(path, "wb") as f:
            f.write(b"x")


def test_retry_reads_only_what_is_missing_or_changed(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "edge_tts", types.SimpleNamespace(Communicate=Fake))
    job = {"lines": [{"i": 0, "text": "a"}, {"i": 1, "text": "b"}], "voice": "v", "rate": "+0%", "out_dir": str(tmp_path)}
    calls.clear()
    assert len(w.do_tts(job)["files"]) == 2 and calls == ["a", "b"]
    calls.clear()
    (tmp_path / "line_0001.mp3").unlink()
    w.do_tts(job)
    assert calls == ["b"]
    calls.clear()
    w.do_tts({**job, "lines": [{"i": 0, "text": "a2"}, {"i": 1, "text": "b"}]})
    assert calls == ["a2"]
    calls.clear()
    w.do_tts({**job, "voice": "other"})
    assert sorted(calls) == ["a", "b"]


def test_a_folder_from_before_keeps_its_lines(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "edge_tts", types.SimpleNamespace(Communicate=Fake))
    (tmp_path / "line_0000.mp3").write_bytes(b"old")
    calls.clear()
    w.do_tts({"lines": [{"i": 0, "text": "a"}, {"i": 1, "text": "b"}], "voice": "v", "rate": "+0%", "out_dir": str(tmp_path)})
    assert calls == ["b"]


def test_dub_on_vieneu_reads_only_new_or_changed_lines(tmp_path, monkeypatch):
    from app.pipeline import dub, tts

    asked = []

    def synth(items, cfg, tick):
        asked.append((cfg["tts_voice"], [t for t, _ in items]))
        for _, out in items:
            out.write_bytes(b"RIFF")

    monkeypatch.setattr(tts, "_vieneu_synth", synth)
    cfg = {"dub_voice": "vieneu/Hải Đăng"}
    files = dub._speak({0: "một", 1: "hai"}, cfg, tmp_path)
    assert sorted(files) == [0, 1] and files[0].suffix == ".wav" and asked == [("Hải Đăng", ["một", "hai"])]
    asked.clear()
    dub._speak({0: "một", 1: "hai đã sửa"}, cfg, tmp_path)
    assert asked == [("Hải Đăng", ["hai đã sửa"])]
    asked.clear()
    dub._speak({0: "một", 1: "hai đã sửa"}, {"dub_voice": "vieneu/Trúc Ly"}, tmp_path)
    assert asked == [("Trúc Ly", ["một", "hai đã sửa"])]
    assert dub.voice_name({"dub_voice": "vieneu/Trúc Ly"}) == "Trúc Ly (VieNeu)" and dub.voice_name({}) == "vi-VN-HoaiMyNeural"
