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


class ApiTimeoutTest(unittest.TestCase):
    """One timed-out status call to the provider does not delete a booting machine (2026-12-12: four machines lost)."""

    class Flaky:
        name = "vast"

        def __init__(self, fails):
            self.fails = fails

        def info(self, pod_id):
            if self.fails:
                self.fails -= 1
                raise rent.http.HttpError("Không kết nối được https://console.vast.ai/...: The handshake operation timed out")
            return {"status": "running"}

        def url(self, pod_id):
            return "https://box"

    def _run(self, prov, clock):
        said = []
        with mock.patch.object(rent.time, "time", side_effect=clock), \
                mock.patch.object(rent, "_health", return_value={"ok": True, "ready": True, "pull": {}}), \
                mock.patch.object(rent, "_attach"), mock.patch.object(rent, "_write_state"), \
                mock.patch.object(rent._stop, "wait"), mock.patch("app.proc.check"):
            rent._wait_ready(prov, "1", "t", said.append)
        return said

    def test_a_short_api_timeout_is_asked_again(self):
        said = self._run(self.Flaky(3), iter(range(0, 10000, 10)).__next__)
        self.assertTrue(any("hỏi lại" in s for s in said))
        self.assertTrue(any("sẵn sàng" in s for s in said))

    def test_an_api_silent_for_long_gives_the_machine_up(self):
        with self.assertRaises(rent.http.HttpError):
            self._run(self.Flaky(10 ** 6), iter(range(0, 10 ** 7, 60)).__next__)


if __name__ == "__main__":
    unittest.main()
