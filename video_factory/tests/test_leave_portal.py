"""A portal worker leaves the portal for good (the owner, 2026-12-07: "xoá portal firebase"): what it read from the
server (API keys, the channels' YouTube/Facebook logins) is kept on its own disk, the channels it keeps become its own,
the others stay as quiet copies, and it is no longer locked to a server that is about to disappear."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import cloud, config, db, handover


class LeavePortalTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for p in (mock.patch.object(config, "DATA", self.tmp), mock.patch.object(db, "DB_FILE", self.tmp / "f.db"),
                  mock.patch.object(config, "SETTINGS_FILE", self.tmp / "settings.json")):
            p.start()
            self.addCleanup(p.stop)
        db.init()
        config.save_settings({"worker_locked": True, "cloud_enabled": True, "cloud_pairing": "code"})
        self.jp = db.save_channel(None, "tiengnhat", {"hub_key": "tiengnhat", "hub_at": 3, "handed_over": True, "tts_engine": "vieneu"})
        self.rv = db.save_channel(None, "Rơm Vàng", {"hub_key": "rom-vang", "hub_at": 3, "handed_over": True})

    def leave(self):
        secrets = {"settings": {"anthropic_api_key": "k1", "provider_keys": {"gemini": "g"}},
                   "logins": {"tiengnhat": {"youtube": "yt-token"}}}
        with mock.patch.object(handover, "fetch_secrets", return_value=secrets), mock.patch.object(cloud, "pairing", return_value={"x": 1}), \
                mock.patch.object(cloud, "restart"):
            return cloud.leave(["tiengnhat"])

    def test_the_kept_channel_is_this_machines_own(self):
        self.leave()
        cfg = db.get_channel(self.jp)["config"]
        self.assertFalse(cfg.get("hub_key"))
        self.assertFalse(cfg.get("handed_over"))
        self.assertEqual(cfg["tts_engine"], "vieneu")
        self.assertEqual(db.get_channel_token(self.jp), "yt-token")

    def test_the_others_stay_quiet_copies(self):
        self.leave()
        cfg = db.get_channel(self.rv)["config"]
        self.assertFalse(cfg.get("hub_key"))
        self.assertTrue(cfg.get("handed_over"))   # nothing automatic runs for it here

    def test_keys_kept_and_no_longer_locked(self):
        got = self.leave()
        s = config.load_settings()
        self.assertEqual(s["anthropic_api_key"], "k1")
        self.assertEqual(s["provider_keys"]["gemini"], "g")
        self.assertFalse(s["worker_locked"])
        self.assertFalse(s["cloud_enabled"])
        self.assertFalse(s["cloud_pairing"])
        self.assertIn("tiengnhat", got["own"])

    def test_a_packaged_copy_runs_on_its_own(self):
        with mock.patch("sys.frozen", True, create=True):
            self.assertFalse(cloud.must_pair())


if __name__ == "__main__":
    unittest.main()
