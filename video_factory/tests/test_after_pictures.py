"""After the pictures of a "chỉ vẽ ảnh" run: Tập 4 (2026-12-08) stopped on ffprobe of a missing audio/042.wav once its
181 pictures were drawn, and the owner's bell said only "Video lỗi: <title>" - and "0 cảnh còn lại không vẽ lại nữa"."""
from tests import isolate

isolate.data("vf_after_pictures_test_")

import unittest  # noqa: E402
from unittest import mock  # noqa: E402

from app import jobs  # noqa: E402


class AfterPictures(unittest.TestCase):
    def test_a_scene_with_no_voice_gets_no_second_picture_yet(self):
        scenes = [{"alt_prompt": "a close view"}, {"narration": "n"}]
        with mock.patch.object(jobs, "media_duration", side_effect=AssertionError("no voice: not measured")):
            self.assertEqual(jobs.alt_scenes(987654, scenes), [])

    def test_the_bell_says_what_went_wrong(self):
        e = RuntimeError(r"Lệnh lỗi (1): C:\Users\x\ffmpeg\bin\ffprobe.exe -v error ..." + "\n"
                         + r"D:\VideoFactory\data\projects\1\audio\042.wav: No such file or directory")
        self.assertEqual(jobs.err_brief(e), "042.wav: No such file or directory")
        self.assertEqual(jobs.err_brief(ValueError("Không có máy nào rảnh")), "Không có máy nào rảnh")

    def test_no_word_when_nothing_is_left_to_draw(self):
        told = []
        ok = jobs.draw_pipelined([], lambda i: None, lambda i: ("p", []), lambda *a: None, None, 1, lambda m: None,
                                 lambda n: None, lambda: None, budget=0.001, over=told.append)
        self.assertEqual(told, [])

    def test_the_owners_notes_are_rewritten_a_few_at_a_time_into_the_words_drawn(self):
        # Tập 4: 37 notes in one call ran past the answer's length and none was applied; and the rewrite went to
        # image_prompt while a staged scene is drawn from staged_prompt
        from app import sets
        from app.pipeline import script
        scenes = [{"narration": "n", "image_prompt": f"old {k}", "staged_prompt": f"staged {k}", "staged": {"camera": {}}}
                  for k in range(20)]
        sb = {"scenes": scenes}
        calls = []

        def ask(system, prompt, schema, max_tokens):
            got = [int(x) for x in __import__("re").findall(r"Scene (\d+):", prompt)]
            calls.append(got)
            return {"scenes": [{"index": i, "image_prompt": f"new {i}", "video_prompt": ""} for i in got]}

        with mock.patch.object(script, "_ask", ask), mock.patch.object(script, "_system", lambda ch: ""),                 mock.patch.object(sets, "blocking_key", lambda sc: "k"):
            for sc in scenes:
                sc["staged_for"] = "k"
            n = script.apply_owner_fixes({"id": 1, "config": {}}, sb, {k: {"image": "wrong"} for k in range(20)}, lambda m: None)
        self.assertEqual(n, 20)
        self.assertTrue(all(len(c) <= script.OWNER_FIX_BATCH for c in calls))
        self.assertEqual(scenes[3]["staged_prompt"], "new 3")
        self.assertEqual(scenes[3]["image_prompt"], "old 3")


if __name__ == "__main__":
    unittest.main()
