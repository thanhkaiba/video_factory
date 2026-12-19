"""Regional drawing (images.add_regions, sets.scene_regions, layout.regions): each person of the director's blocking
is drawn from their own words and only their own face, held to their box."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from tests import isolate  # noqa: E402

isolate.data("vf_regions_test_")   # never the app's real data (tests/isolate.py)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import cast, db, layout, sets  # noqa: E402
from app.pipeline import images  # noqa: E402

WF = json.loads((Path(__file__).resolve().parents[1] / "workflows" / "flux3_klein_int8.json").read_text(encoding="utf-8"))


class RegionsTest(unittest.TestCase):
    def setUp(self):
        db.init()
        self.cid = 901
        cast.save(self.cid, [{"name": "Cường", "look": "A 50-year-old Vietnamese man, burly, green shirt"},
                             {"name": "Huệ", "look": "A 26-year-old Vietnamese woman, tall, red blouse"}])
        for n in ("Cường", "Huệ"):
            sets.pic(self.cid, n, "portrait").write_bytes(b"x")
        self.ch = {"id": self.cid, "config": {}}
        self.sc = {"cast": ["Cường"], "shot": "medium", "image_prompt": "x", "acting": {"Cường": "stern"},
                   "layout": [{"who": "Cường", "x": .3, "feet": .9, "size": .8, "pose": "sit", "facing": "right"},
                              {"who": "Huệ", "x": .65, "feet": .85, "size": .8, "pose": "stand", "facing": "left"},
                              {"who": "extra", "x": .9, "feet": .6, "size": .3, "pose": "walk", "facing": "back"}]}

    def test_masks_cover_each_person_only(self):
        from PIL import Image
        got = layout.regions(self.sc["layout"], 672, 384, Path(os.environ["VF_DATA_DIR"]) / "m")
        self.assertEqual(len(got), 3)
        m = Image.open(got[0][1])
        self.assertEqual(m.size, (672, 384))
        self.assertEqual(m.getpixel((int(.3 * 672), int(.7 * 384))), 255)   # on Cường
        self.assertEqual(m.getpixel((int(.65 * 672), int(.5 * 384))), 0)    # not on Huệ

    def test_each_region_has_its_own_words_and_face(self):
        base, lead, regs = sets.scene_regions(self.ch, {"scenes": [self.sc]}, self.sc, (672, 384))
        self.assertEqual([r["who"] for r in regs], ["Cường", "Huệ", "extra"])
        self.assertEqual([len(r["refs"]) for r in regs], [1, 1, 0])
        self.assertIn("portrait", regs[0]["refs"][0].name.lower() + "portrait")
        self.assertNotEqual(regs[0]["refs"][0], regs[1]["refs"][0])
        # no "sitting on the ground" by default: where someone sits is the director's to say (#129: a pub's floor)
        self.assertIn(", sitting, ", regs[0]["text"])
        self.assertNotIn("on the ground", regs[0]["text"])
        self.assertIn("stern", regs[0]["text"])
        self.assertIn("exactly 3 people", lead)
        # an unblocked scene: drawn as before
        self.assertEqual(sets.scene_regions(self.ch, {}, {**self.sc, "layout": []}, (672, 384)), ([], "", []))

    def test_flux3_boxes_place_each_person_and_object(self):
        sc = {**self.sc, "things": [{"what": "brass tray", "x": .4, "y": .7, "w": .2, "h": .15}]}
        refs, head, table = sets.scene_boxes(self.ch, {"scenes": [sc]}, sc, (1344, 768))
        rows = json.loads(table)
        self.assertEqual([r["id"] for r in rows], ["cuong_1", "hue_1", "a_villager_1", "brass_tray_1"])
        for r in rows:   # [top, left, bottom, right] on 0-1000, inside the frame
            t, l, b, rr = r["bbox"]
            self.assertTrue(0 <= t < b <= 1000 and 0 <= l < rr <= 1000, r)
            self.assertIn(f"<{r['id']}>", head)
        self.assertLess(rows[0]["bbox"][3], rows[1]["bbox"][3])   # Cường left of Huệ
        self.assertEqual(rows[3]["bbox"], [700, 400, 850, 600])
        # faces in the box order, each row naming its own reference image; the one seen from behind gets none
        self.assertEqual([t for t, _ in refs], ["Cường's face", "Huệ's face"])
        self.assertIn("reference image 1", rows[0]["desc"])
        self.assertIn("reference image 2", rows[1]["desc"])
        self.assertNotIn("reference image", rows[2]["desc"])
        self.assertIn("exactly 3 people", head)
        # a close shot of hands: only the objects
        _, head, table = sets.scene_boxes(self.ch, {}, {**sc, "shot": "hands", "image_prompt": "Two hands set the brass tray down."}, (1344, 768))
        self.assertEqual([r["id"] for r in json.loads(table)], ["brass_tray_1", "hands_1"])
        self.assertNotIn("people", head)
        self.assertEqual(sets.scene_boxes(self.ch, {}, {**sc, "layout": [], "things": []}, (1344, 768)), ([], "", ""))

    def test_the_speaker_looks_at_the_one_spoken_to(self):
        sc = {**self.sc, "speakers": ["Cường"], "layout": [{**self.sc["layout"][0], "facing": "front"}, self.sc["layout"][1]]}
        rows = json.loads(sets.scene_boxes(self.ch, {}, sc, (1344, 768))[2])
        self.assertIn("towards Huệ on the right", rows[0]["desc"])
        self.assertNotIn("facing the viewer", rows[0]["desc"])
        alone = {**sc, "layout": sc["layout"][:1]}   # alone in the picture: facing the camera stays
        self.assertIn("facing the viewer", json.loads(sets.scene_boxes(self.ch, {}, alone, (1344, 768))[2])[0]["desc"])

    def test_only_the_speaker_mouth_moves(self):
        from PIL import Image

        from app.pipeline import lipsync
        folder = Path(os.environ["VF_DATA_DIR"]) / "talk"
        got = lipsync.masks(self.sc["layout"], "Huệ", 832, 480, folder)
        me, rest = Image.open(got[0]).convert("L"), Image.open(got[1]).convert("L")
        self.assertEqual(me.getpixel((int(.65 * 832), int(.5 * 480))), 255)    # Huệ
        self.assertEqual(me.getpixel((int(.3 * 832), int(.7 * 480))), 0)
        self.assertEqual(rest.getpixel((int(.3 * 832), int(.7 * 480))), 255)   # Cường
        self.assertEqual(rest.getpixel((int(.65 * 832), int(.5 * 480))), 0)
        self.assertIsNone(lipsync.masks(self.sc["layout"][:1], "Cường", 832, 480, folder))   # alone
        self.assertIsNone(lipsync.masks(self.sc["layout"], "Bà Nhung", 832, 480, folder))   # speaker not blocked
        wf = lipsync.workflow("p.png", "a.wav", "x", 832, 480, 6.0, 1, ("m1.png", "m2.png", "q.wav"))
        self.assertEqual(wf["3"]["inputs"]["name"], lipsync.PATCH_MULTI)
        talks = [n["inputs"] for n in wf.values() if n["class_type"] == "WanInfiniteTalkToVideo"]
        self.assertEqual(len(talks), 2)
        for t in talks:
            self.assertEqual(t["mode"], "two_speakers")
            self.assertEqual(wf[t["mode.mask_1"][0]]["class_type"], "ImageToMask")
            self.assertEqual(wf[wf[t["mode.mask_1"][0]]["inputs"]["image"][0]]["inputs"]["image"], "m1.png")
            self.assertEqual(wf[wf[t["mode.audio_encoder_output_2"][0]]["inputs"]["audio"][0]]["inputs"]["audio"], "q.wav")
        single = lipsync.workflow("p.png", "a.wav", "x", 832, 480, 6.0, 1)
        self.assertTrue(all(n["inputs"]["mode"] == "single_speaker" for n in single.values() if n["class_type"] == "WanInfiniteTalkToVideo"))

    def test_hands_come_in_from_the_bottom(self):
        sc = {"shot": "hands", "cast": ["Huệ"], "props": ["the bamboo stake"], "layout": [],
              "image_prompt": "Two thin hands push the bamboo stake down into the gap in the row.",
              "things": [{"what": "row of bamboo stakes", "x": 0, "y": .15, "w": 1, "h": .7},
                         {"what": "stake held in two hands", "x": .45, "y": .1, "w": .1, "h": .75}]}
        _, head, table = sets.scene_boxes(self.ch, {}, sc, (1344, 768))
        hands = next(r for r in json.loads(table) if r["id"] == "hands_1")
        # a foot stepping onto a boat is no view of hands: no hands box (Tập 4 scene 39 got two hands, three times)
        foot = {**sc, "image_prompt": "One bare foot in a sandal steps onto the stake row."}
        self.assertNotIn("hands_1", [x["id"] for x in json.loads(sets.scene_boxes(self.ch, {}, foot, (1344, 768))[2])])
        t, l, b, r = hands["bbox"]
        self.assertEqual(b, 1000)                       # from the bottom edge
        self.assertTrue(l < 450 and r > 550 and t > 100, hands["bbox"])   # up to the stake, around it
        self.assertIn("bottom edge", hands["desc"])
        self.assertIn("of a 26-year-old Vietnamese woman", hands["desc"])
        self.assertIn("<hands_1>", head)
        # the picture without boxes says it too
        refs, lead = sets.scene_refs(self.ch, {}, {**sc, "image_prompt": "hands"}, (1344, 768))
        self.assertIn("bottom edge", lead)

    def test_objects_in_front_of_or_under_people(self):
        sc = {"shot": "medium", "props": ["the bamboo stake"], "cast": ["Cường"],
              "layout": [{"who": "Cường", "x": .3, "feet": .8, "size": .5, "pose": "sit", "facing": "front"},
                         {"who": "Huệ", "x": .7, "feet": 1.1, "size": 1.1, "pose": "stand", "facing": "front"}],
              "things": [{"what": "straw mat", "x": .1, "y": .7, "w": .45, "h": .2},
                         {"what": "brass tray on mat", "x": .25, "y": .75, "w": .12, "h": .08},
                         {"what": "split-bamboo stake", "x": .6, "y": .85, "w": .3, "h": .05},
                         {"what": "veranda", "x": 0, "y": .1, "w": .5, "h": .3}]}
        rows = {r["id"]: r["desc"] for r in json.loads(sets.scene_boxes(self.ch, {}, sc, (1344, 768))[2])}
        self.assertIn("with Cường on it", rows["straw_mat_1"])               # a mat: they sit on it
        self.assertIn("in front of Cường", rows["brass_tray_on_mat_2"])       # a tray "on mat" is still a tray
        self.assertNotIn("under", rows["brass_tray_on_mat_2"])
        self.assertIn("in front of Huệ", rows["split_bamboo_stake_3"])        # the scene's prop on her body: before her
        self.assertIn("the thing this picture is about", rows["split_bamboo_stake_3"])
        self.assertEqual(rows["veranda_4"], "the veranda")                     # behind everyone: nothing said
        # a hedge is not the stake because both are bamboo; a pen the woman stands before (feet in frame) is not in front
        sc2 = {"shot": "medium", "props": ["the bamboo stake", "the duck pen"],
               "layout": [{"who": "Cường", "x": .5, "feet": .9, "size": .6, "pose": "stand", "facing": "back"}],
               "things": [{"what": "bamboo hedge with gate", "x": 0, "y": .1, "w": 1, "h": .3},
                          {"what": "long duck pen full of ducks", "x": .2, "y": .4, "w": .7, "h": .35},
                          {"what": "bamboo stake on the bricks", "x": .4, "y": .87, "w": .2, "h": .06}]}
        r2 = {r["id"]: r["desc"] for r in json.loads(sets.scene_boxes(self.ch, {}, sc2, (1344, 768))[2])}
        self.assertEqual(r2["bamboo_hedge_with_gate_1"], "the bamboo hedge with gate")
        self.assertNotIn("in front", r2["long_duck_pen_full_of_ducks_2"])
        self.assertIn("the thing this picture is about", r2["long_duck_pen_full_of_ducks_2"])
        self.assertIn("in front of Cường", r2["bamboo_stake_on_the_bricks_3"])

    def test_the_workflow_holds_each_region_to_its_mask(self):
        wf = images.add_references(json.loads(json.dumps(WF)), ["place.png"])
        wf = images.add_regions(wf, [{"text": "Cường", "mask": "m1.png", "refs": ["cuong.png"]},
                                     {"text": "Huệ", "mask": "m2.png", "refs": ["hue.png"]}], 0.5)
        by = lambda c: [k for k, n in wf.items() if n["class_type"] == c]   # noqa: E731
        self.assertEqual(len(by("ConditioningSetMask")), 2)
        self.assertEqual(len(by("ConditioningCombine")), 2)
        self.assertEqual(len(by("ReferenceLatent")), 3)   # the place for the whole picture, one face per region
        sampler = wf["7"]["inputs"]
        self.assertEqual(wf[sampler["positive"][0]]["class_type"], "ConditioningCombine")
        # each face's ReferenceLatent feeds a text encoding of that region only, which its mask then holds
        for k in by("ConditioningSetMask"):
            cond = wf[wf[k]["inputs"]["conditioning"][0]]
            self.assertEqual(cond["class_type"], "ReferenceLatent")
            self.assertEqual(wf[cond["inputs"]["conditioning"][0]]["class_type"], "CLIPTextEncode")
        loads = {n["inputs"]["image"] for n in wf.values() if n["class_type"] == "LoadImage"}
        self.assertEqual(loads, {"place.png", "cuong.png", "hue.png", "m1.png", "m2.png"})
        # every link points at a node that exists
        for n in wf.values():
            for v in n["inputs"].values():
                if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str):
                    self.assertIn(v[0], wf)

    def test_two_people_keep_their_sides(self):
        # Tập 4's back garden: Thảo left of Huệ, then over Huệ's shoulder with Huệ on the left (the 180-degree line)
        p = lambda who, x: {"who": who, "x": x, "feet": 1.2, "size": 1.3, "pose": "stand", "facing": "front"}   # noqa: E731
        scenes = [{"place": "garden"}, {"place": "garden"}, {"place": "garden"}, {"place": "yard"}, {"place": "yard"},
                  {"place": "garden"}, {"place": "garden"}, {"place": "garden"}]
        shots = {0: {"people": [p("Thảo", .15), p("Huệ", .62)]},
                 1: {"people": [p("Huệ", .3), p("Thảo", .72)]},          # swapped
                 2: {"people": [p("Thảo", .2), p("Huệ", .7), p("extra", .05)]},
                 3: {"people": [p("Huệ", .2), p("Thảo", .8)]},           # another place: its own sides
                 4: {"people": [p("Huệ", .3), p("Thảo", .7)]},
                 5: {"people": [p("Huệ", .3), p("Thảo", .7)]},           # back in the garden: swapped from how it was left
                 6: {"people": [p("Huệ", .3), p("Thảo", .7)], "restage": True},   # the director places them anew
                 7: {"people": [p("Huệ", .25), p("Thảo", .75)]}}
        got = sets.side_breaks(scenes, shots)
        self.assertEqual([g.split(":")[0] for g in got], ["scene 1", "scene 5"])
        self.assertTrue(got[0].startswith("scene 1: Huệ is on the left of Thảo"))

    def test_a_long_episode_is_staged_in_parts_that_run_on(self):
        # ~180 scenes do not fit one answer: places first, then parts, each told how the scenes before it are staged
        calls = []
        p = lambda who, x: {"who": who, "x": x, "feet": 1.0, "size": .9, "pose": "sit", "facing": "front"}   # noqa: E731

        def ask(note=""):
            calls.append(note)
            if "whole episode's" in note:
                return {"places": [{"name": "yard"}], "objects": [], "variants": [], "shots": [{"index": 0}], "fixes": []}
            a, b = map(int, note.split("ONLY for scenes ")[1].split(".")[0].split(" to "))
            swap = "BROKE RULE h" in note or a == 0
            return {"places": [{"name": "junk"}], "objects": [], "variants": [], "fixes": [{"index": a, "image_prompt": "y" * 50}],
                    "shots": [{"index": i, "clip": "still", "people": [p("Thảo", .2 if swap else .8), p("Huệ", .8 if swap else .2)]}
                              for i in range(a - 1, b + 2)]}   # one scene too many each side: dropped

        scenes = [{"place": "yard"} for _ in range(70)]
        by = lambda o: {int(x.get("index", -1)): x for x in o.get("shots") or []}   # noqa: E731
        said = []
        out = sets._plan_parts(ask, scenes, by, "BROKE RULE h): {}.\n\n", said.append)
        self.assertEqual(sorted(by(out)), list(range(70)))
        self.assertEqual(out["places"], [{"name": "yard"}])
        self.assertEqual(len(out["fixes"]), 3)
        # a part that swaps sides is said, not asked again (owner, 2026-12-13: no back-and-forth): one call a part
        self.assertEqual(len(calls), 1 + 3)
        self.assertTrue(any("sai trục 180°" in m for m in said), said)
        self.assertIn("HOW THE SCENES BEFORE THIS PART ARE STAGED", calls[2])
        self.assertIn("29: place=yard", calls[2])
        self.assertFalse(any("BROKE RULE h" in c for c in calls))   # (never asked again)

    def test_the_review_corrects_scenes_and_keeps_their_blocking(self):
        from unittest import mock

        from app.pipeline import script
        sb = {"scenes": [{"narration": "a", "image_prompt": "Thảo stands. No people around.", "cast": ["Cường"], "place": "yard",
                          "layout": self.sc["layout"][:1]} for _ in range(35)]}
        asked = []

        def ask(system, prompt, schema, **k):
            asked.append(prompt)
            a = int(prompt.split("Check scenes ")[1].split(" ")[0])
            return {"scenes": [{"index": a, "problem": "no people names people", "image_prompt": "Cường sits on the mat by the brass tray, " * 2,
                                "people": [], "things": []},
                               {"index": a + 40, "problem": "outside the part", "image_prompt": "x" * 50, "people": [], "things": []}]}

        with mock.patch.object(script, "_ask", ask), mock.patch.object(script, "_system", lambda ch: "system"):
            self.assertEqual(sets.review(self.ch, sb, lambda m: None), 2)
        self.assertEqual(len(asked), 2)                                     # 35 scenes: two parts
        self.assertIn("as the drawing model reads it", asked[0])
        self.assertNotIn("No people", asked[0].split("The scenes to check:")[1])   # the words as positive() makes them
        self.assertTrue(sb["scenes"][0]["image_prompt"].startswith("Cường sits"))
        self.assertEqual(sb["scenes"][0]["layout"], self.sc["layout"][:1])   # a words-only fix keeps the blocking
        self.assertEqual(sb["scenes"][0]["review_notes"], ["no people names people"])
        self.assertEqual(sb["scenes"][1]["image_prompt"], "Thảo stands. No people around.")

    def test_a_sheet_style_has_no_backdrop(self):
        style = ("2D hand-drawn animated film still, clean confident line art, fresh soft colours with earthy browns and "
                 "rice-field greens, simple uncluttered watercolour backgrounds with few details, softly blurred behind the "
                 "people, realistic adult proportions")
        got = sets.plain_style(style)
        self.assertNotRegex(got, r"field|background|behind")
        self.assertIn("clean confident line art", got)
        self.assertIn("realistic adult proportions", got)

    def test_a_sheet_style_has_no_weather_or_street(self):
        # channel 63, 2026-12-18: 'sea mist' and 'wet cobblestones' stood Jonas on a wet reflecting floor
        style = ("cinematic semi-realistic digital painting, visible painterly brushwork, cool blue-teal North Sea light with "
                 "soft sea mist, warm golden light from windows and lamps, deep soft shadows, rich texture in red brick, "
                 "thatch, wet cobblestones and weathered wood")
        got = sets.plain_style(style)
        self.assertNotRegex(got, r"mist|wet|cobble|brick|lamps")
        self.assertIn("visible painterly brushwork", got)
        self.assertIn("deep soft shadows", got)

    def test_a_flashback_listener_keeps_the_flashback_look(self):
        p = lambda who: {"who": who, "x": .5, "feet": 1, "size": .9, "pose": "stand", "facing": "left"}   # noqa: E731
        scenes = [{"cast": ["Huệ"], "layout": [p("Huệ")]} for _ in range(12)]
        scenes[4] = {"cast": ["Bà Nhung"], "layout": [p("Bà Nhung"), p("Huệ")]}   # she listens, between two of hers
        scenes[9] = {"cast": ["Bà Nhung"], "layout": [p("Bà Nhung"), p("Huệ")]}   # far after: today's Huệ
        v = [{"base": "Huệ", "name": "Huệ (ngày cưới)", "scenes": [1, 3, 5]}]
        self.assertEqual(sets.fill_variants(scenes, v), 2)   # scenes 2 and 4
        self.assertEqual(scenes[4]["cast_as"], {"Huệ": "Huệ (ngày cưới)"})
        self.assertIn("Huệ", scenes[4]["cast"])
        self.assertNotIn("cast_as", scenes[9])
        self.assertEqual(v[0]["scenes"], [1, 2, 3, 4, 5])

    def test_auto_stops_pass_without_the_owner(self):
        from app import gates
        cid = db.save_channel(None, "auto", {"gates_auto": True})
        vid = db.create_video(cid, "t")
        self.assertTrue(gates.on({"gates_auto": True}))
        got = gates.ask(vid, "cast", [{"id": "Thảo"}], lambda m: None)
        self.assertEqual(got["notes"], {})
        self.assertIn("Thảo", gates.shown(vid, "cast"))
        gates.stop(vid, "pictures", [{"id": "0"}], lambda m: None, fix=lambda n: "")
        self.assertIn("pictures", gates._meta(vid)["gates_done"])

    def test_hands_of_someone_seen_whole_are_not_seen_by_their_owner(self):
        # Tập 4 scene 173: Huệ crouching, seen from the chin down, and a second pair of hands from the bottom edge
        from app import sets
        self.assertTrue(sets.body_shown({"image_prompt": "A woman, seen from the chin down, crouches and closes both hands around a stake."}))
        self.assertFalse(sets.body_shown({"image_prompt": "Two weathered hands press a clip into the ledger."}))

    def test_a_hands_scene_that_paints_its_person_whole(self):
        # the owner on Tập 4 scene 4; 142, 144: a person painted whole is seen medium, not as hands from behind
        from app import sets
        self.assertTrue(sets.whole_person({"image_prompt": "A thin, angular 26-year-old Vietnamese woman holds a basket of eggs."}))
        self.assertTrue(sets.whole_person({"image_prompt": "Medium view, both women seen from the waist up, one crouches."}))
        self.assertFalse(sets.whole_person({"image_prompt": "The thick sunburnt hand of a stocky 55-year-old woman sets a bowl down."}))
        self.assertFalse(sets.whole_person({"image_prompt": "A small metal hair clip lies in the open palm of an old woman."}))
        self.assertFalse(sets.whole_person({"image_prompt": "The thin, mud-flecked fingers of a 32-year-old woman grip the basket rim."}))

    def test_only_a_room_is_told_its_furniture(self):
        # Tập 4 scene 173: a hands picture in the back garden was told "bare floor and walls"
        import inspect
        from app import sets
        self.assertIn('plan_.get("indoor")', inspect.getsource(sets.scene_boxes))

    def test_a_stake_and_an_egg_keep_their_real_size(self):
        # Tập 4 174-176: a pen stake drawn as thick as a bamboo trunk
        from app import sets
        sc = {"staged": {"lying": [{"what": "one upright bamboo stake", "w": .05, "d": .05, "h": 1.2},
                                   {"what": "duck egg", "w": .06, "d": .05, "h": .05}]}}
        self.assertIn("slender: about 1.2 m tall and only 5 cm thick", sets.sized(sc, None, "one upright bamboo stake"))
        self.assertIn("small: about 6 cm across", sets.sized(sc, None, "duck egg"))
        self.assertEqual(sets.sized(sc, {"landmarks": [{"what": "banana clump", "w": 2.5, "d": 2.5, "h": 4}]}, "banana clump"), "")
        pen = {"landmarks": [{"what": "split-bamboo duck pen", "w": 4, "d": 3, "h": 1}, {"what": "rows of mustard greens", "w": 12, "d": 9, "h": .3}]}
        self.assertIn("large: about 4 m long and 3 m wide", sets.sized({}, pen, "split-bamboo duck pen"))   # scene 4
        self.assertEqual(sets.sized({}, pen, "rows of mustard greens"), "")

    def test_dusk_takes_the_place_layout_not_its_light(self):
        from app import sets
        self.assertIn("dusk", sets.lit_by({"image_prompt": "In a back garden at dusk, a woman walks."}))
        self.assertEqual(sets.lit_by({"image_prompt": "A sunny yard."}), "")
        # Tập 4 172-176: the pen pulled up at 125, copied whole from the place picture
        got = sets.lit_by({"image_prompt": "A garden at dusk.", "staged": {"torn": ["split-bamboo duck pen"]}})
        self.assertIn("the open ground is exactly as this scene describes it", got)
        self.assertNotIn("duck pen", got)   # positive words: naming the pen at CFG 1 draws it
        self.assertNotIn(" not ", got)

    def test_winter_mist_takes_the_place_layout_not_its_sky(self):
        # Tập 4 scene 29: a cold misty winter morning came out twice under the place picture's blue sky
        from app import sets
        got = sets.lit_by({"image_prompt": "A village courtyard on a cold misty winter morning in 1986, grey light."})
        self.assertIn("the sky, weather and light are this scene's own: cold misty winter", got)
        self.assertTrue(got.startswith(" (its layout and buildings") and got.endswith(")"))
        # Tập 4 41, 45, 53: a room lit by its kerosene lamp drawn with the daylight window of the room's picture
        self.assertIn("lit by this scene's own kerosene lamp light", sets.lit_by({"image_prompt": "A dim room; the kerosene lamp is the only light."}))
        dusk = sets.lit_by({"image_prompt": "A garden at dusk in the rain."})
        self.assertIn("dusk light; the sky, weather and light are this scene's own: rain)", dusk)

    def test_a_carrying_pole_is_on_the_shoulder(self):
        # the owner on Tập 4 scene 167: the pole held at the waist
        from app import learn
        self.assertIn("across one shoulder", learn.fixes({}, "A woman carries two baskets of rice on a bamboo carrying pole."))
        self.assertEqual(learn.fixes({}, "A woman sits by the well."), "")

    def test_no_people_draws_nobody(self):
        # Tập 4's egg basket: "No people." was read as people and the body words brought a boy to the table
        from app import jobs
        cfg = {"style_prompt": "2D film still, softly blurred behind the people, natural hands and limbs, expressive faces"}
        p = jobs._full_prompt(cfg, "A basket of duck eggs on a plank table. No people. Close view.", None, people=False)
        self.assertNotIn("person", p)
        self.assertNotRegex(p, r"\b(people|hands|faces|legs)\b")
        self.assertIn("duck eggs", p)
        self.assertIn("deserted and still", p)   # scene 121: two girls among the greens of an empty garden
        p = jobs._full_prompt({}, "A basket of duck eggs on a plank table. No people.", None)   # even when not told
        self.assertNotIn("two legs", p)
        self.assertIn("two legs", jobs._full_prompt({}, "A woman counts duck eggs.", None))

    def test_the_directors_blocking_reaches_the_storyboard(self):
        # sets.plan works on a copy; _sets_take puts its choices in the real storyboard. The blocking went missing there
        # (Tập 4, 2026-12-07): no scene had a layout and Klein never got its boxes
        from unittest import mock

        from app import jobs
        vid = 9901
        sb = {"scenes": [{"narration": "a", "image_prompt": "x" * 50, "cast": ["Cường"]}]}

        def plan(ch, work, log):   # what the director's plan writes into the copy
            work["sets"] = {"places": [], "objects": []}
            work["scenes"][0].update(layout=self.sc["layout"], horizon=.42, clip="still",
                                     things=[{"what": "a brass tray", "x": .4, "y": .8, "w": .2, "h": .1}])

        with mock.patch.object(sets, "give_marks", return_value=[]), mock.patch.object(sets, "plan", plan), \
                mock.patch.object(jobs, "_variants", lambda *a: None):
            self.assertTrue(jobs._sets_take(jobs._sets_prep(self.ch, sb, lambda m: None), sb, vid, lambda m: None))
        got = json.loads((jobs.project_dir(vid) / "storyboard.json").read_text(encoding="utf-8"))["scenes"][0]
        self.assertEqual(got["layout"], self.sc["layout"])
        self.assertEqual(got["things"][0]["what"], "a brass tray")
        self.assertEqual(got["horizon"], .42)


if __name__ == "__main__":
    unittest.main()
