from app import config
from app.pipeline import script


def test_measured_rate_replaces_the_language_default(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path)
    cfg = {"language": "ro", "format": "long", "tts_engine": "elevenlabs", "voice_api": "OlBp4oyr3FBAGEAtJOnU", "duration_min": 20, "duration_sec": 50}
    default = script.units_per_sec(cfg)
    assert script.note_rate(cfg, 136, 3381, 2512) == round(3381 / 2512, 4)
    assert script.note_rate(cfg, 136, 3381, 2512) == round(3381 / 2512, 4)   # rendered again: still one video
    assert script.units_per_sec(cfg) == round(3381 / 2512, 4) != default
    assert script._budget(cfg)[0] == int(1200 * 3381 / 2512)
    other = {**cfg, "voice_api": "someone-else"}
    assert script.units_per_sec(other) == default


def test_shorts_are_not_measured(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path)
    assert script.note_rate({"language": "ro", "format": "short"}, 1, 300, 50) is None
