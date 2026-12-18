"""The night/dusk and changed-place plates are drawn side by side on the lent machines (2026-12-18), the changed place
at an hour only after the changed place itself is drawn (it is drawn from it)."""
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from app import sets


class StatePlatesTest(unittest.TestCase):
    def test_side_by_side_and_in_order(self):
        d = Path(tempfile.mkdtemp())

        def plate(cid, place, angle, gone=(), hour=""):
            return d / f"{place}_{angle}_{'-'.join(gone)}_{hour}.png"
        for pl in ("a", "b", "c"):
            plate(63, pl, "x").write_bytes(b"x")
        items = {("a", "x", (), "night"): [1], ("b", "x", (), "dusk"): [2], ("c", "x", ("pen",), ""): [3],
                 ("c", "x", ("pen",), "night"): [4]}
        live, most, order = [0], [0], []
        lock = threading.Lock()

        def gen(ch, sb, prompt, w, h, f, refs=None, people=True):
            self.assertTrue(all(Path(r).exists() for r in refs or []))
            with lock:
                live[0] += 1
                most[0] = max(most[0], live[0])
            time.sleep(0.2)
            f.write_bytes(b"x")
            with lock:
                live[0] -= 1
                order.append(f.name)
        with mock.patch.object(sets, "state_plates", return_value=items), mock.patch.object(sets, "plate", side_effect=plate), \
                mock.patch.object(sets, "_gen", side_effect=gen), mock.patch.object(sets, "library", return_value={"places": {}}), \
                mock.patch.object(sets, "_painted_out", side_effect=lambda sb, p, a, g, base, out: base), \
                mock.patch("app.pipeline.images.helper_slots", return_value=3):
            got = sets.draw_state_plates({"id": 63, "config": {}}, {"sets": {}}, log=lambda m: None)
        self.assertEqual(len(got), 4)
        self.assertGreaterEqual(most[0], 2)
        self.assertEqual(order[-1], "c_x_pen_night.png")


if __name__ == "__main__":
    unittest.main()
