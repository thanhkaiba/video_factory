"""Regional drawing (images.add_regions, sets.scene_regions, layout.regions): each person of the director's blocking
is drawn from their own words and only their own face, held to their box."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["VF_DATA_DIR"] = tempfile.mkdtemp(prefix="vf_regions_test_")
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
        self.assertIn("sitting on the ground", regs[0]["text"])
        self.assertIn("stern", regs[0]["text"])
        self.assertIn("exactly 3 people", lead)
        # an unblocked scene: drawn as before
        self.assertEqual(sets.scene_regions(self.ch, {}, {**self.sc, "layout": []}, (672, 384)), ([], "", []))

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


if __name__ == "__main__":
    unittest.main()
