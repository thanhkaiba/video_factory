"""A dropped look at a drawing machine's history is waited out: the picture goes on being drawn there. Tập 4 (2026-12-07):
one unanswered poll of the 4090 over a Tailscale relay stopped the whole drawing stage, twice."""
import unittest
from unittest import mock

from app import http
from app.pipeline import images


class PollBlip(unittest.TestCase):
    def run_with(self, answers, grace=300):
        calls = iter(answers)

        def get_json(url, **kw):
            a = next(calls)
            if isinstance(a, Exception):
                raise a
            return a

        with mock.patch.object(images, "_base", return_value="http://peer:8188"), \
                mock.patch.object(images, "on_helper", return_value=False), \
                mock.patch.object(images, "keep_cool"), \
                mock.patch.object(images.http, "post_json", return_value={"prompt_id": "p1"}), \
                mock.patch.object(images.http, "get_json", side_effect=get_json), \
                mock.patch.object(images.http, "request", return_value=b"PNG"), \
                mock.patch.object(images, "POLL_GRACE", grace), \
                mock.patch.object(images.time, "sleep"):
            return images._comfy_run_once({"1": {"class_type": "SaveImage"}})

    def test_blips_then_the_picture(self):
        done = {"p1": {"status": {"completed": True}, "outputs": {"9": {"images": [{"filename": "a.png"}]}}}}
        got = self.run_with([http.HttpError("timed out"), http.HttpError("timed out"), {}, done])
        self.assertEqual(got, b"PNG")

    def test_gone_for_good_fails(self):
        with self.assertRaises(http.HttpError):   # comfy_run makes it an ImageError, as before
            self.run_with([http.HttpError("timed out")] * 5, grace=-1)


if __name__ == "__main__":
    unittest.main()
