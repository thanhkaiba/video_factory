"""A review that runs on is stopped and what it checked is kept (owner, 2026-12-09: "Để tránh agent review ảnh lan man
hoặc quá tiểu tiết thì nên có cơ chế timeout review")."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import isolate

isolate.data("vf_reviewtimeout_")

from PIL import Image  # noqa: E402

from app import config, llm, sets  # noqa: E402
from app.pipeline import script  # noqa: E402


class ReviewTimeoutTest(unittest.TestCase):
    def setUp(self):
        self.pic = Path(tempfile.mkdtemp()) / "p.png"
        Image.new("RGB", (64, 48), "gray").save(self.pic)

    def test_the_limit_holds_only_inside_and_caps_the_cli(self):
        self.assertEqual(llm._timeout(), float(llm.CLI_TIMEOUT))
        with llm.time_limit(90):
            self.assertEqual(llm._timeout(), 90.0)
        self.assertEqual(llm._timeout(), float(llm.CLI_TIMEOUT))

    def test_a_cli_review_past_its_limit_raises_review_timeout(self):
        def slow(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))
        with mock.patch("app.proc.call", side_effect=slow), mock.patch.object(llm, "_cli_env", return_value=(None, lambda: None)), \
                mock.patch.object(llm, "_given", return_value=""):
            with llm.time_limit(45), self.assertRaises(llm.ReviewTimeout):
                llm._run_cli_once(["claude"], "", Path("."), "Claude Code")
            with self.assertRaises(llm.LLMError) as e:   # no review limit: the old message, not a review timeout
                llm._run_cli_once(["claude"], "", Path("."), "Claude Code")
            self.assertNotIsInstance(e.exception, llm.ReviewTimeout)

    def test_the_picture_is_kept_when_its_review_runs_on(self):
        with mock.patch.object(script, "_check_image_scored", side_effect=llm.ReviewTimeout("slow")):
            ok, why, score = script.check_image_scored(self.pic, {"image_prompt": "x", "narration": "y"})
        self.assertTrue(ok)
        self.assertIn("giữ ảnh", why)

    def test_the_clip_and_the_sheet_too(self):
        with mock.patch.object(script, "_check_clip", side_effect=llm.ReviewTimeout("slow")):
            self.assertEqual(script.check_clip(self.pic, {"video_prompt": "x"}), (True, ""))
        with mock.patch.object(sets, "_check_set_ask", side_effect=llm.ReviewTimeout("slow")):
            with self.assertRaises(llm.ReviewTimeout):   # draw_sets catches it and keeps the sheet ("Chưa kiểm được")
                sets._check_set({"id": 1}, {"look": "x"}, {"front": self.pic})

    def test_the_limit_is_a_setting(self):
        with mock.patch.object(config, "get", side_effect=lambda k, d=None: 60 if k == "review_timeout" else d):
            self.assertEqual(script.review_limit(), 60.0)
            self.assertEqual(script.review_limit(1.5), 90.0)


if __name__ == "__main__":
    unittest.main()
