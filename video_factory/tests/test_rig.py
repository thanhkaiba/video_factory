import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import peerjob, rig


def pts(**over):
    """COCO-18 points of one person standing in the middle of a 1280x720 frame, facing the camera."""
    base = {"nose": [640, 200], "neck": [640, 260], "r_sho": [600, 270], "r_elb": [590, 340], "r_wri": [585, 400],
            "l_sho": [680, 270], "l_elb": [690, 340], "l_wri": [695, 400], "r_hip": [615, 420], "r_knee": [612, 540],
            "r_ank": [610, 660], "l_hip": [665, 420], "l_knee": [668, 540], "l_ank": [670, 660], "r_eye": [630, 190],
            "l_eye": [650, 190], "r_ear": [620, 195], "l_ear": [660, 195]}
    out = {k: [x, y, 3.0, True] for k, (x, y) in base.items()}
    out.update(over)
    return out


class Frames(unittest.TestCase):
    def test_a_clip_is_4k_plus_1_frames_between_2_and_4_seconds(self):
        for s in (0, 1.0, 2.6, 3.1, 5.0, 9.0):
            n = rig.frames_for(s)
            self.assertEqual((n - 1) % 4, 0)
            self.assertTrue(33 <= n <= 65, (s, n))
        self.assertEqual(rig.frames_for(3.0), 49)

    def test_a_clip_plays_at_its_own_speed_and_holds_its_end(self):
        t = rig.times({"clip": "Nod", "start": 0.5}, {"Nod": 1.0}, 17)
        self.assertAlmostEqual(t[0], 0.5)
        self.assertAlmostEqual(t[8], 1.0)          # half a second later: the clip's end
        self.assertEqual(t[-1], 1.0)               # held there


class Facts(unittest.TestCase):
    def test_where_how_much_and_which_way(self):
        j = {"size": [1280, 720], "people": {"A": pts()}}
        f = rig.facts(j)[0]
        self.assertEqual((f["side"], f["shown"], f["facing"]), ("middle", "the whole body", "facing the camera"))

    def test_a_back_and_a_cut_body(self):
        away = {k: False for k in ("nose", "r_eye", "l_eye")}
        P = pts(**{k: [*pts()[k][:3], v] for k, v in away.items()})
        for k in ("r_ank", "l_ank", "r_knee", "l_knee"):
            P[k] = [P[k][0], 900, 3.0, True]       # below the frame
        P = {k: [v[0] - 560, *v[1:]] for k, v in P.items()}   # at the left edge
        f = rig.facts({"size": [1280, 720], "people": {"B": P}})[0]
        self.assertEqual((f["side"], f["shown"], f["facing"]), ("left", "from the waist up", "with their back to the camera"))

    def test_a_point_behind_the_camera_is_not_seen(self):
        P = {k: [v[0], v[1], -1.0, True] for k, v in pts().items()}
        self.assertEqual(rig.facts({"size": [1280, 720], "people": {"C": P}}), [])

    def test_the_face_box_is_round_the_speakers_head(self):
        x0, y0, x1, y1 = rig.face_box({"size": [1280, 720], "people": {"A": pts()}}, "A")
        self.assertTrue(x0 < 630 < 650 < x1 and y0 < 190 < 200 < y1)
        self.assertIsNone(rig.face_box({"size": [1280, 720], "people": {"A": pts()}}, "Z"))


class Bodies(unittest.TestCase):
    def test_age_build_and_sex_from_the_look(self):
        hb, h, hunch = rig.body({"name": "Bà Tư", "look": "A 62-year-old Vietnamese woman, small and wiry, slightly round-backed."})
        self.assertEqual(hb["gender"], 0.0)
        self.assertLess(hb["weight"], .5)
        self.assertLess(h, 1.52)
        self.assertGreater(hunch, 0)
        hb, h, _ = rig.body({"name": "Cường", "look": "A 50-year-old Vietnamese man, tall and burly, broad shoulders"})
        self.assertEqual(hb["gender"], 1.0)
        self.assertGreater(hb["weight"], .5)
        self.assertGreater(h, 1.63)

    def test_a_variant_is_dressed_by_its_own_look(self):
        self.assertIn(("rehmanpolanski_hair_bun_brown", "Hair"), rig.wear({"name": "Bà Sửu", "look": "a 55-year-old woman"}))


class Subject(unittest.TestCase):
    def test_the_speaker_under_another_name_is_found(self):
        j = {"people": [{"who": "Cường (áo trắng)"}, {"who": "Bà Tư"}]}
        self.assertEqual(rig.subject({"speakers": ["Cường"]}, j), "Cường (áo trắng)")
        self.assertEqual(rig.subject({"speakers": [], "staged": {"on": "Bà Tư"}}, j), "Bà Tư")


class Pick(unittest.TestCase):
    def test_a_clip_not_in_the_library_falls_back_to_the_pose_idle(self):
        sb = {"scenes": [{"shot": "medium", "image_prompt": "x", "staged": {"present": [{"who": "A", "pose": "sit"}, {"who": "B"}]}}]}
        lib = {"Sitting Idle": 8.0, "Standing Idle": 10.0, "Pointing": 2.0}
        ask = mock.Mock(return_value={"people": [{"who": "A", "clip": "Dancing", "start": 1, "why": ""},
                                                 {"who": "B", "clip": "Pointing", "start": 9, "why": ""}]})
        with mock.patch.object(rig, "clips", return_value=lib):
            got = rig.pick(sb, 0, 3.0, ask=ask)
            self.assertEqual(got["A"], {"clip": "Sitting Idle", "start": 1.0})
            self.assertEqual(got["B"]["clip"], "Pointing")
            self.assertLess(got["B"]["start"], 2.0)       # within the clip
            rig.pick(sb, 0, 3.0, ask=ask)                 # kept in the scene: not asked again
        self.assertEqual(ask.call_count, 1)


class Moods(unittest.TestCase):
    def test_sad_is_the_owners_middle_strength(self):
        self.assertEqual(rig.mood("sad"), {"eyes": -8, "pupil_y": -8, "eyebrow": -8, "smile": -.5})
        self.assertEqual(rig.mood("tense"), {})


class TalkJob(unittest.TestCase):
    def test_a_talk_job_needs_its_files_and_names(self):
        with self.assertRaises(peerjob.JobError):
            peerjob.plan("talk", {"items": []})
        with self.assertRaises(peerjob.JobError):
            peerjob.plan("talk", {"items": [{"name": "../x.mp4", "image": {"blob": "0" * 64}, "audio": {"blob": "1" * 64}}]})
        with mock.patch.object(peerjob, "has_blob", return_value=True):
            self.assertEqual(peerjob.plan("talk", {"items": [{"name": "talk.mp4", "image": {"blob": "0" * 64}, "audio": {"blob": "1" * 64}}]}), 1)

    def test_only_a_machine_with_liveportrait_gets_it(self):
        self.assertFalse(peerjob._runs({"can": {"talk": False}}, "talk"))
        self.assertTrue(peerjob._runs({"can": {"talk": True}}, "talk"))

    def test_joyvasa_venv_found_beside_its_folder(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d) / "joyvasa" / "JoyVASA"
            (repo / "src").mkdir(parents=True)
            py = Path(d) / "joyvasa" / ".venv" / "Scripts" / "python.exe"
            py.parent.mkdir(parents=True)
            py.write_text("")
            with mock.patch.object(peerjob, "talk_repo", return_value=repo):
                self.assertEqual(peerjob.talk_python(), py)


class StartsSkipUnstaged(unittest.TestCase):
    def test_a_scene_without_staging_is_left_to_the_usual_drawing(self):
        sb = {"scenes": [{"clip": "motion"}], "sets": {"plans": {}}}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(rig, "ready", return_value=(True, "")):
            left = rig.starts({"id": 1}, {"format": "16:9"}, sb, [0], Path(d), lambda i: Path(d) / "p.png", lambda i: Path(d) / "a.wav",
                              lambda *a: "", lambda m: None)
        self.assertEqual(left, [0])


class StartsOverlap(unittest.TestCase):
    """Blender builds a few scenes at a time while the drawing machine draws the built ones; a frame is checked while
    the next one is drawn; a frame that fails its check is drawn again with the next seed before anything new."""

    def run_starts(self, n, fails, slow=0.0):
        import contextlib
        import threading
        from app.pipeline import images, rigdraw

        sb = {"scenes": [{"clip": "motion", "staged": {"present": [{"who": "A"}]}} for _ in range(n)]}
        events, lock = [], threading.Lock()

        def note(e):
            with lock:
                events.append(e)

        def render(jobs, folder, log):
            import time
            if jobs[0]["i"]:
                time.sleep(slow)   # a later Blender run, while the first scenes are drawn
            for j in jobs:
                note(("built", j["i"]))
                for s in ("_preview.png", "_depth.png", "_pose.png"):
                    Path(j["out"] + s).write_bytes(b"x")
                Path(j["out"] + "_joints.json").write_text(json.dumps({"size": [1280, 720], "people": {}}), encoding="utf-8")

        def draw(pose, depth, prompt, w, h, seed, out):
            note(("drawn", int(Path(depth).name[:3]), seed))
            out.write_bytes(str(seed).encode())

        def check(cand, preview, said, sheets=None):
            i, seed = int(cand.name[:3]), int(cand.stem.split("_")[-1])
            return {"ok": (i, seed) not in fails, "problem": "two people" if (i, seed) in fails else ""}

        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            with mock.patch.object(rig, "ready", return_value=(True, "")),                     mock.patch.object(rig.blockout, "scene_job", return_value={"x": 1}),                     mock.patch.object(rig, "_seconds", return_value=3.0), mock.patch.object(rig, "pick", return_value={}),                     mock.patch.object(rig, "jobs_for", side_effect=lambda sb_, it, folder, w, h: [{"i": i, "out": str(folder / f"{i:03d}")} for i in it]),                     mock.patch.object(rig, "render", side_effect=render),                     mock.patch.object(rig, "words", return_value={"start": "s", "motion": "m"}),                     mock.patch.object(rig, "_refs", return_value=([], "")), mock.patch.object(rig, "check", side_effect=check),                     mock.patch.object(rigdraw, "control", side_effect=draw),                     mock.patch.object(images, "drawing_on", side_effect=lambda **k: contextlib.nullcontext()):
                left = rig.starts({"id": 1}, {"format": "16:9"}, sb, list(range(n)), d, lambda i: d / f"pic{i}.png",
                                  lambda i: d / "a.wav", lambda *a: "p", lambda m: None)
            pics = {i: (d / f"pic{i}.png").read_bytes() for i in range(n) if (d / f"pic{i}.png").exists()}
        return left, events, pics, sb

    def test_every_scene_gets_a_start_frame_and_a_failed_one_is_drawn_again(self):
        left, events, pics, sb = self.run_starts(5, {(1, 77)})
        self.assertEqual(left, [])
        self.assertEqual(sorted(pics), [0, 1, 2, 3, 4])
        self.assertEqual(pics[1], b"78")   # the second seed passed
        self.assertEqual(sb["scenes"][1]["rig"]["tries"], [(77, False, "two people"), (78, True, "")])
        self.assertEqual(sb["scenes"][1]["rig"]["words"]["start"], "s")

    def test_drawing_starts_before_blender_has_built_every_scene(self):
        _left, events, pics, _sb = self.run_starts(6, set(), slow=.5)
        first_draw = next(k for k, e in enumerate(events) if e[0] == "drawn")
        last_build = max(k for k, e in enumerate(events) if e[0] == "built")
        self.assertLess(first_draw, last_build)
        self.assertEqual(len(pics), 6)

    def test_batches_start_small(self):
        self.assertEqual(rig._batches(list(range(7))), [[0, 1], [2, 3, 4, 5], [6]])


class LooksFromTheLibrary(unittest.TestCase):
    """Tập 5 trial: the storyboard's words dressed Bà Tư in brown, her sheet (the library's look) in a checked
    headscarf and purple blouse; the 3D way's words and the check follow the sheet."""

    def test_the_library_look_wins(self):
        sb = {"cast": [{"name": "Bà Tư", "look": "A 62-year-old woman, dark brown headscarf"}, {"name": "Lâm", "look": "A boy"}]}
        lib = {"Bà Tư": {"name": "Bà Tư", "look": "A 62-year-old woman, checked headscarf, purple blouse"}}
        with mock.patch.object(rig.cast, "find", side_effect=lambda cid, n: lib.get(n)):
            got = rig.looks_of(sb, 1)
        self.assertIn("purple", got["Bà Tư"])
        self.assertEqual(got["Lâm"], "A boy")

    def test_a_nameless_villager_takes_no_sheet_place(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for n in ("ba_tu", "ba_suu", "cuong"):
                (d / f"{n}_body.jpg").write_bytes(b"x")
            seen = [{"who": w, "side": "left"} for w in ("Bà Tư", "village man in the queue", "Bà Sửu", "Cường")]
            with mock.patch.object(rig.cast, "angle", side_effect=lambda cid, n, v: d / f"{rig.cast.slug(n)}_body.jpg"),                     mock.patch.object(rig.cast, "portrait", side_effect=lambda cid, n: d / f"{rig.cast.slug(n)}.jpg"),                     mock.patch.object(rig.cast, "find", return_value=None),                     mock.patch("app.sets.scene_plate", return_value=None):
                refs, _ = rig._refs({"id": 1}, {"cast": []}, {}, seen)
        self.assertEqual([r.name for r in refs], ["ba_tu_body.jpg", "ba_suu_body.jpg", "cuong_body.jpg"])

    def test_the_check_is_shown_the_sheets(self):
        seen = {}
        rig.check(Path("a.png"), Path("b.png"), "shot", ask=lambda s, p, sch, **k: seen.update(k, prompt=p) or {"ok": True},
                  sheets=[Path("ba_tu_body.jpg")])
        self.assertEqual(seen["images"], [Path("a.png"), Path("b.png"), Path("ba_tu_body.jpg")])
        self.assertIn("Picture 3 is the sheet of ba_tu", seen["prompt"])


class Unhide(unittest.TestCase):
    """Tập 5 trial scene 2: Bà Sửu on the road right behind Cường's shoulder, as the camera saw them."""

    def job(self):
        return {"camera": {"x": 0.0, "y": 0.0, "dir": [1.0, 0.0], "hfov": 60, "fix": {"who": "Cường"}},
                "people": [{"who": "Cường", "x": 2.6, "y": 0.0}, {"who": "Bà Sửu", "x": 4.2, "y": 0.1},
                           {"who": "villager", "x": 3.0, "y": 1.2}]}

    def test_the_one_behind_steps_aside_clear_of_everyone(self):
        j = self.job()
        self.assertEqual(rig.unhide(j), ["Bà Sửu"])
        p = {q["who"]: q for q in j["people"]}
        self.assertEqual((p["Cường"]["x"], p["Cường"]["y"]), (2.6, 0.0))   # the shot's subject stays
        ang = lambda q: math.degrees(math.atan2(q["y"], q["x"]))   # noqa: E731
        for o in ("Cường", "villager"):
            self.assertGreater(abs(ang(p["Bà Sửu"]) - ang(p[o])), 6)
        self.assertAlmostEqual(p["Bà Sửu"]["x"], 4.2, places=2)   # as far off as before

    def test_in_a_tight_shot_the_one_hidden_is_left_out(self):
        # Tập 5 trial scene 7: Cường's close-up, Bà Sửu right behind him, no room in the frame to step aside
        j = {"camera": {"x": 0.0, "y": 0.0, "dir": [1.0, 0.0], "hfov": 40, "fix": {"who": "Cường"}},
             "people": [{"who": "Cường", "x": 1.1, "y": 0.0}, {"who": "Bà Sửu", "x": 2.75, "y": -0.07}]}
        self.assertEqual(rig.unhide(j), ["Bà Sửu (left out)"])
        self.assertEqual([p["who"] for p in j["people"]], ["Cường"])

    def test_nobody_in_the_way_nobody_moves(self):
        j = self.job()
        j["people"][1]["y"] = -1.5
        self.assertEqual(rig.unhide(j), [])


class Behind(unittest.TestCase):
    def test_the_staging_sees_someone_behind_a_nearer_one(self):
        from app import floorplan
        figs = [{"who": "Cường", "x": .5, "size": 1.3, "depth": 2.5}, {"who": "Bà Sửu", "x": .34, "size": .79, "depth": 4.1},
                {"who": "Bà Tư", "x": .1, "size": 3.0, "depth": .9}]
        self.assertEqual(floorplan.behind(figs, 1216 / 832, skip=("Bà Tư",)), [("Bà Sửu", "Cường")])
        figs[1]["x"] = .75
        self.assertEqual(floorplan.behind(figs, 1216 / 832, skip=("Bà Tư",)), [])


class StepParts(unittest.TestCase):
    """The step panel's 3D parts: counted as the scenes are done, made-again ones counted apart."""

    def test_the_picture_steps_parts_as_they_go(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self.assertEqual([p["state"] for p in rig.parts(d, "images", "sheets", "running")], ["now", "todo", "todo"])
            rig.mark(d, "build", total=3, state="now")
            rig.mark(d, "draw", total=3, state="now")
            for i in (0, 1, 2):
                rig.mark(d, "build", done=i)
            rig.mark(d, "draw", done=0)
            rig.mark(d, "draw", redo=1)
            rig.mark(d, "draw", done=0)   # the same scene twice is one
            sheets, build, draw = rig.parts(d, "images", "images", "running")
            self.assertEqual(sheets["state"], "done")
            self.assertEqual((build["state"], build["done"], build["total"]), ("done", 3, 3))
            self.assertEqual((draw["state"], draw["done"], draw["total"], draw["redo"]), ("now", 1, 3, 1))
            self.assertEqual({p["state"] for p in rig.parts(d, "images", "clips", "done")}, {"done"})

    def test_the_clip_steps_parts_count_moving_and_speaking_clips(self):
        sb = {"scenes": [{"clip": "motion"}, {"clip": "lipsync"}, {"clip": "motion"}]}
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            rig.clip_plan(d, sb, [0, 1, 2], lambda i: i == 0)
            vace, talk = rig.parts(d, "clips", "clips", "running")
            self.assertEqual((vace["done"], vace["total"], vace["state"]), (1, 2, "now"))
            self.assertEqual((talk["done"], talk["total"]), (0, 1))


if __name__ == "__main__":
    unittest.main()
