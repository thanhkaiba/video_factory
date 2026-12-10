"""One person, many names: an outfit or age variant ("Cường (áo trắng)") is its base character for the voice.
Tập 5 (2026-12-10) listed Cường under three names and the voice step was about to design three voices for one man."""
import unittest
from unittest import mock

from app import cast, jobs, voicedesign

ROSTER = [
    {"name": "Cường", "look": "army-green shirt", "timbre": "man"},
    {"name": "Cường (áo trắng)", "look": "white shirt", "timbre": "man"},
    {"name": "Cường (áo may ô)", "look": "undershirt", "timbre": "man"},
    {"name": "Khoát (lúc trẻ)", "look": "young", "variant_of": "Ông Khoát"},
    {"name": "Ông Khoát", "look": "old"},
    {"name": "Ba (thợ rèn)", "look": "a smith with no base in the cast"},
    {"name": "Hạnh", "look": "girl", "timbre": "young_woman"},
]


class Person(unittest.TestCase):
    def test_a_variant_is_its_base(self):
        self.assertEqual(cast.person("Cường (áo trắng)", ROSTER), "Cường")
        self.assertEqual(cast.person("Cường (áo may ô)", ROSTER), "Cường")
        self.assertEqual(cast.person("Khoát (lúc trẻ)", ROSTER), "Ông Khoát")   # by variant_of, the names differ

    def test_a_plain_name_and_a_bracket_without_a_base_stay(self):
        self.assertEqual(cast.person("Cường", ROSTER), "Cường")
        self.assertEqual(cast.person("Hạnh", ROSTER), "Hạnh")
        self.assertEqual(cast.person("Ba (thợ rèn)", ROSTER), "Ba (thợ rèn)")   # a person of their own


class VoiceStep(unittest.TestCase):
    def test_a_variant_speaks_with_its_persons_voice(self):
        ch = {"id": 1, "config": {}}
        sb = {"voices": {cast.slug("Cường"): {"voice": "v_cuong", "name": "Cường"}}}
        with mock.patch.object(cast, "load", return_value=[dict(c) for c in ROSTER]):
            people = jobs._people(ch, sb)
        self.assertEqual(people[cast.slug("Cường (áo trắng)")]["tts_voice"], "v_cuong")
        self.assertEqual(people[cast.slug("Cường (áo may ô)")]["tts_voice"], "v_cuong")

    def test_one_voice_is_designed_for_one_man_under_three_names(self):
        ch = {"id": 1, "config": {"voice_api": True, "character_voices": True}}
        scenes = [{"speakers": ["Cường"]}, {"speakers": ["Cường (áo trắng)"]}, {"speakers": ["Cường (áo may ô)"]},
                  {"speakers": ["Hạnh"]}]
        seen = {}

        def make(ch_, vid, engine, need, scenes_, folder, log, keep=()):
            seen["need"] = [c["name"] for c in need]
            return {}

        with mock.patch.object(cast, "load", return_value=[dict(c) for c in ROSTER]), \
                mock.patch.object(jobs.script, "has_key", return_value=True), \
                mock.patch.object(jobs.tts, "engine_for", return_value="elevenlabs_v4"), \
                mock.patch.object(jobs.tts, "voice_catalog", return_value=[]), \
                mock.patch.object(voicedesign, "make", side_effect=make):
            jobs.cast_voices(ch, {"_video": 0}, scenes, lambda *a: None)
        self.assertEqual(sorted(seen["need"]), ["Cường", "Hạnh"])

    def test_the_voice_design_hears_all_the_lines_of_the_man(self):
        scenes = [{"speakers": ["Cường"], "narration": "“Nhà tôi sáu miệng ăn.”", "speech": [{"who": "Cường"}]},
                  {"speakers": ["Cường (áo trắng)"], "narration": "“Thôi thì thôi!”", "speech": [{"who": "Cường (áo trắng)"}]}]
        said = voicedesign._lines_of(scenes, "Cường", ROSTER)
        self.assertEqual(len(said), 2)


if __name__ == "__main__":
    unittest.main()
