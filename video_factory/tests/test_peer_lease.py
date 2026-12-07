"""Borrowing another machine is by the hour (the owner, 2026-12-07): a machine borrows another for the time it asks,
at most one hour; when the hour is up and the lender has a video of its own waiting, that video goes first; with
nothing waiting, the borrower must ask again for another hour. While lent, the lender keeps its own videos waiting."""
import time
import unittest
from unittest import mock

from app import config, peers


class LeaseTest(unittest.TestCase):
    def setUp(self):
        peers._lease.update(who="", until=0.0, at=0.0)
        self.vals = {"lend_gpu": True, "gpu_rent": False}
        for p in (mock.patch.object(config, "get", side_effect=lambda k: self.vals.get(k, config.DEFAULTS.get(k))),
                  mock.patch.object(config, "rented", return_value=False),
                  mock.patch.object(peers, "_busy", return_value=0), mock.patch.object(peers, "_own_waiting", return_value=False),
                  mock.patch.object(peers, "_drawing_for_others", return_value=False)):
            p.start()
            self.addCleanup(p.stop)

    def test_at_most_one_hour(self):
        got = peers.grant("may-1660", 180)
        self.assertLessEqual(got["until"] - time.time(), 3600 + 1)
        self.assertGreater(got["until"] - time.time(), 3500)

    def test_one_borrower_at_a_time(self):
        peers.grant("may-1660", 60)
        with self.assertRaises(ValueError):
            peers.grant("may-khac", 60)

    def test_while_lent_the_lender_keeps_its_own_videos_waiting(self):
        peers.grant("may-1660", 60)
        self.assertEqual(peers.lent(), "may-1660")

    def test_hour_up_and_a_video_of_its_own_waiting_it_goes_first(self):
        peers.grant("may-1660", 60)
        peers._lease["until"] = time.time() - 1
        self.assertEqual(peers.lent(), "")
        with mock.patch.object(peers, "_own_waiting", return_value=True):
            with self.assertRaises(ValueError):
                peers.grant("may-1660", 60)   # asked again: refused, its own video first

    def test_hour_up_and_nothing_waiting_the_borrower_asks_again(self):
        peers.grant("may-1660", 60)
        peers._lease["until"] = time.time() - 1
        got = peers.grant("may-1660", 60)
        self.assertGreater(got["until"], time.time() + 3500)

    def test_a_lease_left_unused_frees_the_lender(self):
        peers.grant("may-1660", 60)
        peers._lease["at"] = time.time() - peers.IDLE_END - 1
        self.assertEqual(peers.lent(), "")

    def test_no_lending_while_it_makes_its_own_video(self):
        with mock.patch.object(peers, "_busy", return_value=1):
            with self.assertRaises(ValueError):
                peers.grant("may-1660", 60)

    def test_lending_off_refuses(self):
        self.vals["lend_gpu"] = False
        with self.assertRaises(ValueError):
            peers.grant("may-1660", 60)


class BorrowerTest(unittest.TestCase):
    def setUp(self):
        peers._mine.clear()

    def test_only_peers_that_lent_to_this_machine_draw(self):
        around = [{"url": "https://a:8765", "comfy_url": "http://1.1.1.1:8188", "free": True, "name": "a"},
                  {"url": "https://b:8765", "comfy_url": "http://2.2.2.2:8188", "free": True, "name": "b"}]

        def post(url, body, headers, timeout=30):
            if url.startswith("https://a"):
                return {"until": time.time() + 3600}
            raise ValueError("máy này có video của nó đang chờ")

        vals = {"helpers_on": True, "help_images": True}
        with mock.patch.object(config, "get", side_effect=lambda k: vals.get(k, config.DEFAULTS.get(k))), \
                mock.patch.object(peers, "scan", return_value=around), mock.patch.object(peers, "_post", side_effect=post) as p, \
                mock.patch.object(peers, "card", return_value={"name": "may-1660"}):
            self.assertEqual(peers.helpers(), ["http://1.1.1.1:8188"])
            self.assertEqual(peers.helpers(), ["http://1.1.1.1:8188"])
        self.assertEqual(sum(1 for c in p.call_args_list if c[0][0].startswith("https://a")), 1)   # held, not asked again


if __name__ == "__main__":
    unittest.main()
