"""Tests for multi-hour peer GPU borrowing, remote ComfyUI Prompt Studio, and multi-platform channel branding."""
from __future__ import annotations

import io
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from app import config, db, peer_studio, peers
from app.pipeline import images


def _sample_png_bytes(color=(40, 120, 210), size=(64, 64)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


class MultiHourLeaseAndStudioTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.tmp = Path(self.td.name)
        self.p_data = mock.patch.object(config, "DATA", self.tmp)
        self.p_data.start()
        db.init()
        peers._lease.update(who="", until=0.0, at=0.0, manual=False)
        peers._mine.clear()

    def tearDown(self):
        peers._lease.update(who="", until=0.0, at=0.0, manual=False)
        peers._mine.clear()
        self.p_data.stop()
        self.td.cleanup()

    def test_manual_multi_hour_lease_on_lender_and_early_release(self):
        vals = {"lend_gpu": True, "gpu_rent": False}
        with mock.patch.object(config, "get", side_effect=lambda k: vals.get(k, config.DEFAULTS.get(k))), \
                mock.patch.object(config, "rented", return_value=False), \
                mock.patch.object(peers, "_busy", return_value=0), \
                mock.patch.object(peers, "_own_waiting", return_value=False), \
                mock.patch.object(peers, "_drawing_for_others", return_value=False), \
                mock.patch.object(peers, "_comfy_up"):
            # Manual 4-hour borrow grants ~4 hours and survives 10-minute idle pauses between prompts
            got = peers.grant("JUMP-WINDOWS", 240, manual=True)
            self.assertTrue(got["manual"])
            self.assertGreater(got["until"] - time.time(), 4 * 3600 - 30)
            peers._lease["at"] = time.time() - 300   # between two renewals (every 4 minutes): still lent
            self.assertEqual(peers.lent(), "JUMP-WINDOWS")

            # Another machine cannot steal or release it
            with self.assertRaises(ValueError):
                peers.release_lender("OTHER-PC")

            # Borrower returns early -> free immediately
            peers.release_lender("JUMP-WINDOWS")
            self.assertEqual(peers.lent(), "")

    def test_a_manual_lease_ends_without_renewals_and_yields_to_own_video_after_an_hour(self):
        vals = {"lend_gpu": True, "gpu_rent": False}
        waiting = {"v": False}
        with mock.patch.object(config, "get", side_effect=lambda k: vals.get(k, config.DEFAULTS.get(k))), \
                mock.patch.object(config, "rented", return_value=False), \
                mock.patch.object(peers, "_busy", return_value=0), \
                mock.patch.object(peers, "_own_waiting", side_effect=lambda: waiting["v"]), \
                mock.patch.object(peers, "_drawing_for_others", return_value=False), \
                mock.patch.object(peers, "_jobs_for_others", return_value=False), \
                mock.patch.object(peers, "_comfy_up"):
            peers.grant("JUMP-WINDOWS", 600, manual=True)
            peers._lease["at"] = time.time() - peers.MANUAL_IDLE_END - 5   # the borrower's app gone: no renewal
            self.assertEqual(peers.lent(), "")
            peers.grant("JUMP-WINDOWS", 600, manual=True)
            peers.grant("JUMP-WINDOWS", 600, manual=True)   # a renewal keeps when it began
            peers._lease["since"] = time.time() - peers.LEASE_MAX - 5
            self.assertEqual(peers.lent(), "JUMP-WINDOWS")   # past the hour, nothing of its own waiting: still lent
            waiting["v"] = True
            self.assertEqual(peers.lent(), "")               # its own video waits: it comes first

    def test_a_peer_not_borrowed_is_never_drawn_on(self):
        with mock.patch.object(peer_studio, "list_leases", return_value=[]), \
                mock.patch.object(peer_studio, "_find_peer", return_value={"name": "BUSY-PC", "comfy_url": "http://x:8188"}):
            with self.assertRaises(ValueError):
                peer_studio.start_peer_draw({"peer": "BUSY-PC", "prompt": "a cat"})

    def test_a_channel_admin_cannot_brand_another_channel_nor_borrow_machines(self):
        from app import accounts

        admin = {"role": "admin", "channels": [5]}
        self.assertTrue(accounts.allowed(admin, "POST", "/api/studio/channels/5/platforms/youtube/art/upload", lambda v: None))
        self.assertFalse(accounts.allowed(admin, "POST", "/api/studio/channels/6/platforms/youtube/art/upload", lambda v: None))
        self.assertFalse(accounts.allowed(admin, "POST", "/api/studio/peers/borrow", lambda v: None))

    def test_borrow_peer_and_remote_draw_roundtrip(self):
        fake_peer = {
            "name": "DESKTOP-P2R8703",
            "host": "desktop-p2r8703",
            "url": "https://desktop-p2r8703.ts.net:8765",
            "ip": "100.98.156.11",
            "version": "8584f7d",
            "lend": True,
            "free": True,
            "why": "",
            "lent_to": "",
            "comfy_up": True,
            "gpu": "RTX 4090 Laptop",
            "comfy_url": "http://100.98.156.11:8188",
        }
        png = _sample_png_bytes((220, 140, 50), (128, 72))

        with mock.patch.object(peers, "scan", return_value=[fake_peer]), \
                mock.patch.object(peers, "card_name", return_value="JUMP-WINDOWS"), \
                mock.patch.object(peers, "_post", return_value={"until": time.time() + 3600}) as post_mock:
            lease = peer_studio.borrow_peer(fake_peer["url"], hours=4.0)
            self.assertEqual(lease["name"], "DESKTOP-P2R8703")
            self.assertGreater(lease["remaining_sec"], 3 * 3600)
            self.assertEqual(len(peer_studio.list_leases()), 1)
            self.assertTrue(post_mock.called)

            # Queue 1 remote draw onto the borrowed machine's ComfyUI
            captured_base = []

            def fake_comfy_run(wf, kind="images", timeout=1800):
                captured_base.append(getattr(images._tls, "base", None))
                return png

            with mock.patch.object(peer_studio.http, "alive", return_value=True), \
                    mock.patch.object(images, "_comfy_run", side_effect=fake_comfy_run):
                started = peer_studio.start_peer_draw({
                    "peer_url": fake_peer["url"],
                    "workflow": "z_image_turbo_fp8.json",
                    "style": "cinematic",
                    "aspect": "16:9",
                    "prompt": "cánh đồng lúa chín vàng lúc hoàng hôn",
                    "count": 1,
                })
                did = started["ids"][0]
                for _ in range(40):
                    rows = peer_studio.list_peer_draws()
                    cur = next((r for r in rows if r["id"] == did), None)
                    if cur and cur["status"] != "running":
                        break
                    time.sleep(0.05)

            self.assertEqual(captured_base, ["http://100.98.156.11:8188"])
            img_path = peer_studio.draw_image_path(did)
            self.assertIsNotNone(img_path)
            self.assertTrue(img_path.is_file())

            # Return borrowed machine
            peer_studio.return_peer(fake_peer["url"])
            self.assertEqual(peer_studio.list_leases(), [])


class MultiPlatformBrandingTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.tmp = Path(self.td.name)
        self.p_data = mock.patch.object(config, "DATA", self.tmp)
        self.p_data.start()
        db.init()
        self.cid = db.save_channel(None, "Rơm Vàng", {
            "language": "vi",
            "content_type": "story",
            "niche": "Truyện quê hương Việt Nam ấm áp",
            "style_prompt": "warm Vietnamese countryside illustration",
        })

    def tearDown(self):
        self.p_data.stop()
        self.td.cleanup()

    def test_ai_suggest_and_platform_cover_avatar_saving(self):
        with mock.patch.object(peer_studio.llm, "ask_as", side_effect=RuntimeError("offline fallback")):
            sug = peer_studio.ai_suggest_platform(self.cid, "youtube", "YouTube")
        self.assertTrue(sug["suggested_handle"])
        self.assertTrue(sug["avatar_prompt"])
        self.assertTrue(sug["cover_prompt"])
        self.assertTrue(sug["strategy_tip"])

        # Persisted in channel config
        ch = db.get_channel(self.cid)
        self.assertEqual(ch["config"]["platforms"]["youtube"]["suggest"]["cover_prompt"], sug["cover_prompt"])

        # Save cover with safe-band typography overlay across all platforms
        raw = _sample_png_bytes((30, 60, 110), (320, 180))
        res = peer_studio.save_platform_art_bytes(
            cid=self.cid,
            pid="youtube",
            kind="cover",
            raw_bytes=raw,
            apply_all=True,
            overlay_title="Rơm Vàng",
            overlay_tagline="Chuyện làng quê Việt",
        )
        self.assertTrue(res["ok"])
        for pid, spec in peer_studio.PLATFORM_BRAND_SPECS.items():
            f = self.tmp / "brand" / str(self.cid) / f"{pid}_cover.jpg"
            self.assertTrue(f.is_file(), f"Missing cover for {pid}")
            with Image.open(f) as im:
                self.assertEqual(im.size, spec["cover_out"])

        info = peer_studio.platform_art_info(self.cid, "instagram")
        self.assertTrue(info["own_cover"])
        self.assertIn("instagram_cover.jpg", info["cover_url"])

    def test_studio_api_preserves_suggest_when_saving_platforms(self):
        import sys
        import types

        # Provide lightweight stub if fastapi isn't in global Python so studio_api routes can be exercised directly
        added_stub = False
        if "fastapi" not in sys.modules:
            fa = types.ModuleType("fastapi")

            class _Router:
                def get(self, *_a, **_kw):
                    return lambda fn: fn

                def post(self, *_a, **_kw):
                    return lambda fn: fn

                def delete(self, *_a, **_kw):
                    return lambda fn: fn

            class _HTTPException(Exception):
                def __init__(self, status_code: int, detail: str = ""):
                    super().__init__(detail)
                    self.status_code = status_code
                    self.detail = detail

            fa.APIRouter = _Router
            fa.File = lambda default=None: default
            fa.Form = lambda default=None: default
            fa.HTTPException = _HTTPException
            fa.Request = object
            fa.UploadFile = object
            sys.modules["fastapi"] = fa
            added_stub = True

        try:
            from app import studio_api

            with mock.patch.object(peer_studio.llm, "ask_as", side_effect=RuntimeError("offline")):
                sug_res = studio_api.studio_platform_suggest(self.cid, "instagram")
            self.assertTrue(sug_res["ok"])

            # Save handle/url/mode via save_channel_platforms -> `suggest` must remain intact
            saved = studio_api.save_channel_platforms(self.cid, {
                "platforms": {
                    "instagram": {
                        "enabled": True,
                        "handle": "@romvang.reels",
                        "url": "https://instagram.com/romvang.reels",
                        "mode": "reels",
                    }
                }
            })
            ig = next(p for p in saved["platforms"] if p["id"] == "instagram")
            self.assertEqual(ig["handle"], "@romvang.reels")
            self.assertIsNotNone(ig["suggest"])
            self.assertEqual(ig["suggest"]["suggested_handle"], sug_res["suggest"]["suggested_handle"])

            cat = studio_api.studio_peer_catalog()
            self.assertTrue(len(cat["workflows"]) >= 1)
            self.assertTrue(len(cat["styles"]) >= 5)
            self.assertTrue(len(cat["aspects"]) >= 4)
        finally:
            if added_stub:
                sys.modules.pop("fastapi", None)


if __name__ == "__main__":
    unittest.main()
