"""The voice step on ElevenLabs: each speaking character gets a voice designed for them (owner, 2026-12-09: "dùng API tạo
giọng đi, nhưng giọng không phải vx4")."""
from tests import isolate

isolate.data("vf_voicedesign_test_")

import base64  # noqa: E402
import json  # noqa: E402
import tempfile  # noqa: E402
import unittest  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest import mock  # noqa: E402

from app import config, http, jobs, steps, voicedesign  # noqa: E402


class VoiceDesign(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.dir = Path(tempfile.mkdtemp())

    def fake_request(self, url, method="GET", body=None, headers=None, timeout=0, params=None):
        self.calls.append((method, url, body))
        if url.endswith("/text-to-voice/design"):
            return json.dumps({"text": body["text"], "previews": [
                {"audio_base_64": base64.b64encode(b"mp3-%d" % k).decode(), "generated_voice_id": f"gen{k}", "media_type": "audio/mpeg",
                 "duration_secs": 5, "language": "vi"} for k in range(3)]}).encode()
        if url.endswith("/text-to-voice"):
            return json.dumps({"voice_id": "AbCdEfGhIjKlMnOpQrSt"}).encode()
        raise AssertionError(url)

    def words(self, ch, people, scenes, narrator=False):
        return {c["name"]: {"description": f"{c['name']}: a northern Vietnamese woman of seventy, husky and slow", "sample": "x" * 150}
                for c in people}

    def test_a_character_gets_a_voice_made_for_them(self):
        with mock.patch.object(voicedesign, "_key", return_value="k"), mock.patch.object(voicedesign, "write", self.words), \
                mock.patch.object(http, "request", self.fake_request), mock.patch.object(voicedesign.costs, "add_api"):
            got = voicedesign.make({"id": 1, "config": {}}, 47, "elevenlabs_v4", [{"name": "Bà Tư"}], [], self.dir, lambda m: None)
        self.assertEqual(got["Bà Tư"]["voice"], "AbCdEfGhIjKlMnOpQrSt")
        self.assertEqual(len(got["Bà Tư"]["previews"]), 3)   # kept for the owner to hear
        self.assertTrue((self.dir / got["Bà Tư"]["previews"][0]).read_bytes().startswith(b"mp3-"))
        design = next(b for m, u, b in self.calls if u.endswith("/design"))
        self.assertEqual(design["model_id"], "eleven_ttv_v3")
        create = next(b for m, u, b in self.calls if u.endswith("/text-to-voice"))
        self.assertEqual((create["generated_voice_id"], create["labels"]["vf"]), ("gen0", "1"))

    def test_a_full_account_gives_up_only_the_apps_own_old_voices(self):
        state = {"full": True}
        voices = [{"voice_id": "OwnersVoice000000000", "labels": {}, "created_at_unix": 1},
                  {"voice_id": "AppVoiceOld000000000", "labels": {"vf": "1"}, "created_at_unix": 2, "name": "old"},
                  {"voice_id": "AppVoiceUsed00000000", "labels": {"vf": "1"}, "created_at_unix": 0, "name": "used"}]

        def req(url, method="GET", body=None, headers=None, timeout=0, params=None):
            self.calls.append((method, url, body))
            if url.endswith("/text-to-voice") and state["full"]:
                raise http.HttpError("400 voice_limit_reached")
            if url.endswith("/voices") and method == "GET":
                return json.dumps({"voices": voices}).encode()
            if method == "DELETE":
                state["full"] = False
                return b"{}"
            return self.fake_request(url, method, body, headers, timeout)

        with mock.patch.object(voicedesign, "_key", return_value="k"), mock.patch.object(voicedesign, "write", self.words), \
                mock.patch.object(http, "request", req), mock.patch.object(voicedesign.costs, "add_api"):
            got = voicedesign.make({"id": 1, "config": {}}, 47, "elevenlabs_v4", [{"name": "Thịnh"}], [], self.dir, lambda m: None,
                                   keep={"AppVoiceUsed00000000"})
        self.assertIn("Thịnh", got)
        self.assertEqual([u for m, u, b in self.calls if m == "DELETE"], [f"{voicedesign.API}/voices/AppVoiceOld000000000"])

    def test_the_voice_step_offers_elevenlabs_and_runs_it_with_no_voxcpm_voice(self):
        cfg = {"tts_engine": "voxcpm", "tts_voice": "quang_manh", "language": "vi", "where": {"voice": "peer"}}
        with mock.patch.object(steps, "voice_api", return_value="elevenlabs_v4"):
            need = steps.needs("voice", cfg, {})
        self.assertIn("api", need["kinds"])
        self.assertEqual(need["api"], "elevenlabs_v4")
        c = steps.apply(dict(cfg), "voice", "api:elevenlabs_v4")
        self.assertEqual((c["tts_engine"], c["voice_api"], c["tts_voice"], c["where"]["voice"]), ("elevenlabs_v4", True, "", "local"))
        self.assertIn("ElevenLabs", steps.label("api:elevenlabs_v4"))

    def test_a_voxcpm_voice_is_not_given_to_elevenlabs(self):
        people = [{"name": "Cường", "tts_voice": "vx4_cuong"}, {"name": "Huệ", "tts_voice": "AbCdEfGhIjKlMnOpQrSt"}]
        with mock.patch.object(jobs.cast, "load", return_value=people):
            got = jobs._people({"id": 1, "config": {"voice_api": True}})
        self.assertEqual(got[jobs.cast.slug("Cường")]["tts_voice"], "")
        self.assertEqual(got[jobs.cast.slug("Huệ")]["tts_voice"], "AbCdEfGhIjKlMnOpQrSt")

    def test_the_narrator_is_made_once_per_channel(self):
        with mock.patch.object(voicedesign, "NARRATORS", self.dir / "n.json"), \
                mock.patch.object(voicedesign, "make", return_value={"Người kể chuyện": {"voice": "NarratorVoice0000000"}}) as mk:
            self.assertEqual(voicedesign.narrator({"id": 3, "config": {}}, 47, "elevenlabs_v4", [], self.dir, print), "NarratorVoice0000000")
            self.assertEqual(voicedesign.narrator({"id": 3, "config": {}}, 48, "elevenlabs_v4", [], self.dir, print), "NarratorVoice0000000")
        self.assertEqual(mk.call_count, 1)


if __name__ == "__main__":
    unittest.main()
