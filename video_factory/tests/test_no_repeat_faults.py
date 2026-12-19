"""Faults the owner met that were fixed in code without a test: each one pinned here so it cannot come back unseen
(the owner, 2026-12-09: "lỗi đã gặp thì không được lặp lại"). One test per fault, named after what went wrong."""
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import cast, config, db
from app.pipeline import images, script, sfx


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for p in (mock.patch.object(config, "DATA", self.tmp), mock.patch.object(db, "DB_FILE", self.tmp / "f.db")):
            p.start()
            self.addCleanup(p.stop)
        db.init()


class Sounds(Tmp):
    def test_f7d6a9f_no_empty_mmaudio_call_when_every_effect_was_found(self):
        # an empty list sent to the rented GPU was refused, and MMAudio then counted as broken for six hours
        with mock.patch.object(sfx, "mm_run") as run:
            sfx._mm_made([{"want": "knock", "seconds": 2.0}], [], {}, lambda *_: None, {})
        run.assert_not_called()
        self.assertLess(sfx._GEN_FAILED.get("mmaudio", 0), __import__("time").time() + 1)

    def test_5704309_self_repair_never_turns_music_or_sounds_off(self):
        # "no music for the channel" took the music out of every later Rơm Vàng video over one CUDA error
        from app import selfheal

        cid = db.save_channel(None, "Rơm Vàng", {"sfx": True, "music_provider": "comfyui", "ai_clips": 40})
        vid = db.create_video(cid, "t", "")
        with mock.patch.object(selfheal.llm, "available", return_value=(True, "")), \
                mock.patch("app.pipeline.tts.health", return_value=(False, "")):
            opts = selfheal.setting_options(vid)
        for o in opts:
            self.assertFalse(o["key"] == "sfx" and not o["value"], o)
            self.assertFalse(o["key"] == "music_provider" and o["value"] in ("none", ""), o)


class Downloads(Tmp):
    def test_72203a1_a_line_closed_early_is_not_a_finished_file(self):
        from app.setup import tasks

        class Resp(io.BytesIO):
            status = 200
            headers = {"Content-Length": "1000"}

        dest = self.tmp / "model.safetensors"
        with mock.patch.object(tasks._opener, "open", return_value=Resp(b"x" * 400)):
            with self.assertRaises(RuntimeError) as e:
                tasks.download("https://example.invalid/m", dest, lambda *a, **k: None)
        self.assertIn("bị ngắt", str(e.exception))
        self.assertFalse(dest.exists())   # the part stays a part: the next try goes on from it


class Prompts(unittest.TestCase):
    def test_3efd22f_f591f97_the_clip_tail_names_only_what_is_there_and_asks_for_full_movement(self):
        # CFG 1 draws what is named: 'nobody walks into the picture' brought strangers (Tập 3: 50 of 66 clips);
        # 'small natural movements' shrank a flinch to a breath (Tập 4)
        low = images.CLIP_TAIL.lower()
        for bad in ("nobody", "no one", "no people", "small natural movements", "never "):
            self.assertNotIn(bad, low)
        self.assertIn("clear and full", low)

    def test_742f58d_552493b_the_check_asks_for_floating_tools_bodiless_arms_space_and_logic(self):
        with mock.patch.object(script, "_ask", return_value={"seen": "", "score": 9}) as ask:
            script._check_image_scored(Path("x.png"), {"image_prompt": "a", "narration": "b"}, "", [])
        rules = ask.call_args[0][0]
        self.assertIn("floats beside the hand", rules)
        self.assertIn("from an edge with no body", rules)
        self.assertIn("`space_wrong`", rules)
        self.assertIn("`logic_wrong`", rules)

    def test_ea4e3e1_used_story_machinery_is_never_used_again(self):
        # Rơm Vàng's first three episodes all turned on a ledger and a public confession
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        with mock.patch.object(config, "DATA", tmp):
            cast.save_devices(7, ["cuốn sổ nợ làm bằng chứng", "nhận lỗi trước cả làng"])
            bible = cast.bible(7)
        self.assertIn("ALREADY USED IN EARLIER EPISODES", bible)
        self.assertIn("cuốn sổ nợ làm bằng chứng", bible)
        self.assertIn("not even renamed", bible)

    def test_a_videos_own_facts_and_devices_are_never_read_back_to_it_as_an_earlier_episode(self):
        # #134, 2026-12-19: its own facts, saved by a run stopped half way, came back as "Tập 1" and the review gave its
        # script 3/10 for retelling an earlier episode - itself
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        with mock.patch.object(config, "DATA", tmp):
            cast.save_facts(7, ["Tập 1: Tomasz wpisał swoje nazwisko", "Tập 2: Kiełb dostał naganę"])
            cast.save_devices(7, ["zeszyt z zasadami", "stary dziennik"])
            own = ["Tập 2: Kiełb dostał naganę", "zeszyt z zasadami"]
            bible = cast.bible(7, "", own)
            self.assertIn("Tomasz wpisał", bible)            # an earlier episode's stays
            self.assertNotIn("Kiełb dostał", bible)          # its own does not
            self.assertNotIn("zeszyt z zasadami", bible)
            self.assertIn("stary dziennik", bible)
            # the storyboard's own items match without the episode tag the save put in front
            self.assertNotIn("Kiełb", cast.bible(7, "", ["Kiełb dostał naganę"]))
            self.assertIn("Kiełb", cast.bible(7))

    def test_the_review_is_given_the_bible_without_the_videos_own_entries(self):
        src = (Path(__file__).resolve().parents[1] / "app" / "pipeline" / "script.py").read_text(encoding="utf-8")
        i = src.index("own = [*(ch.get(\"_own\") or ()), *(sb.get(\"facts\") or []), *(sb.get(\"devices\") or [])]")
        self.assertIn("castlib.bible(ch.get(\"id\"), ch.get(\"serial\", \"\"), own)", src[i:i + 400])
        jobs_src = (Path(__file__).resolve().parents[1] / "app" / "jobs.py").read_text(encoding="utf-8")
        self.assertIn('ch = {**ch, "_own": _own_saved(vid)}', jobs_src)
        self.assertIn("if x not in _own_saved(vid)] + new", jobs_src)   # a direction run again replaces, never adds


class Checks(unittest.TestCase):
    def test_0d77519_one_failed_picture_check_skips_only_that_picture(self):
        from app import jobs
        checked, held = [], []

        def check(i, path):
            checked.append(i)
            if i < 3:
                raise script.ScriptError("review offline")
            return True, "", 9

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(images, "helpers", return_value=[]):
            jobs.draw_pipelined(list(range(4)), lambda i: Path(tmp)/f"{i}.png", lambda i: ("", []),
                                lambda prompt, refs, f: f.touch(), check, 1, lambda m: None,
                                lambda n: None, lambda: None, kept=held.append)
        self.assertEqual(sorted(checked), [0, 1, 2, 3])
        self.assertEqual(sorted(held), [0, 1, 2])


class Retry(unittest.TestCase):
    def test_29952dc_a_failed_music_run_is_tried_once_more_after_the_card_is_cleared(self):
        # Tập 3 lost its music to one "CUDA driver version is insufficient" error
        src = (Path(__file__).resolve().parents[1] / "app" / "jobs.py").read_text(encoding="utf-8")
        i = src.index("dọn bộ nhớ card rồi thử lại một lần")
        tail = src[i:i + 600]
        self.assertIn("comfy.free_memory()", tail)
        self.assertIn("music.generate(", tail)


if __name__ == "__main__":
    unittest.main()
