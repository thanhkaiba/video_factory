"""The channel's AI and the fallback both out of quota: the error names both, and the queue wakes when the first of
them is back (4090, 2026-12-15: it said only "Claude Code is out", while the channel's Codex had run out first)."""
import time

import pytest

from app import config, llm


def test_both_out_names_both_and_wakes_at_the_first(monkeypatch):
    now = time.time()
    monkeypatch.setattr(llm, "_out", {})
    monkeypatch.setattr(llm, "_out_sig", {})
    monkeypatch.setattr(llm, "_sig", lambda p: "")
    monkeypatch.setattr(llm, "signin_changed", lambda: False)
    monkeypatch.setattr(llm, "fallback_target", lambda: ("claude_code", "claude-opus-5-5"))

    def call(provider, model):
        raise llm.QuotaError("x đã hết hạn mức sử dụng.", now + (1800 if provider == "codex" else 3600))

    with pytest.raises(llm.QuotaError) as e:
        llm._with_fallback("codex", "gpt", call)
    assert "Codex" in str(e.value) and "Claude Code" in str(e.value)
    assert abs(e.value.retry_at - (now + 1800)) < 2


def test_the_fallback_answers_when_only_the_channel_ai_is_out(monkeypatch):
    monkeypatch.setattr(llm, "_out", {})
    monkeypatch.setattr(llm, "_out_sig", {})
    monkeypatch.setattr(llm, "_sig", lambda p: "")
    monkeypatch.setattr(llm, "signin_changed", lambda: False)
    monkeypatch.setattr(llm, "fallback_target", lambda: ("claude_code", ""))

    def call(provider, model):
        if provider == "codex":
            raise llm.QuotaError("out", time.time() + 600)
        return {"ok": provider}

    assert llm._with_fallback("codex", "gpt", call) == {"ok": "claude_code"}
