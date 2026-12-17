"""The channel's pictures and files to download, and the open-folder button only from the machine itself (2026-12-16)."""
from fastapi.testclient import TestClient

from app import config, db, main


def test_assets_listed_and_served(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path)
    db.init()
    cid = db.save_channel(None, "Kênh ảnh", {})
    (tmp_path / "channels" / str(cid) / "outro").mkdir(parents=True)
    (tmp_path / "brand" / str(cid)).mkdir(parents=True)
    for rel in ("channels/%d/watermark.png", "channels/%d/watermark.old.png", "brand/%d/fb_cover.png",
                "channels/%d/outro/outro.mp4", "channels/%d/outro/upload.png"):
        (tmp_path / (rel % cid)).write_bytes(b"x")
    names = {(a["area"], a["name"]) for a in main._assets(cid)}
    assert names == {("ch", "watermark.png"), ("brand", "fb_cover.png"), ("outro", "outro.mp4")}
    c = TestClient(main.app, base_url="http://127.0.0.1")
    r = c.get(f"/api/channels/{cid}/asset/brand/fb_cover.png?dl=1")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    assert c.get(f"/api/channels/{cid}/asset/ch/watermark.old.png").status_code == 404
    assert c.get(f"/api/channels/{cid}/asset/ch/..%2F..%2Fsettings.json").status_code == 404


def test_open_folder_refused_through_a_proxy():
    class R:
        def __init__(self, host, headers):
            self.client, self.headers = type("C", (), {"host": host})(), headers
    assert main._is_local(R("127.0.0.1", {}))
    assert not main._is_local(R("127.0.0.1", {"x-forwarded-for": "100.1.2.3"}))
    assert not main._is_local(R("127.0.0.1", {"tailscale-user-login": "a@b"}))
    assert not main._is_local(R("100.1.2.3", {}))
