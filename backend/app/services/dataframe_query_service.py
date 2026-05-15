import io
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import gspread
import pandas as pd
from langchain_experimental.agents import create_pandas_dataframe_agent
from langchain_openai import ChatOpenAI

from app.ai.llm import llm
from app.core.config import settings

_ALLOWED_FILE_SUFFIXES = {".csv", ".xlsx", ".xls"}


def _model_llm(model: str | None) -> ChatOpenAI:
    if model:
        return ChatOpenAI(
            model=model,
            base_url=settings.LITELLM_PROXY_URL,
            api_key=settings.LITELLM_API_KEY,
            timeout=60,
            max_retries=2,
        )
    return llm


def _extract_sheet_id_from_url(url: str) -> str:
    parsed = urlparse(url)
    if "docs.google.com" not in parsed.netloc:
        raise ValueError("Invalid Google Sheet URL")

    path_parts = [segment for segment in parsed.path.split("/") if segment]
    if "d" in path_parts:
        idx = path_parts.index("d")
        if idx + 1 < len(path_parts):
            return path_parts[idx + 1]

    query = parse_qs(parsed.query)
    if "id" in query and query["id"]:
        return query["id"][0]

    raise ValueError("Could not extract Google Sheet ID from URL")


def _build_gspread_client() -> gspread.Client:
    raw = (settings.GOOGLE_SERVICE_ACCOUNT_JSON or "").strip()
    # Allow .env values wrapped in single or double quotes.
    raw = raw.strip("\"").strip("'")
    if not raw:
        raise ValueError("GOOGLE_SERVICE_ACCOUNT_JSON is not configured")

    try:
        data = json.loads(raw)
        return gspread.service_account_from_dict(data)
    except json.JSONDecodeError:
        path = Path(raw).expanduser()
        if not path.exists():
            raise ValueError("GOOGLE_SERVICE_ACCOUNT_JSON must be JSON content or a valid file path")
        return gspread.service_account(filename=str(path))


def load_dataframe_from_upload(file_name: str, content: bytes) -> tuple[pd.DataFrame, str]:
    suffix = Path(file_name or "").suffix.lower()
    if suffix not in _ALLOWED_FILE_SUFFIXES:
        raise ValueError("Only .csv, .xlsx, and .xls files are supported")

    if suffix == ".csv":
        df = pd.read_csv(io.BytesIO(content))
    else:
        df = pd.read_excel(io.BytesIO(content))

    if df.empty:
        raise ValueError("The uploaded file does not contain any rows")

    return df, file_name or "uploaded_file"


def load_dataframe_from_google_sheet(
    *,
    google_sheet_id: str | None,
    google_sheet_url: str | None,
    worksheet: str | None,
) -> tuple[pd.DataFrame, str]:
    sheet_id = (google_sheet_id or "").strip()
    if not sheet_id and google_sheet_url:
        sheet_id = _extract_sheet_id_from_url(google_sheet_url.strip())

    if not sheet_id:
        raise ValueError("Provide google_sheet_id or google_sheet_url")

    client = _build_gspread_client()
    spreadsheet = client.open_by_key(sheet_id)

    ws = spreadsheet.worksheet(worksheet) if worksheet else spreadsheet.sheet1
    rows = ws.get_all_records()
    if not rows:
        raise ValueError("Google Sheet has no data rows")

    df = pd.DataFrame(rows)
    return df, spreadsheet.title


def answer_question_with_dataframe(
    *,
    df: pd.DataFrame,
    question: str,
    model: str | None,
) -> str:
    if not question.strip():
        raise ValueError("Question is required")

    working_df = df.copy()
    if len(working_df) > 5000:
        working_df = working_df.head(5000)

    # Pandas agent relies on Python REPL tools for dataframe reasoning.
    agent = create_pandas_dataframe_agent(
        _model_llm(model),
        working_df,
        verbose=False,
        allow_dangerous_code=True,
    )
    result = agent.invoke({"input": question.strip()})
    output = result.get("output") if isinstance(result, dict) else str(result)
    return str(output).strip()
