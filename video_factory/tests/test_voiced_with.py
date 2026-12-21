"""A line read with another voice than the channel's now is read again (#137: 12 opening lines in a woman's voice)."""
from app import jobs


def test_the_voice_a_line_is_read_with_names_engine_voice_and_cast(monkeypatch):
    monkeypatch.setattr(jobs.tts, "engine_for", lambda cfg: cfg.get("tts_engine") or "elevenlabs")
    a = jobs.voiced_with({"tts_engine": "voxcpm", "tts_voice": "el_piotr_pl"})
    assert a == "voxcpm:el_piotr_pl"
    assert jobs.voiced_with({"tts_voice": "21m00Tcm4TlvDq8ikWAM"}) != a
    assert jobs.voiced_with({"tts_engine": "voxcpm", "tts_voice": "el_piotr_pl", "character_voices": True}) != a


def test_the_voice_step_reads_again_what_another_voice_read():
    import inspect

    src = inspect.getsource(jobs)
    assert 'sc.get("voiced_with") not in (None, now_voice)' in src and 'sc["voiced_with"] = now_voice' in src
