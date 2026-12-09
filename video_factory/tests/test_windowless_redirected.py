"""pythonw with its output redirected to files has no console: the programs it starts must still get no window."""
import subprocess
import unittest
from unittest import mock

from app import windowless


class RedirectedNoConsole(unittest.TestCase):
    def test_children_hidden_without_a_console(self):
        base = subprocess.Popen.__init__
        seen = {}

        def fake(self, *a, **kw):
            seen.update(kw)
            raise RuntimeError("stop")

        try:
            subprocess.Popen.__init__ = fake
            with mock.patch.object(windowless, "headless", return_value=False), \
                    mock.patch.object(windowless, "no_console", return_value=True), \
                    mock.patch.object(windowless, "_log", None):
                windowless.setup()
                with self.assertRaises(RuntimeError):
                    subprocess.Popen(["nvidia-smi"])
            self.assertTrue(seen["creationflags"] & 0x08000000)
            self.assertIs(seen["stdin"], subprocess.DEVNULL)
            self.assertIsNone(seen.get("stdout"))
        finally:
            subprocess.Popen.__init__ = base

    def test_console_run_left_alone(self):
        base = subprocess.Popen.__init__
        try:
            with mock.patch.object(windowless, "headless", return_value=False), \
                    mock.patch.object(windowless, "no_console", return_value=False):
                windowless.setup()
            self.assertIs(subprocess.Popen.__init__, base)
        finally:
            subprocess.Popen.__init__ = base


if __name__ == "__main__":
    unittest.main()
