"""The home page's machines board (the owner, 2026-12-07: "phần banner to này thay bằng thông số máy và nhiệt độ máy"):
each of the owner's machines with its card's load and temperature, its memory and disk, read without counting power."""
import unittest
from unittest import mock

from app import peers, remote


class BoardTest(unittest.TestCase):
    def test_a_snapshot_counts_no_energy(self):
        with mock.patch.object(remote, "_gpus", return_value=[{"name": "RTX 4090", "temp": 61, "util": 90}]), \
                mock.patch.object(remote, "energy") as en:
            s = remote.snapshot()
        en.assert_not_called()
        self.assertEqual(s["gpus"][0]["temp"], 61)
        self.assertIn("ram_total_gb", s)

    def test_every_machine_with_its_numbers(self):
        around = [{"name": "clawride", "url": "https://clawride:8765", "version": "v", "working": 0, "lent_to": "", "lend": True, "free": True, "why": ""}]
        with mock.patch.object(peers, "scan", return_value=around), mock.patch.object(peers, "card", return_value={"name": "JUMP", "version": "dev"}), \
                mock.patch.object(remote, "snapshot", return_value={"gpus": []}), \
                mock.patch.object(peers, "_get", return_value={"stats": {"gpus": [{"name": "RTX 5070", "temp": 70}]}}):
            got = peers.board()
        self.assertEqual([m["name"] for m in got], ["JUMP", "clawride"])
        self.assertTrue(got[0]["me"])
        self.assertEqual(got[1]["stats"]["gpus"][0]["temp"], 70)
        self.assertEqual(got[1]["url"], "https://clawride:8765")

    def test_a_machine_that_does_not_answer_is_shown_without_numbers(self):
        around = [{"name": "clawride", "url": "https://clawride:8765", "version": "v", "working": 0, "lent_to": "", "lend": True, "free": True, "why": ""}]
        with mock.patch.object(peers, "scan", return_value=around), mock.patch.object(peers, "card", return_value={"name": "JUMP"}), \
                mock.patch.object(remote, "snapshot", return_value={}), mock.patch.object(peers, "_get", side_effect=OSError("down")):
            got = peers.board()
        self.assertIsNone(got[1]["stats"])


if __name__ == "__main__":
    unittest.main()
