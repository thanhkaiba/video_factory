import json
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


if __name__ == "__main__":
    unittest.main()
