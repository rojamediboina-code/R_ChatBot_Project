from collections.abc import AsyncIterator, Generator
from types import SimpleNamespace
import json
import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.auth_service import get_current_user


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    original_startup = list(app.router.on_startup)
    original_shutdown = list(app.router.on_shutdown)
    app.router.on_startup.clear()
    app.router.on_shutdown.clear()
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=uuid.uuid4())
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    app.router.on_startup[:] = original_startup
    app.router.on_shutdown[:] = original_shutdown


class _FakeSessionLocal:
    def __init__(self, db_obj: object) -> None:
        self._db_obj = db_obj

    def __call__(self) -> "_FakeSessionLocal":
        return self

    async def __aenter__(self) -> object:
        return self._db_obj

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        return False


@pytest.mark.asyncio
async def test_run_session_streams_sse_events_and_done(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.api import research_digest as api

    session_id = uuid.uuid4()
    fake_session = SimpleNamespace(
        id=session_id,
        user_id=uuid.uuid4(),
        topic="robustness",
        include_pdf_reading=False,
        max_iterations=1,
        max_papers_per_iteration=2,
        model=None,
        status="pending",
    )

    async def _fake_get_research_session(db, *, session_id: uuid.UUID, user_id: uuid.UUID):
        return fake_session

    async def _fake_append_research_update(
        db,
        *,
        session_id: uuid.UUID,
        step_index: int,
        event_type: str,
        payload: dict,
    ):
        return None

    progress_calls: list[dict] = []

    async def _fake_update_research_session_progress(
        db,
        *,
        session_id: uuid.UUID,
        status: str,
        iterations_completed: int | None = None,
        error_message: str | None = None,
        report=None,
    ):
        progress_calls.append(
            {
                "status": status,
                "iterations_completed": iterations_completed,
                "error_message": error_message,
                "has_report": report is not None,
            }
        )

    async def _fake_run_research_digest(**kwargs) -> AsyncIterator[dict]:
        yield {
            "type": "status",
            "stage": "search",
            "iteration": 1,
            "message": "Searching...",
        }
        yield {
            "type": "iteration_complete",
            "iteration": 1,
            "new_papers": 1,
            "total_papers": 1,
            "coverage_score": 0.6,
            "enough_information": False,
        }
        yield {
            "type": "report",
            "report": {
                "executive_summary": "Short summary",
                "key_findings": [],
                "important_papers": [],
                "emerging_trends": [],
                "contradictions": [],
                "open_problems": [],
                "future_directions": [],
                "references": [],
            },
            "paper_count": 1,
        }

    monkeypatch.setattr(api, "SessionLocal", _FakeSessionLocal(db_obj=object()))
    monkeypatch.setattr(api, "get_research_session", _fake_get_research_session)
    monkeypatch.setattr(api, "append_research_update", _fake_append_research_update)
    monkeypatch.setattr(api, "update_research_session_progress", _fake_update_research_session_progress)
    monkeypatch.setattr(api, "run_research_digest", _fake_run_research_digest)

    response = client.post(f"/api/research/sessions/{session_id}/run")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")

    body = response.text
    assert "data: [DONE]" in body

    data_lines = [line for line in body.splitlines() if line.startswith("data: ") and line != "data: [DONE]"]
    parsed = [json.loads(line.removeprefix("data: ")) for line in data_lines]

    event_types = [item["type"] for item in parsed]
    assert event_types == ["status", "iteration_complete", "report"]

    assert progress_calls[0]["status"] == "running"
    assert progress_calls[0]["iterations_completed"] == 0
    assert any(call["iterations_completed"] == 1 for call in progress_calls)
    assert progress_calls[-1]["status"] == "completed"
    assert progress_calls[-1]["has_report"] is True


def test_run_session_rejects_completed_session_with_conflict(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.api import research_digest as api

    session_id = uuid.uuid4()
    fake_session = SimpleNamespace(
        id=session_id,
        user_id=uuid.uuid4(),
        topic="already done",
        include_pdf_reading=False,
        max_iterations=1,
        max_papers_per_iteration=2,
        model=None,
        status="completed",
    )

    async def _fake_get_research_session(db, *, session_id: uuid.UUID, user_id: uuid.UUID):
        return fake_session

    monkeypatch.setattr(api, "SessionLocal", _FakeSessionLocal(db_obj=object()))
    monkeypatch.setattr(api, "get_research_session", _fake_get_research_session)

    response = client.post(f"/api/research/sessions/{session_id}/run")

    assert response.status_code == 409
    payload = response.json()
    assert "already completed" in payload["detail"].lower()
