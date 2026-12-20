"""The owner, 2026-12-07: "tôi không thuê GPU" - a video run only to draw its pictures rents nothing and stops after
its pictures."""
import unittest
from unittest import mock

from app import gates, jobs


class PicturesOnlyTest(unittest.TestCase):
    def test_the_mark_is_read_from_the_video(self):
        self.assertTrue(jobs.pictures_only({"meta": {"pictures_only": True}}))
        self.assertFalse(jobs.pictures_only({"meta": {}}))
        self.assertFalse(jobs.pictures_only(None))

    def test_it_stops_at_the_pictures_with_the_mark_taken_off(self):
        saved = {}
        with mock.patch.object(jobs.db, "get_video", return_value={"id": 1, "meta": {"pictures_only": True, "hub": "x"}}), \
             mock.patch.object(jobs.db, "update_video", side_effect=lambda vid, **f: saved.update(f)):
            with self.assertRaises(gates.GateStop):
                jobs._pictures_stop(1)
        self.assertEqual(saved["meta"], {"hub": "x"})   # going on from the stop makes the rest as usual

    def test_a_stepwise_video_draws_before_its_voices_too(self):
        """RO #139, 2026-12-20: the owner wanted pictures and thumbnail first (ElevenLabs credits run out fast); the
        stepwise branch read the voices before looking at the mark."""
        src = open(jobs.__file__, encoding="utf-8").read()
        self.assertIn("if stepwise and not first and not only:", src)

    def test_the_queue_does_not_rent_for_it(self):
        src = open(jobs.__file__, encoding="utf-8").read()
        self.assertIn("if config.rented() and not pictures_only(v) and not _rent_ready(v):", src)


if __name__ == "__main__":
    unittest.main()


class PeerStepNeedsNoComfyHere(unittest.TestCase):
    def test_a_step_drawn_on_the_other_machines_asks_nothing_of_this_one(self):
        """2026-12-07: Tập 4 stopped with 'máy chưa cài ComfyUI' on the 1660 although its pictures go to the 4090."""
        from app import config
        from app.setup import comfy

        vals = {"peer_only": True, "gpu_rent": False}
        with mock.patch.object(config, "rented", return_value=False), \
             mock.patch.object(config, "get", side_effect=lambda k, d=None: vals.get(k, d)), \
             mock.patch.object(comfy, "installed", return_value=False), \
             mock.patch.object(comfy.images, "comfy_alive", return_value=False):
            comfy.ensure_running(log=lambda m: None)   # no ImageError: nothing to start here


class ClaudeSignInCheck(unittest.TestCase):
    def test_a_machine_with_no_login_file_is_told_so_not_crashed(self):
        """2026-12-07 on the 4090: NameError 'sys' in claude_signed_in stopped the queue's claim (hub.caps)."""
        import os
        import tempfile

        from app import config, llm

        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": tempfile.mkdtemp()}, clear=False), \
             mock.patch.object(config, "get", return_value=""):
            os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
            os.environ.pop("ANTHROPIC_API_KEY", None)
            self.assertIn(llm.claude_signed_in(), (True, False))
