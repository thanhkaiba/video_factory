"""The owner's machines find each other on his Tailscale network and show who is around (the owner, 2026-12-07: "các
máy tự tìm nhau ... và hiển thị danh sách xung quanh"; "không máy nào là trung tâm, mỗi máy là peer độc lập, chỉ nhờ
nhau nếu máy kia online"). No hub: a machine asks the others directly."""
import json
import subprocess
import unittest
from unittest import mock

from app import config, peers, tailnet

STATUS = {"BackendState": "Running", "Self": {"HostName": "jump-windows", "DNSName": "jump-windows.tail1.ts.net.", "TailscaleIPs": ["100.88.44.57"]},
          "Peer": {
              "a": {"HostName": "desktop-4090", "DNSName": "desktop-4090.tail1.ts.net.", "TailscaleIPs": ["100.98.156.11", "fd7a::1"], "Online": True, "OS": "windows"},
              "b": {"HostName": "clawride", "DNSName": "clawride.tail1.ts.net.", "TailscaleIPs": ["100.101.197.27"], "Online": True, "OS": "windows"},
              "c": {"HostName": "old-laptop", "DNSName": "old-laptop.tail1.ts.net.", "TailscaleIPs": ["100.1.1.1"], "Online": False, "OS": "linux"},
              "d": {"HostName": "phone", "DNSName": "phone.tail1.ts.net.", "TailscaleIPs": ["100.2.2.2"], "Online": True, "OS": "android"}}}


def ts(cmd, **k):
    return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(STATUS) if cmd[1] == "status" else "", stderr="")


class TailnetPeersTest(unittest.TestCase):
    def test_the_machines_that_are_on_now(self):
        with mock.patch.object(tailnet, "exe", return_value="T:/tailscale.exe"), mock.patch.object(tailnet.subprocess, "run", side_effect=ts):
            got = tailnet.around()
        self.assertEqual([p["host"] for p in got], ["desktop-4090", "clawride", "phone"])
        self.assertEqual(got[0], {"host": "desktop-4090", "dns": "desktop-4090.tail1.ts.net", "ip": "100.98.156.11", "os": "windows"})

    def test_no_tailscale_nobody_around(self):
        with mock.patch.object(tailnet, "exe", return_value=""):
            self.assertEqual(tailnet.around(), [])

    def test_this_machine_opens_its_app_and_its_comfyui_to_the_tailnet_only(self):
        seen = []
        with mock.patch.object(tailnet, "exe", return_value="T:/tailscale.exe"), \
                mock.patch.object(tailnet.subprocess, "run", side_effect=lambda cmd, **k: seen.append(cmd[1:]) or ts(cmd)):
            tailnet.share(8770, 8188)
        self.assertIn(["serve", "--bg", "--https=8765", "http://127.0.0.1:8770"], seen)
        self.assertIn(["serve", "--bg", "--tcp", "8188", "tcp://127.0.0.1:8188"], seen)
        self.assertFalse([c for c in seen if "funnel" in c])


class PeersTest(unittest.TestCase):
    def setUp(self):
        peers._mem.update(at=0.0, list=[])
        self.around = mock.patch.object(tailnet, "around", return_value=[
            {"host": "desktop-4090", "dns": "desktop-4090.tail1.ts.net", "ip": "100.98.156.11", "os": "windows"},
            {"host": "clawride", "dns": "clawride.tail1.ts.net", "ip": "100.101.197.27", "os": "windows"},
            {"host": "phone", "dns": "phone.tail1.ts.net", "ip": "100.2.2.2", "os": "android"}])
        self.around.start()
        self.addCleanup(self.around.stop)

    def cards(self, url, timeout=0):
        if "desktop-4090" in url:
            return {"app": "video-factory", "name": "Máy 4090", "version": "abc1234", "working": 7, "lend": True, "comfy": 8188}
        if "clawride" in url:
            return {"app": "video-factory", "name": "Máy 5070", "version": "abc1234", "working": 0, "lend": True, "comfy": 8188}
        raise OSError("refused")   # the phone runs no app

    def test_only_machines_that_run_the_app_are_listed_each_with_its_state(self):
        with mock.patch.object(peers, "_get", side_effect=self.cards):
            got = peers.scan(force=True)
        self.assertEqual([(p["name"], p["working"], p["free"]) for p in got], [("Máy 4090", 7, False), ("Máy 5070", 0, True)])
        self.assertEqual(got[1]["url"], "https://clawride.tail1.ts.net:8765")
        self.assertEqual(got[1]["comfy_url"], "http://100.101.197.27:8188")

    def test_a_free_machine_that_lends_draws_for_this_one(self):
        vals = {"helpers_on": True, "help_images": True, "comfy_helpers": ""}
        with mock.patch.object(peers, "_get", side_effect=self.cards), mock.patch.object(config, "get", side_effect=lambda k: vals.get(k, config.DEFAULTS.get(k))):
            self.assertEqual(peers.helpers(), ["http://100.101.197.27:8188"])
            vals["helpers_on"] = False
            self.assertEqual(peers.helpers(), [])

    def test_a_machine_that_does_not_lend_is_listed_but_not_used(self):
        def cards(url, timeout=0):
            c = self.cards(url)
            return {**c, "lend": False}
        with mock.patch.object(peers, "_get", side_effect=cards):
            got = peers.scan(force=True)
        self.assertFalse(any(p["free"] for p in got))
        self.assertEqual(got[1]["why"], "không cho mượn card")

    def test_this_machines_own_card(self):
        from app import jobs
        with mock.patch.object(jobs, "working", return_value=3):
            c = peers.card()
        self.assertEqual(c["app"], "video-factory")
        self.assertEqual(c["working"], 3)
        self.assertIn("lend", c)
        self.assertNotIn("key", json.dumps(c).lower())


if __name__ == "__main__":
    unittest.main()
