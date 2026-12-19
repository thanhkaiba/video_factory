"""The machine is held awake while the app is away for an update."""
import subprocess
import time

import pytest

from app import config, updater


def test_hold_awake_runs_powershell_that_holds(monkeypatch):
    if not config.IS_WINDOWS:
        pytest.skip("Windows only")
    p = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", updater.AWAKE_PS.format(s=1)],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0, err


def test_swapper_starts_the_hold(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(config, "DATA", tmp_path)
    (tmp_path / "update").mkdir()
    monkeypatch.setattr(updater.subprocess, "Popen", lambda argv, **k: calls.append(argv))
    monkeypatch.setattr(config, "IS_WINDOWS", True)
    updater._spawn_swapper(tmp_path / "new", "t")
    assert any(a[0] == "powershell" and "SetThreadExecutionState" in a[-1] for a in calls)
