"""Regression tests for the Flow Omni 1.2 Flash prompt, staging, script, GPU VRAM and export fixes.
Runnable directly without pytest: python -m tests.test_flow_review_fixes
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from tests import isolate

TMP = isolate.data("vf_review_fixes_")

from app import dreamina_pack, flow_pack, flowdraw, prompt_check, sets, staging_check, timeline as T  # noqa: E402
from app.pipeline import images, script, tlrender  # noqa: E402


class FlowReviewFixesTest(unittest.TestCase):
    def test_offscreen_voice_never_evicts_onscreen_character_ref(self):
        order = ["Cuong", "Ba Suu", "Thinh"]
        # Thinh speaks from off-screen (1 line), Ba Suu is on-screen listening silently (0 lines)
        got = flow_pack.pick_refs(
            order,
            speaks={"Cuong": 1, "Thinh": 1},
            subject={"Cuong": 1},
            framed={"Cuong": 2, "Ba Suu": 2},
            on_screen={"Cuong", "Ba Suu"},
        )
        self.assertEqual(got, ["Cuong", "Ba Suu"])
        # When only 1 character is on-screen, the spare 2nd slot can still hold the off-screen voice
        got_spare = flow_pack.pick_refs(
            ["Cuong", "Thinh"],
            speaks={"Thinh": 1},
            subject={"Cuong": 1},
            framed={"Cuong": 1},
            on_screen={"Cuong"},
        )
        self.assertEqual(got_spare, ["Cuong", "Thinh"])

    def test_director_preserves_parentheses_and_folds_vietnamese_outfits(self):
        sc = {
            "tests": [
                {"what": "Cường (áo trắng) stands on the left (facing Bà Tư), holding the receiver", "must": True}
            ],
            "acting": {"extra": "laughing hard, shoulders shaking"},
            "staged": {"present": [{"who": "Cường (áo trắng)", "x": 1, "y": 1}, {"who": "villager", "x": 2, "y": 1}]},
        }
        got = flow_pack.director(
            sc,
            stand_in={"villager": "Người làng 2"},
            here=["Cường (áo trắng)", "Người làng 2"],
            framed=["Cường (áo trắng)", "Người làng 2"],
        )
        self.assertIn("Cuong stands on the left (facing Ba Tu), holding the receiver", got)
        self.assertNotIn("áo trắng", got)
        self.assertIn("Acting: Nguoi lang 2: laughing hard", got)

    def test_marks_keeps_headwear_before_under_it_and_style_branches_by_light(self):
        khoat = ("A 58-year-old Vietnamese man, thin. He wears an olive-green pith helmet, thin grey hair showing at "
                 "the temples under it. Faded pale khaki high-collared cadre jacket, loose grey trousers.")
        mk = flow_pack.marks(khoat)
        self.assertIn("olive-green pith helmet, thin grey hair showing at the temples under it", mk)
        night_style = flow_pack.style_for_light("Light in every shot, the same from the first frame to the last: night, dark sky.")
        self.assertNotIn("clear sunlight", night_style)
        self.assertIn("Night scenes", night_style)
        self.assertIn("clear sunlight", flow_pack.style_for_light(""))

    def test_spoken_vi_handles_thousands_decimals_and_percentages(self):
        self.assertEqual(dreamina_pack.spoken_vi("Giá 1.500 đồng"), "Giá một nghìn năm trăm đồng")
        self.assertEqual(dreamina_pack.spoken_vi("Nặng 1,5 tấn, tăng 30%"), "Nặng một phẩy năm tấn, tăng ba mươi phần trăm")

    def test_name_people_rewrites_multiword_garment_nouns(self):
        # tap5_s040_prompt.txt: "a stooped old man in a padded jacket"
        looks = {
            "Cường": "A 50-year-old Vietnamese man, tall and burly. Faded army-green shirt.",
            "Người làng 2": "A 66-year-old Vietnamese man, stooped. Old grey padded jacket.",
        }
        got = flow_pack.name_people(
            "a stooped old man in a padded jacket laughs on the right",
            ["Cường", "Người làng 2"],
            looks,
        )
        self.assertEqual(got, "Nguoi lang 2 laughs on the right")

    def test_groups_splits_on_more_than_two_chars_reverse_camera_and_light_change(self):
        sb = {
            "scenes": [
                {
                    "setup": "stall|from_road",
                    "narration": "một hai ba",
                    "layout": [{"who": "Cường"}, {"who": "Bà Tư"}],
                    "staged": {"camera": {"x": 2, "y": 7, "dir": [1, 0], "hfov": 46}, "time": "day 1 morning",
                               "present": [{"who": "Cường"}, {"who": "Bà Tư"}]},
                },
                {
                    "setup": "stall|from_road",
                    "narration": "bốn năm sáu",
                    "layout": [{"who": "Bà Sửu"}, {"who": "Hạnh"}],
                    "staged": {"camera": {"x": 2, "y": 7, "dir": [1, 0], "hfov": 46}, "time": "day 1 morning",
                               "present": [{"who": "Bà Sửu"}, {"who": "Hạnh"}]},
                },
                {
                    "setup": "stall|from_behind",
                    "narration": "bảy tám",
                    "layout": [{"who": "Bà Sửu"}],
                    "staged": {"camera": {"x": 9, "y": 7, "dir": [-1, 0], "hfov": 46}, "time": "day 1 morning",
                               "present": [{"who": "Bà Sửu"}]},
                },
                {
                    "setup": "stall|from_behind",
                    "narration": "chín mười",
                    "layout": [{"who": "Bà Sửu"}],
                    "staged": {"camera": {"x": 9, "y": 7, "dir": [-1, 0], "hfov": 46}, "time": "night of day 1",
                               "present": [{"who": "Bà Sửu"}]},
                },
            ]
        }
        got = flow_pack.groups(sb, 0, 1, 4, 10.0, Path("nowhere"), flow_narrates=True)
        # Split between 0 & 1 (>2 unique characters), between 1 & 2 (180° camera flip), between 2 & 3 (day -> night)
        self.assertEqual(got, [[0], [1], [2], [3]])

    def test_prompt_check_catches_period_count_unquoted_digits_place_conflict_and_duration_overflow(self):
        bad = (
            "# duration: 5\n"
            "# seconds: 6.40\n"
            "# scenes: 1-2\n"
            "# language: vi\n"
            "# props: \n"
            "# dividers: \n"
            "# place: lang_rom_crowd_s005\n"
            "# cast: lang_rom_char_cuong\n"
            "@lang_rom_crowd_s005 is the place.\n"
            "Shot 1 (0.0-6.4s): close-up on Cuong. The camera looks the way @lang_rom_scene_stall does. "
            "Cuong (facing the camera, in Vietnamese): Năm 1991 rồi!\n"
            "Only these 1 people appear: Cuong, Ba Tu."
        )
        fl = " | ".join(prompt_check.faults(bad, ["lang_rom_crowd_s005", "lang_rom_scene_stall", "lang_rom_char_cuong"]))
        self.assertIn("Only these 1 people appear", fl)
        self.assertIn("1991", fl)
        self.assertIn("conflicts with '# place: lang_rom_crowd_s005'", fl)
        self.assertIn("exceeds clip duration", fl)

    def test_staging_check_ascii_keeper_no_false_positive_and_duplicate_identical_name_caught(self):
        plan = {
            "size": 15,
            "landmarks": [{"what": "shop counter", "x": 5, "y": 5, "w": 0.6, "d": 4, "h": 1, "z": 0, "divides": True}],
            "spots": {"seller": {"x": 6, "y": 5, "about": "Ba Tu behind the counter", "keeper": True}},
        }
        # Bà Tư (with diacritics) matches "Ba Tu" in spot.about -> clean!
        ok_sc = {"place": "shop", "staged": {"present": [{"who": "Bà Tư", "x": 6, "y": 5}]}}
        self.assertEqual(staging_check.faults(ok_sc, plan, {}), [])
        # "An" is NOT matched inside "An elderly keeper behind the counter"
        plan2 = dict(plan, spots={"seller": {"x": 6, "y": 5, "about": "An elderly keeper behind the counter", "keeper": True}})
        bad_an = {"place": "shop", "staged": {"present": [{"who": "An", "x": 6, "y": 5}]}}
        self.assertTrue(any("keeper's side" in f for f in staging_check.faults(bad_an, plan2, {})))
        # Identical name present twice at different coordinates + missing `over`
        dup = {"place": "shop", "staged": {"frame": "over_shoulder", "on": "Cường", "over": "Hạnh",
                                           "present": [{"who": "Cường", "x": 2, "y": 2}, {"who": "Cường", "x": 3, "y": 4}]}}
        fl = " | ".join(staging_check.faults(dup, plan, {}, {"Hạnh": "A 22-year-old woman."}))
        self.assertIn("present twice", fl)
        self.assertIn("looks over Hạnh's shoulder, who is not present", fl)

    def test_sets_leaves_removes_outfit_variant_and_keeper_flag_blocks_visitors(self):
        plan = {
            "size": 12,
            "landmarks": [{"what": "counter", "x": 6, "y": 6, "w": 0.6, "d": 4, "h": 1, "z": 0, "divides": True}],
            "spots": {
                "seller": {"x": 7.2, "y": 6, "pose": "stand", "about": "the seller's place", "keeper": True},
                "guest": {"x": 4.5, "y": 6, "pose": "stand", "about": "customer place", "keeper": False},
            },
            "cams": {"front": {"x": 1, "y": 6, "to_x": 9, "to_y": 6, "view": "from road"}},
        }
        self.assertNotIn("seller", sets.free_spots(plan, "Cường", []))
        sb = {
            "sets": {"places": [{"name": "shop", "look": "shop", "angles": [{"id": "front", "view": "v", "view_vi": "v", "scenes": [0, 1]}]}],
                     "plans": {"shop": plan}},
            "scenes": [
                {"place": "shop", "narration": "a", "cast": ["Cường (áo trắng)"]},
                {"place": "shop", "narration": "b", "cast": []},
            ],
        }
        staged = {
            0: {"angle": "front", "time": "t1", "restage": True, "frame": "wide", "on": "", "over": "",
                "moves": [{"who": "Cường (áo trắng)", "spot": "seller", "x": 0, "y": 0, "pose": "stand", "faces": "west"}],
                "leaves": [], "put": [], "take": []},
            1: {"angle": "front", "time": "t1", "restage": False, "frame": "wide", "on": "", "over": "",
                "moves": [], "leaves": ["Cường"], "put": [], "take": []},
        }
        issues = sets._apply_stage(sb, {"shop": plan}, staged, 16 / 9)
        self.assertTrue(any("another person's place" in m for m in issues))
        # Auto-relocated to the customer side (x < 6), never left behind the counter (7.2)
        self.assertLess(sb["scenes"][0]["staged"]["present"][0]["x"], 6.0)
        # `leaves: ["Cường"]` removed `"Cường (áo trắng)"` completely in scene 1
        self.assertEqual(sb["scenes"][1]["staged"]["present"], [])

    def test_staged_breaks_remembers_opening_wide_axis(self):
        scenes = [
            {"place": "yard", "staged": {"time": "t1", "on": "", "over": ""}, "speakers": [],
             "layout": [{"who": "Cường (áo trắng)", "x": 0.25, "size": 0.5}, {"who": "Bà Sửu", "x": 0.75, "size": 0.5}]},
            {"place": "yard", "staged": {"time": "t1", "on": "Bà Sửu", "over": "Cường"}, "speakers": ["Bà Sửu"],
             "layout": [{"who": "Bà Sửu", "x": 0.25, "size": 0.8}, {"who": "Cường", "x": 0.8, "size": 1.2}]},
        ]
        br = sets.staged_breaks(scenes, {0: {"restage": True}, 1: {"restage": False}})
        self.assertEqual(len(br), 1)
        self.assertIn("swap sides from scene 0", br[0])

    def test_flowdraw_pads_person_sheet_on_mismatched_aspect_instead_of_cropping_head_and_feet(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            style = d / "style.png"
            Image.new("RGB", (600, 900), (230, 230, 230)).save(style)

            def fake_run(args, **k):
                # Flow returns a wide 1200x800 image for a tall 832x1216 character sheet, red pixels at top & bottom
                im = Image.new("RGB", (1200, 800), (230, 230, 230))
                for x in range(550, 650):
                    im.putpixel((x, 2), (220, 20, 20))      # top of head
                    im.putpixel((x, 797), (20, 20, 220))   # feet at bottom
                im.save(args[args.index("--out") + 1])
                return mock.Mock(returncode=0, stdout="OK", stderr="")

            out = d / "front.png"
            cfg = {"image_provider": "flow", "flow_url": "https://flow/p", "flow_style_person": str(style)}
            fake_picfix = mock.Mock(unstar=lambda im: (im, True))
            with mock.patch.dict("sys.modules", {"app.picfix": fake_picfix}), mock.patch.object(flowdraw.subprocess, "run", fake_run):
                flowdraw.draw(1, cfg, "character front", 832, 1216, out, None, person=True)
            res = Image.open(out)
            self.assertEqual(res.size, (832, 1216))
            # Padding added top & bottom grey bars, so center top/bottom border is grey background, not cropped body
            self.assertGreater(res.getpixel((416, 5))[1], 200)

    def test_flow_narrated_clip_does_not_double_play_narrator_wav_and_subtitles_mark_speaker_turns(self):
        doc = {
            "video": 1,
            "fps": 24,
            "size": [1280, 720],
            "tracks": {},
            "finish": T.FINISH,
            "shots": [
                {
                    "id": "s001",
                    "dur": 5.0,
                    "cut_in": 0.0,
                    "clip": {"cur": 0, "versions": [{"file": "s001.mp4"}], "stale": False},
                    "picture": {"cur": -1, "versions": []},
                    "sound": {"own": True, "flow_narrated": True, "gain": 1.0, "mute": []},
                    "lines": [{"scene": 1, "at": 0.0, "dur": 4.0, "text": "Lời dẫn Flow đã tự đọc.", "who": "narrator", "narr": True, "wav": "000.wav"}],
                },
                {
                    "id": "s002",
                    "dur": 5.0,
                    "cut_in": 0.0,
                    "clip": {"cur": 0, "versions": [{"file": "s002.mp4"}], "stale": False},
                    "picture": {"cur": -1, "versions": []},
                    "sound": {"own": True, "gain": 1.0, "mute": []},
                    "lines": [
                        {"scene": 2, "at": 0.0, "dur": 2.2, "text": "Vai chính phải thuộc chữ.", "who": "Ông Khoát", "narr": False, "wav": ""},
                        {"scene": 3, "at": 2.3, "dur": 2.4, "text": "Thuộc thì về thuộc!", "who": "Bà Sửu", "narr": False, "wav": ""},
                    ],
                },
            ],
        }
        # Flow already narrated s001 -> lines_heard must NOT overlay 000.wav on top
        self.assertEqual(tlrender.lines_heard(doc), [])
        cues = tlrender.subtitles(doc)
        self.assertTrue(any(t.startswith("— Thuộc thì về thuộc") for _, _, t, _ in cues), cues)

    def test_script_dialogue_drama_has_no_narrator_tag_contradiction_and_vram_scales_for_12gb_5070(self):
        ch = {
            "id": 0,
            "name": "Làng Rơm",
            "config": {
                "language": "vi",
                "content_type": "story",
                "dialogue_drama": True,
                "format": "long",
                "duration_min": 15,
            },
        }
        sys_prompt = script._system(ch)
        self.assertNotIn('always attributed ("Mẹ chồng nói: ...")', sys_prompt)
        self.assertIn("18-20 Vietnamese words", sys_prompt)

        wf = {
            "1": {"class_type": "CLIPTextEncode", "inputs": {"text": "x"}},
            "2": {"class_type": "KSampler", "inputs": {"positive": ["1", 0]}},
            "3": {"class_type": "VAEDecode", "inputs": {"vae": ["4", 0]}},
        }
        with mock.patch.object(images, "_card_vram_gb", return_value=12.0):
            out12 = images.add_references(json.loads(json.dumps(wf)), ["a.png", "b.png", "c.png", "d.png"])
        mp12 = [n["inputs"]["megapixels"] for n in out12.values() if n.get("class_type") == "ImageScaleToTotalPixels"]
        self.assertEqual(mp12, [0.25, 0.25, 0.25, 0.25])  # 1.0 MP total on 12 GB RTX 5070 (vs 1.5 MP on 16 GB 4090)


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
