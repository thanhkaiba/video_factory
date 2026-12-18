"""A scene's reading feeling and pace, changed by the owner on the video page: kept in the storyboard, and the scene's
voice is made again (owner, 2026-12-09: "Lời đưa cho giọng đọc nên kèm cảm xúc")."""
import unittest

from tests import isolate

isolate.data("vf_scenefeel_")

from app import db, jobs, main  # noqa: E402


class SceneFeelTest(unittest.TestCase):
    def setUp(self):
        self.vid = db.create_video(1, "Tập thử")
        db.update_video(self.vid, status="review")
        jobs.save_storyboard(self.vid, {"title": "Tập thử", "scenes": [
            {"narration": "“A lô!”", "spoken": "“A lô!”", "image_prompt": "a man", "delivery": "", "pace": "normal",
             "speech": [{"who": "Cường", "delivery": "loud"}], "speakers": ["Cường"]},
            {"narration": "Làng yên.", "spoken": "Làng yên.", "image_prompt": "a village", "delivery": "soft", "pace": "slow",
             "speech": [], "speakers": []}]})
        self.audio = [jobs.scene_files(self.vid, i)[0] for i in range(2)]
        for a in self.audio:
            a.parent.mkdir(parents=True, exist_ok=True)
            a.write_bytes(b"x")

    def save(self, i, **body):
        base = {"narration": "", "spoken": "", "image_prompt": "", "video_prompt": "", "motion": "zoom_in"}
        sc = jobs.load_storyboard(self.vid)["scenes"][i]
        base.update(narration=sc["narration"], spoken=sc["spoken"], image_prompt=sc["image_prompt"])
        base.update(body)
        return main.update_scene(self.vid, i, base)

    def test_a_speakers_new_feeling_is_kept_and_the_voice_redone(self):
        self.save(0, delivery=None, speech=["shouts"], pace="normal")
        sc = jobs.load_storyboard(self.vid)["scenes"][0]
        self.assertEqual(sc["speech"][0]["delivery"], "shouts")
        self.assertFalse(self.audio[0].exists())
        self.assertTrue(self.audio[1].exists())

    def test_the_narrators_feeling_and_pace(self):
        self.save(1, delivery="sad", speech=[], pace="fast")
        sc = jobs.load_storyboard(self.vid)["scenes"][1]
        self.assertEqual((sc["delivery"], sc["pace"]), ("sad", "fast"))
        self.assertFalse(self.audio[1].exists())

    def test_nothing_changed_keeps_the_voice(self):
        self.save(0, delivery=None, speech=["loud"], pace="normal")
        self.save(1, delivery="soft", speech=[], pace="slow")
        self.assertTrue(all(a.exists() for a in self.audio))

    def test_an_unknown_feeling_is_ignored(self):
        self.save(1, delivery="dancing", speech=[], pace="sideways")
        sc = jobs.load_storyboard(self.vid)["scenes"][1]
        self.assertEqual((sc["delivery"], sc["pace"]), ("soft", "slow"))
        self.assertTrue(self.audio[1].exists())


    def test_a_line_fixed_keeps_the_directors_sets(self):
        # 2026-12-18: 8 lines fixed in #129 sent the director over all 270 scenes again
        from app import sets

        sb = jobs.load_storyboard(self.vid)
        sb["sets_key"] = sets.key(sb)
        jobs.save_storyboard(self.vid, sb)
        self.save(1, narration="Làng yên. Gió nổi.", spoken="Làng yên. Gió nổi.")
        sb = jobs.load_storyboard(self.vid)
        self.assertEqual(sb["scenes"][1]["narration"], "Làng yên. Gió nổi.")
        self.assertEqual(sb["sets_key"], sets.key(sb))
        self.assertFalse(self.audio[1].exists())

    def test_sets_not_made_yet_stay_owed(self):
        from app import sets

        sb = jobs.load_storyboard(self.vid)
        sb["sets_key"] = "made-for-another-draft"
        jobs.save_storyboard(self.vid, sb)
        self.save(1, narration="Làng yên. Gió nổi.", spoken="Làng yên. Gió nổi.")
        self.assertNotEqual(jobs.load_storyboard(self.vid)["sets_key"], sets.key(jobs.load_storyboard(self.vid)))


if __name__ == "__main__":
    unittest.main()
