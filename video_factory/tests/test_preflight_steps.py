"""Before a step runs, what it needs is checked on the machine that runs it, and the video STOPS with a plain message
instead of going on without it (the owner, 2026-12-09: "lỗi đã gặp thì không được lặp lại" - the sound step picked the
sounds by their names because the machine had no CLAP to listen with)."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import config, db, preflight_steps as pf
from app.pipeline import sfx

CUE = {"want": "a wooden door knock", "line": "", "seconds": 3.0, "ambience": False, "out": "x.mp3"}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for p in (mock.patch.object(config, "DATA", self.tmp), mock.patch.object(config, "TOOLS", self.tmp / "tools"),
                  mock.patch.object(db, "DB_FILE", self.tmp / "f.db")):
            p.start()
            self.addCleanup(p.stop)
        db.init()
        sfx._EARS.clear()
        self.addCleanup(sfx._EARS.clear)


class NoListeningWithoutEars(Base):
    """CLAP missing: never pick a sound by its name - stop and say which machine lacks it."""

    def test_find_stops_without_ears(self):
        with mock.patch.object(sfx, "ears", return_value=None), mock.patch.object(sfx, "choose") as choose:
            with self.assertRaises(sfx.NoEars) as e:
                sfx.find([dict(CUE)], log=lambda *_: None)
        choose.assert_not_called()                       # not even the sound editor is asked
        self.assertIn("chưa có CLAP để nghe tiếng động", str(e.exception))
        self.assertIn("Máy ", str(e.exception))
        self.assertIsInstance(e.exception, pf.PreflightError)   # a plain stop: the self-repair leaves it alone

    def test_listen_stops_without_ears(self):
        with mock.patch.object(sfx, "ears", return_value=None):
            with self.assertRaises(sfx.NoEars):
                sfx.listen([{"key": "a", "path": "x.mp3", "want": "knock"}])
        self.assertIsNone(sfx.listen([]))

    def test_a_listener_that_does_not_run_stops_the_step(self):
        class P:   # the CLAP process: prints a traceback and fails
            returncode = 1
            stdout = iter(["Traceback: no module named transformers\n"])

            def wait(self, timeout=None):
                return 1

            def kill(self):
                pass

        with mock.patch.object(sfx, "ears", return_value=Path("py.exe")), \
                mock.patch.object(sfx.subprocess, "Popen", return_value=P()), mock.patch.object(sfx.proc, "check"),                 mock.patch.object(config, "find_tool", return_value="ffmpeg"):
            with self.assertRaises(sfx.NoEars) as e:
                sfx.listen([{"key": "a", "path": "x.mp3", "want": "knock"}])
        self.assertIn("no module named transformers", str(e.exception))
        self.assertEqual(sfx._EARS, {})   # looked for again next time

    def test_the_ears_own_environment_is_looked_at_first(self):
        py = sfx.clap_home() / ".venv" / ("Scripts/python.exe" if config.IS_WINDOWS else "bin/python")
        py.parent.mkdir(parents=True)
        py.write_bytes(b"")
        with mock.patch.object(sfx, "_probe", return_value=True) as probe, mock.patch("app.setup.comfy.python_exe", return_value=None):
            self.assertEqual(sfx.ears(), py)
        self.assertEqual(probe.call_args[0][0], py)

    def test_the_owner_switching_listening_off_is_said_too(self):
        with mock.patch.object(config, "get", side_effect=lambda k: False if k == "sfx_listen" else None):
            self.assertIn("tắt nghe thử", sfx.no_ears_reason())


class StepChecks(Base):
    def test_sound_step_needs_ears_wherever_the_sounds_are_made(self):
        # here or on the rented GPU the sounds are listened to on this machine; on a peer, on the peer (lender())
        for where in ("local", "rent", "peer"):
            with mock.patch.object(sfx, "ears", return_value=None), mock.patch.object(config, "find_tool", return_value="ff"), \
                    mock.patch.object(pf, "_rent_keys", return_value=[]), mock.patch.object(pf, "_hub_problems", return_value=[]):
                got = pf.check("music", {"sfx": True}, where) if where != "peer" else pf.lender("music", {"sfx": True})
            self.assertTrue(any("CLAP" in x for x in got), where)

    def test_no_ears_needed_without_effects_or_with_an_api_maker(self):
        with mock.patch.object(sfx, "ears", return_value=None), mock.patch.object(config, "find_tool", return_value="ff"), \
                mock.patch.object(pf, "_hub_problems", return_value=[]):
            self.assertEqual(pf.check("music", {"sfx": False}, "local"), [])
            self.assertEqual(pf.check("music", {"sfx": True, "sfx_api": True}, "local"), [])

    def test_a_half_installed_mmaudio_is_a_problem_here(self):
        py = sfx.mm_python()
        py.parent.mkdir(parents=True)
        py.write_bytes(b"")   # the environment is there, the weights are not
        with mock.patch.object(sfx, "ears", return_value=Path("py")), mock.patch.object(config, "find_tool", return_value="ff"), \
                mock.patch.object(pf, "_hub_problems", return_value=[]), mock.patch.object(config, "rented", return_value=False):
            got = pf.check("music", {"sfx": True}, "local")
        self.assertTrue(any("MMAudio cài dở" in x for x in got), got)

    def test_render_needs_ffmpeg_and_ffprobe(self):
        # Tập 4 stopped on ffprobe of a voice file: a missing ffprobe is said before anything is made
        with mock.patch.object(config, "find_tool", side_effect=lambda n: None if n == "ffprobe" else "ffmpeg.exe"):
            got = pf.check("render", {})
        self.assertEqual(len(got), 1)
        self.assertIn("ffprobe", got[0])

    def test_voxcpm_voice_must_be_on_the_machine(self):
        from app import myvoice
        from app.pipeline import tts

        with mock.patch.object(myvoice, "names", return_value=["duc"]), mock.patch.object(config, "find_tool", return_value="ff"), \
                mock.patch.object(tts, "voxcpm_installed", return_value=False):
            got = pf.check("voice", {"tts_engine": "voxcpm", "tts_voice": "nam_8x"}, "local")
            self.assertTrue(any("nam_8x" in x for x in got))
            self.assertTrue(any("VoxCPM2 chưa cài" in x for x in got))
            with mock.patch.object(pf, "_rent_keys", return_value=[]):   # read on the rented GPU: no local install needed
                got = pf.check("voice", {"tts_engine": "voxcpm", "tts_voice": "duc"}, "rent")
            self.assertEqual(got, [])

    def test_rented_steps_need_the_rental_keys(self):
        with mock.patch.object(config, "get", return_value=None):
            got = pf.check("image", {}, "rent")
        self.assertTrue(any("R2" in x for x in got))
        self.assertTrue(any("API key" in x for x in got))

    def test_peer_steps_are_answered_by_the_peer(self):
        with mock.patch.object(pf, "_qa_ai", return_value=[]):
            self.assertEqual(pf.check("image", {}, "peer"), [])
            self.assertEqual(pf.check("image", {"where": {"image": "peer"}}), [])

    def test_pictures_are_never_drawn_unchecked_for_want_of_the_ai(self):
        # jobs: qa = image_qa and script.has_key() - with no AI signed in the pictures went through unchecked
        from app import llm

        with mock.patch.object(llm, "ready", return_value=False):
            got = pf.check("image", {"image_qa": "on", "where": {"image": "peer"}})
            self.assertTrue(any("Kiểm ảnh" in x for x in got), got)
            self.assertEqual(pf.check("image", {"image_qa": "off", "where": {"image": "peer"}}), [])
        with mock.patch.object(llm, "ready", return_value=True):
            self.assertEqual(pf.check("image", {"image_qa": "on", "where": {"image": "peer"}}), [])

    def test_a_peer_voice_is_answered_by_the_peer(self):
        # the voice and the sound step go to the peers as jobs (app/peerjob.py): VoxCPM2 and CLAP are the peer's to have;
        # the voice's recordings still come from this machine
        from app.pipeline import sfx, tts

        with mock.patch.object(config, "find_tool", return_value="ff"), mock.patch.object(tts, "voxcpm_installed", return_value=False), \
                mock.patch("app.myvoice.names", return_value=["duc"]):
            self.assertEqual(pf.check("voice", {"where": {"voice": "peer"}, "tts_engine": "voxcpm", "tts_voice": "duc"}), [])
            got = pf.check("voice", {"where": {"voice": "peer"}, "tts_engine": "voxcpm", "tts_voice": "nam"})
            self.assertTrue(any("nam" in x for x in got), got)
            self.assertTrue(any("VoxCPM2 chưa cài" in x for x in pf.check("voice", {"where": {"voice": "local"}, "tts_engine": "voxcpm", "tts_voice": "duc"})))
        with mock.patch.object(config, "find_tool", return_value="ff"), mock.patch.object(sfx, "no_ears_reason", return_value="chưa có CLAP"), \
                mock.patch.object(pf, "_hub_problems", return_value=[]):
            self.assertEqual(pf.check("music", {"where": {"music": "peer"}}), [])
            self.assertIn("chưa có CLAP", pf.check("music", {"where": {"music": "local"}}))
            # ... and the peer answers for itself
            self.assertIn("chưa có CLAP", pf.lender("music", {}))
        with mock.patch.object(tts, "voxcpm_installed", return_value=False):
            self.assertTrue(pf.lender("voice", {"tts_engine": "voxcpm"}))
            self.assertEqual(pf.lender("voice", {"tts_engine": "edge"}), [])

    def test_clips_need_wan_on_this_machine(self):
        from app import hub

        with mock.patch.dict(hub._mem, {"caps": {"models": {"wan22_i2v": False}}}):
            self.assertTrue(pf.check("clip", {"ai_clips": 40}, "local"))
            self.assertEqual(pf.check("clip", {"ai_clips": 0}, "local"), [])
        with mock.patch.dict(hub._mem, {"caps": {"models": {"wan22_i2v": True}}}):
            self.assertEqual(pf.check("clip", {"ai_clips": 40}, "local"), [])

    def test_local_image_and_voice_use_the_machines_own_list(self):
        from app import hub

        probs = [{"text": "Ảnh: chưa cài ComfyUI"}, {"text": "Giọng đọc: chưa cài/chưa chạy vieneu"}, {"text": "AI viết: x"}]
        with mock.patch.object(hub, "problems", return_value=probs), mock.patch.dict(hub._mem, {"caps": {"x": 1}}), \
                mock.patch.object(config, "find_tool", return_value="ff"):
            self.assertEqual(pf.check("image", {}, "local"), ["Ảnh: chưa cài ComfyUI"])
            self.assertEqual(pf.check("voice", {"tts_engine": "vieneu"}, "local"), ["Giọng đọc: chưa cài/chưa chạy vieneu"])

    def test_require_stops_with_every_problem_and_the_machine_name(self):
        with mock.patch.object(pf, "CHECKS", {"music": lambda c, w: ["chưa có CLAP"], "render": lambda c, w: []}), \
                mock.patch.object(pf, "machine_name", return_value="1660"):
            with self.assertRaises(pf.PreflightError) as e:
                pf.require({}, ("music", "render"))
            self.assertIn("Máy 1660", str(e.exception))
            self.assertIn("Âm thanh: chưa có CLAP", str(e.exception))
            pf.require({}, ("render",))   # nothing missing: goes on

    def test_steps_left_skips_what_is_made(self):
        from app import jobs

        vid = db.create_video(db.save_channel(None, "K", {}), "t", "")
        scenes = [{}, {}]
        (self.tmp / "p").mkdir()
        with mock.patch.object(jobs, "project_dir", return_value=self.tmp / "p"):
            for i in range(2):
                a, img = jobs.scene_files(vid, i)
                a.parent.mkdir(parents=True, exist_ok=True)
                img.parent.mkdir(parents=True, exist_ok=True)
                a.write_bytes(b"x")
            self.assertEqual(pf.steps_left(vid, scenes, db.get_video(vid)), ("image", "clip", "music", "render"))
            self.assertEqual(pf.steps_left(vid, scenes, {"meta": {"pictures_only": True}}), ("image",))

    def test_a_preflight_stop_is_not_a_fault_for_the_self_repair(self):
        # jobs' runner logs "Dừng video:", not "LỖI:", so the self-repair never turns a step off to get past it
        src = (Path(__file__).resolve().parents[1] / "app" / "jobs.py").read_text(encoding="utf-8")
        i = src.index("except preflight_steps.PreflightError as e:")
        self.assertLess(i, src.index("except Exception as e:", i))
        self.assertIn('db.log(vid, f"Dừng video: {e}")', src[i:i + 600])
        self.assertIn("preflight_steps.require(cfg, preflight_steps.steps_left(", src)


class SystemPage(Base):
    def test_ears_can_be_installed_from_the_system_page(self):
        from app.setup import system

        self.assertIn("sfx_clap", system.INSTALLERS)
        self.assertEqual(sfx.clap_home(), config.TOOLS / "engines" / "clap")
        # the cache the installer fills is the one the listener reads
        self.assertIn('str(config.TOOLS / "engines" / "clap" / "hf")', (Path(sfx.__file__)).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
