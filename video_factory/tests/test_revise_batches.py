"""The script review's fixes are asked a few notes at a time (Wattenbüll, 2026-12-17: one answer for ~40 notes on a
270-scene script was so long that Claude Code returned only its last piece and the review step was skipped)."""
import unittest
from unittest import mock

from app.pipeline import script


def note(scene, sev="high"):
    return {"scene": scene, "severity": sev, "problem": f"p{scene}", "fix": f"f{scene}"}


class ReviseBatchTest(unittest.TestCase):
    def test_groups_are_small_and_keep_one_scene_together(self):
        issues = [note(s) for s in range(20)] + [note(5), note(5), note(-1)]
        groups = script._revise_batches(issues)
        self.assertTrue(all(len(g) <= script.REVISE_BATCH + 2 for g in groups))
        self.assertEqual(groups[0][0]["scene"], -1)
        self.assertEqual(sum(len(g) for g in groups), len(issues))
        self.assertEqual(len([g for g in groups if any(i["scene"] == 5 for i in g)]), 1)

    def run_revise(self, answers):
        sb = {"title": "T", "scenes": [{"narration": f"n{i}", "spoken": "", "image_prompt": f"i{i}"} for i in range(30)]}
        calls = []

        def ask(system, prompt, schema, **kw):
            calls.append(prompt)
            a = answers[len(calls) - 1]
            if isinstance(a, Exception):
                raise a
            return a
        with mock.patch.object(script, "_ask", side_effect=ask), mock.patch.object(script, "_system", return_value=""), \
                mock.patch.object(script, "_script_text", return_value="SCRIPT"):
            n = script.revise({"config": {}}, sb, [note(s) for s in range(12)])
        return sb, n, calls

    def test_answers_are_merged_by_the_original_index(self):
        a1 = {"title": "T", "scenes": [{"index": "2", "action": "delete"}, {"index": "3", "action": "edit", "narration": "new3"}]}
        a2 = {"title": "T", "scenes": [{"index": "10", "action": "edit", "narration": "new10"}, {"index": "11", "action": "insert", "narration": "added"}]}
        sb, n, calls = self.run_revise([a1, a2])
        self.assertEqual(len(calls), 2)
        texts = [s["narration"] for s in sb["scenes"]]
        self.assertNotIn("n2", texts)
        self.assertIn("new3", texts)
        self.assertEqual(texts[texts.index("new10") + 1], "n11")
        self.assertEqual(texts[texts.index("n11") + 1], "added")
        self.assertEqual(n, 4)

    def test_a_failed_group_is_left_out(self):
        a2 = {"title": "T", "scenes": [{"index": "10", "action": "edit", "narration": "new10"}]}
        sb, n, _ = self.run_revise([RuntimeError("not valid JSON"), a2])
        self.assertEqual(n, 1)

    def test_every_group_failing_raises(self):
        with self.assertRaises(RuntimeError):
            self.run_revise([RuntimeError("x")] * 30)   # (each failed group's notes are asked again one by one)


if __name__ == "__main__":
    unittest.main()
