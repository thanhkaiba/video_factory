"""A rented machine past the stall time that is still booting is waited for; one that stands still is given up."""
import unittest
from unittest import mock

from app import rent


class Prov:
    def __init__(self, logs):
        self.out = list(logs)

    def logs(self, pod_id):
        return self.out.pop(0) if len(self.out) > 1 else self.out[0]


class StillBootingTest(unittest.TestCase):
    def test_comfy_starting_is_waited_for_then_given_up(self):
        text = "[pull] done in 57 s\n[boot] comfyui\ncurl: (7) Failed to connect to 127.0.0.1 port 8188\n"
        seen = {}
        with mock.patch.object(rent.time, "time", return_value=1000.0):
            self.assertIn("ComfyUI", rent._still_booting(Prov([text]), "1", seen))
        with mock.patch.object(rent.time, "time", return_value=1000.0 + 60 * rent.COMFY_START_MAX + 1):
            self.assertEqual(rent._still_booting(Prov([text]), "1", seen), "")

    def test_ready_or_new_lines_wait_and_silence_does_not(self):
        self.assertIn("sẵn sàng", rent._still_booting(Prov(["[boot] comfyui\ncurl: x\n[boot] ready\n"]), "1", {}))
        seen = {}
        p = Prov(["[pull] 1 GB\n", "[pull] 1 GB\n"])
        self.assertTrue(rent._still_booting(p, "1", seen))      # first look: it printed something
        self.assertEqual(rent._still_booting(p, "1", seen), "")  # nothing new since: stalled
        self.assertEqual(rent._still_booting(Prov([""]), "1", {}), "")


if __name__ == "__main__":
    unittest.main()
