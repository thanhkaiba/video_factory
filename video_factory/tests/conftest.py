"""Every test writes its settings to a file of its own, never to the machine's real data/settings.json.

Tests are run with VF_DATA_DIR pointing at the real data folder (the Flow and staging tests read the real storyboards).
Two modules saved settings there: test_lan_clips left the 1660 with no picture helpers and the rented GPU switched off
(2026-12-12), and test_gpu_rent's own guard (VF_DATA_DIR set at its import) is too late once another test imported the
app first. A test that saves a setting sees it; the machine never does.
"""
import pytest

from app import config


@pytest.fixture(autouse=True)
def _own_settings_file(tmp_path, monkeypatch):
    # from the defaults: what a test sees never depends on how this machine is set up
    monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "settings.json")
    yield
