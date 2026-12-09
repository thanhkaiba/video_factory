"""Tập 5 (2026-12-09): the first AI call of a fresh app was the web research, Claude Code cut its answer at its own
4000-token default and the outline was skipped. The research call raises the cap itself."""
import os
import unittest
from unittest import mock

from app import llm


class ResearchCap(unittest.TestCase):
    def test_the_research_call_raises_the_cli_cap(self):
        seen = {}

        def run(cmd, prompt, work, name):
            seen["cap"] = os.environ.get("CLAUDE_CODE_MAX_OUTPUT_TOKENS")
            return mock.Mock(stdout='{"result": "ok", "is_error": false}', stderr="", returncode=0)

        with mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(llm, "_exe", return_value="claude"), \
                mock.patch.object(llm, "_run_cli", side_effect=run), mock.patch.object(llm, "_count_cli"):
            os.environ.pop("CLAUDE_CODE_MAX_OUTPUT_TOKENS", None)
            self.assertEqual(llm._research("s", "p", "claude_code", ""), ("ok", True))
        self.assertGreaterEqual(int(seen["cap"]), 32000)


if __name__ == "__main__":
    unittest.main()
