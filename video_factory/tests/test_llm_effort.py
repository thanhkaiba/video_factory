"""A stored Claude choice "<model>@<effort>": the model goes to --model, the effort to --effort (2026-12-14: subtitle
translation on claude-sonnet-5-5@high)."""
import json
import types

from app import llm


def test_effort_split():
    assert llm._effort("claude-sonnet-5-5@high") == ("claude-sonnet-5-5", "high")
    assert llm._effort("claude-opus-5-5") == ("claude-opus-5-5", "")
    assert llm._effort("claude-opus-5-5@turbo") == ("claude-opus-5-5", "")
    assert llm._effort("") == ("", "")


def test_claude_code_gets_model_and_effort(monkeypatch):
    seen = {}

    def run(cmd, prompt, work, who):
        seen["cmd"] = cmd
        return types.SimpleNamespace(stdout=json.dumps({"structured_output": {"ok": 1}, "result": "{\"ok\": 1}"}), stderr="", returncode=0)

    monkeypatch.setattr(llm, "_exe", lambda name: "C:/claude.exe")
    monkeypatch.setattr(llm, "_run_cli", run)
    try:
        llm._ask_claude_code("sys", "hi", {"type": "object"}, "claude-sonnet-5-5@high", [])
    except Exception:  # noqa: BLE001 - only the command line matters here
        pass
    cmd = seen["cmd"]
    assert cmd[cmd.index("--model") + 1] == "claude-sonnet-5-5"
    assert cmd[cmd.index("--effort") + 1] == "high"


def test_no_effort_flag_without_one(monkeypatch):
    seen = {}
    monkeypatch.setattr(llm, "_exe", lambda name: "C:/claude.exe")
    monkeypatch.setattr(llm, "_run_cli", lambda cmd, *a: seen.setdefault("cmd", cmd) and types.SimpleNamespace(stdout="{}", stderr="", returncode=0))
    try:
        llm._ask_claude_code("sys", "hi", {"type": "object"}, "claude-opus-5-5", [])
    except Exception:  # noqa: BLE001
        pass
    assert "--effort" not in seen["cmd"] and seen["cmd"][seen["cmd"].index("--model") + 1] == "claude-opus-5-5"


def test_queue_wait_uses_each_channels_own_pace():
    from app import jobs

    vids = [{"channel_id": 56, "status": "published", "meta": {"cost": {"work_sec": w}}} for w in (330, 430, 600)]
    vids += [{"channel_id": 9, "status": "review", "meta": {"cost": {"work_sec": 40000}}}]   # one story video: too few
    vids += [{"channel_id": 56, "status": "failed", "meta": {"cost": {"work_sec": 99999}}}]
    assert jobs.typical_seconds(vids) == {56: 430}
