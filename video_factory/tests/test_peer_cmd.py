"""The "cmd" peer job: a command run in its own folder on a machine that takes commands."""
import time
from pathlib import Path

import pytest

from app import config, peerjob


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path / "data")
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(config, "get", lambda k, d=None: True if k == "peer_commands" else d)
    return peerjob.Store()


def _wait(st, jid):
    for _ in range(300):
        v = st.view(jid)
        if v["status"] in ("done", "error"):
            return v
        time.sleep(0.1)
    raise AssertionError("never ended")


def test_runs_python_in_its_folder_and_fetches(store, tmp_path):
    j = store.submit("cmd", {"shell": "python", "folder": "pltest", "fetch": ["out/r.json"],
                             "script": "import os\nos.makedirs('out', exist_ok=True)\nopen('out/r.json','w').write('{}')\nprint('xin chào', os.getcwd())"}, "me")
    v = _wait(store, j["id"])
    assert v["status"] == "done", v
    assert v["result"]["code"] == 0
    assert any("xin chào" in line for line in v["result"]["tail"])
    assert (tmp_path / "tools" / "peercmd" / "pltest" / "out" / "r.json").exists()
    assert "out__r.json" in v["files"] and "log.txt" in v["files"]


def test_exit_code_is_reported(store):
    v = _wait(store, store.submit("cmd", {"shell": "python", "script": "import sys; sys.exit(3)"}, "me")["id"])
    assert v["status"] == "done" and v["result"]["code"] == 3


@pytest.mark.parametrize("bad", [{"shell": "bash", "script": "ls"}, {"script": ""}, {"script": "x", "folder": "../up"},
                                 {"script": "x", "fetch": ["../secret"]}, {"script": "x", "fetch": ["C:/Windows/x"]}])
def test_bad_requests(store, bad):
    with pytest.raises(peerjob.JobError):
        store.submit("cmd", bad, "me")


def test_refused_when_commands_off(store, monkeypatch):
    monkeypatch.setattr(config, "get", lambda k, d=None: d)
    with pytest.raises(peerjob.Refused):
        store.submit("cmd", {"script": "echo hi"}, "me")


def test_a_command_does_not_wait_behind_a_long_job(tmp_path, monkeypatch):
    import threading

    monkeypatch.setattr(config, "DATA", tmp_path / "data")
    (tmp_path / "data").mkdir(exist_ok=True)
    monkeypatch.setattr(config, "get", lambda k, d=None: True if k == "peer_commands" else d)
    release = threading.Event()

    def slow(spec, work, out, progress):
        release.wait(20)
        return {}

    st = peerjob.Store({**peerjob.RUNNERS, "music": slow})
    real = peerjob.plan
    monkeypatch.setattr(peerjob, "plan", lambda kind, spec: 1 if kind == "music" else real(kind, spec))
    long = st.submit("music", {"seconds": 5}, "me")
    v = _wait(st, st.submit("cmd", {"shell": "python", "script": "print('ok')"}, "me")["id"])
    assert v["status"] == "done" and st.view(long["id"])["status"] in ("queued", "running")
    release.set()
    assert _wait(st, long["id"])["status"] == "done"
