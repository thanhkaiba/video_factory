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


if __name__ == "__main__":
    unittest.main()
