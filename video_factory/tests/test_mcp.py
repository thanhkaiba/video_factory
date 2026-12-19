"""Tests for the Video Factory MCP server (JSON-RPC 2.0, tools, resources, prompts, stdio)."""
from __future__ import annotations

import io
import json
import unittest

from tests import isolate

DATA_DIR = isolate.data("vf_mcp_")

from app import config, db, mcp_server  # noqa: E402


def _call_tool(name: str, arguments: dict | None = None, req_id: int = 1) -> dict:
    resp = mcp_server.handle_message({
        "jsonrpc": "2.0",
        "id": req_id,
        "method": "tools/call",
        "params": {"name": name, "arguments": arguments or {}},
    })
    assert resp is not None
    assert "result" in resp, f"Unexpected error response: {resp}"
    res = resp["result"]
    assert res.get("isError") is False, f"Tool {name} returned error: {res}"
    return res["structuredContent"]


class TestMcpServer(unittest.TestCase):
    def test_protocol_handshake_and_discovery(self) -> None:
        init = mcp_server.handle_message({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "test"}},
        })
        self.assertEqual(init["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(init["result"]["serverInfo"]["name"], "video-factory")
        self.assertIn("tools", init["result"]["capabilities"])
        self.assertIn("resources", init["result"]["capabilities"])

        # Notification returns None
        self.assertIsNone(mcp_server.handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}))

        # Ping
        ping = mcp_server.handle_message({"jsonrpc": "2.0", "id": 2, "method": "ping"})
        self.assertEqual(ping["result"], {})

        # Tools, resources, prompts list
        tools = mcp_server.handle_message({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})["result"]["tools"]
        names = {t["name"] for t in tools}
        self.assertIn("create_channel", names)
        self.assertIn("create_video", names)
        self.assertIn("update_storyboard_scene", names)

        resources = mcp_server.handle_message({"jsonrpc": "2.0", "id": 4, "method": "resources/list"})["result"]["resources"]
        uris = {r["uri"] for r in resources}
        self.assertIn("vf://overview", uris)
        self.assertIn("vf://languages", uris)

        prompts = mcp_server.handle_message({"jsonrpc": "2.0", "id": 5, "method": "prompts/list"})["result"]["prompts"]
        self.assertTrue(any(p["name"] == "setup_new_channel" for p in prompts))

    def test_languages_include_it_pl_ro(self) -> None:
        langs = _call_tool("list_languages")["languages"]
        for code in ("it", "pl", "ro", "de", "ja", "vi"):
            self.assertIn(code, langs)
        self.assertEqual(len(langs["it"]["kokoro_voices"]), 2)

    def test_channel_cast_video_storyboard_timeline_flow(self) -> None:
        # 1. Create channel (defaults safely to private & hold_for_review)
        created = _call_tool("create_channel", {
            "name": "Nocna Zmiana Test",
            "config": {"language": "pl", "content_type": "story", "niche": "Polish night shift mystery"},
        })
        cid = created["channel_id"]
        self.assertEqual(created["channel"]["config"]["language"], "pl")
        self.assertFalse(created["channel"]["config"]["auto_publish"])
        self.assertEqual(created["channel"]["config"]["privacy"], "private")

        # 2. Update channel partially without wiping existing niche
        updated = _call_tool("update_channel", {
            "channel_id": cid,
            "config_patch": {"duration_min": 20, "duration_max": 28},
        })
        self.assertEqual(updated["channel"]["config"]["niche"], "Polish night shift mystery")
        self.assertEqual(updated["channel"]["config"]["duration_min"], 20)

        # 3. Invalid language rejected cleanly as tool error
        bad = mcp_server.handle_message({
            "jsonrpc": "2.0",
            "id": 99,
            "method": "tools/call",
            "params": {"name": "create_channel", "arguments": {"name": "Bad", "config": {"language": "xx_nope"}}},
        })
        self.assertTrue(bad["result"]["isError"])

        # 4. Cast save & list
        cast_res = _call_tool("save_cast", {
            "channel_id": cid,
            "characters": [{"name": "Marek", "look": "35-year-old night receptionist in a wool coat"}],
        })
        self.assertEqual(cast_res["count"], 1)
        self.assertEqual(_call_tool("list_cast", {"channel_id": cid})["characters"][0]["name"], "Marek")

        # 5. Create video safely (enqueue=False -> status='gate')
        vid_res = _call_tool("create_video", {
            "channel_id": cid,
            "topic": "7 rules of the Bieszczady mountain hotel",
            "enqueue": False,
        })
        vid = vid_res["video_id"]
        self.assertEqual(vid_res["status"], "gate")

        # 6. Write storyboard & timeline fixture, test read + edit with _orig backup
        pdir = config.PROJECTS / str(vid)
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "storyboard.json").write_text(json.dumps({
            "title": "7 zasad hotelu w Bieszczadach",
            "scenes": [
                {"narration": "Pierwsza noc była cicha.", "spoken": "Pierwsza noc była cicha.", "image_prompt": "foggy hotel", "video_prompt": "", "motion": "zoom_in"},
                {"narration": "O północy zgasło światło.", "spoken": "O północy zgasło światło.", "image_prompt": "dark corridor", "video_prompt": "", "motion": "pan_left"},
            ],
        }, ensure_ascii=False), encoding="utf-8")
        (pdir / "timeline.json").write_text(json.dumps({
            "shots": [{"id": "s001", "dur": 6.5, "ok": True, "lines": [{"text": "a"}]}],
            "audio": [],
            "overlays": [],
            "fx": [],
            "finish": {"narr_lufs": -16},
            "publish": {},
        }), encoding="utf-8")

        sb = _call_tool("get_storyboard", {"video_id": vid, "scene_start": 0, "scene_limit": 1})
        self.assertEqual(sb["total_scenes"], 2)
        self.assertEqual(sb["returned_scenes"], 1)

        ed = _call_tool("update_storyboard_scene", {
            "video_id": vid,
            "scene_index": 1,
            "image_prompt": "dark corridor with flickering emergency lamp",
        })
        self.assertTrue(ed["updated"])
        self.assertTrue((pdir / "_orig").exists())
        self.assertEqual(ed["scene"]["image_prompt"], "dark corridor with flickering emergency lamp")

        tl = _call_tool("get_timeline", {"video_id": vid, "include_shots": True})
        self.assertEqual(tl["shot_count"], 1)
        self.assertEqual(tl["total_duration_sec"], 6.5)

        # 7. Read-only inspection tools: get_status, list_channels, get_channel, list_videos, get_video, get_logs, defaults
        status = _call_tool("get_status")
        self.assertGreaterEqual(status["channel_count"], 1)
        self.assertIn("pl", status["languages"])

        ch_list = _call_tool("list_channels")
        self.assertTrue(any(c["id"] == cid for c in ch_list["channels"]))
        ch_detail = _call_tool("get_channel", {"channel_id": cid})
        self.assertEqual(ch_detail["channel"]["name"], "Nocna Zmiana Test")

        v_list = _call_tool("list_videos", {"channel_id": cid})
        self.assertTrue(any(v["id"] == vid for v in v_list["videos"]))
        v_detail = _call_tool("get_video", {"video_id": vid})
        self.assertTrue(v_detail["files"]["has_storyboard"])
        self.assertTrue(v_detail["files"]["has_timeline"])

        logs = _call_tool("get_logs", {"video_id": vid})
        self.assertIn("logs", logs)
        self.assertIn("notifications", logs)

        defs = _call_tool("get_channel_defaults")
        self.assertIn("language", defs["defaults"])

        # 8. Control video: cancel & queue pause/resume
        ctrl = _call_tool("control_video", {"action": "cancel", "video_id": vid})
        self.assertEqual(ctrl["status"], "cancelled")
        self.assertTrue(_call_tool("control_video", {"action": "pause_queue"})["queue_paused"])
        self.assertFalse(_call_tool("control_video", {"action": "resume_queue"})["queue_paused"])

    def test_all_resources_readable(self) -> None:
        for uri in ("vf://overview", "vf://channels", "vf://languages", "vf://providers", "vf://defaults"):
            res = mcp_server.handle_message({"jsonrpc": "2.0", "id": 50, "method": "resources/read", "params": {"uri": uri}})
            self.assertIn("result", res)
            self.assertEqual(res["result"]["contents"][0]["uri"], uri)
            parsed = json.loads(res["result"]["contents"][0]["text"])
            self.assertIsInstance(parsed, dict)

    def test_http_router_when_fastapi_available(self) -> None:
        try:
            from fastapi import FastAPI
            from fastapi.testclient import TestClient
            from app import mcp_api
        except ImportError:
            self.skipTest("fastapi/httpx not installed in this Python")

        test_app = FastAPI()
        test_app.include_router(mcp_api.router)
        client = TestClient(test_app)

        # Initialize over Streamable HTTP
        r = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["result"]["serverInfo"]["name"], "video-factory")
        sid = r.headers.get("mcp-session-id")
        self.assertTrue(sid)

        # Notification returns 202
        r2 = client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}, headers={"Mcp-Session-Id": sid})
        self.assertEqual(r2.status_code, 202)

        # GET /mcp with Accept: text/event-stream -> 405; JSON -> discovery metadata
        self.assertEqual(client.get("/mcp", headers={"Accept": "text/event-stream"}).status_code, 405)
        self.assertEqual(client.get("/mcp").status_code, 200)
        self.assertEqual(client.get("/api/mcp/info").status_code, 200)

        # Cross-origin POST blocked with 403
        r_bad = client.post("/mcp", json={"jsonrpc": "2.0", "id": 9, "method": "ping"}, headers={"Origin": "https://evil.example"})
        self.assertEqual(r_bad.status_code, 403)

        # DELETE session
        self.assertEqual(client.delete("/mcp", headers={"Mcp-Session-Id": sid}).status_code, 200)

    def test_secrets_never_leak(self) -> None:
        scrubbed = mcp_server._scrub({
            "name": "ok",
            "anthropic_api_key": "sk-secret-123",
            "nested": {"provider_keys": {"elevenlabs": "el-secret"}},
        })
        self.assertEqual(scrubbed["anthropic_api_key"], "[redacted]")
        self.assertEqual(scrubbed["nested"]["provider_keys"], "[redacted]")

        # Providers catalog never returns keys
        provs = _call_tool("list_providers")
        raw_txt = json.dumps(provs)
        self.assertNotIn("sk-secret-123", raw_txt)

    def test_stdio_transport_and_resources(self) -> None:
        requests = [
            json.dumps({"jsonrpc": "2.0", "id": 10, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 11, "method": "resources/read", "params": {"uri": "vf://overview"}}),
            json.dumps({"jsonrpc": "2.0", "id": 12, "method": "prompts/get", "params": {"name": "setup_new_channel", "arguments": {"language": "ro"}}}),
            "{bad json",
        ]
        stdin = io.StringIO("\n".join(requests) + "\n")
        stdout = io.StringIO()
        mcp_server.serve_stdio(stdin=stdin, stdout=stdout)
        lines = [json.loads(line) for line in stdout.getvalue().splitlines() if line.strip()]
        # 4 responses (notification produces none)
        self.assertEqual(len(lines), 4)
        self.assertEqual(lines[0]["id"], 10)
        self.assertEqual(lines[1]["id"], 11)
        self.assertEqual(lines[1]["result"]["contents"][0]["uri"], "vf://overview")
        self.assertEqual(lines[2]["id"], 12)
        self.assertEqual(lines[3]["error"]["code"], -32700)

    def test_batch_and_unknown_method(self) -> None:
        batch = mcp_server.handle_payload([
            {"jsonrpc": "2.0", "id": 1, "method": "ping"},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "no/such"},
        ])
        self.assertEqual(len(batch), 2)
        self.assertEqual(batch[0]["result"], {})
        self.assertEqual(batch[1]["error"]["code"], -32601)


if __name__ == "__main__":
    unittest.main()
