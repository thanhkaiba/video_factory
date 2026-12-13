"""Audio-story channels (app/pipeline/audiostory.py): the reading's sentences and their times, how the story is cut
into parts for the voice, and the subtitle file."""
import json
import shutil
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

import subprocess

from app import config
from app.pipeline import audiostory as AS


def _part(folder: Path, k: int, text: str, secs: float) -> None:
    n = len(text)
    st = [secs * i / n for i in range(n)]
    en = [secs * (i + 1) / n for i in range(n)]
    (folder / f"{k:03d}.json").write_text(json.dumps({"text": text, "alignment": {
        "characters": list(text), "character_start_times_seconds": st, "character_end_times_seconds": en}}, ensure_ascii=False), encoding="utf-8")
    with wave.open(str(folder / f"{k:03d}.wav"), "wb") as w:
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
        with mock.patch.object(AS, "_seconds", side_effect=lambda p: 6.0 if p.name == "000.wav" else 4.0):
            subs, total, wavs = AS.sentences(self.dir)
        self.assertEqual([s[2] for s in subs], ["Mười hai giờ đêm.", "Anh dùng gì ạ?", "Hạ Vũ hỏi.", "Tuyết rơi.", "Trời sáng."])
        self.assertAlmostEqual(subs[0][0], 0.0)
        self.assertGreaterEqual(subs[3][0], 6.0 + AS.GAP - 1e-6)   # the second part starts after the first and the pause
        self.assertTrue(all(a < b for a, b, _ in subs))
        self.assertAlmostEqual(total, 10.0 + 2 * AS.GAP)
        self.assertEqual(len(wavs), 2)

    def test_parts_are_short_whole_sentences_of_one_paragraph(self):
        s1, s2, s3 = "Câu một " + "a" * 150 + ".", "Câu hai " + "b" * 150 + ".", "Ngắn."
        parts = AS.parts_of([f"{s1} {s2} {s3}", "Đoạn mới."])
        self.assertEqual(parts, [(s1, AS.BREATH), (f"{s2} {s3}", AS.GAP), ("Đoạn mới.", AS.GAP)])
        self.assertTrue(all(len(t) <= AS.PART_CHARS for t, _ in parts))
        long = "x" * 400 + "."
        self.assertEqual(AS.parts_of([long]), [(long, AS.GAP)])   # a sentence longer than a part is still read whole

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

    def test_further_shorts_never_overlap_and_are_made_once(self):
        from app import jobs

        proj = self.dir
        subs = [[i * 5.0, i * 5.0 + 4.5, f"Câu {i}."] for i in range(120)]   # ten minutes, a sentence every 5 s
        (proj / "subs.json").write_text(json.dumps(subs), encoding="utf-8")
        (proj / "teaser_src.mp4").write_bytes(b"x")
        state = {"meta": {"teaser_cut": {"t0": 290.0, "length": 58.0}, "description": "Mô tả.", "tags": []}}
        video = lambda vid: {"id": 1, "channel_id": 55, "title": "Truyện", "meta": dict(state["meta"])}  # noqa: E731
        upd = lambda vid, **k: state.update(meta=k["meta"]) if "meta" in k else None  # noqa: E731
        cuts, ups = [], []
        pick = lambda block, lo, hi, title, lang: {"first": 0, "last": len(block) - 1, "hook": f"Hook {block[0]['start']:.0f}", "why": ""}  # noqa: E731
        with mock.patch.object(jobs.db, "get_video", side_effect=video), \
             mock.patch.object(jobs.db, "get_channel", return_value={"id": 55, "config": {"language": "vi", "shorts_count": 3, "shorts_seconds": 59}}), \
             mock.patch.object(jobs.db, "update_video", side_effect=upd), mock.patch.object(jobs.db, "log"), \
             mock.patch.object(jobs, "project_dir", return_value=proj), mock.patch.object(jobs.script, "has_key", return_value=True), \
             mock.patch.object(jobs.script, "pick_teaser", side_effect=pick), \
             mock.patch.object(jobs, "_cut_vertical", side_effect=lambda proj, cfg, src, t0, length, *a: cuts.append((t0, t0 + length, src.name))), \
             mock.patch.object(jobs.youtube, "upload", side_effect=lambda *a, **k: ups.append(a[3]) or f"S{len(ups)}"), \
             mock.patch.object(jobs.youtube, "post_comment", return_value="C"):
            self.assertEqual(jobs.more_shorts(1, "FULL"), 2)
            self.assertEqual(jobs.more_shorts(1, "FULL"), 0)   # a retry makes nothing twice
        self.assertEqual(len(cuts), 2)
        spans = [(290.0, 348.0)] + [(a, b) for a, b, _ in cuts]
        for i, (a, b) in enumerate(spans):
            self.assertLessEqual(b - a, 59.0)
            for c, d in spans[i + 1:]:
                self.assertTrue(b <= c or d <= a, spans)
        self.assertTrue(all(n == "teaser_src.mp4" for _, _, n in cuts))
        self.assertTrue(all("https://youtu.be/FULL" in d for d in ups))
        self.assertEqual([x["id"] for x in state["meta"]["shorts_more"]], ["S1", "S2"])


if __name__ == "__main__":
    unittest.main()


class MusicAndPicture(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_music_sits_under_the_voice(self):
        ff = config.find_tool("ffmpeg")
        subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:d=12", "-af", "volume=0.5", "-ar", "48000", "-ac", "2",
                        str(self.dir / "narration.wav")], check=True)
        music = self.dir / "music.wav"
        subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=660:d=5", "-ar", "44100", str(music)], check=True)
        mix = AS._with_music(self.dir, music, 12.0, ff, 0)
        self.assertAlmostEqual(AS._seconds(mix), 12.0, delta=0.2)      # as long as the voice: the 5 s track looped
        self.assertFalse((self.dir / "_music_turn.wav").exists())

    def test_music_file_and_loop_mode(self):
        with mock.patch.object(config, "DATA", self.dir):
            self.assertIsNone(AS.music_file(9))
            (self.dir / "channels" / "9").mkdir(parents=True)
            (self.dir / "channels" / "9" / "music.mp3").write_bytes(b"x")
            self.assertEqual(AS.music_file(9).name, "music.mp3")
        from PIL import Image
        bg = self.dir / "background.png"
        Image.new("RGB", (64, 36), (10, 20, 40)).save(bg)
        bg.with_suffix(".json").write_text('{"mode": "free"}', encoding="utf-8")
        with mock.patch.object(AS, "_loop_free") as free, mock.patch.object(AS.subprocess, "run"):
            AS.make_loop(bg, self.dir / "loop.mp4", self.dir / "_frames")
        free.assert_called_once()
