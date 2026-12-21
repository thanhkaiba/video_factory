"""Tests for Studio v2 backend APIs, Pro Studio shell, Opportunity Ranking, Smart Source Recommender, and Chrome Extension bridge."""
from __future__ import annotations

import base64
import io
import json
import pathlib
import py_compile
import shutil
import sys
import types
import unittest

from PIL import Image

from tests.isolate import data as isolated_data

ROOT = pathlib.Path(__file__).resolve().parents[1]

try:
    import fastapi  # noqa: F401
    from fastapi.testclient import TestClient
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False


def _run_coro(coro):
    """Drive a simple async coroutine without spawning a Windows socketpair event loop."""
    try:
        while True:
            coro.send(None)
    except StopIteration as exc:
        return exc.value


def _png_bytes(color=(40, 120, 220)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 36), color).save(buf, format="PNG")
    return buf.getvalue()


def _install_fastapi_stub_if_missing():
    """Allows importing and calling app.studio_api handlers directly in environments without fastapi installed."""
    if "fastapi" in sys.modules:
        return None
    mod = types.ModuleType("fastapi")

    class _HTTPException(Exception):
        def __init__(self, status_code: int, detail: str = ""):
            super().__init__(detail)
            self.status_code = status_code
            self.detail = detail

    class _APIRouter:
        def __init__(self):
            self.routes = []

        def _reg(self, method, path):
            def dec(fn):
                self.routes.append((method, path, fn))
                return fn
            return dec

        get = lambda self, p, **kw: self._reg("GET", p)
        post = lambda self, p, **kw: self._reg("POST", p)
        put = lambda self, p, **kw: self._reg("PUT", p)
        delete = lambda self, p, **kw: self._reg("DELETE", p)

    class _UploadFile:
        def __init__(self, filename: str, data: bytes):
            self.filename = filename
            self._data = data

        async def read(self) -> bytes:
            return self._data

    mod.APIRouter = _APIRouter
    mod.HTTPException = _HTTPException
    mod.UploadFile = _UploadFile
    mod.Request = object
    mod.File = lambda default=None: default
    mod.Form = lambda default=None: default
    sys.modules["fastapi"] = mod
    responses = types.ModuleType("fastapi.responses")
    responses.FileResponse = lambda p, **kw: {"file": str(p)}
    sys.modules["fastapi.responses"] = responses
    return ("fastapi", "fastapi.responses")


class TestStudioV2Logic(unittest.TestCase):
    """Direct handler & data tests that run in every Python environment (with or without FastAPI installed)."""

    def setUp(self):
        self._stubbed = None if HAS_FASTAPI else _install_fastapi_stub_if_missing()
        self.tmp = isolated_data("studio_v2_")
        from app import db, jobs, studio_api

        self.db = db
        self.jobs = jobs
        self.api = studio_api

    def tearDown(self):
        if self._stubbed:
            for name in self._stubbed:
                sys.modules.pop(name, None)
            sys.modules.pop("app.studio_api", None)

    def test_python_modules_compile_cleanly(self):
        for rel in ("app/db.py", "app/studio_api.py", "app/main.py"):
            py_compile.compile(str(ROOT / rel), doraise=True)

    def test_frontend_v2_and_legacy_files_present(self):
        idx = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn("/static/v2/studio.css", idx)
        self.assertIn("/static/v2/main.js", idx)
        self.assertIn("/legacy", idx)

        legacy = (ROOT / "app" / "static" / "index_legacy.html").read_text(encoding="utf-8")
        self.assertIn("/static/app.js", legacy)

        for rel in (
            "app/static/v2/studio.css",
            "app/static/v2/api.js",
            "app/static/v2/main.js",
            "app/static/v2/views/home.js",
            "app/static/v2/views/queue.js",
            "app/static/v2/views/channel.js",
            "app/static/v2/views/video.js",
            "app/static/v2/views/settings.js",
        ):
            self.assertTrue((ROOT / rel).is_file(), f"Missing Studio v2 asset: {rel}")

    def test_multi_platform_hub(self):
        cid = self.db.save_channel(None, "Global Economics", {
            "language": "ja",
            "content_type": "facts",
            "format": "long",
            "duration_min": 11,
            "explainer_graphics": True,
        })
        res = self.api.save_channel_platforms(cid, {
            "platforms": {
                "spotify": {"enabled": True, "handle": "@global-econ-pod", "url": "https://open.spotify.com/show/abc", "rss": "https://example.com/rss.xml"},
                "apple_music": {"enabled": True, "handle": "Global Econ", "url": "https://podcasts.apple.com/show/123"},
                "tiktok": {"enabled": True, "handle": "@globalecon_jp", "auto_short": True},
            }
        })
        plats = {p["id"]: p for p in res["platforms"]}
        self.assertTrue(plats["spotify"]["enabled"])
        self.assertTrue(plats["spotify"]["connected"])
        self.assertEqual(plats["spotify"]["handle"], "@global-econ-pod")
        self.assertTrue(plats["apple_music"]["connected"])
        self.assertTrue(plats["tiktok"]["connected"])

        fetched = {p["id"]: p for p in self.api.get_channel_platforms(cid)["platforms"]}
        self.assertEqual(fetched["spotify"]["url"], "https://open.spotify.com/show/abc")

    def test_opportunity_ranking_prefers_high_rpm_explainer(self):
        cid_de = self.db.save_channel(None, "Weltwirtschaft Karten", {
            "language": "de",
            "content_type": "facts",
            "format": "long",
            "duration_min": 12,
            "explainer_graphics": True,
            "niche": "European supply chains & energy maps",
            "topics": "Semiconductors\nRare Earths\nGas pipelines",
            "audience": "German professionals",
            "schedule_days": [0, 2, 4],
            "platforms": {"spotify": {"enabled": True, "handle": "@welt"}},
        })
        cid_vi = self.db.save_channel(None, "Short Clip VN", {
            "language": "vi",
            "content_type": "vietsub",
            "format": "short",
            "duration_min": 1,
        })
        items = self.api.studio_opportunities()["items"]
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["channel_id"], cid_de)
        self.assertGreater(items[0]["score"], items[1]["score"])
        self.assertIn(items[0]["tier"], ("S", "A"))
        self.assertIn("rpm", items[0]["parts"])
        self.assertEqual(items[1]["channel_id"], cid_vi)

    def test_smart_douyin_source_recommender_ranks_best_source(self):
        from app.pipeline import vietsub

        sources_txt = "\n".join([
            "# Kênh A (Hit mạnh)",
            "https://www.douyin.com/video/7000000000000000001",
            "https://www.douyin.com/video/7000000000000000002",
            "https://www.douyin.com/video/7000000000000000003",
            "",
            "# Kênh B (Đã cạn)",
            "https://www.douyin.com/video/7000000000000000010",
            "",
            "# Kênh C (Mới)",
            "https://www.douyin.com/video/7000000000000000020",
        ])
        cid = self.db.save_channel(None, "Review Phim Douyin", {
            "language": "vi",
            "content_type": "vietsub",
            "format": "long",
            "sources": sources_txt,
        })
        # Kênh A: 1 episode already published with 85,000 views, 2 remaining
        vid_a = self.db.create_video(cid, "Tập hit A1")
        self.db.update_video(
            vid_a,
            title="Tập hit A1",
            status="published",
            youtube_id="yt_hit_a1",
            meta={
                "source": {"key": vietsub._known_key("https://www.douyin.com/video/7000000000000000001"), "series": "Kênh A (Hit mạnh)"},
                "stats": {"viewCount": 85000, "likeCount": 4200, "commentCount": 310},
            },
        )
        # Kênh B: its only episode is already done (0 remaining)
        vid_b = self.db.create_video(cid, "Tập cũ B1")
        self.db.update_video(
            vid_b,
            title="Tập cũ B1",
            status="published",
            youtube_id="yt_old_b1",
            meta={
                "source": {"key": vietsub._known_key("https://www.douyin.com/video/7000000000000000010"), "series": "Kênh B (Đã cạn)"},
                "stats": {"viewCount": 500},
            },
        )

        data = self.api.recommend_sources(cid)
        recs = data["recommended"]
        self.assertGreaterEqual(len(recs), 1)
        self.assertEqual(recs[0]["name"], "Kênh A")
        self.assertEqual(recs[0]["note"], "Hit mạnh")
        self.assertEqual(recs[0]["remaining"], 2)
        self.assertNotEqual(recs[0]["name"], "Kênh B")
        self.assertEqual(data["remaining_links"], 3)

    def test_chrome_extension_bridge_prompts_and_uploads(self):
        from app import cast

        cid = self.db.save_channel(None, "AI Cinema", {"language": "en", "content_type": "story", "format": "long"})
        cast.save(cid, [{"name": "Detective Kai", "look": "35yo noir detective, trench coat, rain-slick hair"}])
        vid = self.db.create_video(cid, "Episode 1")
        self.db.update_video(vid, title="Episode 1")
        self.jobs.save_storyboard(vid, {
            "title": "Episode 1",
            "scenes": [
                {"narration": "A rainy neon alley.", "image_prompt": "cyberpunk alley, rain", "video_prompt": "slow push-in"},
                {"narration": "World trade map.", "image_prompt": "", "graphic": {"type": "route_map"}},
            ],
        })

        self.assertTrue(self.api.ext_ping()["ok"])
        ws = self.api.ext_workspace()
        self.assertEqual(len(ws["channels"]), 1)
        self.assertEqual(len(ws["videos"]), 1)

        items_res = self.api.ext_video_items(vid)
        self.assertEqual(len(items_res["scenes"]), 2)
        self.assertEqual(items_res["scenes"][0]["prompt"], "cyberpunk alley, rain")
        self.assertTrue(items_res["scenes"][1]["has_graphic"])
        self.assertEqual(len(items_res["clips"]), 1)
        self.assertEqual(items_res["clips"][0]["prompt"], "slow push-in")

        self.api.ext_update_prompt(vid, {
            "kind": "scene",
            "index": 0,
            "prompt": "cyberpunk alley, rain, dramatic rim lighting",
        })
        self.api.ext_update_prompt(vid, {
            "kind": "clip",
            "scene_index": 0,
            "prompt": "gentle handheld dolly forward",
        })
        sb = self.jobs.load_storyboard(vid)
        self.assertEqual(sb["scenes"][0]["image_prompt"], "cyberpunk alley, rain, dramatic rim lighting")
        self.assertEqual(sb["scenes"][0]["video_prompt"], "gentle handheld dolly forward")

        # Upload scene image via data_url (Chrome Extension style)
        b64 = base64.b64encode(_png_bytes()).decode("ascii")
        res_img = _run_coro(self.api.ext_upload_result(
            kind="scene",
            cid=cid,
            vid=vid,
            slug="",
            view="front",
            scene_index=0,
            clip_id="",
            data_url=f"data:image/png;base64,{b64}",
            file=None,
        ))
        self.assertTrue(res_img["ok"])
        _, img_path = self.jobs.scene_files(vid, 0)
        self.assertTrue(img_path.exists())

        # Upload character portrait via UploadFile-like object
        class _FakeFile:
            def __init__(self, filename, raw):
                self.filename = filename
                self._raw = raw
            async def read(self):
                return self._raw

        slug = cast.slug("Detective Kai")
        res_cast = _run_coro(self.api.ext_upload_result(
            kind="cast",
            cid=cid,
            vid=0,
            slug=slug,
            view="front",
            scene_index=-1,
            clip_id="",
            data_url="",
            file=_FakeFile("kai.png", _png_bytes((200, 80, 40))),
        ))
        self.assertTrue(res_cast["ok"])
        cast_res = self.api.ext_channel_cast(cid)
        self.assertTrue(any(c["slug"] == slug and c["views"].get("front") for c in cast_res["cast"]))

        # Upload video clip
        res_clip = _run_coro(self.api.ext_upload_result(
            kind="clip",
            cid=cid,
            vid=vid,
            slug="",
            view="front",
            scene_index=0,
            clip_id="",
            data_url="",
            file=_FakeFile("clip.mp4", b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom"),
        ))
        self.assertTrue(res_clip["ok"])
        self.assertTrue(self.jobs.clip_file(vid, 0).exists())

        # Save cast prompt directly on channel (works even when vid == 0)
        res_cp = self.api.ext_update_cast_prompt(cid, {"slug": slug, "prompt": "noir detective in rain, updated coat"})
        self.assertTrue(res_cp["ok"])
        self.assertEqual(cast.load(cid)[0]["look"], "noir detective in rain, updated coat")

        # Upload thumbnail directly from Flow
        res_th = _run_coro(self.api.ext_upload_result(
            kind="thumbnail",
            cid=cid,
            vid=vid,
            slug="",
            view="front",
            scene_index=-1,
            clip_id="",
            data_url=f"data:image/png;base64,{b64}",
            file=None,
        ))
        self.assertTrue(res_th["ok"])
        self.assertTrue((self.jobs.project_dir(vid) / "thumb_bg.png").exists())

    def test_flow_manual_ext_pause_push_and_continue(self):
        from unittest import mock
        from app import flowdraw, gates

        self.assertTrue(flowdraw.manual_ext({"image_provider": "flow"}))
        self.assertFalse(flowdraw.manual_ext({"image_provider": "flow", "flow_auto_playwright": True}))
        self.assertFalse(flowdraw.manual_ext({"image_provider": "comfyui"}))

        cid = self.db.save_channel(None, "Flow Manual Film", {
            "language": "en",
            "content_type": "story",
            "format": "long",
            "image_provider": "flow",
            "flow_url": "https://labs.google/fx/tools/flow/project/test",
        })
        vid = self.db.create_video(cid, "Noir Ep 1")
        sb = {
            "title": "Noir Ep 1",
            "characters": [{"name": "Lan", "look": "young detective"}],
            "scenes": [
                {"narration": "Scene 1", "image_prompt": "rainy street"},
                {"narration": "Scene 2", "image_prompt": "neon cafe"},
            ],
        }
        self.jobs.save_storyboard(vid, sb)
        ch = self.db.get_channel(cid)

        # 1. Pipeline pauses cleanly at GateStop and sets active push pointer
        with self.assertRaises(gates.GateStop):
            self.jobs._flow_ext_pause(vid, ch, sb, "images", [0, 1], 2, lambda m: None)

        v = self.db.get_video(vid)
        self.assertEqual(v["meta"]["flow_wait"]["stage"], "images")
        self.assertEqual(v["meta"]["flow_wait"]["missing"], [0, 1])

        active = self.api.ext_get_active()
        self.assertEqual(active["vid"], vid)
        self.assertEqual(active["scene_index"], 0)

        # 2. App explicitly pushes Scene 2 -> Extension sees new nonce + auto_inject=True
        pushed = self.api.ext_set_active({"cid": cid, "vid": vid, "tab": "scenes", "scene_index": 1, "auto_inject": True})
        self.assertGreater(pushed["nonce"], 0)
        self.assertEqual(self.api.ext_get_active()["scene_index"], 1)

        # 3. Uploading Scene 0 live-updates flow_wait progress (1/2)
        b64 = base64.b64encode(_png_bytes()).decode("ascii")
        _run_coro(self.api.ext_upload_result(
            kind="scene", cid=cid, vid=vid, slug="", view="front",
            scene_index=0, clip_id="", data_url=f"data:image/png;base64,{b64}", file=None,
        ))
        fw = self.db.get_video(vid)["meta"]["flow_wait"]
        self.assertEqual(fw["done"], 1)
        self.assertEqual(fw["missing"], [1])

        # 4. Continue without force rejects while Scene 1 is missing
        with self.assertRaises(Exception):
            self.api.ext_continue_video(vid, {"stage": "images", "force": False})

        # 5. Upload Scene 1 -> continue succeeds, clears flow_wait, sets flow_images_done and enqueues
        _run_coro(self.api.ext_upload_result(
            kind="scene", cid=cid, vid=vid, slug="", view="front",
            scene_index=1, clip_id="", data_url=f"data:image/png;base64,{b64}", file=None,
        ))
        with mock.patch.object(self.jobs, "enqueue") as enq:
            res = self.api.ext_continue_video(vid, {"stage": "images"})
            self.assertTrue(res["ok"])
            enq.assert_called_once_with(vid)
        v_after = self.db.get_video(vid)
        self.assertTrue(v_after["meta"].get("flow_images_done"))
        self.assertNotIn("flow_wait", v_after["meta"])

        # 6. Thumbnail in manual Flow mode NEVER invokes Playwright flowdraw.draw
        bg = self.jobs.project_dir(vid) / "thumb_bg_manual.png"
        with mock.patch.object(flowdraw, "draw", side_effect=AssertionError("Playwright must not run!")):
            self.jobs.make_thumb_bg(ch, sb, bg, img_backend="flow", log=lambda m: None)
        self.assertTrue(bg.exists())

    def test_chrome_extension_bundle_valid(self):
        ext_dir = ROOT / "extensions" / "vf_flow_companion"
        manifest = json.loads((ext_dir / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["manifest_version"], 3)
        self.assertIn("sidePanel", manifest["permissions"])
        for rel in ("background.js", "content.js", "sidepanel.html", "sidepanel.css", "sidepanel.js", "README.md"):
            self.assertTrue((ext_dir / rel).is_file(), f"Missing extension file: {rel}")


@unittest.skipUnless(HAS_FASTAPI, "fastapi not installed in this interpreter")
class TestStudioV2HTTP(unittest.TestCase):
    """Full ASGI HTTP route tests via FastAPI TestClient."""

    def setUp(self):
        self.tmp = isolated_data("studio_v2_http_")
        from app import db, main

        self.db = db
        self.client = TestClient(main.app, base_url="http://127.0.0.1")

    def tearDown(self):
        pass

    def test_http_routes(self):
        # the home page is the unified studio (2026-12-21); the v2 page is kept at /v2
        r_home = self.client.get("/")
        self.assertEqual(r_home.status_code, 200)
        self.assertIn("/static/legacy_plus.js", r_home.text)
        r_new = self.client.get("/v2")
        self.assertEqual(r_new.status_code, 200)
        self.assertIn("/static/v2/studio.css", r_new.text)

        r_old = self.client.get("/legacy")
        self.assertEqual(r_old.status_code, 200)
        self.assertIn("/static/app.js", r_old.text)

        self.assertTrue(self.client.get("/api/ext/ping").json()["ok"])
        st = self.client.get("/api/state").json()
        self.assertTrue(len(st.get("platform_catalog", [])) >= 6)


if __name__ == "__main__":
    unittest.main()
