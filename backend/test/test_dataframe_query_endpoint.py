from collections.abc import Generator

import pandas as pd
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
    app.dependency_overrides[get_current_user] = lambda: {"id": "test-user"}
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    app.router.on_startup[:] = original_startup
    app.router.on_shutdown[:] = original_shutdown


def test_query_dataframe_with_uploaded_csv(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    df = pd.DataFrame(
        [
            {"name": "Alice", "score": 10},
            {"name": "Bob", "score": 20},
        ]
    )

    def fake_load_dataframe_from_upload(file_name: str, content: bytes):
        assert file_name.endswith(".csv")
        assert content
        return df, file_name

    def fake_answer_question_with_dataframe(*, df: pd.DataFrame, question: str, model: str | None):
        assert question == "What is the highest score?"
        assert model is None
        return "The highest score is 20."

    monkeypatch.setattr(
        "app.api.dataframe_query.load_dataframe_from_upload",
        fake_load_dataframe_from_upload,
    )
    monkeypatch.setattr(
        "app.api.dataframe_query.answer_question_with_dataframe",
        fake_answer_question_with_dataframe,
    )

    response = client.post(
        "/api/dataframe/query",
        data={"question": "What is the highest score?"},
        files={"file": ("scores.csv", b"name,score\nAlice,10\nBob,20\n", "text/csv")},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["answer"] == "The highest score is 20."
    assert payload["source_type"] == "file"
    assert payload["source_name"] == "scores.csv"
    assert payload["row_count"] == 2
    assert payload["column_count"] == 2
    assert payload["columns"] == ["name", "score"]


def test_query_dataframe_with_google_sheet(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    df = pd.DataFrame(
        [
            {"region": "East", "sales": 100},
            {"region": "West", "sales": 250},
        ]
    )

    def fake_load_dataframe_from_google_sheet(
        *,
        google_sheet_id: str | None,
        google_sheet_url: str | None,
        worksheet: str | None,
    ):
        assert google_sheet_id == "sheet-123"
        assert google_sheet_url is None
        assert worksheet == "Sales"
        return df, "Quarterly Sales"

    def fake_answer_question_with_dataframe(*, df: pd.DataFrame, question: str, model: str | None):
        assert question == "Which region has the highest sales?"
        assert model == "gpt-4o"
        return "West has the highest sales."

    monkeypatch.setattr(
        "app.api.dataframe_query.load_dataframe_from_google_sheet",
        fake_load_dataframe_from_google_sheet,
    )
    monkeypatch.setattr(
        "app.api.dataframe_query.answer_question_with_dataframe",
        fake_answer_question_with_dataframe,
    )

    response = client.post(
        "/api/dataframe/query",
        data={
            "question": "Which region has the highest sales?",
            "model": "gpt-4o",
            "google_sheet_id": "sheet-123",
            "worksheet": "Sales",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["answer"] == "West has the highest sales."
    assert payload["source_type"] == "google_sheet"
    assert payload["source_name"] == "Quarterly Sales"
    assert payload["row_count"] == 2
    assert payload["column_count"] == 2
    assert payload["columns"] == ["region", "sales"]


def test_query_dataframe_rejects_multiple_sources(client: TestClient) -> None:
    response = client.post(
        "/api/dataframe/query",
        data={
            "question": "How many rows?",
            "google_sheet_id": "sheet-123",
        },
        files={"file": ("data.csv", b"a,b\n1,2\n", "text/csv")},
    )

    assert response.status_code == 400
    assert "exactly one source" in response.json()["detail"]


def test_query_dataframe_rejects_missing_source(client: TestClient) -> None:
    response = client.post(
        "/api/dataframe/query",
        data={"question": "How many rows?"},
    )

    assert response.status_code == 400
    assert "exactly one source" in response.json()["detail"]
