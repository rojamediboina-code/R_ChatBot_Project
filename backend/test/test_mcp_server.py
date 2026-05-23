"""Tests for the Research Digest MCP Server."""

import json
import pytest
from httpx import ASGITransport, AsyncClient

from mcp_server.server import app


def _test_client() -> AsyncClient:
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


@pytest.mark.asyncio
async def test_mcp_initialize():
    """Test MCP initialize request."""
    async with _test_client() as client:
        response = await client.post(
            "/",
            json={
                "jsonrpc": "2.0",
                "id": "init-1",
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {
                        "name": "test-client",
                        "version": "1.0",
                    },
                },
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["jsonrpc"] == "2.0"
        assert data["id"] == "init-1"
        assert "result" in data
        assert data["result"]["protocolVersion"] == "2024-11-05"
        assert "mcp-session-id" in response.headers


@pytest.mark.asyncio
async def test_mcp_tools_list():
    """Test tools/list request."""
    async with _test_client() as client:
        response = await client.post(
            "/",
            json={
                "jsonrpc": "2.0",
                "id": "tools-1",
                "method": "tools/list",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["jsonrpc"] == "2.0"
        assert data["id"] == "tools-1"
        assert "result" in data
        assert "tools" in data["result"]
        
        tools = data["result"]["tools"]
        tool_names = {t["name"] for t in tools}
        
        # Check that expected tools are available
        assert "search_papers" in tool_names
        assert "arxiv" in tool_names
        assert "crossref" in tool_names
        
        # Check tool schemas
        search_tool = next(t for t in tools if t["name"] == "search_papers")
        assert "inputSchema" in search_tool
        schema = search_tool["inputSchema"]
        assert schema["type"] == "object"
        assert "query" in schema["properties"]
        assert "max_results" in schema["properties"]
        assert "source" in schema["properties"]


@pytest.mark.asyncio
async def test_mcp_health_check():
    """Test health check endpoint."""
    async with _test_client() as client:
        response = await client.get("/health")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"


@pytest.mark.asyncio
async def test_mcp_server_info():
    """Test server info endpoint."""
    async with _test_client() as client:
        response = await client.get("/info")
        
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "research-digest-server"
        assert "capabilities" in data
        assert "tools/list" in data["capabilities"]
        assert "tools/call" in data["capabilities"]


@pytest.mark.asyncio
async def test_mcp_invalid_method():
    """Test request with invalid method."""
    async with _test_client() as client:
        response = await client.post(
            "/",
            json={
                "jsonrpc": "2.0",
                "id": "invalid-1",
                "method": "unknown_method",
            },
        )

        assert response.status_code == 400
        data = response.json()
        assert data["jsonrpc"] == "2.0"
        assert data["id"] == "invalid-1"
        assert "error" in data
        assert data["error"]["code"] == -32601


@pytest.mark.asyncio
async def test_mcp_malformed_json():
    """Test request with malformed JSON."""
    async with _test_client() as client:
        response = await client.post(
            "/",
            content="not valid json",
            headers={"Content-Type": "application/json"},
        )

        assert response.status_code == 400
        data = response.json()
        assert "error" in data
        assert data["error"]["code"] == -32700


@pytest.mark.asyncio
async def test_session_management():
    """Test session management across requests."""
    async with _test_client() as client:
        # First request creates a session
        response1 = await client.post(
            "/",
            json={
                "jsonrpc": "2.0",
                "id": "init-1",
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1.0"},
                },
            },
        )
        
        session_id_1 = response1.headers.get("mcp-session-id")
        assert session_id_1
        
        # Second request without session ID creates a new session
        response2 = await client.post(
            "/",
            json={
                "jsonrpc": "2.0",
                "id": "tools-1",
                "method": "tools/list",
            },
        )
        
        session_id_2 = response2.headers.get("mcp-session-id")
        assert session_id_2
        
        # Session IDs should be different
        assert session_id_1 != session_id_2
        
        # Request with session ID should reuse that session
        response3 = await client.post(
            "/",
            json={
                "jsonrpc": "2.0",
                "id": "tools-2",
                "method": "tools/list",
            },
            headers={"mcp-session-id": session_id_1},
        )
        
        session_id_3 = response3.headers.get("mcp-session-id")
        assert session_id_3 == session_id_1


@pytest.mark.asyncio
async def test_tools_call_crossref_without_source_uses_crossref(monkeypatch: pytest.MonkeyPatch):
    """Calling crossref tool without source should still dispatch to crossref search."""

    called = {"arxiv": 0, "crossref": 0}

    async def _fake_arxiv(query: str, max_results: int):
        called["arxiv"] += 1
        return []

    async def _fake_crossref(query: str, max_results: int):
        called["crossref"] += 1
        return [{"arxiv_id": "doi:1", "title": "t", "summary": "s", "url": "u", "authors": [], "categories": []}]

    monkeypatch.setattr("mcp_server.server.search_arxiv", _fake_arxiv)
    monkeypatch.setattr("mcp_server.server.search_crossref", _fake_crossref)

    async with _test_client() as client:
        response = await client.post(
            "/",
            json={
                "jsonrpc": "2.0",
                "id": "call-1",
                "method": "tools/call",
                "params": {
                    "name": "crossref",
                    "arguments": {
                        "query": "llm evaluation",
                        "max_results": 3,
                    },
                },
            },
        )

    assert response.status_code == 200
    assert called["crossref"] == 1
    assert called["arxiv"] == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
