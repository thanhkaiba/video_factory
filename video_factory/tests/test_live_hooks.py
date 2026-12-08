"""Logic read live: data/rules/hooks.py is loaded again whenever it changes, and its functions are called while
pictures are drawn, checked and their words reviewed - no restart of the app (the owner, 2026-12-08)."""
from tests import isolate

isolate.data("vf_live_hooks_test_")

import os  # noqa: E402
import time  # noqa: E402
import unittest  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest import mock  # noqa: E402

from app import jobs, preflight, rules  # noqa: E402
from app.pipeline import script  # noqa: E402

_t = [time.time() + 100]


def write(code: str) -> None:
    f = rules.hooks_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(code, encoding="utf-8")
    _t[0] += 10   # a new mtime every write, even within one second
    os.utime(f, (_t[0], _t[0]))


class LiveHooks(unittest.TestCase):
    def setUp(self):
        rules.hooks_file().unlink(missing_ok=True)
        rules._hooks.update(mtime=None, mod=None)

    def test_the_template_is_written_and_does_nothing(self):
        self.assertEqual(rules.hook("brief", ("p", []), "p", [], {}, {}), ("p", []))
        self.assertIn("def verdict", rules.hooks_file().read_text(encoding="utf-8"))
        self.assertEqual(rules.hook("brief", ("p", []), "p", [], {}, {}), ("p", []))

    def test_a_change_of_the_file_is_the_next_call(self):
        write("def check_note(scene):\n    return 'one'\n")
        self.assertEqual(rules.hook("check_note", "", {}), "one")
        write("def check_note(scene):\n    return 'two'\n")
        self.assertEqual(rules.hook("check_note", "", {}), "two")
        # broken: the last good one stays; raising: the default
        write("def check_note(scene)\n")
        self.assertEqual(rules.hook("check_note", "", {}), "two")
        write("def check_note(scene):\n    raise ValueError('x')\n")
        self.assertEqual(rules.hook("check_note", "", {}), "")

    def test_the_hooks_reach_the_drawing_the_check_and_the_review(self):
        write("def brief(prompt, refs, scene, sb):\n    return prompt + ' LIVE', refs\n"
              "def check_note(scene):\n    return 'hair is no fault'\n"
              "def verdict(ok, problem, score, scene):\n"
              "    return (True, '', 8) if 'hair' in problem else (ok, problem, score)\n"
              "def review_note(rows):\n    return f'{len(rows)} rows'\n")
        with mock.patch.object(jobs, "_set_brief", return_value=("words", [("x", "f")])):
            self.assertEqual(jobs.set_brief({}, {}, {}, {}, (1, 1), False), ("words LIVE", [("x", "f")]))
        sc = {"image_prompt": "A yard.", "narration": "n"}
        self.assertEqual(jobs._seen_as({"scenes": [sc]}, sc)["live_note"], "hair is no fault")
        with mock.patch.object(script, "_halves", return_value=[]), \
                mock.patch.object(script, "_check_image_scored", return_value=(False, "grey hair bun shows", 4)):
            self.assertEqual(script.check_image_scored(Path("x.png"), sc), (True, "", 8))
        with mock.patch.object(script, "review_briefs", return_value=[]) as rv:
            preflight.review({"id": 7, "config": {}}, {"scenes": [dict(sc)]}, [0], lambda m: None)
        self.assertIn("1 rows", rv.call_args.args[2])


if __name__ == "__main__":
    unittest.main()
