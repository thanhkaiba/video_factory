"""Audio-story channels (app/pipeline/audiostory.py): the reading's sentences and their times, how the story is cut
into parts for the voice, and the subtitle file."""
import json
import shutil
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from app.pipeline import audiostory as AS


def _part(folder: Path, k: int, text: str, secs: float) -> None:
    n = len(text)
    st = [secs * i / n for i in range(n)]
    en = [secs * (i + 1) / n for i in range(n)]
    (folder / f"{k:02d}.json").write_text(json.dumps({"text": text, "alignment": {
        "characters": list(text), "character_start_times_seconds": st, "character_end_times_seconds": en}}, ensure_ascii=False), encoding="utf-8")
    with wave.open(str(folder / f"{k:02d}.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
        w.writeframes(b"\0\0" * int(24000 * secs))


class AudioStory(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_sentences_follow_the_voice_across_parts(self):
        _part(self.dir, 0, 'Mười hai giờ đêm. "Anh dùng gì ạ?" Hạ Vũ hỏi.', 6.0)
        _part(self.dir, 1, "Tuyết rơi.\n\nTrời sáng.", 4.0)
        with mock.patch.object(AS, "_seconds", side_effect=lambda p: 6.0 if p.name == "00.wav" else 4.0):
            subs, total, wavs = AS.sentences(self.dir)
        self.assertEqual([s[2] for s in subs], ["Mười hai giờ đêm.", "Anh dùng gì ạ?", "Hạ Vũ hỏi.", "Tuyết rơi.", "Trời sáng."])
        self.assertAlmostEqual(subs[0][0], 0.0)
        self.assertGreaterEqual(subs[3][0], 6.0 + AS.GAP - 1e-6)   # the second part starts after the first and the pause
        self.assertTrue(all(a < b for a, b, _ in subs))
        self.assertAlmostEqual(total, 10.0 + 2 * AS.GAP)
        self.assertEqual(len(wavs), 2)

    def test_parts_never_split_a_paragraph_and_stay_short(self):
        paras = ["a" * 500, "b" * 500, "c" * 500, "d" * 100]
        parts = AS.parts_of(paras)
        self.assertEqual(parts, [["a" * 500, "b" * 500], ["c" * 500, "d" * 100]])
        self.assertEqual(AS.parts_of(["x" * 2000]), [["x" * 2000]])   # one long paragraph is still read whole

    def test_subtitles_stay_until_the_next_line_unless_a_long_pause(self):
        out = self.dir / "s.ass"
        AS.write_ass([[0.0, 2.0, "Một."], [2.3, 4.0, "Hai."], [8.0, 9.0, "Ba."]], out)
        rows = [r for r in out.read_text(encoding="utf-8-sig").splitlines() if r.startswith("Dialogue")]
        self.assertIn("0:00:02.25", rows[0])   # until just before "Hai."
        self.assertIn("0:00:04.60", rows[1])   # a long pause after "Hai.": it goes 0.6 s after it ends
        self.assertTrue(all(f"MarginL" not in r for r in rows))

    def test_the_short_is_cut_from_the_copy_without_words(self):
        from app import jobs

        proj = self.dir
        for f in ("final.mp4", "teaser_src.mp4"):
            (proj / f).write_bytes(b"x")
        (proj / "subs.json").write_text("[]", encoding="utf-8")
        ran = {}
        with mock.patch.object(jobs.db, "get_video", return_value={"channel_id": 1, "title": "T", "meta": {}}), \
             mock.patch.object(jobs.db, "get_channel", return_value={"config": {"language": "vi", "teaser_pick": "opening"}}), \
             mock.patch.object(jobs.db, "update_video"), mock.patch.object(jobs.db, "log"), \
             mock.patch.object(jobs, "project_dir", return_value=proj), mock.patch.object(jobs, "teaser_text", return_value=""), \
             mock.patch("app.proc.run", side_effect=lambda args, **k: ran.setdefault("args", args)):
            jobs.cut_teaser(1)
        args = ran["args"]
        self.assertEqual(args[args.index("-i") + 1], str(proj / "teaser_src.mp4"))
        self.assertNotIn("crop=iw:ih*0.78", " ".join(args))


if __name__ == "__main__":
    unittest.main()
