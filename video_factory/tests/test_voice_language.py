"""A German channel's villagers were cast with ElevenLabs voices this app designed for Vietnamese grandmothers
(channel 63, 2026-12-17): the casting now sees only the designed voices of the channel's own language."""
import unittest
from unittest import mock

from app.pipeline import tts


class VoiceLanguageTest(unittest.TestCase):
    V = [{"id": "a", "name": "Roger", "_lang": ""}, {"id": "b", "name": "Bà Mận · video 59", "_lang": "vi"},
         {"id": "c", "name": "Hilde · video 129", "_lang": "de"}]

    def test_only_the_channels_language(self):
        self.assertEqual([v["id"] for v in tts._for_language(self.V, {"language": "de"})], ["a", "c"])
        self.assertEqual([v["id"] for v in tts._for_language(self.V, {"language": "vi"})], ["a", "b"])
        self.assertNotIn("_lang", tts._for_language(self.V, {"language": "vi"})[0])

    def test_a_label_says_the_language(self):
        self.assertEqual(tts._designed_lang({"vf": "1", "lang": "de"}), "de")
        self.assertEqual(tts._designed_lang({"gender": "male"}), "")

    def test_an_older_voice_takes_its_videos_channel_language(self):
        with mock.patch("app.db.get_video", return_value={"channel_id": 1}), \
                mock.patch("app.db.get_channel", return_value={"config": {"language": "vi"}}):
            self.assertEqual(tts._designed_lang({"vf": "1", "video": "59"}), "vi")


    def test_a_voice_whose_video_is_gone_goes_by_its_name(self):
        with mock.patch("app.db.get_video", return_value=None):
            self.assertEqual(tts._designed_lang({"vf": "1", "video": "48"}, "Bà Tư · video 48"), "vi")
            self.assertEqual(tts._designed_lang({"vf": "1", "video": "48"}, "Hilde · video 48"), "")


if __name__ == "__main__":
    unittest.main()
