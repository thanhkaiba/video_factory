"""Offline regression tests for original-film production. No provider calls."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import isolate
isolate.data("vf_film_quality_")

from app import flow_check, flow_pack, jobs, prompt_check, timeline
from app.pipeline import filmqa, script, tlrender


class FilmQuality(unittest.TestCase):
    def test_song_overflow_is_flagged_before_generation(self):
        header = "# duration: 10\n# seconds: 10.42\n"
        self.assertTrue(any("spoken timing" in f for f in prompt_check.faults(header, [])))
        self.assertFalse(prompt_check.faults(header.replace("10.42", "9.04"), []))

    def test_layout_without_staging_and_voice_only(self):
        sc = {"layout": [{"who": "Cường"}, {"who": "Bà Sửu"}], "speakers": ["Ông Khoát"]}
        self.assertEqual(flow_pack._in_frame(sc, {}), ["Cường", "Bà Sửu"])
        self.assertEqual(flow_pack._in_frame({"speakers": ["Khoát"]}, {}), [])
        self.assertEqual(flow_pack._in_frame({"shot": "hands", "cast": ["A"]}, {}), [])
        self.assertEqual(flow_pack._in_frame({"shot": "medium", "cast": ["A"], "staged": {
            "present": [], "camera": {"dir": [1, 0], "hfov": 30}}}, {}), ["A"])
        self.assertTrue(prompt_check.faults("Must show: Exactly three people and one dog. No people appear.", []))

    def test_close_and_crowd(self):
        self.assertEqual(flow_pack.focus({"shot": "close", "speakers": ["Hạnh"]}, ["Lâm", "Hạnh"]), "Hạnh")
        sc = {"layout": [{"who": n} for n in ("Hạnh", "Thịnh", "Bố Thịnh", "Cường", "Lâm")],
              "image_prompt": "Thịnh, Bố Thịnh, and Hạnh alone on stage."}
        self.assertEqual(flow_pack._in_frame(sc, {}), ["Hạnh", "Thịnh", "Bố Thịnh"])
        sc["image_prompt"] += " Five people, all visible."
        self.assertEqual(len(flow_pack._in_frame(sc, {})), 5)

    def test_each_frame_must_pass(self):
        exp = {"people": ["An", "Bình"], "sides": [], "light": "day"}
        seen = [{"frame": n, "people": [{"who": w}]} for n, w in enumerate(["An", "Bình"])]
        self.assertEqual(len(flow_check.judge(exp, seen, {})), 2)
        self.assertTrue(flow_check.judge(exp, [], {}))
        fr = {"frame": 0, "people": [], "anatomy": "extra hand", "continuity": "missing prop"}
        self.assertEqual(len(flow_check.judge(dict(exp, insert=True), [fr], {})), 2)

    def test_silent_beats(self):
        old = {"scenes": [4, 6], "trim": 7.5, "lines": [{"scene": 6, "at": 5}]}
        self.assertEqual([x["at"] for x in flow_check.beats(old)], [0, 2.5, 5])
        self.assertEqual(flow_check.beats(dict(old, lines=[]))[0]["scene"], 4)
        sc = {"silent": True, "silent_s": 3.2, "narration": "Bà hít một hơi."}
        with patch.object(timeline, "storyboard", return_value={"scenes": [sc]}):
            d = timeline.build(112)
        self.assertEqual(tlrender.subtitles(d), [])
        self.assertEqual(d["shots"][0]["dur"], 3.2)

    def test_flow_review_uses_silent_first_beat_and_previous_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "s001.mp4").touch()
            (out / "s002.mp4").touch()
            entry = {"file": "s002.mp4", "scenes": [2, 3], "seconds": 5, "lines": []}
            (out / "clips.json").write_text(json.dumps([{"file": "s001.mp4", "scenes": [1, 1]}, entry]))
            sb = {"scenes": [{"place": "yard", "silent": True} for _ in range(3)]}
            def frames(video, times, folder):
                images = [folder / f"{i}.jpg" for i in range(len(times))]
                for path in images:
                    path.touch()
                return images
            answer = {"frames": [{"frame": i, "people": [], "anatomy": "", "continuity": "", "lip_sync": ""}
                                 for i in range(3)]}
            with patch.object(flow_check, "_setup", return_value=(sb, 0, entry, {}, {})), \
                    patch.object(flow_check, "_frames", side_effect=frames), patch.object(timeline, "seconds", return_value=3), \
                    patch.object(flow_check.llm, "ask", return_value=answer) as ask:
                report = flow_check.check_clip(1, out, "s002")
                self.assertEqual([x["scene"] for x in report["scenes"]], [2, 3])
                self.assertEqual(report["faults"], [])
                self.assertEqual([len(x.kwargs["images"]) for x in ask.call_args_list], [4, 4])

    def test_timeline_rejects_bad_prompt_before_spending(self):
        from app import timeline_api
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out/"prompts").mkdir()
            (out/"prompts/s001.txt").write_text("Must show: exactly three people. No people appear.")
            doc = {"flow": {"dir": tmp, "url": "test"}, "shots": [{"id": "s001"}]}
            with patch.object(timeline, "get", return_value=doc), patch.object(timeline_api.tltasks, "start") as run:
                with self.assertRaises(timeline_api.HTTPException) as err:
                    timeline_api.flow_clip(1, "s001", {"confirm": True, "max_credits": 30})
                self.assertEqual(err.exception.status_code, 409)
                run.assert_not_called()

    def test_missing_half_song(self):
        text = "Rơm vàng em phơi đầu ngõ... ai thương thì vào mà xem!"
        sc = {"narration": text, "speakers": ["Bà Sửu"], "video_prompt": "Ba Suu sings."}
        self.assertGreater(flow_pack.seconds_of(sc, None), 8)
        expected = [("s022", 0, 5, text)]
        self.assertTrue(filmqa.compare(expected, [{"start": 0, "end": 5, "text": text.split("...")[0]}]))
        self.assertEqual(filmqa.compare(expected, [{"start": 0, "end": 5, "text": text}]), [])
        self.assertTrue(filmqa.compare(expected, [{"start": 8, "end": 10, "text": text}]))

    def test_partial_pack_and_stale_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "a.mp4"
            src.write_bytes(b"a")
            s = {"id": "s002", "scenes": [2, 3], "dur": 2, "clip": {"versions": [{"file": str(src)}], "cur": 0}}
            d = {"video": 1, "shots": [s], "flow": {"dir": tmp}}
            with patch.object(timeline, "storyboard", return_value={"scenes": [{}, {}, {}]}):
                self.assertIn("1/3", filmqa.blockers(d)[0])
                s["scenes"] = [1, 3]
                self.assertFalse(filmqa.blockers(d))
                s["clip"]["stale"] = True
                self.assertTrue(filmqa.blockers(d))
            old = tlrender.cut_sig(d)
            with patch.object(tlrender, "_ff", side_effect=lambda args: Path(args[-1]).touch()), patch.object(timeline, "seconds", return_value=2), \
                    patch.object(tlrender, "_has_audio", return_value=False), patch.object(tlrender.render, "_venc", return_value=[]):
                def cut():
                    return tlrender._cut(s, d, Path(tmp), 320, 180, 24, None, "")
                first = cut()
                src.write_bytes(b"a new source")
                self.assertNotEqual(cut(), first)
                self.assertNotEqual(old, tlrender.cut_sig(d))

    def test_failed_check_is_held_not_a_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            held = []
            def paint(prompt, refs, dst):
                dst.write_bytes(b"draft")
            def fail(*a):
                raise script.ScriptError("no reviewer")
            with patch.object(jobs.images, "helpers", return_value=[]):
                jobs.draw_pipelined([0], lambda i: Path(tmp)/"0.png", lambda i: ("", []), paint,
                                    fail, 1, print, lambda x: None, lambda: None, kept=held.append)
            self.assertEqual(held, [0])

    def test_score_after_rewrite(self):
        before = dict(score=5, issues=[{"severity": "high"}], summary="chronology")
        after = dict(score=6, issues=[], summary="fixed")
        sb = {}
        with patch.object(script, "review", side_effect=[before, after]), patch.object(script, "revise", return_value=1), \
                patch.object(script.llm, "describe", return_value="offline"):
            script.review_loop({"config": {"content_type": "story", "script_min_score": 8}}, sb, "", lambda x: None)
        self.assertEqual(sb["review"]["rounds"], 2)   # the second pass found nothing to fix: done
        self.assertTrue(sb["review"]["passed"])       # no score holds a script (owner, 2026-12-19)
        self.assertEqual(sb["review"]["initial_score"], 5)

    def test_motion_budget_reuses_existing_and_reaches_climax(self):
        scenes = [{} for _ in range(20)]
        scenes[17]["tension"] = "peak"
        self.assertEqual(jobs.motion_picks(scenes, list(range(20)), 3, {5}), [0, 5, 17])
        self.assertEqual(jobs.motion_picks(scenes, [5], 0, {5}), [])

    def test_freeze_only_on_motion(self):
        found = {"freezes": [(1, 4), (6, 8)]}
        self.assertEqual(len(filmqa.freeze_warnings(found, [("clip", 5, 10)])), 1)

