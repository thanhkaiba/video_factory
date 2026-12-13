"""The Claude Code CLI's answer cap never drops below CLI_MIN_OUT, whatever a call asks for (a 4000 cap made Tập 6's
outline fail in a freshly started app)."""
import os

from app import llm


def test_cap_has_a_floor():
    os.environ.pop("CLAUDE_CODE_MAX_OUTPUT_TOKENS", None)
    old = llm._exe
    llm._exe = lambda name: None   # stop before running anything
    try:
        try:
            llm._ask_claude_code("s", "p", {}, "", [], max_tokens=4000)
        except llm.LLMError:
            pass
        assert int(os.environ["CLAUDE_CODE_MAX_OUTPUT_TOKENS"]) >= llm.CLI_MIN_OUT
    finally:
        llm._exe = old


if __name__ == "__main__":
    test_cap_has_a_floor(); print("ok")
