"""The packaged app (the 4090 and the 5070 run the .exe) works without a key until 2027-02-07, then stops until a key
is pasted; the app run from source (the owner's 1660) has no limit. The owner, 2026-12-07: "bản mới sẽ kích hoạt lại
key bản quyền trên 4090 và 5070 trong vòng 2 tháng, quá 2 tháng hết bản quyền ... thì auto chặn"."""
import datetime as dt
import unittest
from pathlib import Path
from unittest import mock

from app import license


class Day(dt.date):
    now = dt.date(2026, 12, 7)

    @classmethod
    def today(cls):
        return cls.now


class GrantTest(unittest.TestCase):
    def setUp(self):
        self.file = Path(__file__).with_name("_licence_test.key")
        self.file.unlink(missing_ok=True)
        for p in (mock.patch.object(license, "_FILE", self.file), mock.patch.object(license.dt, "date", Day),
                  mock.patch.object(license, "machine_id", return_value="ABCDEF123456")):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lambda: self.file.unlink(missing_ok=True))
        Day.now = dt.date(2026, 12, 7)

    def packaged(self, yes=True):
        return mock.patch.object(license, "_packaged", return_value=yes)

    def test_from_source_there_is_no_limit(self):
        Day.now = dt.date(2030, 1, 1)
        with self.packaged(False):
            st = license.status()
        self.assertTrue(st["valid"])
        self.assertFalse(st["limited"])

    def test_the_packaged_app_runs_two_months_without_a_key(self):
        self.assertEqual(license.GRANT_UNTIL, "2027-02-07")
        with self.packaged():
            st = license.status()
            self.assertTrue(st["valid"] and st["limited"])
            self.assertEqual((st["until"], st["days_left"], st["trial"]), ("2027-02-07", 62, False))
            Day.now = dt.date(2027, 2, 7)
            self.assertTrue(license.status()["valid"])

    def test_after_that_it_is_blocked_and_says_why(self):
        Day.now = dt.date(2027, 2, 8)
        with self.packaged():
            st = license.status()
        self.assertFalse(st["valid"])
        self.assertIn("2027-02-07", st["reason"])

    def test_a_machine_paired_with_the_portal_is_blocked_too(self):
        from app import cloud
        Day.now = dt.date(2027, 3, 1)
        with self.packaged(), mock.patch.object(cloud, "pairing", return_value={"worker": "may-4090"}):
            self.assertFalse(license.status()["valid"])

    def test_a_key_for_this_machine_carries_on_after_the_two_months(self):
        Day.now = dt.date(2027, 3, 1)
        self.file.write_text(license.make_key("2027-06-30", "ABCDEF123456"), encoding="utf-8")
        with self.packaged():
            st = license.status()
        self.assertTrue(st["valid"])
        self.assertEqual(st["until"], "2027-06-30")

    def test_an_old_or_foreign_key_does_not_cut_the_two_months_short(self):
        self.file.write_text(license.make_key("2026-01-01", "ABCDEF123456"), encoding="utf-8")
        with self.packaged():
            st = license.status()
        self.assertTrue(st["valid"])
        self.assertEqual(st["until"], "2027-02-07")
        self.file.write_text(license.make_key("2028-01-01", "OTHERMACHINE"), encoding="utf-8")
        Day.now = dt.date(2027, 3, 1)
        with self.packaged():
            self.assertFalse(license.status()["valid"])


if __name__ == "__main__":
    unittest.main()
