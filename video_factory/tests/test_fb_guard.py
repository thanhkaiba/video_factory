"""Facebook guard: limits per Page and per login, a brake when Facebook says the account is blocked, a log.
2026-12-15 the owner's account was suspended after a burst of automated actions."""
import os
import tempfile

os.environ.setdefault("VF_DATA_DIR", tempfile.mkdtemp(prefix="vf_fbguard_"))

import pytest  # noqa: E402

from app.pipeline import facebook, fb_guard  # noqa: E402


@pytest.fixture()
def g(tmp_path, monkeypatch):
    clock = {"t": 1_800_000_000.0}
    monkeypatch.setattr(fb_guard, "_file", lambda: tmp_path / "facebook_guard.json")
    monkeypatch.setattr(fb_guard, "_now", lambda: clock["t"])
    monkeypatch.setattr(fb_guard, "_sleep", lambda s: clock.__setitem__("t", clock["t"] + s))
    monkeypatch.setattr(fb_guard, "active", lambda: True)
    monkeypatch.setattr(fb_guard, "limits", lambda: {k: dict(v) for k, v in fb_guard.LIMITS.items()})
    return clock


def test_publishes_are_spaced_then_capped_per_page(g):
    start = g["t"]
    for _ in range(4):
        fb_guard.acquire(7, "publish", "video")
    assert g["t"] - start >= 3 * 600          # each waited out the gap between two publishes
    with pytest.raises(fb_guard.Refused) as e:
        fb_guard.acquire(7, "publish", "video")  # a fifth on the same Page today: refused, not waited for a day
    assert e.value.until > g["t"] + 3600
    g["t"] += 700
    fb_guard.acquire(8, "publish", "video")      # another Page still may
    log = fb_guard.status()["log"]
    assert log[0]["ok"] is False or log[1]["ok"] is False


def test_blocked_account_stops_everything_until_cleared(g):
    fb_guard.result(None, "read", "GET me/accounts", False,
                    "Đăng nhập Facebook đã hết hạn (You cannot access the app till you log in to www.facebook.com and follow the instructions given.)", 190, 0)
    assert fb_guard.status()["stop"]
    for kind in ("read", "engage", "publish"):
        with pytest.raises(fb_guard.Refused):
            fb_guard.acquire(3, kind, "x")
    g["t"] += 30 * 86400                          # time alone does not lift it
    with pytest.raises(fb_guard.Refused):
        fb_guard.check(3)
    fb_guard.clear("test")
    fb_guard.acquire(3, "read", "GET x")


def test_one_inaccessible_page_stops_only_that_page(g):
    fb_guard.result(5, "read", "GET me", False, "This Page access token belongs to a Page that is not accessible.", 190)
    with pytest.raises(fb_guard.Refused):
        fb_guard.acquire(5, "read", "GET x")
    fb_guard.acquire(6, "read", "GET x")


def test_rate_limit_answer_and_usage_headers_pause(g):
    fb_guard.result(1, "engage", "POST c/comments", False, "too many calls", 4)
    p = fb_guard.status()["pause"]
    assert p and p["until"] == g["t"] + fb_guard.PAUSE_RATE
    g["t"] = p["until"] + 1
    fb_guard.acquire(1, "engage", "x")
    assert fb_guard.usage_of({"X-App-Usage": '{"call_count": 85, "total_time": 10, "total_cputime": 3}'}) == 85
    assert fb_guard.usage_of({"X-Business-Use-Case-Usage": '{"1": [{"type": "pages", "call_count": 20, "total_time": 91}]}'}) == 91
    fb_guard.result(1, "read", "GET x", True, usage=91)
    assert fb_guard.status()["pause"]


def test_call_goes_through_the_guard(g, monkeypatch):
    sent = []

    def send(method, path, params, token, files, video, timeout):
        sent.append(path)
        if path == "boom":
            raise facebook.FacebookError("Facebook tạm chặn hành động này (blocked).", 368)
        return {"ok": 1}, {}

    monkeypatch.setattr(facebook, "_send", send)
    assert facebook.call("POST", "c1/comments", {"message": "hi"}, "T", kind="engage", cid=2) == {"ok": 1}
    assert fb_guard.status()["log"][0]["kind"] == "engage"
    with pytest.raises(facebook.FacebookError):
        facebook.call("POST", "boom", {}, "T", cid=2)
    with pytest.raises(facebook.FacebookError) as e:
        facebook.call("GET", "me", {}, "T", cid=2)   # stopped: never reaches Facebook
    assert e.value.code == -1 and sent == ["c1/comments", "boom"]


def test_reads_are_not_logged(g):
    fb_guard.acquire(1, "read", "GET a")
    fb_guard.result(1, "read", "GET a", True)
    assert fb_guard.status()["log"] == []
