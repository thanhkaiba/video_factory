"""Tập 4, 2026-12-09: the tunnel to the rented machine answered "error 1033" for a while and the clip step gave up its
last 4 clips while the machine kept working. A dropped way to the machine is waited for and the work taken up again."""
import unittest
from unittest import mock

from app import http, rent
from app.pipeline import images


class WaitBack(unittest.TestCase):
    def test_a_dropped_tunnel_is_waited_for_and_the_prompt_taken_up(self):
        calls = {"n": 0}

        def run(workflow, kind, timeout, known_pid=None):
            calls["n"] += 1
            if calls["n"] == 1:
                raise http.HttpError("GET .../comfy/history/x -> HTTP 530: error code: 1033")
            return b"clip"

        with mock.patch.object(images, "_comfy_run", run), \
             mock.patch.object(images, "_rented_running", lambda wf: "pid-1"), \
             mock.patch.object(images, "_rented_saved", lambda wf, kind: None), \
             mock.patch.object(rent, "wait_back", lambda: True):
            self.assertEqual(images._comfy_run_back({}, "video", 60), b"clip")
        self.assertEqual(calls["n"], 2)

    def test_a_result_saved_on_r2_meanwhile_is_taken(self):
        def run(workflow, kind, timeout, known_pid=None):
            raise http.HttpError("HTTP 530")

        with mock.patch.object(images, "_comfy_run", run), \
             mock.patch.object(images, "_rented_running", lambda wf: None), \
             mock.patch.object(images, "_rented_saved", lambda wf, kind: b"from-r2"), \
             mock.patch.object(rent, "wait_back", lambda: True):
            self.assertEqual(images._comfy_run_back({}, "video", 60), b"from-r2")

    def test_a_machine_that_stays_gone_is_the_error(self):
        def run(workflow, kind, timeout, known_pid=None):
            raise http.HttpError("HTTP 530")

        with mock.patch.object(images, "_comfy_run", run), \
             mock.patch.object(images, "_rented_running", lambda wf: None), \
             mock.patch.object(rent, "wait_back", lambda: False):
            with self.assertRaises(http.HttpError):
                images._comfy_run_back({}, "video", 60)

    def test_wait_back_returns_when_the_health_check_answers(self):
        answers = iter([RuntimeError("1033"), {"ok": True}])

        def health(base, token, timeout=15):
            a = next(answers)
            if isinstance(a, Exception):
                raise a
            return a

        with mock.patch.dict(rent._s, {"pod": "1", "base": "https://x", "token": "t"}), \
             mock.patch.object(rent, "_health", health), mock.patch.object(rent.time, "sleep", lambda s: None):
            self.assertTrue(rent.wait_back(wait=60, every=0, log=lambda m: None))


if __name__ == "__main__":
    unittest.main()
