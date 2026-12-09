"""The owner, 2026-12-07: pressing 'Nghe giọng' on the characters page rented a GPU. A sample never rents one."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from app import cast, config, db, jobs, main, rent


class PreviewNoRent(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        ch = {"id": 1, "config": {"where": {"voice": "rent"}, "language": "vi"}}
        self.p = [mock.patch.object(db, "get_channel", return_value=ch),
                  mock.patch.object(cast, "load", return_value=[{"name": "Thảo", "tts_voice": "duc"}]),
                  mock.patch.object(config, "DATA", self.d),
                  mock.patch.object(rent, "live", return_value=False)]
        for x in self.p:
            x.start()
        self.c = TestClient(main.app, base_url="http://127.0.0.1")

    def tearDown(self):
        for x in self.p:
            x.stop()

    def test_no_machine_rented_no_sample_read(self):
        with mock.patch.object(jobs, "preview_character") as made:
            r = self.c.post(f"/api/channels/1/cast/{cast.slug('Thảo')}/preview", json={})
        self.assertEqual(r.status_code, 400)
        self.assertIn("không tự thuê máy", r.json()["detail"])
        made.assert_not_called()

    def test_a_sample_heard_before_is_played_again(self):
        def make(ch, who, line, out):
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"RIFFwav")
        with mock.patch.object(rent, "live", return_value=True), mock.patch.object(jobs, "preview_character", side_effect=make):
            self.assertEqual(self.c.post(f"/api/channels/1/cast/{cast.slug('Thảo')}/preview", json={}).content, b"RIFFwav")
        with mock.patch.object(jobs, "preview_character") as made:   # no machine now: the kept one is played
            r = self.c.post(f"/api/channels/1/cast/{cast.slug('Thảo')}/preview", json={})
        self.assertEqual(r.content, b"RIFFwav")
        made.assert_not_called()


if __name__ == "__main__":
    unittest.main()


class VoiceClipPlayed(PreviewNoRent):
    def test_without_a_machine_the_voices_own_recording_is_played(self):
        d = self.d / "voices" / "duc"
        d.mkdir(parents=True)
        (d / "buon.mp3").write_bytes(b"sad")
        (d / "ke_thuong.mp3").write_bytes(b"plain")
        with mock.patch.object(config, "VOICES", self.d / "voices"), mock.patch.object(jobs, "preview_character") as made:
            r = self.c.post(f"/api/channels/1/cast/{cast.slug('Thảo')}/preview", json={})
        self.assertEqual((r.status_code, r.content), (200, b"plain"))
        made.assert_not_called()
