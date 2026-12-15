"""#91 on the 4090 (2026-12-15): a Japanese listening line went to the Vietnamese voice (no sound), and Codex refused
the director's schema (optional properties), so that step was skipped."""
import tempfile
from pathlib import Path
from unittest import mock


def test_japanese_lines_get_a_japanese_voice():
    from app import jobs

    tmp = Path(tempfile.mkdtemp())
    scenes = [{"narration": "六時はちょっと早いです。", "speakers": []},
              {"narration": "Bạn đã cầm chìa khóa ra cửa thì đồng nghiệp gọi.", "speakers": []},
              {"narration": "Bánh xe lướt qua tấm biển 止まれ.", "speakers": []}]
    todo = [("ろくじはちょっとはやいです。", tmp / "000.wav"), (scenes[1]["narration"], tmp / "001.wav"),
            ("Bánh xe lướt qua tấm biển tô ma rê.", tmp / "002.wav")]
    calls = []

    def fake_synth(items, cfg, tick):
        calls.append((cfg.get("tts_engine"), [Path(o).stem for _, o in items]))
        for _, o in items:
            Path(o).write_bytes(b"")

    ch = {"id": 5, "config": {"language": "vi", "tts_engine": "vieneu", "character_voices": True}}
    with mock.patch.object(jobs, "_people", return_value={}), \
            mock.patch.object(jobs.tts, "synthesize", side_effect=fake_synth), \
            mock.patch.object(jobs.tts, "health", side_effect=lambda e: (e == "aivis", "")):
        try:
            jobs._voice_scenes(ch, scenes, todo, lambda n: None)
        except Exception:  # noqa: BLE001 - the room pass after reading needs ffmpeg and real wavs
            pass
    got = dict(calls)
    assert got["aivis"] == ["000"], calls
    assert got["vieneu"] == ["001", "002"], calls


def test_a_japanese_channel_keeps_its_own_voice():
    from app.pipeline import tts

    assert tts.japanese_voice({"language": "ja", "tts_engine": "aivis"}) is None
    assert not tts.japanese_only("Bánh xe lướt qua tấm biển 止まれ.")
    assert tts.japanese_only("[cười] いいですよ。")


def test_codex_gets_a_strict_schema_and_optional_nulls_go_away():
    from app import llm

    schema = {"type": "object", "properties": {
        "prompts": {"type": "array", "items": {"type": "object", "properties": {
            "i": {"type": "integer"}, "shot": {"type": "string", "enum": ["wide", "close"]}, "note": {"type": "string"}},
            "required": ["i"]}}},
        "required": ["prompts"]}
    s = llm._strict(schema)
    item = s["properties"]["prompts"]["items"]
    assert item["required"] == ["i", "shot", "note"] and item["additionalProperties"] is False
    assert item["properties"]["note"]["type"] == ["null", "string"] and None in item["properties"]["shot"]["enum"]
    assert item["properties"]["i"] == {"type": "integer"}
    assert s["additionalProperties"] is False
    data = {"prompts": [{"i": 1, "shot": None, "note": "x"}, {"i": 2, "shot": "wide", "note": None}]}
    assert llm._unnull(data, schema) == {"prompts": [{"i": 1, "note": "x"}, {"i": 2, "shot": "wide"}]}
    assert schema["properties"]["prompts"]["items"]["required"] == ["i"]   # the caller's schema is left as it was
