"""FastAPI Streamable HTTP transport for the Video Factory MCP Server (`/mcp`).

Mounted into `app/main.py` alongside `studio_api` and `timeline_api`.
Any MCP client supporting Streamable HTTP (Claude Code, Antigravity, Cursor, Codex, etc.)
can connect directly to `http://127.0.0.1:8765/mcp` while Video Factory is running.
"""
from __future__ import annotations

import json
import secrets
import sys
from pathlib import Path
from urllib.parse import urlparse

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from . import config, mcp_server

router = APIRouter()
_SESSIONS: set[str] = set()


def _is_local_request(request: Request) -> bool:
    host = (request.headers.get("host") or "").split(":")[0].lower()
    if host not in ("127.0.0.1", "localhost", "testserver") and not host.endswith(".ts.net"):
        return False
    origin = request.headers.get("origin")
    if origin:
        netloc = urlparse(origin).netloc.lower()
        if netloc != (request.headers.get("host") or "").lower():
            return False
    return True


@router.post("/mcp")
async def mcp_post(request: Request):
    """MCP Streamable HTTP endpoint (JSON-RPC 2.0 request/response & batch)."""
    if not _is_local_request(request):
        return JSONResponse({"error": "MCP endpoint accepts local connections only."}, status_code=403)
    raw = await request.body()
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        return JSONResponse(mcp_server._rpc_err(None, -32700, f"Parse error: {e}"), status_code=400)

    sid = request.headers.get("mcp-session-id") or ""
    if not sid:
        sid = secrets.token_hex(16)
        _SESSIONS.add(sid)

    reply = mcp_server.handle_payload(payload)
    headers = {"Mcp-Session-Id": sid, "MCP-Protocol-Version": mcp_server.DEFAULT_PROTOCOL}
    if reply is None:
        return Response(status_code=202, headers=headers)
    return JSONResponse(reply, status_code=200, headers=headers)


@router.get("/mcp")
async def mcp_get(request: Request):
    """Per MCP Streamable HTTP spec, return 405 for SSE stream requests when server is request/response only."""
    if not _is_local_request(request):
        return JSONResponse({"error": "Forbidden"}, status_code=403)
    accept = (request.headers.get("accept") or "").lower()
    if "text/event-stream" in accept:
        return Response(status_code=405, headers={"Allow": "POST, DELETE"})
    return JSONResponse({
        "name": mcp_server.SERVER_INFO["name"],
        "version": mcp_server.SERVER_INFO["version"],
        "protocolVersions": list(mcp_server.PROTOCOL_VERSIONS),
        "endpoint": "/mcp",
        "transport": "streamable-http",
        "tools": [t["name"] for t in mcp_server.TOOLS],
        "resources": [r["uri"] for r in mcp_server.RESOURCES],
    })


@router.delete("/mcp")
async def mcp_delete(request: Request):
    if not _is_local_request(request):
        return JSONResponse({"error": "Forbidden"}, status_code=403)
    sid = request.headers.get("mcp-session-id") or ""
    _SESSIONS.discard(sid)
    return Response(status_code=200)


@router.get("/api/mcp/info")
def mcp_info():
    """Human-friendly MCP connection snippets for external agents (Claude Code, Antigravity, Cursor, Codex)."""
    port = int(getattr(config, "RUN_PORT", 0) or config.get("port") or 8765)
    url = f"http://127.0.0.1:{port}/mcp"
    py = sys.executable
    root = str(Path(config.ROOT).resolve())
    data_dir = str(Path(config.DATA).resolve())
    return {
        "server": mcp_server.SERVER_INFO,
        "http_url": url,
        "data_dir": data_dir,
        "tool_count": len(mcp_server.TOOLS),
        "resource_count": len(mcp_server.RESOURCES),
        "tools": [{"name": t["name"], "description": t["description"]} for t in mcp_server.TOOLS],
        "client_configs": {
            "claude_code_http": f"claude mcp add --transport http video-factory {url}",
            "mcp_json_http": {
                "mcpServers": {
                    "video-factory": {
                        "url": url,
                    }
                }
            },
            "mcp_json_stdio": {
                "mcpServers": {
                    "video-factory": {
                        "command": py,
                        "args": ["-m", "app.mcp_server", "--data-dir", data_dir],
                        "cwd": root,
                    }
                }
            },
        },
    }
