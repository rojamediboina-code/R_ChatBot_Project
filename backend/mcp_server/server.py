from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse

from mcp_server.tools import search_arxiv, search_crossref

PROTOCOL_VERSION = "2024-11-05"
SESSION_HEADER = "mcp-session-id"

app = FastAPI(title="research-digest-server")
_sessions: dict[str, dict[str, Any]] = {}


def _jsonrpc_result(request_id: Any, result: dict[str, Any], *, session_id: str, status_code: int = 200) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"jsonrpc": "2.0", "id": request_id, "result": result},
        headers={SESSION_HEADER: session_id},
    )


def _jsonrpc_error(request_id: Any, code: int, message: str, *, session_id: str, status_code: int = 400) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": code, "message": message},
        },
        headers={SESSION_HEADER: session_id},
    )


def _resolve_session_id(session_id: str | None) -> str:
    if session_id and session_id.strip():
        sid = session_id.strip()
        _sessions.setdefault(sid, {})
        return sid

    sid = str(uuid.uuid4())
    _sessions.setdefault(sid, {})
    return sid


def _tools_payload() -> list[dict[str, Any]]:
    input_schema = {
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "max_results": {"type": "integer", "minimum": 1, "maximum": 25},
            "source": {"type": "string", "enum": ["arxiv", "crossref"]},
        },
        "required": ["query"],
        "additionalProperties": True,
    }

    return [
        {
            "name": "search_papers",
            "description": "Search research papers from arXiv or Crossref.",
            "inputSchema": input_schema,
        },
        {
            "name": "arxiv",
            "description": "Search papers on arXiv.",
            "inputSchema": input_schema,
        },
        {
            "name": "crossref",
            "description": "Search papers on Crossref.",
            "inputSchema": input_schema,
        },
    ]


def _tool_source(tool_name: str, source_arg: str | None) -> str:
    if source_arg:
        source = source_arg.strip().lower()
        if source in {"arxiv", "crossref"}:
            return source

    lowered = tool_name.strip().lower()
    if lowered in {"crossref", "search_crossref"}:
        return "crossref"
    if lowered in {"arxiv", "search_arxiv"}:
        return "arxiv"

    return "arxiv"


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/info")
async def info() -> dict[str, Any]:
    return {
        "name": "research-digest-server",
        "protocolVersion": PROTOCOL_VERSION,
        "capabilities": ["tools/list", "tools/call"],
    }


@app.post("/")
async def handle_rpc(request: Request, mcp_session_id: str | None = Header(default=None, alias=SESSION_HEADER)):
    session_id = _resolve_session_id(mcp_session_id)

    try:
        payload = await request.json()
    except json.JSONDecodeError:
        return _jsonrpc_error(None, -32700, "Parse error", session_id=session_id)
    except Exception:
        return _jsonrpc_error(None, -32700, "Parse error", session_id=session_id)

    if not isinstance(payload, dict):
        return _jsonrpc_error(None, -32600, "Invalid Request", session_id=session_id)

    request_id = payload.get("id")
    method = payload.get("method")
    params = payload.get("params") if isinstance(payload.get("params"), dict) else {}

    if method == "initialize":
        _sessions[session_id]["initialized"] = True
        return _jsonrpc_result(
            request_id,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "research-digest-server", "version": "1.0.0"},
            },
            session_id=session_id,
        )

    if method == "notifications/initialized" or method == "ping":
        return _jsonrpc_result(request_id, {}, session_id=session_id)

    if method == "tools/list":
        return _jsonrpc_result(request_id, {"tools": _tools_payload()}, session_id=session_id)

    if method == "tools/call":
        tool_name = str(params.get("name") or "").strip()
        arguments = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        query = str(arguments.get("query") or "").strip()
        max_results = int(arguments.get("max_results") or 6)

        if not tool_name:
            return _jsonrpc_error(request_id, -32602, "Missing tool name", session_id=session_id)
        if not query:
            return _jsonrpc_error(request_id, -32602, "Missing query", session_id=session_id)

        source = _tool_source(tool_name, str(arguments.get("source") or "") or None)
        try:
            if source == "crossref":
                papers = await search_crossref(query, max_results)
            else:
                papers = await search_arxiv(query, max_results)
        except Exception as exc:
            return _jsonrpc_error(
                request_id,
                -32000,
                f"Tool execution failed: {exc}",
                session_id=session_id,
                status_code=500,
            )

        return _jsonrpc_result(
            request_id,
            {
                "content": [{"type": "json", "json": {"papers": papers}}],
                "structuredContent": {"papers": papers},
            },
            session_id=session_id,
        )

    return _jsonrpc_error(request_id, -32601, f"Method not found: {method}", session_id=session_id)
