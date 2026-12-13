"""The director's part of the sets keeps each finished step: a run stopped midway goes on from there (2026-12-13:
one restart threw away two hours of Tập 6's director calls and they were all asked again)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import jobs


class SetsResume(unittest.TestCase):
    def test_a_stopped_run_goes_on_from_the_last_step(self):
        sb = {"scenes": [{"narration": "a", "cast": []}, {"narration": "b", "cast": []}]}
        calls = []
        with tempfile.TemporaryDirectory() as d:
            def plan(ch, work, log):
                calls.append("plan")
                work["sets"] = {"places": [{"name": "yard", "angles": []}]}

            def stage_fail(ch, work, log, aspect, progress):
                calls.append("stage")
                work["sets"]["stage_progress"] = {"staged": {"0": {"x": 1}}, "extras": {}}
                progress(work["sets"]["stage_progress"])
                raise KeyboardInterrupt   # the app stopped here

            def stage_ok(ch, work, log, aspect, progress):
                calls.append("stage")
                self.assertEqual(work["sets"]["stage_progress"]["staged"], {"0": {"x": 1}})   # what the first run did

            common = [mock.patch.object(jobs, "project_dir", lambda vid: Path(d)),
                      mock.patch.object(jobs.sets, "cast_in", lambda w: []),
                      mock.patch.object(jobs.sets, "give_marks", lambda *a: (calls.append("marks"), [])[1]),
                      mock.patch.object(jobs.cast, "load", lambda cid: []),
                      mock.patch.object(jobs.sets, "plan", plan),
                      mock.patch.object(jobs, "_variants", lambda *a: None),
                      mock.patch.object(jobs, "review_and_restage", lambda *a: calls.append("review")),
                      mock.patch.object(jobs.sets, "reword", lambda *a: calls.append("reword"))]
            for p in common:
                p.start()
            try:
                with mock.patch.object(jobs.sets, "stage", stage_fail):
                    box = jobs._sets_prep({"id": 1, "config": {}}, sb, lambda m: None, 7)
                    try:
                        box["thread"].join()
                    except KeyboardInterrupt:
                        pass
                self.assertTrue((Path(d) / "sets_work.json").exists())
                calls.clear()
                with mock.patch.object(jobs.sets, "stage", stage_ok):
                    box = jobs._sets_prep({"id": 1, "config": {}}, sb, lambda m: None, 7)
                    box["thread"].join()
                self.assertEqual(calls, ["stage", "review", "reword"])   # marks and plan were not asked again
                self.assertIn("sets", box)
                self.assertFalse((Path(d) / "sets_work.json").exists())
            finally:
                for p in common:
                    p.stop()


if __name__ == "__main__":
    unittest.main()
