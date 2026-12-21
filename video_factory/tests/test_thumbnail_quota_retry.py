"""A thumbnail YouTube refused for its quota is set again later, and the owner is not told to verify the channel
(#142, 2026-12-21: its video kept YouTube's own frame while the same channel had set #137's)."""
from app.pipeline import youtube


class _E(Exception):
    def __init__(self, msg):
        super().__init__(msg)
        self.content = ('{"error": {"message": "%s"}}' % msg).encode()


def test_quota_is_told_apart_from_a_refusal():
    assert youtube.quota_hit(_E("The request cannot be completed because you have exceeded your quota."))
    assert youtube.quota_hit(_E("HttpError 429 too many thumbnails"))
    assert not youtube.quota_hit(_E("The authenticated user doesn't have permissions to upload and set custom video thumbnails."))


def test_the_thumbnail_is_set_again_until_the_quota_lets_it(monkeypatch):
    calls = []

    def fake_set(cid, vid, thumb):
        calls.append(vid)
        if len(calls) < 3:
            raise _E("quotaExceeded")
    monkeypatch.setattr(youtube, "set_thumbnail", fake_set)
    done = []
    import threading
    started = []
    real = threading.Thread

    class T(real):
        def start(self):
            started.append(self)
            self.run()
    monkeypatch.setattr(threading, "Thread", T)
    youtube.retry_thumbnail(1, "abc", None, log=done.append, tries=5, wait=0)
    assert calls == ["abc"] * 3 and done and "lần thử lại" in done[-1]
