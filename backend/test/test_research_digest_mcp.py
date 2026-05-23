import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timezone

import pytest

from app.schemas.research_digest import ResearchDigestReport
from app.services import research_digest_service as service


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict, headers: dict[str, str] | None = None) -> None:
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self) -> dict:
        return self._payload


class _FakeAsyncClient:
    def __init__(self, *, timeout: float) -> None:
        self.timeout = timeout
        self.requests: list[tuple[str, dict[str, str], dict]] = []

    async def __aenter__(self) -> "_FakeAsyncClient":
        return self

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        return False

    async def post(self, url: str, *, headers: dict[str, str], json: dict) -> _FakeResponse:
        self.requests.append((url, headers, json))
        method = json.get("method")
        if method == "initialize":
            return _FakeResponse(
                status_code=200,
                payload={"jsonrpc": "2.0", "id": "research-digest-init", "result": {"capabilities": {}}},
                headers={"mcp-session-id": "session-123"},
            )

        if method == "tools/call":
            return _FakeResponse(
                status_code=200,
                payload={
                    "jsonrpc": "2.0",
                    "id": json.get("id"),
                    "result": {
                        "structuredContent": {
                            "papers": [
                                {
                                    "id": "2401.12345",
                                    "title": "Efficient Test-Time Adaptation",
                                    "abstract": "A compact abstract.",
                                    "url": "https://arxiv.org/abs/2401.12345",
                                    "pdf_url": "https://arxiv.org/pdf/2401.12345.pdf",
                                    "published": "2024-01-23T00:00:00+00:00",
                                    "authors": ["Ada Lovelace"],
                                    "categories": ["cs.LG"],
                                }
                            ]
                        }
                    },
                },
            )

        raise AssertionError(f"Unexpected MCP method: {method}")


@pytest.mark.asyncio
async def test_search_via_mcp_normalizes_structured_content(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_client = _FakeAsyncClient(timeout=20.0)

    def _factory(*, timeout: float):
        assert timeout >= 5
        return fake_client

    monkeypatch.setattr(service.httpx, "AsyncClient", _factory)
    monkeypatch.setattr(service.settings, "RESEARCH_MCP_URL", "https://mcp.example.com")
    monkeypatch.setattr(service.settings, "RESEARCH_MCP_AUTH_TOKEN", "token-abc")
    monkeypatch.setattr(service.settings, "RESEARCH_MCP_TIMEOUT_SECONDS", 20)
    monkeypatch.setattr(service.settings, "RESEARCH_MCP_TOOL_SEARCH", "search_papers")
    monkeypatch.setattr(service.settings, "RESEARCH_MCP_TOOL_ARXIV", "")
    monkeypatch.setattr(service.settings, "RESEARCH_MCP_TOOL_CROSSREF", "")

    # Reset global cache/session state for deterministic test assertions.
    service._SEARCH_CACHE.clear()
    service._MCP_SESSION_ID = None

    results = await service._search_via_mcp(source="arxiv", query="test adaptation", max_results=4)

    assert len(results) == 1
    assert results[0]["arxiv_id"] == "2401.12345"
    assert results[0]["title"] == "Efficient Test-Time Adaptation"
    assert results[0]["summary"] == "A compact abstract."

    assert len(fake_client.requests) == 2
    _, init_headers, init_body = fake_client.requests[0]
    _, call_headers, call_body = fake_client.requests[1]

    assert init_body["method"] == "initialize"
    assert "Authorization" in init_headers
    assert init_headers["Authorization"] == "Bearer token-abc"

    assert call_body["method"] == "tools/call"
    assert call_body["params"]["name"] == "search_papers"
    assert call_body["params"]["arguments"]["source"] == "arxiv"
    assert call_headers.get("mcp-session-id") == "session-123"


@pytest.mark.asyncio
async def test_run_research_digest_event_contract_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    published = datetime(2025, 5, 1, tzinfo=timezone.utc).isoformat()

    async def _fake_search_arxiv(query: str, max_results: int) -> list[dict]:
        return [
            {
                "arxiv_id": "2405.00001",
                "title": "Robust Agent Evaluation",
                "summary": "This paper studies robust evaluation setups for LLM agents.",
                "url": "https://arxiv.org/abs/2405.00001",
                "pdf_url": None,
                "published": published,
                "authors": ["A. Researcher"],
                "categories": ["cs.AI"],
            }
        ]

    async def _fake_build_digest_with_llm(
        *, topic: str, papers: list[dict[str, object]], model: str | None
    ) -> ResearchDigestReport:
        return ResearchDigestReport(
            executive_summary=f"Digest for {topic}",
            key_findings=["Finding"],
            important_papers=[],
            emerging_trends=[],
            contradictions=[],
            open_problems=[],
            future_directions=[],
            references=[],
        )

    monkeypatch.setattr(service, "_search_arxiv", _fake_search_arxiv)
    monkeypatch.setattr(service, "_build_digest_with_llm", _fake_build_digest_with_llm)

    events: list[dict] = []
    async for event in service.run_research_digest(
        topic="agent robustness",
        include_pdf_reading=False,
        max_iterations=1,
        max_papers_per_iteration=3,
        model=None,
    ):
        events.append(event)

    event_types = [e.get("type") for e in events]
    assert event_types[0] == "query_refined"
    assert "status" in event_types
    assert "paper" in event_types
    assert "iteration_complete" in event_types
    assert event_types[-1] == "report"

    report_event = events[-1]
    assert report_event["paper_count"] == 1
    assert "report" in report_event
    assert report_event["report"]["executive_summary"].startswith("Digest for")


@pytest.mark.asyncio
async def test_run_research_digest_missing_mcp_url_emits_single_actionable_warning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _fake_search_arxiv(query: str, max_results: int) -> list[dict]:
        raise RuntimeError("RESEARCH_MCP_URL is not configured")

    monkeypatch.setattr(service, "_search_arxiv", _fake_search_arxiv)

    events: list[dict] = []
    async for event in service.run_research_digest(
        topic="mcp configuration",
        include_pdf_reading=False,
        max_iterations=2,
        max_papers_per_iteration=3,
        model=None,
    ):
        events.append(event)

    warning_events = [e for e in events if e.get("type") == "warning"]
    assert len(warning_events) == 1
    assert "research mcp server is not configured" in warning_events[0]["message"].lower()
    assert "set research_mcp_url" in warning_events[0]["message"].lower()
    assert all("Crossref fallback unavailable" not in str(e.get("message", "")) for e in warning_events)

    assert events[-1]["type"] == "report"
    assert events[-1]["paper_count"] == 0
