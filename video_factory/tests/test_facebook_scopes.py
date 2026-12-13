"""The Facebook login asks for ads permissions only on a channel that boosts: a Meta app made for the Page use case has
none, and asking for them fails the whole login ("Invalid Scopes")."""
import os
import tempfile

os.environ["VF_DATA_DIR"] = tempfile.mkdtemp(prefix="vf_fbscopes_")

from app import db  # noqa: E402
from app.pipeline import facebook  # noqa: E402


def test_ads_scopes_only_when_boosting():
    db.init()
    plain = db.save_channel(None, "Page only", {"fb_ad_account": "", "fb_boost": "off"})
    boost = db.save_channel(None, "Boosts", {"fb_ad_account": "act_123", "fb_boost": "auto"})
    assert facebook.scopes_for(plain) == facebook.PAGE_SCOPES
    assert set(facebook.ADS_SCOPES) <= set(facebook.scopes_for(boost))
    assert "pages_manage_posts" in facebook.scopes_for(plain)


def test_reel_three_steps():
    """A Reel goes start -> the whole file to the upload address with the Page token -> finish PUBLISHED with its words."""
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from pathlib import Path

    from app import config

    seen = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n)
            seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}, body))
            if self.path.startswith("/up/"):
                out = {"success": True}
            elif b"upload_phase=start" in body:
                out = {"video_id": "777", "upload_url": f"http://127.0.0.1:{srv.server_port}/up/777"}
            else:
                out = {"success": True}
            raw = json.dumps(out).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(raw)))
            self.end_headers(); self.wfile.write(raw)

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        config.save_settings({"fb_graph_url": f"http://127.0.0.1:{srv.server_port}"})
        db.init()
        cid = db.save_channel(None, "Reels", {})
        facebook._store(cid, {"page_id": "55", "page_name": "P", "token": "PAGETOKEN"})
        f = Path(os.environ["VF_DATA_DIR"]) / "r.mp4"
        f.write_bytes(b"x" * 1000)
        r = facebook.upload_reel(cid, f, "Tiêu đề #Shorts", log=lambda m: None)
        assert r["video_id"] == "777"
        paths = [s[0] for s in seen]
        assert paths[0] == "/55/video_reels" and paths[1] == "/up/777" and paths[2] == "/55/video_reels"
        up = seen[1]
        assert up[1].get("authorization") == "OAuth PAGETOKEN" and up[1].get("file_size") == "1000" and len(up[2]) == 1000
        assert b"video_state=PUBLISHED" in seen[2][2] and b"video_id=777" in seen[2][2]
    finally:
        srv.shutdown()
        config.save_settings({"fb_graph_url": ""})


def test_pages_from_granular_scopes():
    """me/accounts empty (Login for Business, a Page in a business portfolio): the Pages come from debug_token's
    granular scopes and each one's token from its id."""
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from app import config

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path.startswith("/me/accounts"):
                out = {"data": []}
            elif self.path.startswith("/debug_token"):
                out = {"data": {"granular_scopes": [{"scope": "pages_show_list", "target_ids": ["548"]},
                                                     {"scope": "pages_manage_posts", "target_ids": ["548"]}, {"scope": "public_profile"}]}}
            elif self.path.startswith("/548"):
                out = {"id": "548", "name": "Rơm Vàng", "access_token": "PT"}
            else:
                out = {}
            raw = json.dumps(out).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(raw)))
            self.end_headers(); self.wfile.write(raw)

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        config.save_settings({"fb_graph_url": f"http://127.0.0.1:{srv.server_port}", "fb_app_id": "1", "fb_app_secret": "s"})
        assert facebook._pages("UT") == [{"id": "548", "name": "Rơm Vàng", "token": "PT"}]
    finally:
        srv.shutdown()
        config.save_settings({"fb_graph_url": "", "fb_app_id": "", "fb_app_secret": ""})


if __name__ == "__main__":
    test_pages_from_granular_scopes()
    print("PASS test_pages_from_granular_scopes")
    test_ads_scopes_only_when_boosting()
    print("PASS test_ads_scopes_only_when_boosting")
    test_reel_three_steps()
    print("PASS test_reel_three_steps")
