"""A machine joins the owner's Tailscale network with a key the owner types in the portal (Máy → the machine):
the owner, 2026-12-07: "trên firebase trong phần máy, thêm ô nhập tailscale key đi". The key is never logged,
never kept, and never comes back in an answer or an error."""
import subprocess
import unittest
from unittest import mock

from app import tailnet

KEY = "tskey-auth-kABC123CNTRL-abcdefGHIJKL0123456789"


def done(out="", code=0, err=""):
    return subprocess.CompletedProcess([], code, stdout=out, stderr=err)


class TailnetTest(unittest.TestCase):
    def test_joins_with_the_key_and_says_the_address(self):
        calls = []

        def run(cmd, **k):
            calls.append(cmd)
            if cmd[1] == "ip":
                return done("100.101.102.103\n")
            if cmd[1] == "status":
                return done('{"BackendState": "Running", "Self": {"DNSName": "may-4090.tail1234.ts.net.", "HostName": "may-4090"}}')
            return done()

        with mock.patch.object(tailnet, "exe", return_value="T:/tailscale.exe"), mock.patch.object(tailnet.subprocess, "run", side_effect=run):
            got = tailnet.join(KEY)
        self.assertEqual(calls[0][:2], ["T:/tailscale.exe", "up"])
        self.assertIn(f"--auth-key={KEY}", calls[0])
        self.assertEqual(got, {"installed": True, "online": True, "ip": "100.101.102.103", "name": "may-4090.tail1234.ts.net"})
        self.assertNotIn(KEY, str(got))

    def test_a_refused_key_is_not_repeated_in_the_error(self):
        with mock.patch.object(tailnet, "exe", return_value="T:/tailscale.exe"), \
                mock.patch.object(tailnet.subprocess, "run", return_value=done(code=1, err=f"backend error: invalid key {KEY}: not valid")):
            with self.assertRaises(ValueError) as e:
                tailnet.join(KEY)
        self.assertNotIn(KEY, str(e.exception))
        self.assertIn("invalid key", str(e.exception))

    def test_what_is_not_a_tailscale_key_never_reaches_a_command(self):
        with mock.patch.object(tailnet, "exe", return_value="T:/tailscale.exe"), mock.patch.object(tailnet.subprocess, "run") as run:
            for bad in ("", "hello", "tskey-auth-x --login-server=http://evil", "tskey-auth-a b"):
                with self.assertRaises(ValueError):
                    tailnet.join(bad)
            run.assert_not_called()

    def test_installed_first_when_the_machine_has_none(self):
        seen = []
        with mock.patch.object(tailnet, "exe", side_effect=["", "T:/tailscale.exe", "T:/tailscale.exe", "T:/tailscale.exe"]), \
                mock.patch.object(tailnet.subprocess, "run", side_effect=lambda cmd, **k: seen.append(cmd[0:3]) or done("{}")):
            tailnet.join(KEY)
        self.assertEqual(seen[0], ["winget", "install", "--id"])

    def test_only_the_owner_may_send_it(self):
        from app import cloud
        self.assertFalse(cloud._manager_may({}, "a,b", "POST", "/api/system/tailscale"))


if __name__ == "__main__":
    unittest.main()
