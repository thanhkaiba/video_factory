"""An owner's note that only takes something out of a picture erases it there; any other note draws it again
(the far second church tower, Wattenbüll 2026-12-18)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from app import erase_note


class EraseNote(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.pic = self.d / "p.png"
        Image.new("RGB", (100, 60), (120, 130, 140)).save(self.pic)

    def _apply(self, split, box=(0.2, 0.0, 0.4, 0.5)):
        erased = []
        with mock.patch.object(erase_note, "split", return_value=split), \
                mock.patch("app.sets._where", return_value=list(box) if box else None), \
                mock.patch("app.pipeline.inpaint.fetch"), \
                mock.patch("app.pipeline.inpaint.erase", side_effect=lambda src, m, dst: erased.append(Image.open(m).getbbox())):
            got = erase_note.apply(self.pic, "note", log=lambda *_: None)
        return got, erased

    def test_a_note_that_only_takes_out_is_erased(self):
        got, erased = self._apply((["the far tower"], ""))
        self.assertIsNone(got)
        self.assertEqual(len(erased), 1)
        x0, y0, x1, y1 = erased[0]
        self.assertTrue(x0 <= 20 and x1 >= 40 and y1 >= 30)   # the found box, a little wider

    def test_a_note_that_asks_more_is_drawn_again(self):
        got, erased = self._apply((["the far tower"], "make the sky darker"))
        self.assertEqual(got, "note")
        self.assertEqual(erased, [])

    def test_a_thing_not_found_is_drawn_again(self):
        got, erased = self._apply((["the far tower"], ""), box=None)
        self.assertEqual(got, "note")
        self.assertEqual(erased, [])

    def test_a_box_over_most_of_the_picture_is_no_thing(self):
        got, erased = self._apply((["the far tower"], ""), box=(0.0, 0.0, 1.0, 1.0))
        self.assertEqual(got, "note")

    def test_no_eraser_draws_again(self):
        with mock.patch.object(erase_note, "split", return_value=(["x"], "")), \
                mock.patch("app.pipeline.inpaint.fetch", side_effect=OSError("offline")):
            self.assertEqual(erase_note.apply(self.pic, "note", log=lambda *_: None), "note")

    def test_a_place_note_that_erases_keeps_the_picture_and_drops_its_night(self):
        from app import sets

        lib = {"places": {"the tower": {"angles": {"south": {"ok": True}}}}, "objects": {}}
        with mock.patch.object(sets, "_lib_dir", return_value=self.d), mock.patch.object(sets, "library", return_value=lib), \
                mock.patch.object(sets, "save_library") as saved, \
                mock.patch.object(erase_note, "apply", return_value=None) as ap:
            day = sets.plate(1, "the tower", "south")
            night = sets.plate(1, "the tower", "south", hour="night")
            day.write_bytes(b"x")
            night.write_bytes(b"x")
            sets.note_place({"id": 1, "config": {}}, "place", "the tower|south", "bỏ cái tháp ở xa")
        ap.assert_called_once()
        self.assertTrue(day.exists())
        self.assertFalse(night.exists())
        self.assertNotIn("fix", lib["places"]["the tower"]["angles"]["south"])
        saved.assert_not_called()


if __name__ == "__main__":
    unittest.main()
