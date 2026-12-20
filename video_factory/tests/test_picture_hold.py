"""One picture held through each passage with a few key moments (the channel's `picture_hold` "chapter",
reuse.plan_chapters) - the owner, 2026-12-19, after measuring the winning videos of the Polish, Romanian and Japanese
channels' genres: no picture for every sentence."""
from tests import isolate

isolate.data("vf_picture_hold_test_")

import unittest  # noqa: E402
from unittest import mock  # noqa: E402

from app import db, jobs, reuse  # noqa: E402
from app.pipeline import render, script  # noqa: E402

SENTENCE = "one two three four five six seven eight nine ten eleven twelve"   # ~5 s spoken


def _story(chapters=(("Night one", 60), ("Night two", 30))):
    return {"scenes": [{"narration": SENTENCE, "image_prompt": f"picture {c}-{k}", "chapter": c}
                       for c, n in chapters for k in range(n)]}


class Passages(unittest.TestCase):
    def test_opening_minute_then_chapters_cut_into_passages_of_a_few_minutes(self):
        sb = _story()
        parts = reuse.passages(sb["scenes"])
        self.assertLessEqual(sum(reuse.est_sec(sb["scenes"][i]) for i in parts[0]), reuse.HOOK_SEC + 6)
        self.assertEqual(sorted(i for p in parts for i in p), list(range(90)))   # every scene, once
        for p in parts[1:]:
            self.assertEqual(len({sb["scenes"][i]["chapter"] for i in p}), 1)   # never across a chapter
            self.assertLessEqual(sum(reuse.est_sec(sb["scenes"][i]) for i in p), reuse.PASSAGE_SEC * 1.5)


class Plan(unittest.TestCase):
    def test_the_ais_keys_and_holds_are_kept_inside_their_passage(self):
        sb = _story()
        parts = reuse.passages(sb["scenes"])
        p1 = parts[1]

        def ask(ch, scenes, parts_, keys, hook):
            return [{"passage": 1, "master_prompt": "A dark railway station at night, one lamp",
                     "keys": [{"index": p1[5], "hold": 3}, {"index": p1[0], "hold": 2},   # its first scene: refused
                              {"index": 999, "hold": 2}, {"index": p1[20], "hold": 50}]}]

        saved = reuse.plan_chapters({"config": {}}, sb, set(), log=lambda *_: None, ask=ask, keys=3, hook=5)
        sc = sb["scenes"]
        self.assertGreater(saved, 60)
        self.assertEqual(sc[p1[0]]["image_prompt"], "A dark railway station at night, one lamp")
        self.assertNotIn("reuse", sc[p1[0]])
        self.assertNotIn("reuse", sc[p1[5]])                       # a key moment: its own picture
        self.assertEqual(sc[p1[6]]["reuse"]["from"], p1[5])        # held for 3 sentences: its own and the next two
        self.assertEqual(sc[p1[7]]["reuse"]["from"], p1[5])
        self.assertEqual(sc[p1[8]]["reuse"]["from"], p1[0])        # then back to the passage's picture
        self.assertEqual(sc[p1[20] + reuse.KEY_HOLD - 1]["reuse"]["from"], p1[20])   # a hold is capped
        self.assertEqual(sc[p1[20] + reuse.KEY_HOLD]["reuse"]["from"], p1[0])
        # the groups hold although a key sits between a passage picture and its later sentences
        self.assertEqual(reuse.master_of(sc, p1[8]), p1[0])
        self.assertIn(p1[8], reuse.groups(sc)[p1[0]])
        self.assertEqual(reuse.view_of(sc[p1[8]]), ("wide", "center"))   # the whole picture, not a cut

    def test_without_the_ai_peaks_are_the_key_moments_and_drawn_scenes_keep_their_picture(self):
        sb = _story((("A", 40),))
        sb["scenes"][30]["tension"] = "peak"
        with mock.patch.object(script, "has_key", return_value=False):
            reuse.plan_chapters({"config": {}}, sb, {25}, log=lambda *_: None)
        self.assertNotIn("reuse", sb["scenes"][30])
        self.assertNotIn("reuse", sb["scenes"][25])   # already drawn
        drawn = [i for i, s in enumerate(sb["scenes"]) if "reuse" not in s]
        self.assertLess(len(drawn), 20)

    def test_a_map_is_never_held_nor_holds_the_passage(self):   # the explainer channel's maps (geomap), #133
        sb = _story((("A", 40),))
        sc = sb["scenes"]
        for i in (0, 1, 12, 13):
            sc[i]["graphic"] = {"kind": "map_route_full"}
        with mock.patch.object(script, "has_key", return_value=False):
            reuse.plan_chapters({"config": {}}, sb, set(), log=lambda *_: None, keys=2, hook=0)
        for i in (0, 1, 12, 13):
            self.assertNotIn("reuse", sc[i])
        sources = {s["reuse"]["from"] for s in sc if s.get("reuse")}
        self.assertTrue(sources)
        self.assertFalse(sources & {0, 1, 12, 13})
        self.assertIn(2, sources)   # the passage's picture: its first scene that is no map

    def test_a_sentence_at_another_place_is_not_held_on_the_passages_picture(self):
        # #142 (2026-12-21): the doctors reporting to the prison gate were held on the court corridor
        sb = _story((("Appeal", 40),))   # scenes 0-11 the opening minute, 12-39 one passage
        sc = sb["scenes"]
        for i in range(40):
            sc[i]["place"] = "the court corridor"
        sc[20]["place"], sc[21]["place"], sc[22]["place"] = "the prison gate", "the Łódź prison gate", "the court corridor"
        sc[30]["place"] = "a hospital records office"   # one sentence: a passing mention
        sc[33]["place"] = "the prison gate"             # the gate again, alone: holds the gate picture
        reuse.plan_chapters({"config": {}}, sb, set(), log=lambda *_: None, ask=lambda *a: [], keys=0, hook=0)
        self.assertNotIn("reuse", sc[20])                      # drawn itself: the story moved to the gate
        self.assertEqual(sc[21]["reuse"]["from"], 20)          # the same gate, named longer: holds the gate picture
        self.assertEqual(sc[22]["reuse"]["from"], 12)          # back in the corridor: the passage's picture
        self.assertEqual(sc[30]["reuse"]["from"], 12)          # a mention keeps the passage's picture
        self.assertEqual(sc[33]["reuse"]["from"], 20)
        self.assertTrue(reuse.same_place("", "the prison gate"))
        self.assertFalse(reuse.same_place("the court corridor", "the prison gate"))

    def test_the_channel_settings_are_kept_and_switch_sharing_on(self):
        for k in ("picture_hold", "chapter_keys", "hook_pictures"):
            self.assertIn(k, db.CHANNEL_DEFAULTS)   # (save_channel keeps only these)
        cfg = {"picture_hold": "chapter"}
        self.assertTrue(jobs._reuse_on(cfg) and jobs._hold_on(cfg))
        self.assertFalse(jobs._hold_on({"picture_reuse": True}))


class Render(unittest.TestCase):
    def test_a_held_picture_is_one_clip_per_run(self):
        sc = [{"dur": 5.0, "hold": 0}, {"dur": 5.0, "hold": 0}, {"dur": 5.0, "hold": 0},
              {"dur": 5.0},                                     # a key moment's own picture
              {"dur": 5.0, "hold": 3}, {"dur": 5.0, "hold": 3},
              {"dur": 5.0, "hold": 0}, {"dur": 5.0, "hold": 0, "cards": [{"kind": "chapter"}]}, {"dur": 5.0, "hold": 0}]
        # a card does not split a run: it is laid on the held clip at its scene (owner, 2026-12-20, RO #136)
        self.assertEqual(render.held_runs(sc), {0: 2, 4: 5, 6: 8})
        sc[7]["graphic"] = {"kind": "chart_bar"}   # a graphic does
        self.assertEqual(render.held_runs(sc), {0: 2, 4: 5})
        long = [{"dur": 100.0, "hold": 0} for _ in range(7)]
        runs = render.held_runs(long)
        self.assertTrue(all(sum(long[k]["dur"] for k in range(a, b + 1)) <= render.HOLD_MAX for a, b in runs.items()))
        self.assertEqual(sorted(k for a, b in runs.items() for k in range(a, b + 1)), list(range(6)))   # (the 7th alone)

    def test_a_held_run_is_drawn_with_depth_unless_something_is_laid_on_it(self):
        # owner, 2026-12-21: 2.5D parallax for the DE/PL/RO channels that hold one picture for minutes
        sc = [{"dur": 5.0, "hold": 0}, {"dur": 5.0, "hold": 0}, {"dur": 5.0, "hold": 0},
              {"dur": 4.0, "motion": "pan_left"},
              {"dur": 5.0, "hold": 3}, {"dur": 5.0, "hold": 3, "mark": {"when": "1990"}},
              {"dur": 5.0, "graphic": {"kind": "map"}}]
        runs = render.held_runs(sc)
        in_run = {k for a, b in runs.items() for k in range(a, b + 1)}
        frames, moves = render.depth_plan(sc, runs, in_run, {}, 0.5, 30)
        self.assertEqual(frames, {0: 465, 3: 135})        # the run 0-2 as one 15 s clip; the key moment alone
        self.assertIn(moves[0], render.HOLD_3D_MOVES)
        self.assertEqual(moves[3], "pan_left")
        self.assertNotIn(4, frames)                        # a date label is laid on that run: made plainly


if __name__ == "__main__":
    unittest.main()
