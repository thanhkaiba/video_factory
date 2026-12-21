"""A rule the owner strikes out is never used and never learned again, on a channel kept on this machine. Tập 4
(2026-12-08): "Vietnam in the 1990s was not so poor it had no gutters" - the channel had learned to reject metal
drainpipes, gutters and glass windows, and the checks threw out good pictures for them."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import config, learn

RULES = [{"avoid": "metal drainpipes and gutters", "instead": "", "where": [], "period": True, "hits": 153, "videos": 1},
         {"avoid": "glass-paned windows", "instead": "", "where": [], "period": True, "hits": 101, "videos": 1},
         {"avoid": "garbled letters and numbers", "instead": "", "where": [], "period": False, "hits": 26, "videos": 1}]


class Strike(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        (self.d / "learn").mkdir()
        (self.d / "learn" / "images_7.json").write_text(json.dumps(RULES), encoding="utf-8")
        self.p = [mock.patch.object(config, "DATA", self.d), mock.patch.object(learn, "_hub_url", lambda ch: None)]
        for p in self.p:
            p.start()
        learn._cache.clear()

    def tearDown(self):
        for p in self.p:
            p.stop()
        learn._cache.clear()
        learn._never.pop("local:7", None)

    def test_struck_rules_are_gone_and_stay_gone(self):
        ch = {"id": 7, "config": {}}
        learn.strike(ch, ["metal drainpipes and gutters", "glass-paned windows"])
        self.assertEqual([r["avoid"] for r in learn.load(ch, fresh=True)], ["garbled letters and numbers"])
        # learned again from new rejections: not kept
        learn.save(ch, [*learn.load(ch), {"avoid": "glass-paned windows", "hits": 5, "videos": 1}])
        learn._cache.clear()
        learn._never.clear()   # a new run of the app reads the struck list from disk
        self.assertNotIn("glass-paned windows", [r["avoid"] for r in learn.load(ch, fresh=True)])


class PeriodFollowsTheStory(unittest.TestCase):
    """Tập 4 (2026-12-08), the owner: "rules like these should follow the script, not be hard-coded"."""

    SB = {"setting": "a Red River Delta village, 1990", "period_look": "low tiled houses",
          "anachronisms": ["motorbike", "electric light bulb", "paved road"]}

    def test_what_the_scene_has_is_not_wrong_for_it(self):
        from app.pipeline import script

        got = script.period_note(self.SB, "Anh Lâm dắt chiếc xe máy ra ngõ. Lâm wheels his motorbike out of the lane.")
        line = next(x for x in got.splitlines() if x.startswith("Wrong for this period"))
        self.assertNotIn("motorbike", line)
        self.assertIn("electric light bulb", line)

    def test_only_the_story_s_list_is_wrong(self):
        from app.pipeline import script

        got = script.period_note(self.SB, "a courtyard")
        self.assertIn("do not reject a picture for a period detail that is not listed", got)

    def test_the_writer_gets_no_fixed_list_of_wrong_things(self):
        import inspect

        from app.pipeline import script

        src = inspect.getsource(script)
        self.assertNotIn("'Chinese-style barrel roof tiles'", src)
        self.assertNotIn("'glass \"\n        \"windows'", src)


if __name__ == "__main__":
    unittest.main()


def test_a_rule_s_own_words_never_bring_the_thing_it_avoids_into_a_scene():
    """#141 (2026-12-21): the rule against 'extra small wall clocks' said '..., one tower clock' (learned at #129's
    church) - every school room and kitchen was told to draw a clock, and the check rejected the clock."""
    from app import learn

    clock = {"avoid": "extra small wall clocks", "where": ["room", "school", "tower"], "hits": 67, "videos": 2,
             "instead": "plain brick or whitewashed panelled walls, bare plank doors, one tower clock"}
    phone = {"avoid": "duplicate telephone handsets", "where": ["phone", "telephone", "call"], "hits": 30, "videos": 2,
             "instead": "exactly one telephone handset joined to its base by one coiled cord"}
    sky = {"avoid": "sunny blue sky", "where": ["field"], "hits": 30, "videos": 2,
           "instead": "low grey overcast winter sky with cold mist"}
    arms = {"avoid": "tanker berth without loading arms", "where": ["berth"], "hits": 30, "videos": 2,
            "instead": "tall steel loading arms standing on the pier"}
    dial = {"avoid": "jumbled clock dial numerals", "where": ["clock", "dial", "hands"], "hits": 30, "videos": 2,
            "instead": "clock dial with plain black hour marks and two hands"}
    sb = {"learned": [clock, phone, sky, arms, dial]}
    assert learn.fixes(sb, "Hilde folds her hands on the desk") == ""
    assert learn.fixes(sb, "the kitchen wall clock above the stove") .endswith("clock dial with plain black hour marks and two hands")
    assert learn.fixes(sb, "Hilde at the chalkboard in the school room") == "plain brick or whitewashed panelled walls, bare plank doors"
    assert "one tower clock" in learn.fixes(sb, "the church tower above the dike, inside its clock room")
    assert "telephone handset" in learn.fixes(sb, "a beige wall telephone in the corridor")
    assert learn.fixes(sb, "she calls out to her son") == ""
    assert learn.fixes(sb, "a rice field at noon") == "low grey overcast winter sky with cold mist"
    assert learn.fixes(sb, "a tanker at the berth") == "tall steel loading arms standing on the pier"
