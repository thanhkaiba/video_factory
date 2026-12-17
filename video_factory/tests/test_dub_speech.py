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


def _run_checked(tmp_path, monkeypatch, spans):
    import numpy as np

    from app.pipeline import musiccheck

    (tmp_path / "background.wav").write_bytes(b"i")
    (tmp_path / "speech.wav").write_bytes(b"v")
    n = dub.RATE
    monkeypatch.setattr(musiccheck, "decode", lambda p, rate: np.full(n, 0.5 if p.name == "speech.wav" else 0.0, dtype=np.float32))
    monkeypatch.setattr(musiccheck, "check", lambda *a, **k: spans)
    said = []
    out = dub._checked(tmp_path / "orig.wav", tmp_path, lambda f: None, {"source_audio": "check"}, said.append)
    return out, said


def test_music_that_could_not_be_checked_takes_the_original_voices_with_it(tmp_path, monkeypatch):
    import wave

    import numpy as np

    out, said = _run_checked(tmp_path, monkeypatch, [{"start": 0.0, "end": 1.0, "claimed": True, "found": [], "why": "không kiểm tra được"}])
    with wave.open(str(out)) as w:
        pcm = np.frombuffer(w.readframes(w.getnframes()), np.int16)
    assert not pcm.any() and any("bỏ luôn giọng gốc" in m for m in said)


def test_a_found_song_keeps_the_original_voices(tmp_path, monkeypatch):
    import wave

    import numpy as np

    out, said = _run_checked(tmp_path, monkeypatch, [{"start": 0.0, "end": 1.0, "claimed": True, "found": [{"title": "x"}], "why": "khớp bài"}])
    with wave.open(str(out)) as w:
        pcm = np.frombuffer(w.readframes(w.getnframes()), np.int16)
    assert pcm.any() and not any("bỏ luôn giọng gốc" in m for m in said)
