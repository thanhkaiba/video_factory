"""The picture flow rehearsed on this PC, no GPU: every scene's brief built by the SAME code the drawing uses, and what
is wrong in it found before a picture is paid for (the owner, 2026-12-07: "nên có luồng test local, giả lập luồng tạo
ảnh, không cần gpu")."""
import unittest
from unittest import mock

from tests.test_one_truth import staged_sb


def rehearsal(mutate=None):
    from app import dryrun
    sets, sb, staged = staged_sb()
    sets.fill_unstaged(sb, sb["sets"]["plans"], staged)
    sets._apply_stage(sb, sb["sets"]["plans"], staged, 16 / 9)
    for sc in sb["scenes"]:
        if sc.get("staged"):
            sc["staged_prompt"], sc["staged_for"] = "Bà Nhung sits cross-legged on the straw mats. Huệ stands before her.", sets.blocking_key(sc)
    if mutate:
        mutate(sb)
    with mock.patch.object(sets.cast, "find", return_value=None), mock.patch.object(sets.cast, "load", return_value=[]):
        rows = dryrun.briefs({"id": 1, "config": {}}, {"style_prompt": "style", "image_workflow": "flux3_klein"}, sb, (1216, 832))
    return dryrun, sb, rows


class DryRunTest(unittest.TestCase):
    def test_the_brief_is_the_one_the_drawing_gets(self):
        from app import jobs
        dryrun, sb, rows = rehearsal()
        self.assertEqual(len(rows), len(sb["scenes"]))
        sc = sb["scenes"][0]
        with mock.patch.object(dryrun.sets.cast, "find", return_value=None):
            prompt, _ = jobs.set_brief({"id": 1, "config": {}}, {"style_prompt": "style"}, sb, sc, (1216, 832), True)
        self.assertEqual(rows[0]["prompt"], prompt)
        self.assertIn("Bà Nhung sits cross-legged", prompt)        # the words written from the blocking
        self.assertIn('"bbox"', prompt)                              # and the boxes
        self.assertIn("Bà Nhung sits", rows[0]["check"]["image_prompt"])   # the check reads the same words

    def test_a_clean_plan_has_no_findings(self):
        dryrun, sb, rows = rehearsal()
        self.assertEqual([f for f in dryrun.findings(sb, rows) if f["scene"] == 1], [])

    def test_it_finds_what_went_wrong_in_tap_4(self):
        def spoil(sb):
            S = sb["scenes"]
            S[0]["staged_for"] = "stale"                       # words of another blocking -> the director's old words
            S[0]["image_prompt"] = "A 74-year-old woman alone, not looking up."
            S[1]["shot"] = "hands"; S[1]["staged"]["frame"] = "medium"
            S[4].pop("staged")                                  # a planned place, drawn from words alone
            S[3]["cast_as"] = {"Huệ": "Huệ (ngày cưới)"}       # a wedding look with nobody of that name in the picture
        dryrun, sb, rows = rehearsal(spoil)
        kinds = {(f["scene"], f["kind"]) for f in dryrun.findings(sb, rows)}
        self.assertIn((1, "words"), kinds)
        # "not looking up" no longer reaches the model: the brief drops negative clauses (sets.without_negatives, #129)
        self.assertNotIn((1, "negative"), kinds)
        self.assertNotIn("not looking up", rows[0]["prompt"])
        self.assertIn((2, "shot"), kinds)
        self.assertIn((5, "unstaged"), kinds)

    def test_the_report_groups_by_kind(self):
        dryrun, sb, rows = rehearsal(lambda sb: sb["scenes"][4].pop("staged"))
        text = dryrun.report(sb, rows)
        self.assertIn("unstaged", text)
        self.assertIn("5", text)


class SheetsAgainstTheLookTest(unittest.TestCase):
    """Tập 4, 2026-12-07: Ông Khoát's sheet had no pith helmet, Bà Nhung's showed an upright woman in purple - their
    looks say 'always in his pith helmet', 'tiny, sharply hunched, dark indigo'. Every scene copied the sheet, the
    picture check (which reads the look) rejected every scene, ten tries each."""

    def test_a_sheet_is_checked_against_the_look_itself(self):
        from pathlib import Path
        from app import sets
        from app.pipeline import script
        seen = {}

        def ask(system, content, schema, **k):
            seen["content"] = content
            return {"views": [{"view": "portrait", "ok": False, "fault": "put the pith helmet on his head"}, {"view": "body", "ok": True, "fault": ""}]}

        with mock.patch.object(script, "_ask", side_effect=ask):
            got = sets._check_set({"id": 1}, {"name": "Ông Khoát", "look": "58, always in his olive pith helmet"},
                                  {"portrait": Path("a.jpg"), "body": Path("b.jpg")})
        self.assertEqual(got, {"portrait": "put the pith helmet on his head"})
        for word in ("headwear", "colour", "build", "posture"):
            self.assertIn(word, seen["content"])

    def test_a_character_sheet_takes_no_words_about_places(self):
        # the owner, 2026-12-07: "các nhân vật bị dính background phía sau" - a rule learned for the story's houses
        # ("small window openings closed by plank shutters") was added to every sheet's prompt: shutters behind Bà Nhung
        from pathlib import Path
        from app import sets
        from app.pipeline import images
        sb = {"learned": [{"avoid": "glass windows", "instead": "small window openings closed by plank shutters", "where": ["woman", "house"], "hits": 5}],
              "period_look": "thatched houses and rice fields"}
        sent = {}

        def gen(prompt, negative, w, h, out, **k):
            sent["prompt"] = prompt
            from PIL import Image
            Image.new("RGB", (8, 8)).save(out)

        out = Path(__file__).with_name("_sheet_test.png")
        try:
            with mock.patch.object(images, "generate", side_effect=gen):
                sets._gen({"id": 1, "config": {"style_prompt": "ink style, simple watercolour backgrounds"}}, sb,
                          "Full-length reference of a 74-year-old woman of the house, plain light grey studio background", 64, 64, out, plain=True)
            self.assertNotIn("shutters", sent["prompt"])
            self.assertNotIn("rice fields", sent["prompt"])
            self.assertIn("plain light grey studio background", sent["prompt"])
        finally:
            out.unlink(missing_ok=True)

    def test_the_sheet_check_has_room_to_answer(self):
        # 2026-12-07, Thảo: five views each with a fault against the look; the answer passed the 1500 tokens it was
        # given and the whole check failed ("response exceeded the 1500 output token maximum")
        from app import sets
        from app.pipeline import script
        with mock.patch.object(script, "_ask", return_value={"views": []}) as ask:
            sets._check_set({"id": 1, "config": {}}, {"name": "A", "look": "a woman"}, {"portrait": "p.jpg", "front": "f.jpg"})
        self.assertGreaterEqual(ask.call_args.kwargs["max_tokens"], 4000)
        self.assertIn("one sentence", ask.call_args.args[1])

    def test_the_rehearsal_checks_every_character_of_the_episode(self):
        from pathlib import Path
        from app import dryrun
        sets, sb, _ = staged_sb()
        people = [{"name": "Bà Nhung", "look": "tiny, hunched"}, {"name": "Huệ", "look": "tall"}, {"name": "Nobody here", "look": "x"}]
        with mock.patch.object(sets.cast, "load", return_value=people), mock.patch.object(sets, "pic", return_value=Path(__file__)),                 mock.patch.object(sets, "_check_set", side_effect=lambda ch, who, files: {"body": "make her hunched"} if who["name"] == "Bà Nhung" else {}) as chk:
            got = dryrun.sheets({"id": 1}, sb)
        self.assertEqual(chk.call_count, 2)   # only the episode's cast
        self.assertEqual(got, {"Bà Nhung": {"body": "make her hunched"}})


if __name__ == "__main__":
    unittest.main()
