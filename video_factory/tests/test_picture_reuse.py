"""Shared master pictures (reuse.py) and the channel's figure style (figure_style.py) - the owner, 2026-12-19: a 30-40
minute story drew 300-400 pictures, each one another chance of a fault; fewer pictures, people drawn more simply."""
from tests import isolate

isolate.data("vf_picture_reuse_test_")

import tempfile  # noqa: E402
import unittest  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest import mock  # noqa: E402

from PIL import Image  # noqa: E402

from app import db, figure_style, jobs, reuse, scenespec  # noqa: E402
from app.pipeline import script  # noqa: E402


def _scene(setup="", cast=(), **k):
    return {"narration": "x", "image_prompt": "A woman stands in the kitchen", "setup": setup, "cast": list(cast), **k}


class Grouping(unittest.TestCase):
    def test_fallback_groups_one_setup_and_one_cast_only(self):
        scenes = [_scene("kitchen|a", ["Ana"]), _scene("kitchen|a", ["Ana"]), _scene("kitchen|a", ["Ana"]),
                  _scene("kitchen|a", ["Ana", "Ion"]),   # someone comes in: a new group
                  _scene("kitchen|a", ["Ana", "Ion"]), _scene("yard|b", ["Ana", "Ion"]), _scene("", ["Ana"]), _scene("", ["Ana"])]
        self.assertEqual(reuse.fallback(scenes), [[0, 1, 2], [3, 4]])
        self.assertEqual(reuse.fallback(scenes, drawn={1}), [[3, 4]])   # a drawn scene is never grouped

    def test_fallback_groups_at_most_five(self):
        scenes = [_scene("room|a", ["Ana"]) for _ in range(12)]
        self.assertEqual([len(g) for g in reuse.fallback(scenes)], [5, 5, 2])

    def test_plan_without_the_ai_marks_followers_and_keeps_the_master_plain(self):
        sb = {"scenes": [_scene("kitchen|a", ["Ana"]) for _ in range(3)] + [_scene("yard|b", ["Ana"])]}
        with mock.patch.object(script, "has_key", return_value=False):
            saved = reuse.plan({"config": {}}, sb, set(), log=lambda *_: None)
        self.assertEqual(saved, 2)
        self.assertNotIn("reuse", sb["scenes"][0])
        self.assertEqual([sb["scenes"][i]["reuse"]["from"] for i in (1, 2)], [0, 0])
        self.assertEqual(reuse.groups(sb["scenes"]), {0: [1, 2]})
        self.assertTrue(sb["reuse_planned"])

    def test_a_map_is_never_cut_from_another_nor_cut_for_another(self):
        sb = {"scenes": [_scene("sea|a", []) for _ in range(4)]}
        sb["scenes"][1]["graphic"] = {"kind": "map_route_full"}
        asked = [{"scenes": [0, 1, 2], "master_prompt": "", "views": []}, {"scenes": [2, 3], "master_prompt": "", "views": []}]
        reuse.plan({"config": {}}, sb, set(), log=lambda *_: None, ask=lambda ch, sc, drawn: asked)
        self.assertNotIn("reuse", sb["scenes"][1])
        self.assertEqual(sb["scenes"][3]["reuse"]["from"], 2)

    def test_the_ais_groups_are_checked_by_code(self):
        sb = {"scenes": [_scene("kitchen|a", ["Ana"]), _scene("kitchen|a", ["Ana"]), _scene("yard|b", ["Ana"]),
                         _scene("room|c", ["Ana"]), _scene("room|c", ["Ana"]), _scene("room|c", ["Ana"])]}
        asked = [{"scenes": [0, 1, 2], "master_prompt": "A wide kitchen, a woman at the left by the stove", "views": [
                     {"index": 1, "view": "close", "focus": "left"}, {"index": 2, "view": "medium", "focus": "center"}]},
                 {"scenes": [3, 5], "master_prompt": "not consecutive", "views": []},
                 {"scenes": [4, 5], "master_prompt": "A room", "views": [{"index": 5, "view": "zoom", "focus": "up"}]}]
        reuse.plan({"config": {}}, sb, set(), log=lambda *_: None, ask=lambda ch, sc, drawn: asked)
        sc = sb["scenes"]
        self.assertEqual(sc[0]["image_prompt"], "A wide kitchen, a woman at the left by the stove")   # widened
        self.assertEqual(sc[1]["reuse"], {"from": 0, "view": "close", "focus": "left"})
        self.assertNotIn("reuse", sc[2])   # another place: cut off the group
        self.assertNotIn("reuse", sc[3])
        self.assertEqual(sc[5]["reuse"], {"from": 4, "view": "medium", "focus": "center"})   # unknown words: safe ones

    def test_a_broken_group_is_drawn_the_plain_way(self):
        scenes = [_scene(), _scene(reuse={"from": 0}), _scene(reuse={"from": 7}), _scene(reuse={"from": "x"}),
                  _scene(reuse={"from": 3})]   # its master is itself a follower
        self.assertEqual(reuse.master_of(scenes, 1), 0)
        for i in (0, 2, 3, 4, 9):
            self.assertIsNone(reuse.master_of(scenes, i))
        far = [_scene()] + [_scene(reuse={"from": 0}) for _ in range(6)]
        self.assertEqual(reuse.groups(far), {0: [1, 2, 3, 4]})   # never more than five a group


class TheCut(unittest.TestCase):
    def test_no_cut_is_smaller_than_the_floor(self):
        for size in ((1920, 1080), (1216, 832), (720, 1280)):
            w, h = size
            for view in reuse.VIEWS:
                for focus in reuse.FOCUS:
                    for face in (None, (0, 0, 40, 40), (w - 30, h - 30, 30, 30)):
                        l, t, r, b = reuse.box(size, view, focus, face)
                        self.assertGreaterEqual(r - l, round(w * reuse.FLOOR) - 1)
                        self.assertGreaterEqual(b - t, round(h * reuse.FLOOR) - 1)
                        self.assertTrue(0 <= l < r <= w and 0 <= t < b <= h)
        self.assertEqual(reuse.box((1000, 500), "wide", "left"), (0, 0, 1000, 500))
        l, _, r, _ = reuse.box((1000, 500), "close", "right")
        self.assertGreater((l + r) / 2, 500)

    def test_a_close_cut_centres_on_the_face(self):
        l, t, r, b = reuse.box((1000, 600), "close", "center", (700, 100, 80, 100))
        self.assertTrue(l <= 700 and 780 <= r and t <= 100)

    def test_the_follower_picture_is_cut_at_the_masters_size_and_kept_fresh(self):
        with tempfile.TemporaryDirectory() as d:
            m, f = Path(d) / "000.png", Path(d) / "001.png"
            Image.new("RGB", (320, 180), "red").save(m)
            with mock.patch.object(reuse, "_face", return_value=None):
                reuse.cut(m, f, "close", "left")
            with Image.open(f) as im:
                self.assertEqual(im.size, (320, 180))
            self.assertTrue(reuse.fresh(m, f))
            Image.new("RGB", (320, 180), "blue").save(m)   # the master drawn again
            import os
            import time
            os.utime(m, (time.time() + 5, time.time() + 5))
            self.assertFalse(reuse.fresh(m, f))


class Drawing(unittest.TestCase):
    def test_followers_are_not_drawn_and_are_done_with_their_master(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            scenes = [_scene(), _scene(reuse={"from": 0, "view": "medium", "focus": "center"}),
                      _scene(reuse={"from": 0, "view": "close", "focus": "speaker"}), _scene()]
            grp = reuse.groups(scenes)
            follows = {j for fs in grp.values() for j in fs}
            files = lambda vid, i: (d / f"{i:03d}.wav", d / f"{i:03d}.png")   # noqa: E731
            todo = [i for i in range(4) if not files(0, i)[1].exists() and i not in follows]
            self.assertEqual(todo, [0, 3])
            drawn, seen, done_at = [], [], []

            def paint(prompt, refs, out):
                drawn.append(out.name.split(".")[0])
                Image.new("RGB", (64, 36), "gray").save(out)

            def progress(k):
                done_at.append(sum(1 for i in range(4) if files(0, i)[1].exists()))

            with mock.patch.object(jobs, "scene_files", side_effect=files), mock.patch.object(reuse, "_face", return_value=None):
                jobs.draw_pipelined(todo, lambda i: files(0, i)[1], lambda i: ("p", []), paint,
                                    lambda i, f: (seen.append(i), (True, "", 9))[1], 1, lambda *_: None, progress, lambda: None,
                                    done=lambda i: jobs._reuse_sync(0, scenes, {i: grp[i]} if i in grp else {}))
            self.assertEqual(sorted(drawn), ["000", "003"])
            self.assertNotIn(1, seen)
            self.assertNotIn(2, seen)   # never checked
            self.assertTrue(all(files(0, i)[1].exists() for i in range(4)))
            self.assertEqual(done_at[0], 3 if drawn[0] == "000" else 1)   # the master's followers counted with it

    def test_an_owners_note_on_a_follower_goes_to_the_master(self):
        scenes = [_scene(), _scene(reuse={"from": 0}), _scene(reuse={"from": 0}), _scene()]
        notes, moved = reuse.route_owner(scenes, {1: {"image": "two heads", "clip": "too fast"}, 2: {"image": "hand", "learn": True},
                                                  3: {"image": "sky"}})
        self.assertEqual(moved, {0})
        self.assertEqual(notes[0], {"image": "two heads; hand", "learn": True})
        self.assertEqual(notes[1], {"clip": "too fast"})   # each scene keeps its own clip
        self.assertNotIn(2, notes)
        self.assertEqual(notes[3], {"image": "sky"})

    def test_the_setting_is_kept_by_save_channel(self):
        self.assertIn("picture_reuse", db.CHANNEL_DEFAULTS)
        self.assertIn("figure_style", db.CHANNEL_DEFAULTS)
        self.assertTrue(jobs._reuse_on({"picture_reuse": True}))
        self.assertFalse(jobs._reuse_on({"picture_reuse": True, "picture_source": "footage"}))
        self.assertFalse(jobs._reuse_on({}))


class FigureStyle(unittest.TestCase):
    def test_the_style_words_are_in_every_picture_with_people(self):
        sil = jobs._full_prompt({"style_prompt": "oil", "figure_style": "silhouette"}, "A tall man stands by the window", {})
        self.assertIn("dark silhouette", sil)
        self.assertNotIn("well-shaped face", sil)
        self.assertLess(sil.index("silhouette"), sil.index("A tall man"))   # weighed early
        close = jobs._full_prompt({"figure_style": "painterly"}, "Ana sits.", {}, named=True, body=False)
        self.assertIn("soft and simplified", close)
        self.assertIn("painterly illustration", jobs._full_prompt({"figure_style": "painterly"}, "An empty kitchen", {}, people=False))
        far = jobs._full_prompt({"style_prompt": "cinematic film still", "figure_style": "distant"}, "An old woman waits at the gate", {})
        self.assertIn("from behind, from the side or turned away", far)
        self.assertNotIn("well-shaped face", far)
        self.assertEqual(figure_style.look({"figure_style": "distant"}), "")   # the channel's own photographic look
        self.assertIn("never a close view of a face", figure_style.rule({"figure_style": "distant"}))
        plain = jobs._full_prompt({"style_prompt": "oil"}, "A tall man stands by the window", {})
        self.assertIn("well-shaped face", plain)
        self.assertNotIn("silhouette", plain)
        for s in figure_style.STYLES:   # positive words only: the model draws what is named (CFG 1)
            self.assertNotRegex(figure_style.people({"figure_style": s}) + figure_style.look({"figure_style": s}), r"\bno\b|\bwithout\b|\bnot\b")

    def test_the_writer_rule_switches(self):
        base = {**db.CHANNEL_DEFAULTS, "language": "vi", "content_type": "story"}
        plain = script._system({"name": "K", "config": base})
        sil = script._system({"name": "K", "config": {**base, "figure_style": "silhouette"}})
        self.assertIn("nationality, hair, clothing, expression", plain)
        self.assertNotIn("PEOPLE IN THIS CHANNEL'S PICTURES", plain)
        self.assertIn("PEOPLE IN THIS CHANNEL'S PICTURES", sil)
        self.assertNotIn("nationality, hair, clothing, expression", sil)
        self.assertIn("outline of the clothing", sil)
        self.assertEqual(figure_style.style({"figure_style": "cubist"}), "")

    def test_a_spec_scene_names_no_expression_with_a_figure_style(self):
        spec = {"frame": "medium", "people": [{"who": "Ana", "pose": "stand", "on": "", "side": "left", "depth": "near",
                                               "facing": "viewer", "doing": "waiting", "holding": "", "expression": "a tired smile"}],
                "props": [], "background": "a kitchen", "light": "evening"}
        with mock.patch.object(scenespec, "_looks", return_value={"Ana": "a woman of 40"}), \
                mock.patch.object(scenespec, "_objects", return_value={}), mock.patch.object(scenespec, "sizes", return_value={}):
            plain = scenespec.words(1, {}, spec)
            sil = scenespec.words(1, {}, spec, figure="silhouette")
        self.assertIn("tired smile", plain)
        self.assertNotIn("tired smile", sil)
        self.assertNotIn("five fingers", sil)
        self.assertNotIn("read their faces", sil)
        self.assertIn("read their faces", plain)


if __name__ == "__main__":
    unittest.main()
