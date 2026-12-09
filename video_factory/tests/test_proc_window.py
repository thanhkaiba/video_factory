"""The app runs windowless (pythonw): the programs it starts must not open a terminal window each (owner, 2026-12-09, a
screenshot of empty "claude" windows opened by Tập 5's director: "tại sao làm session thế này")."""
import unittest
from unittest import mock

from app import config, proc


class NoWindow(unittest.TestCase):
    def test_a_program_is_started_without_a_window(self):
        got = {}

        class P:
            pid, returncode = 1, 0

            def __init__(self, cmd, **kw):
                got.update(kw)

            def communicate(self, stdin=None, timeout=None):
                return "", ""

        with mock.patch.object(proc.subprocess, "Popen", P):
            proc.call(["claude", "-p"])
        self.assertEqual(got["creationflags"], 0x08000000 if config.IS_WINDOWS else 0)


if __name__ == "__main__":
    unittest.main()
