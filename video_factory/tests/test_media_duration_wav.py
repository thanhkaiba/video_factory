import tempfile, unittest, wave
from pathlib import Path
from unittest import mock

from app import proc


class WavDurationWithoutFfprobe(unittest.TestCase):
    def test_a_plain_wav_is_read_from_its_header(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "a.wav"
            with wave.open(str(f), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(b"\0\0" * 48000 * 3)
            with mock.patch.object(proc, "run", side_effect=AssertionError("ffprobe started")):
                self.assertAlmostEqual(proc.media_duration(f), 3.0, places=3)

    def test_anything_else_still_goes_to_ffprobe(self):
        with mock.patch.object(proc, "run", return_value='{"format": {"duration": "2.5"}}') as r:
            self.assertEqual(proc.media_duration("x.mp3"), 2.5)
            r.assert_called_once()


if __name__ == "__main__":
    unittest.main()
