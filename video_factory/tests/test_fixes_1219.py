"""Faults found 2026-12-19 and fixed at the step that made them."""
from tests import isolate

isolate.data("vf_fixes_1219_test_")

import unittest  # noqa: E402
from unittest import mock  # noqa: E402

from app import jobs  # noqa: E402
from app.pipeline import images, script  # noqa: E402


class ExplainerReview(unittest.TestCase):
    def _system(self, cfg):
        seen = {}

        def ask(system, user, schema, **k):
            seen["s"] = system
            return {"verdict": "approve", "score": 9, "summary": "ok", "issues": [], "fact_checks": []}

        ch = {"id": None, "name": "Map", "config": {"language": "ja", "content_type": "facts", "format": "long", "duration_min": 15, **cfg}}
        with mock.patch.object(script, "_ask", side_effect=ask):
            script.review(ch, {"title": "t", "scenes": [{"narration": "a", "spoken": "a", "image_prompt": "p"}]}, "topic")
        return seen["s"]

    def test_a_map_explainer_is_reviewed_for_its_angle_sources_spine_maps_and_title(self):
        s = self._system({"explainer_graphics": True})
        for words in ("MAP AND DATA EXPLAINER", "its own angle", "as of when", "question-and-answer spine", "mappable", "generic question"):
            self.assertIn(words, s)
        self.assertNotIn("MAP AND DATA EXPLAINER", self._system({}))


class ScoredAgain(unittest.TestCase):
    def test_an_explainer_under_the_minimum_is_scored_again_after_the_fix(self):
        # #133: fixed at 6/10 and never scored again, so the channel's minimum could not be met
        scores = iter([6, 8])
        issue = {"scene": 1, "severity": "medium", "problem": "p", "fix": "f"}
        rev = lambda *a, **k: {"score": next(scores), "summary": "s", "issues": [issue], "verdict": "revise", "fact_checks": []}   # noqa: E731
        ch = {"config": {"content_type": "facts", "script_min_score": 8}}
        sb = {}
        with mock.patch.object(script, "review", side_effect=rev) as rv, mock.patch.object(script, "revise", return_value=3):
            script.review_loop(ch, sb, "t", lambda *_: None)
        self.assertEqual(rv.call_count, 2)
        self.assertEqual((sb["review"]["initial_score"], sb["review"]["score"], sb["review"]["passed"]), (6, 8, True))


class ReviseHolds(unittest.TestCase):
    def test_a_line_with_no_spoken_is_shown_as_the_voice_reads_it(self):
        # #135: shown "spoken: " empty, the reviewer called the opening a line the voice skips (high), twice
        text = script._script_text({"title": "t", "scenes": [{"narration": "Ana ține un cozonac.", "image_prompt": "p"}]})
        self.assertIn("spoken: Ana ține un cozonac.", text)

    def test_a_group_whose_answer_fails_is_asked_note_by_note(self):
        notes = [{"scene": i, "severity": "medium", "problem": "p", "fix": "f"} for i in range(3)]
        sb = {"scenes": [{"narration": f"n{i}", "image_prompt": "p"} for i in range(3)]}
        calls = []

        def ask(system, content, schema, **k):
            calls.append(content)
            if content.count("- scene ") > 1:
                raise ValueError("answer cut off")
            i = int(content.split("- scene ")[1].split()[0])
            return {"scenes": [{"index": i, "action": "edit", "narration": f"new{i}", "spoken": f"new{i}", "image_prompt": "q"}]}

        with mock.patch.object(script, "_ask", side_effect=ask), mock.patch.object(script, "_system", return_value=""):
            got = script.revise({"config": {}}, sb, notes)
        self.assertEqual(got, 3)
        self.assertEqual([sc["narration"] for sc in sb["scenes"]], ["new0", "new1", "new2"])
        self.assertEqual(sb["_revise_left"], 0)
        self.assertIn("is about every one of them", calls[0])


class OwedSteps(unittest.TestCase):
    def test_a_script_written_before_the_map_step_owes_it(self):
        # #133: written before the map and data step was in the app - 251 AI pictures and no map
        cfg = {"explainer_graphics": True}
        sb = {"scenes": [{"narration": "x"} for _ in range(10)]}
        self.assertEqual(jobs._owed_new_steps(cfg, sb), ["explainer"])
        self.assertEqual(jobs._owed_new_steps(cfg, {**sb, "explainer_planned": True}), [])
        sb["scenes"][3]["graphic"] = {"kind": "chart_bar"}
        self.assertEqual(jobs._owed_new_steps(cfg, sb), [])
        self.assertEqual(jobs._owed_new_steps({}, {"scenes": [{"narration": "x"}] * 10}), [])


class Cancel(unittest.TestCase):
    def test_a_long_ai_pass_stops_at_its_next_call(self):
        class Stop(Exception):
            pass

        def log(m):
            pass

        log.check = mock.Mock(side_effect=Stop)
        with self.assertRaises(Stop):
            script._cancel_point(log)
        script._cancel_point(print)   # a plain log has no check: goes on

    def test_waiting_for_a_free_machine_stops_when_cancelled(self):
        class Stop(Exception):
            pass

        own = "http://127.0.0.1:8188"
        with mock.patch.object(images.config, "get", side_effect=lambda k, d=None: own if k == "comfy_url" else None), \
                mock.patch.object(images, "helpers", return_value=[]):
            images._leased.add(own)   # this machine busy, no helper
            try:
                with self.assertRaises(Stop):
                    with images.drawing_on(cancel=mock.Mock(side_effect=Stop)):
                        pass
            finally:
                images._leased.discard(own)


if __name__ == "__main__":
    unittest.main()
