"""A machine that runs by itself (the 1660 with a rented GPU) may borrow the owner's other machines to draw, without
becoming a worker of the portal: its code is kept apart (borrow_pairing), so nothing that asks "is this a worker?"
(cloud.pairing) sees it - no lock, no hub jobs, no keys read from the server, and "GPU thuê" still runs.
The owner, 2026-12-07: "thế bạn sửa code ... hệ thống này là của tôi mà"."""
import base64
import json
import unittest
from unittest import mock

from app import cloud, config, helper, rent

CODE = base64.urlsafe_b64encode(json.dumps({"uid": "u1", "worker": "may-1660", "key": "k", "db": "https://x.firebaseio.com", "fn": "https://fn"}).encode()).decode()


def settings(**over):
    base = {"cloud_pairing": "", "borrow_pairing": CODE, "helpers_on": True, "help_images": True, "cloud_enabled": False, "worker_locked": False}
    base.update(over)
    return mock.patch.object(config, "get", side_effect=lambda k: base.get(k, config.DEFAULTS.get(k)))


class BorrowTest(unittest.TestCase):
    def test_the_machine_is_no_worker(self):
        with settings():
            self.assertIsNone(cloud.pairing())
            self.assertEqual(cloud.mode(), "")
            rent.check_cloud_off()   # "GPU thuê" may still be switched on

    def test_inside_a_borrow_it_signs_in_with_the_borrow_code(self):
        with settings():
            with cloud.borrowing():
                self.assertEqual(cloud.pairing()["worker"], "may-1660")
                self.assertEqual(cloud.worker_id(), "may-1660")
            self.assertIsNone(cloud.pairing())

    def test_a_real_pairing_wins(self):
        other = base64.urlsafe_b64encode(json.dumps({"uid": "u1", "worker": "may-4090", "key": "k", "db": "https://x.firebaseio.com", "fn": "f"}).encode()).decode()
        with settings(cloud_pairing=other):
            with cloud.borrowing():
                self.assertEqual(cloud.worker_id(), "may-4090")

    def test_helpers_are_wanted_and_looked_for_with_it(self):
        seen = {}

        def parts(cfg, what):
            seen["me"] = cloud.worker_id()
            return {"may-4090": {"info": {"name": "4090", "at": cloud.now_ms(), "lend": True}}, "may-1660": {"info": {}}}

        with settings(), mock.patch.object(cloud, "_workers_parts", side_effect=parts), mock.patch.object(cloud, "_settings", return_value={}):
            self.assertTrue(helper.wanted("images"))
            got = helper.scan(force=True)
            self.assertEqual(seen["me"], "may-1660")
            self.assertEqual([m["id"] for m in got if m["free"]], ["may-4090"])
            self.assertEqual(helper.machines("images"), ["may-4090"])

    def test_without_any_code_no_helper(self):
        with settings(borrow_pairing=""):
            self.assertFalse(helper.wanted("images"))

    def test_the_code_is_a_secret(self):
        from app import main
        self.assertIn("borrow_pairing", main.SECRETS)


if __name__ == "__main__":
    unittest.main()
