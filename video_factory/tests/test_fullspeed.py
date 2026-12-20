"""Programs the app starts are taken out of Windows' efficiency mode (app/fullspeed.py)."""
import subprocess
import sys

import pytest

from app import fullspeed


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_a_started_program_is_opted_out():
    fullspeed.install()
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(1)"])
    try:
        assert p.pid in fullspeed._done
    finally:
        p.wait()


def test_elsewhere_nothing_happens(monkeypatch):
    monkeypatch.setattr(fullspeed.sys, "platform", "linux")
    assert fullspeed.opt_out(0) is False and fullspeed.opt_out_pid(1) is False
