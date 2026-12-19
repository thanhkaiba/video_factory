"""Tests for full-frame Map & Supply-Chain Explainer graphics (overlays, motion, script, jobs cloning)."""
from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from tests import isolate

TMP = isolate.data("vf_explainer_test_")

from app import config, db, jobs  # noqa: E402
from app.pipeline import motion, overlays, script  # noqa: E402


SAMPLE_GRAPHICS = [
    {
        "kind": "map_route_full",
        "title": "マラッカ海峡：日本の生命線",
        "subtitle": "東アジア〜中東の主要タンカールート",
        "source": "Source: METI / IEA 2025",
        "stops": [
            {"name": "東京湾", "lat": 35.6, "lon": 139.8, "hot": False},
            {"name": "台湾海峡", "lat": 24.5, "lon": 119.5, "hot": True},
            {"name": "マラッカ海峡", "lat": 2.5, "lon": 101.2, "hot": True},
            {"name": "ホルムズ海峡", "lat": 26.6, "lon": 56.3, "hot": False},
        ],
    },
    {
        "kind": "chart_bar",
        "title": "世界のフォトレジスト市場シェア",
        "subtitle": "先端半導体に不可欠な感光材（2025年）",
        "source": "Source: SEMI / METI",
        "items": [
            {"label": "日本企業（上位4社）", "value": 90, "display": "90%", "highlight": True},
            {"label": "米国・欧州", "value": 6, "display": "6%", "highlight": False},
            {"label": "韓国・その他", "value": 4, "display": "4%", "highlight": False},
        ],
    },
    {
        "kind": "flow_chain",
        "title": "先端半導体サプライチェーンの急所",
        "subtitle": "1工程でも止まれば世界供給が停止",
        "source": "Source: BCG / SIA",
        "steps": [
            {"stage": "超高純度素材", "detail": "日本の化学メーカーが世界シェア独占", "metric": "90%", "hot": True},
            {"stage": "EUV露光装置", "detail": "オランダASMLが唯一の供給元", "metric": "100%", "hot": True},
            {"stage": "先端製造", "detail": "台湾TSMCが3nm以下を量産", "metric": "92%", "hot": False},
            {"stage": "最終製品", "detail": "AIサーバー・スマホ・自動車へ", "metric": "世界市場", "hot": False},
        ],
    },
    {
        "kind": "split_compare",
        "title": "紅海危機：2つの海上ルート比較",
        "subtitle": "",
        "source": "Source: UNCTAD 2025",
        "left": {
            "heading": "スエズ運河ルート",
            "metric": "28日",
            "points": ["アジア〜欧州の最短航路", "通常時の標準運賃"],
            "tone": "cool",
        },
        "right": {
            "heading": "喜望峰迂回ルート",
            "metric": "42日",
            "points": ["航海日数が+14日増加", "燃料費が1航海あたり約100万ドル増"],
            "tone": "warn",
        },
    },
]


class ExplainerGraphicsTest(unittest.TestCase):
    def test_multi_route_tile_works_offline_with_tactical_grid(self):
        with mock.patch.object(overlays, "basemap", return_value=None):
            got = overlays.multi_route_tile([(35.6, 139.8), (24.5, 119.5), (2.5, 101.2), (26.6, 56.3)], 1280, 720, dark=True)
        self.assertIsNotNone(got)
        tile, norm = got
        self.assertEqual(tile.size, (1280, 720))
        self.assertEqual(len(norm), 4)
        for nx, ny in norm:
            self.assertTrue(0.05 <= nx <= 0.95 and 0.10 <= ny <= 0.90)

    def test_motion_page_html_and_still_preview_for_all_four_kinds(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            with mock.patch.object(overlays, "basemap", return_value=None):
                for spec in SAMPLE_GRAPHICS:
                    kind = spec["kind"]
                    out = d / f"{kind}.png"
                    got = motion.render_still_preview(spec, out, 1280, 720, "ja")
                    self.assertEqual(got, out)
                    im = Image.open(out)
                    self.assertEqual(im.size, (1280, 720))
                    # Ensure real visual variation (not a flat empty frame)
                    lo, hi = im.convert("L").getextrema()
                    self.assertGreater(hi - lo, 120, kind)

                    # Also verify HyperFrames HTML composition renders valid markup
                    _, vars_d, _ = motion._prepare_full_spec(spec, 1920, 1080, None)
                    vars_d.pop("_tile_im", None)
                    html, box = motion._page(kind, 1920, 1080, [vars_d])
                    self.assertEqual(box, (0, 0, 1920, 1080))
                    self.assertIn(spec["title"], html)
                    self.assertIn("gsap.timeline", html)

    def test_render_full_scene_fallback_produces_mp4(self):
        ff = config.find_tool("ffmpeg")
        if not ff:
            self.skipTest("ffmpeg not installed")
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            out_mp4 = d / "scene.mp4"
            with mock.patch.object(motion, "ready", return_value=False), mock.patch.object(overlays, "basemap", return_value=None):
                ok = motion.render_full_scene(SAMPLE_GRAPHICS[2], d / "work", 640, 360, 24, 48, "ja", out_mp4)
            self.assertTrue(ok)
            self.assertTrue(out_mp4.exists() and out_mp4.stat().st_size > 1000)

    def test_explainer_pass_validates_and_skips_opening_and_chapter_starts(self):
        sb = {
            "title": "日本の半導体サプライチェーン",
            "scenes": [
                {"chapter": "導入", "narration": "導入シーン"},
                {"chapter": "導入", "narration": "日本のフォトレジストは世界シェア90%を占める。"},
                {"chapter": "第2章", "narration": "第2章の開始シーン"},
                {"chapter": "第2章", "narration": "東京からマラッカ海峡を経てホルムズ海峡へ。"},
                {"chapter": "第2章", "narration": "4段階のサプライチェーン構造。"},
            ],
        }
        ch = {"name": "日本経済マップ", "config": {"language": "ja", "explainer_graphics": True}}
        fake_out = {
            "graphics": [
                {**SAMPLE_GRAPHICS[1], "i": 0, "stops": [], "steps": [], "left": {"heading": "", "metric": "", "points": [], "tone": ""}, "right": {"heading": "", "metric": "", "points": [], "tone": ""}},
                {**SAMPLE_GRAPHICS[1], "i": 1, "stops": [], "steps": [], "left": {"heading": "", "metric": "", "points": [], "tone": ""}, "right": {"heading": "", "metric": "", "points": [], "tone": ""}},
                {**SAMPLE_GRAPHICS[0], "i": 2, "items": [], "steps": [], "left": {"heading": "", "metric": "", "points": [], "tone": ""}, "right": {"heading": "", "metric": "", "points": [], "tone": ""}},
                {**SAMPLE_GRAPHICS[0], "i": 3, "items": [], "steps": [], "left": {"heading": "", "metric": "", "points": [], "tone": ""}, "right": {"heading": "", "metric": "", "points": [], "tone": ""}},
                {**SAMPLE_GRAPHICS[2], "i": 4, "stops": [], "items": [], "left": {"heading": "", "metric": "", "points": [], "tone": ""}, "right": {"heading": "", "metric": "", "points": [], "tone": ""}},
            ]
        }
        with mock.patch.object(script, "_ask", return_value=fake_out):
            n = script.explainer_pass(ch, sb, "METI 2025 report: Japan holds 90% share.")
        # Scene 0 (hook) and Scene 2 (chapter start) must be skipped; scenes 1, 3, 4 placed
        self.assertEqual(n, 3)
        self.assertNotIn("graphic", sb["scenes"][0])
        self.assertEqual(sb["scenes"][1]["graphic"]["kind"], "chart_bar")
        self.assertNotIn("graphic", sb["scenes"][2])
        self.assertEqual(sb["scenes"][3]["graphic"]["kind"], "map_route_full")
        self.assertEqual(sb["scenes"][4]["graphic"]["kind"], "flow_chain")

    def test_localize_storyboard_and_clone_video_ja_to_de(self):
        db.init()
        ja_cid = db.save_channel(None, "日経マップ解析", {"language": "ja", "content_type": "facts", "explainer_graphics": True})
        de_cid = db.save_channel(None, "Weltwirtschaft Karte", {"language": "de", "content_type": "facts", "explainer_graphics": True})
        src_vid = db.create_video(ja_cid, "半導体サプライチェーン")
        sb = {
            "title": "世界を握る日本の化学メーカー",
            "description": "日本の半導体素材を解説。",
            "tags": ["半導体", "サプライチェーン"],
            "hashtags": ["半導体"],
            "thumbnail_lines": ["世界を握る", "日本90%"],
            "thumbnail_highlight": "日本90%",
            "hook_text": "世界が止まる日",
            "scenes": [
                {"chapter": "導入", "narration": "港のコンテナ船が止まった。", "spoken": "みなとのこんてなせんがとまった。", "image_prompt": "aerial container port at dusk"},
                {"chapter": "導入", "narration": "日本企業が90%を占める。", "spoken": "にほんきぎょうがきゅうじゅっぱーせんとをしめる。", "image_prompt": "cleanroom lab", "graphic": SAMPLE_GRAPHICS[1]},
                {"chapter": "第2章", "narration": "東京からマラッカ海峡への航路。", "spoken": "とうきょうからまらっかかいきょうへのこうろ。", "image_prompt": "cargo ship", "graphic": SAMPLE_GRAPHICS[0]},
            ],
        }
        jobs.save_storyboard(src_vid, sb)
        # Put a reusable photo on scene 0 (non-graphic) and a Japanese graphic preview on scene 1
        Image.new("RGB", (64, 64), (20, 40, 80)).save(jobs.scene_files(src_vid, 0)[1])
        Image.new("RGB", (64, 64), (90, 10, 10)).save(jobs.scene_files(src_vid, 1)[1])

        def fake_ask(sys_p, user_p, schema, **kw):
            if schema is script.LOCALIZE_META_SCHEMA:
                return {
                    "title": "Warum 3 japanische Firmen die globale Chip-Industrie steuern",
                    "title_options": ["Japans geheimes Chip-Monopol"],
                    "description": "Analyse der Halbleiter-Lieferkette.",
                    "tags": ["Halbleiter", "Lieferkette"],
                    "hashtags": ["Wirtschaft"],
                    "thumbnail_lines": ["OHNE JAPAN", "STEHT ALLES"],
                    "thumbnail_highlight": "STEHT ALLES",
                    "hook_text": "Wenn die Welt stillsteht",
                }
            return {
                "scenes": [
                    {"i": 0, "chapter": "Einleitung", "narration": "Ein Containerschiff im Hafen.", "spoken": "Ein Containerschiff im Hafen.", "callout": "", "graphic_texts": []},
                    {"i": 1, "chapter": "Einleitung", "narration": "Japan hält neunzig Prozent.", "spoken": "Japan hält neunzig Prozent.", "callout": "",
                     "graphic_texts": ["Weltmarktanteil Fotolack", "Unverzichtbar für Chips (2025)", "Quelle: SEMI / METI",
                                       "Japan (Top 4)", "90%", "USA & Europa", "6%", "Südkorea & Rest", "4%"]},
                    {"i": 2, "chapter": "Kapitel 2", "narration": "Die Route über Malakka.", "spoken": "Die Route über Malakka.", "callout": "",
                     "graphic_texts": ["Straße von Malakka: Lebensader", "Haupttankerroute Ostasien", "Quelle: METI / IEA 2025",
                                       "Bucht von Tokio", "Taiwanstraße", "Straße von Malakka", "Straße von Hormus"]},
                ]
            }

        with mock.patch.object(script, "_ask", side_effect=fake_ask):
            new_vid = jobs.clone_video_to_channel(src_vid, de_cid, enqueue=False)

        de_sb = jobs.load_storyboard(new_vid)
        self.assertEqual(de_sb["title"], "Warum 3 japanische Firmen die globale Chip-Industrie steuern")
        # Graphic labels translated to German while exact numbers and lat/lon coordinates stayed intact
        self.assertEqual(de_sb["scenes"][1]["graphic"]["title"], "Weltmarktanteil Fotolack")
        self.assertEqual(de_sb["scenes"][1]["graphic"]["items"][0]["value"], 90)
        self.assertEqual(de_sb["scenes"][2]["graphic"]["stops"][0]["name"], "Bucht von Tokio")
        self.assertEqual(de_sb["scenes"][2]["graphic"]["stops"][0]["lat"], 35.6)
        # Non-graphic photo copied for reuse; graphic scene preview NOT copied (so German preview is rendered fresh)
        self.assertTrue(jobs.scene_files(new_vid, 0)[1].exists())
        self.assertFalse(jobs.scene_files(new_vid, 1)[1].exists())


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
