"""source_audio "speech": only the original speech is kept under the dub (no copyrighted film music)."""
from pathlib import Path

from app.pipeline import dub, vietsub


def test_speech_mode_asks_the_separator_for_the_vocals(tmp_path, monkeypatch):
    (tmp_path / "orig.wav").write_bytes(b"x")
    seen = {}

    def fake_worker(job, work, tick):
        seen.update(job)
        out = Path(job["out_dir"]) / "stem.wav"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"v")
        return {"background": str(out)}

    monkeypatch.setattr(vietsub, "_worker", fake_worker)
    got = dub.background(tmp_path / "src.mp4", "speech", tmp_path)
    assert seen["stem"] == "Vocals" and got.name == "speech.wav" and got.read_bytes() == b"v"
    assert dub.LEVEL["speech"] < dub.LEVEL["separate"]


def test_separate_still_keeps_the_music_and_duck_is_the_original(tmp_path, monkeypatch):
    (tmp_path / "orig.wav").write_bytes(b"x")
    monkeypatch.setattr(vietsub, "_worker", lambda job, work, tick: (Path(job["out_dir"]).mkdir(parents=True, exist_ok=True), (Path(job["out_dir"]) / "i.wav").write_bytes(b"i"), {"background": str(Path(job["out_dir"]) / "i.wav")})[2] if job["stem"] == "Instrumental" else None)
    assert dub.background(tmp_path / "src.mp4", "separate", tmp_path).name == "background.wav"
    assert dub.background(tmp_path / "src.mp4", "duck", tmp_path).name == "orig.wav"
    assert dub.background(tmp_path / "src.mp4", "mute", tmp_path) is None


def test_channel_volume_overrides_the_mode_level():
    assert dub.level({}, "check") == dub.LEVEL["check"]
    assert dub.level({"source_volume": 5}, "check") == 0.05
    assert dub.level({"source_volume": "x"}, "duck") == dub.LEVEL["duck"]
