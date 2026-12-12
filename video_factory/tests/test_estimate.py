"""The estimate shown before a video is made (app/estimate.py): hours and money from the channel's factory and the
measured history; a rented GPU bills boot + work + the idle time it is kept + the grace, peers and this machine bill
nothing, an API bills its units. Synthetic history only: nothing is read from or written to the app's data."""
import os
import tempfile
import unittest

from tests import isolate  # noqa: E402

isolate.data("vf_estimate_test_")   # never the real data folder (tests/isolate.py)

from app import estimate as E  # noqa: E402
from app.pipeline import images  # noqa: E402


def rental(price=0.5, boot=600.0, feats=("images",), stats=None, ready=True, hours=1.0):
    return {"pod": "1", "price": price, "since": 1.0, "ready_at": 2.0 if ready else 0.0, "boot_s": boot if ready else None,
            "features": list(feats), "stats": stats or {}, "hours": hours, "cost": round(hours * price, 3)}


def done_video(vid=1, cid=1, scenes=100, steps=None):
    return {"id": vid, "channel_id": cid, "status": "published", "meta": {"scenes": scenes, "duration": scenes * 4.0,
            "cost": {"steps": steps or {"script": {"sec": 2000, "ai_usd": 10.0}, "images": {"sec": 3000, "ai_usd": 1.0},
                                        "render": {"sec": 1000, "ai_usd": 0.0}}}}}


PLAN = {"scenes": 100, "voice_s": 400.0, "chars": 6000, "motion": 10, "lipsync": 5, "lipsync_windows": 6, "tracks": 2,
        "cast": 0, "places": 0, "source": "storyboard"}
RENT_ALL = {"where": {"voice": "rent", "image": "rent", "clip": "rent", "music": "rent"}, "tts_engine": "voxcpm",
            "image_provider": "comfyui", "music_provider": "comfyui", "ai_clips": 50, "lip_sync": True, "image_qa": "off"}


class RatesTest(unittest.TestCase):
    def test_measured_numbers_win_over_the_fallbacks(self):
        rows = [rental(price=0.40, stats={"image": {"n": 100, "seconds": 1000.0}}),
                rental(price=0.60, stats={"image": {"n": 50, "seconds": 1000.0}}),
                rental(ready=False, hours=0.2)]
        m = E.rent_rates(rows)
        self.assertAlmostEqual(m["price"][0], 0.50)
        self.assertAlmostEqual(m["image_s"][0], 15.0)          # median of 10 and 20 s a picture
        self.assertAlmostEqual(m["failed_usd"][0], rows[2]["cost"] / 2)   # the failed boot's money over the 2 rentals that worked
        self.assertNotIn("clip_mid_s", m)                      # nothing measured it: the fallback is used

    def test_a_rental_that_mixed_lipsync_into_clip_says_nothing_about_motion_clips(self):
        mixed = rental(feats=("clips", "lipsync"), stats={"clip": {"n": 10, "seconds": 3000.0}})
        clean = rental(feats=("clips",), stats={"clip": {"n": 10, "seconds": 600.0}})
        new = rental(feats=("clips", "lipsync"), stats={"clip": {"n": 4, "seconds": 1600.0, "p720": 4},
                                                         "lipsync": {"n": 2, "seconds": 300.0, "windows": 3}})
        m = E.rent_rates([mixed, clean, new])
        self.assertEqual(m["clip_fast_s"], (60.0, 1))
        self.assertEqual(m["clip_mid_s"], (400.0, 1))
        self.assertEqual(m["lipsync_window_s"], (100.0, 1))

    def test_windows_follow_the_lipsync_workflow(self):
        self.assertEqual(E.windows(3.0), 1)     # 76 frames: one 81-frame window
        self.assertEqual(E.windows(6.0), 2)     # 151 frames
        self.assertEqual(E.windows(12.0), 5)    # 301 frames: 81 + 4 x 72 > 301 > 81 + 3 x 72


class EstimateTest(unittest.TestCase):
    def test_everything_rented_bills_boot_work_and_grace(self):
        rows = [rental(price=0.5, boot=600.0, feats=("clips", "lipsync"),
                       stats={"image": {"n": 10, "seconds": 200.0}, "clip": {"n": 10, "seconds": 1000.0, "p720": 0},
                              "lipsync": {"n": 3, "seconds": 300.0, "windows": 3}, "tts": {"n": 1, "seconds": 300.0, "items": 100},
                              "music": {"n": 2, "seconds": 100.0}, "sfx": {"n": 1, "seconds": 60.0}})]
        out = E.estimate(RENT_ALL, PLAN, {"rent": rows, "videos": []})
        by = {s["stage"]: s for s in out["steps"]}
        self.assertEqual(by["images"]["sec"], round(20.0 * round(100 * 1.05)))
        self.assertEqual(by["clips"]["sec"], 1000)               # 10 clips x 100 s, no redo with the check off
        self.assertEqual(by["lipsync"]["sec"], 600)              # 6 windows x 100 s
        self.assertEqual(by["voice"]["sec"], 300)                # 100 lines x 3 s
        work = sum(s["gpu_work_s"] for s in out["steps"])
        idle = sum(s["sec"] for s in out["steps"][3:] if s["stage"] in ("thumbnail",))   # thumbnail falls between clips and sound
        self.assertAlmostEqual(out["rent"]["hours"], round((600 + 180 + work + idle) / 3600, 2), places=2)
        self.assertAlmostEqual(out["total"]["gpu_usd"], out["rent"]["usd"], places=1)
        self.assertEqual(out["rent"]["rentals"], 1)
        self.assertEqual(out["basis"]["image_s"], "đo (1 mẫu)")

    def test_peers_and_this_machine_cost_nothing_but_take_hours(self):
        cfg = {**RENT_ALL, "where": {"voice": "peer", "image": "peer", "clip": "peer", "music": "local"}}
        out = E.estimate(cfg, PLAN, {"rent": [], "videos": []}, settings={"machine_mode": "rent"})
        self.assertEqual(out["total"]["gpu_usd"], 0)
        self.assertEqual(out["rent"]["rentals"], 0)
        self.assertGreater(out["total"]["hours"], 1)
        self.assertEqual(out["basis"]["image_s"], "mặc định")

    def test_only_the_clips_rented_after_peer_pictures(self):
        cfg = {**RENT_ALL, "where": {"voice": "peer", "image": "peer", "clip": "rent", "music": "peer"}, "clip_quality": "mid", "image_qa": "on"}
        out = E.estimate(cfg, PLAN, {"rent": [], "videos": []})
        by = {s["stage"]: s for s in out["steps"]}
        self.assertEqual(by["clips"]["sec"], round(E.FALLBACK["clip_mid_s"] * 10 * (1 + 1 / 3)))   # mid tier, 1 in 3 made again
        self.assertEqual(by["images"]["gpu_usd"], 0)
        boot = by["rent_boot"]
        self.assertLess([s["stage"] for s in out["steps"]].index("rent_boot"), [s["stage"] for s in out["steps"]].index("clips"))
        self.assertEqual(boot["sec"], round(E.FALLBACK["boot_s"]))
        self.assertEqual(out["rent"]["price"], E.FALLBACK["price"])

    def test_api_voice_and_ai_money_from_the_finished_videos(self):
        cfg = {"where": {"image": "local"}, "tts_engine": "elevenlabs_v4", "image_provider": "comfyui", "music_provider": "none", "ai_clips": 0}
        hist = {"rent": [], "videos": [done_video(scenes=100), done_video(vid=2, scenes=50, steps={"script": {"sec": 1000, "ai_usd": 10.0}})], "cid": 1}
        out = E.estimate(cfg, PLAN, hist, prices={"elevenlabs_v4": 0.15})
        by = {s["stage"]: s for s in out["steps"]}
        self.assertAlmostEqual(by["voice"]["api_usd"], 6000 / 1000 * 0.15, places=3)
        self.assertAlmostEqual(by["script"]["ai_usd"], (0.1 + 0.2) / 2 * 100, places=2)   # median per scene x 100 scenes
        self.assertEqual(by["script"]["sec"], round((20 + 20) / 2 * 100))
        self.assertNotIn("clips", by)
        self.assertEqual(out["total"]["gpu_usd"], 0)


class PlanTest(unittest.TestCase):
    def test_the_storyboard_decides_motion_and_speaking_clips(self):
        sb = {"scenes": [
            {"narration": "Bà nói: “Về đi con.”", "cast": ["Bà"], "shot": "close", "video_prompt": "x", "clip": "lipsync"},
            {"narration": "Trời tối dần.", "cast": ["Bà"], "shot": "medium", "video_prompt": "x", "clip": "motion"},
            {"narration": "Cánh đồng.", "cast": [], "shot": "wide", "video_prompt": "x"},
            {"narration": "Lúa chín.", "cast": ["Bà"], "shot": "medium", "video_prompt": "x", "clip": "still"},
        ], "cast": [{"name": "Bà"}], "places": []}
        cfg = {"ai_clips": 10, "lip_sync": True, "image_provider": "comfyui"}
        p = E.plan_from_storyboard(cfg, sb, [6.0, 3.0, 2.0, 2.0])
        self.assertEqual((p["scenes"], p["lipsync"], p["lipsync_windows"], p["motion"]), (4, 1, 2, 1))
        self.assertAlmostEqual(p["voice_s"], 13.0)
        off = E.plan_from_storyboard({**cfg, "lip_sync": False}, sb, [6.0, 3.0, 2.0, 2.0])
        self.assertEqual((off["lipsync"], off["motion"]), (0, 2))
        none = E.plan_from_storyboard({**cfg, "ai_clips": 0}, sb)
        self.assertEqual((none["lipsync"], none["motion"]), (0, 0))

    def test_a_video_not_written_yet_takes_the_channel_s_recent_ones(self):
        plans = [{**PLAN, "scenes": 100}, {**PLAN, "scenes": 200}, {**PLAN, "scenes": 180}]
        self.assertEqual(E.typical_plan({}, plans)["scenes"], 180)
        cold = E.typical_plan({"format": "long", "duration_min": 8, "ai_clips": 0}, [], [done_video(scenes=100)], cid=1)
        self.assertEqual(cold["source"], "target")
        self.assertEqual(cold["scenes"], 120)   # 480 s at the 4 s a scene of the channel's finished video
        self.assertEqual(cold["motion"], 0)


class StatTest(unittest.TestCase):
    def test_speaking_clips_and_720p_clips_are_recorded_apart(self):
        talk = {"1": {"class_type": "WanInfiniteTalkToVideo", "inputs": {}}, "2": {"class_type": "WanInfiniteTalkToVideo", "inputs": {}},
                "9": {"class_type": "SaveVideo", "inputs": {}}}
        self.assertEqual(images._stat("clip", talk), ("lipsync", {"windows": 2}))
        wan = {"1": {"class_type": "WanImageToVideo", "inputs": {"width": 1280, "height": 720}}}
        self.assertEqual(images._stat("clip", wan), ("clip", {"p720": 1}))
        wan["1"]["inputs"].update(width=480, height=832)   # a vertical Short at 480p
        self.assertEqual(images._stat("clip", wan), ("clip", {"p720": 0}))
        self.assertEqual(images._stat("image", wan), ("image", {}))


if __name__ == "__main__":
    unittest.main()
