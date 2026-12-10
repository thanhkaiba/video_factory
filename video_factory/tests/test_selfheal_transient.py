"""The AI's CLI being updated on this machine is a passing failure: the video is run again, no setting is changed.
2026-12-10 17:34: an old copy refused the model mid-update, and the self-heal switched the channel's writer to Codex."""
import unittest

from app import selfheal


class CliMidUpdate(unittest.TestCase):
    def test_an_old_copy_refusing_the_model_is_transient(self):
        m = ("Claude Code lỗi: API Error: 400 Claude Code 2.1.204 does not support this model; version 2.1.280 or newer "
             "is required. Run 'claude update', or update the Claude desktop app, then try again.")
        self.assertTrue(selfheal.TRANSIENT.search(m))
        self.assertFalse(selfheal.ACCOUNT.search(m))

    def test_a_missing_program_is_transient(self):
        self.assertTrue(selfheal.TRANSIENT.search("'claude' is not recognized as an internal or external command"))

    def test_a_real_fault_is_not(self):
        self.assertFalse(selfheal.TRANSIENT.search("[Errno 2] No such file or directory: 'rig/011_pose.png'"))


if __name__ == "__main__":
    unittest.main()
