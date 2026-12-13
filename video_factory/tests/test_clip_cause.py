"""Tập 4 scene 1: the director wrote 'the stake drops at her feet and bounces once' with no thrower, Wan made the
stake jump up off the bricks by itself, and the clip check let it pass because the intended motion asked for it."""
import inspect
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import jobs, learn, sets
from app.pipeline import script


class ClipCause(unittest.TestCase):
    def test_director_gives_every_moving_thing_its_cause(self):
        self.assertIn("Whatever moves has its cause in the sentence", sets.SHOT_RULES)
        self.assertIn("frame edge it comes in from", sets.SHOT_RULES)

    def test_check_rejects_a_thing_moving_by_itself_even_when_asked(self):
        self.assertIn("EVEN WHEN the intended motion asks for it", inspect.getsource(script._check_clip))   # the prompt, under check_clip's time limit

    def test_owner_flag_during_the_clip_step_is_learned_only_when_asked(self):
        # a flag becomes a rule for the channel's later clips only when the owner ticked "Học thành luật chung" (its
        # mark carries learn: true); every flag learned channel-wide turned scene-only words into rules (2026-12-12)
        src = inspect.getsource(jobs)
        at = src.index("def take_flags")
        self.assertIn('clip_rules[:] = learn.add_owner_faults(ch, [n_ for j, n_ in mine.items() if n_ and j in taught], "clip")', src[at:at + 3000])
        self.assertIn('if mk.get("learn")', src[at:at + 3000])

    def test_clip_faults_kept_apart_from_picture_faults(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(learn.config, "DATA", Path(d)):
            ch = {"id": 7}
            got = learn.add_owner_faults(ch, ["stake jumps up by itself"], "clip")
            self.assertEqual(got, ["stake jumps up by itself"])
            self.assertEqual(learn.owner_faults(ch), [])
            self.assertEqual(json.loads((Path(d) / "learn" / "owner_clip_faults_7.json").read_text(encoding="utf-8")), got)


if __name__ == "__main__":
    unittest.main()
