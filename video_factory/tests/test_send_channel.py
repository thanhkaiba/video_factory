"""A channel's settings (and its characters' pictures, its book plan) sent to another of the owner's machines with one
button (the owner, 2026-12-07: "có option gửi kênh, bấm gửi cấu hình kênh cho máy peer"). No video, no login goes."""
import base64
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import config, db, peers


class SendChannelTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for p in (mock.patch.object(config, "DATA", self.tmp), mock.patch.object(db, "DB_FILE", self.tmp / "f.db")):
            p.start()
            self.addCleanup(p.stop)
        db.init()

    def make(self):
        cid = db.save_channel(None, "Cuộc Sống", {"tts_engine": "voxcpm", "ai_clips": 0, "hub_key": "cuoc-song", "hub_at": 5,
                                                   "where": {"image": "peer", "voice": "rent"}, "factory": "rent"})
        d = self.tmp / "cast" / str(cid)
        d.mkdir(parents=True, exist_ok=True)
        (d / "cast.json").write_text('[{"name": "An"}]', encoding="utf-8")
        (d / "an.jpg").write_bytes(b"jpg")
        return cid

    def elsewhere(self, pack):
        """The pack taken in on another machine: an empty database there."""
        other = self.tmp / "other"
        other.mkdir(exist_ok=True)
        with mock.patch.object(config, "DATA", other), mock.patch.object(db, "DB_FILE", other / "f.db"), \
             mock.patch.object(config, "rented", return_value=False):
            db.init()
            got = peers.take_channel(pack)
            return got, db.get_channel(got["id"]), other

    def test_the_pack_holds_the_settings_and_the_characters_not_the_hub_link(self):
        pack = peers.pack_channel(self.make())
        self.assertEqual(pack["name"], "Cuộc Sống")
        self.assertEqual(pack["config"]["tts_engine"], "voxcpm")
        for k in ("hub_key", "hub_at"):
            self.assertNotIn(k, pack["config"])
        self.assertEqual(len(pack["files"]), 2)
        json.dumps(pack)   # travels as JSON

    def test_taken_in_as_a_channel_set_for_that_machine(self):
        got, ch, other = self.elsewhere(peers.pack_channel(self.make()))
        self.assertEqual(got["name"], "Cuộc Sống")
        self.assertEqual(ch["config"]["where"], {"image": "local", "voice": "local"})   # a machine on its own card
        self.assertEqual(ch["config"]["factory"], "local")
        self.assertFalse(ch["config"].get("hub_key"))
        self.assertEqual((other / "cast" / str(got["id"]) / "an.jpg").read_bytes(), b"jpg")

    def test_sent_again_it_updates_the_same_channel(self):
        pack = peers.pack_channel(self.make())
        a, _, _ = self.elsewhere(pack)
        b, _, _ = self.elsewhere(pack)
        self.assertEqual(a["id"], b["id"])
        self.assertTrue(b["updated"])

    def test_a_path_out_of_the_folder_is_refused(self):
        bad = base64.urlsafe_b64encode(b"cast/../../evil.txt").decode().rstrip("=")
        got, _, other = self.elsewhere({"name": "X", "config": {}, "files": {bad: base64.b64encode(b"x").decode()}})
        self.assertFalse((self.tmp / "evil.txt").exists())
        self.assertFalse(any(p.name == "evil.txt" for p in other.rglob("*")))

    def test_only_a_machine_found_around_receives(self):
        cid = self.make()
        with mock.patch.object(peers, "scan", return_value=[]), mock.patch.object(peers, "_post") as post:
            with self.assertRaises(ValueError):
                peers.send_channel(cid, "https://evil.example.com:8765")
            post.assert_not_called()

    def test_sent_to_the_peer_it_found(self):
        cid = self.make()
        found = [{"url": "https://clawride.tailbf81e9.ts.net:8765", "name": "clawride"}]
        with mock.patch.object(peers, "scan", return_value=found), mock.patch.object(peers, "_post", return_value={"id": 3, "name": "Cuộc Sống"}) as post:
            peers.send_channel(cid, "https://clawride.tailbf81e9.ts.net:8765/")
        url, body = post.call_args[0][:2]
        self.assertEqual(url, "https://clawride.tailbf81e9.ts.net:8765/api/peers/channel")
        self.assertEqual(body["name"], "Cuộc Sống")


if __name__ == "__main__":
    unittest.main()
