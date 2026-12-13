"""A sign-in's return page (Facebook, Google) is reached without the app's cookie: it lands on localhost while the
owner may use 127.0.0.1, another site to the browser. Every other API still asks for the app's sign-in."""
import os
import tempfile

os.environ["VF_DATA_DIR"] = tempfile.mkdtemp(prefix="vf_oauth_")

from fastapi.testclient import TestClient  # noqa: E402

from app import accounts, main  # noqa: E402


def test_return_pages_need_no_cookie():
    was = accounts.enabled
    accounts.enabled = lambda: True
    try:
        c = TestClient(main.app, base_url="http://localhost:8765")
        h = {"sec-fetch-mode": "navigate"}
        r = c.get("/api/facebook/callback?state=x&code=y", headers=h)
        assert r.status_code == 200 and "Cần đăng nhập" not in r.text, r.text[:200]
        assert "Kết nối thất bại" in r.text, "an unknown state is still refused by the page itself"
        assert c.get("/api/channels", headers=h).status_code == 401
    finally:
        accounts.enabled = was


if __name__ == "__main__":
    test_return_pages_need_no_cookie()
    print("PASS test_return_pages_need_no_cookie")
