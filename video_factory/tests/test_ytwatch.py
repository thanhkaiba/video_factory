"""The channels' YouTube numbers read in the background: every 10 minutes, at once after the Vietnamese midnight (the
day's base for "Lượt xem hôm nay"), and a quota error stops the pass so the loop waits."""
import unittest
from unittest import mock

from tests import isolate

isolate.data("vf_ytwatch_")

from app import db, ytprofile, ytwatch  # noqa: E402


class YtWatch(unittest.TestCase):
    def test_due_every_ten_minutes(self):
        t = 1796800000.0
        self.assertFalse(ytwatch._due(t, t + 300))
        self.assertTrue(ytwatch._due(t, t + 601))

    def test_due_at_once_after_midnight(self):
        # 23:59:30 and 00:00:30 in Vietnam: a minute apart, another day
        t = 1796835570.0
        self.assertNotEqual(ytprofile.today(t), ytprofile.today(t + 60))
        self.assertTrue(ytwatch._due(t, t + 60))

    def test_reads_connected_channels_only_and_stops_on_quota(self):
        chans = [{"id": 1, "name": "A", "yt_connected": True}, {"id": 2, "name": "B", "yt_connected": False}]
        with mock.patch.object(db, "list_channels", return_value=chans), \
             mock.patch.object(ytprofile, "refresh") as rf, mock.patch("app.jobs.refresh_stats") as rs:
            self.assertEqual(ytwatch.read_all(log=lambda m: None), 1)
            rf.assert_called_once_with(1)
            rs.assert_called_once_with(1)
            rf.side_effect = RuntimeError("quotaExceeded")
            with self.assertRaises(RuntimeError):
                ytwatch.read_all(log=lambda m: None)


if __name__ == "__main__":
    unittest.main()
