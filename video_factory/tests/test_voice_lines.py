"""A scene that is nothing but one character's quoted line is read in that character's voice, not the narrator's."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock


class OneLineSceneTest(unittest.TestCase):
    def test_a_scene_of_one_quote_goes_to_its_speaker(self):
        from app import jobs

        tmp = Path(tempfile.mkdtemp())
        scenes = [{"narration": "Ngày ra giêng, cái cọc bay qua rào.", "speakers": []},
                  {"narration": "“Vườn của tôi.”", "speakers": ["Huệ"], "speech": [{"who": "Huệ", "delivery": "angry"}]}]
        todo = [(sc["narration"], tmp / f"{i:03d}.wav") for i, sc in enumerate(scenes)]
        people = {"hue": {"name": "Huệ", "tts_voice": "el_yuna"}}
        calls = []

        def fake_synth(items, cfg, tick):
            calls.append((cfg.get("tts_voice") or "", [str(o) for _, o in items]))
            for _, o in items:
                Path(o).write_bytes(b"")

        ch = {"id": 1, "config": {"tts_engine": "edge", "tts_voice": "quang_manh", "character_voices": True, "voice_direction": True}}
        with mock.patch.object(jobs, "_people", return_value=people), \
                mock.patch.object(jobs.tts, "synthesize", side_effect=fake_synth), \
                mock.patch.object(jobs.tts, "engine_for", return_value="edge"), \
                mock.patch.object(jobs.tts, "directed", side_effect=lambda t, d, c: t):
            try:
                jobs._voice_scenes(ch, scenes, todo, lambda n: None)
            except Exception:  # noqa: BLE001 - the joining after reading needs ffmpeg and real wavs; the reading is what is checked
                pass
        by_voice = {v: outs for v, outs in calls}
        self.assertIn("el_yuna", by_voice, calls)
        self.assertTrue(any("001_s0" in o for o in by_voice["el_yuna"]), calls)
        self.assertTrue(all("001" not in o for o in by_voice.get("quang_manh", []) + by_voice.get("", [])), calls)


if __name__ == "__main__":
    unittest.main()
