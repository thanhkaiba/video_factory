"""A Claude Code call made while the CLI is being installed again by its updater waits and is tried again.
2026-12-08 at 08:47 and 10:47: npm moved the package aside and wrote it back; every call of that minute failed
('claude.exe is not recognized', or an old copy refusing the model) - nine batches of the brief review at once."""
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from app import llm


def done(code: int, err: str = "", out: str = "{}") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess([], code, out, err)


class Updating(unittest.TestCase):
    def run_with(self, results):
        it = iter(results)

        def once(*a, **k):
            r = next(it)
            if isinstance(r, BaseException):
                raise r
            return r

        with mock.patch.object(llm, "_run_cli_once", side_effect=once) as o, mock.patch.object(llm.time, "sleep") as sl:
            got = llm._run_cli(["claude"], "", Path("."), "Claude Code")
        return got, o.call_count, sl.call_count

    def test_a_missing_program_mid_update_is_waited_for(self):
        missing = done(1, "'\"C:\\nvm4w\\nodejs\\claude.exe\"' is not recognized as an internal or external command,")
        got, calls, slept = self.run_with([missing, missing, done(0)])
        self.assertEqual((got.returncode, calls, slept), (0, 3, 2))

    def test_an_old_copy_refusing_the_model_is_waited_for(self):
        old = done(1, out='{"is_error":true,"result":"API Error: 400 Claude Code 2.1.204 does not support this model; '
                         'version 2.1.280 or newer is required."}')
        got, calls, _ = self.run_with([old, done(0)])
        self.assertEqual((got.returncode, calls), (0, 2))
        got, calls, _ = self.run_with([FileNotFoundError("claude.exe"), done(0)])
        self.assertEqual((got.returncode, calls), (0, 2))

    def test_each_try_looks_for_the_program_again(self):
        # 2026-12-10 17:31: mid-update the lookup fell to an old copy in AppData/npm; every retry ran that same copy
        old = done(1, out='{"is_error":true,"result":"API Error: 400 Claude Code 2.1.204 does not support this model; '
                         'version 2.1.280 or newer is required."}')
        ran = []
        stale, fresh = r"C:\old\npm\claude.cmd", r"C:\nvm4w\nodejs\claude"

        def once(cmd, *a, **k):
            ran.append(cmd[0])
            return old if cmd[0] == stale else done(0)

        with mock.patch.object(llm, "_run_cli_once", side_effect=once), mock.patch.object(llm.time, "sleep"), \
                mock.patch.object(llm, "_exe", return_value=fresh):
            got = llm._run_cli([stale, "-p"], "", Path("."), "Claude Code")
        self.assertEqual(got.returncode, 0)
        self.assertEqual(ran, [stale, fresh])

    def test_other_failures_are_not_retried_and_waiting_ends(self):
        got, calls, slept = self.run_with([done(1, "rate limited")])
        self.assertEqual((got.returncode, calls, slept), (1, 1, 0))
        missing = done(1, "is not recognized as an internal or external command")
        got, calls, slept = self.run_with([missing] * (len(llm.UPDATE_WAIT) + 1))
        self.assertEqual((got.returncode, calls, slept), (1, len(llm.UPDATE_WAIT) + 1, len(llm.UPDATE_WAIT)))


if __name__ == "__main__":
    unittest.main()
