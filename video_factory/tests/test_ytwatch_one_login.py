"""A channel whose YouTube login is gone must not stop the other channels' numbers."""
import pytest

from app import db, jobs, ytprofile, ytwatch


def test_a_lost_login_on_one_channel_lets_the_others_be_read(monkeypatch):
    monkeypatch.setattr(db, "list_channels", lambda: [{"id": 1, "name": "A", "yt_connected": True}, {"id": 2, "name": "B", "yt_connected": True}])
    read = []

    def stats(cid):
        if cid == 1:
            raise RuntimeError("Không làm mới được đăng nhập YouTube, hãy kết nối lại kênh (invalid_grant)")
        read.append(cid)

    monkeypatch.setattr(ytprofile, "refresh", lambda cid: None)
    monkeypatch.setattr(jobs, "refresh_stats", stats)
    said = []
    assert ytwatch.read_all(said.append) == 1 and read == [2] and "đăng nhập" in said[0]


def test_a_quota_error_still_stops_the_pass(monkeypatch):
    monkeypatch.setattr(db, "list_channels", lambda: [{"id": 1, "name": "A", "yt_connected": True}])
    monkeypatch.setattr(ytprofile, "refresh", lambda cid: (_ for _ in ()).throw(RuntimeError("quotaExceeded")))
    with pytest.raises(RuntimeError):
        ytwatch.read_all(print)
