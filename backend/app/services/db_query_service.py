import json
import time
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal

from fastapi import HTTPException
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from sqlalchemy import text

from app.ai.llm import llm
from app.core.config import settings
from app.db.session import engine


SCHEMA_CACHE_TTL_SECONDS = 300
MAX_RESULT_ROWS = 100
FORBIDDEN_KEYWORDS = {
    "DROP",
    "DELETE",
    "UPDATE",
    "INSERT",
    "ALTER",
    "CREATE",
    "TRUNCATE",
    "EXEC",
    "EXECUTE",
    "GRANT",
    "REVOKE",
    "COPY",
    "INTO",
    "MERGE",
    "REPLACE",
}

_schema_cache: dict | None = None
_schema_cache_time = 0.0


def _strip_code_fences(content: str) -> str:
    cleaned = content.strip()
    if cleaned.startswith("```") and cleaned.endswith("```"):
        lines = cleaned.splitlines()
        if len(lines) >= 3:
            cleaned = "\n".join(lines[1:-1]).strip()
    return cleaned


def _build_llm(model: str | None) -> ChatOpenAI:
    if not model or model == settings.LLM_MODEL:
        return llm
    return ChatOpenAI(
        model=model,
        base_url=settings.LITELLM_PROXY_URL,
        api_key=settings.LITELLM_API_KEY,
        timeout=30,
        max_retries=2,
    )


async def get_database_schema() -> dict:
    global _schema_cache, _schema_cache_time

    now = time.time()
    if _schema_cache is not None and (now - _schema_cache_time) < SCHEMA_CACHE_TTL_SECONDS:
        return _schema_cache

    query = text(
        """
        SELECT table_name, column_name, data_type, is_nullable
        FROM information_schema.columns
        WHERE table_schema = 'public'
        ORDER BY table_name, ordinal_position
        """
    )

    async with engine.connect() as conn:
        result = await conn.execute(query)
        rows = result.mappings().all()

    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[row["table_name"]].append(
            {
                "column_name": row["column_name"],
                "data_type": row["data_type"],
                "is_nullable": row["is_nullable"] == "YES",
            }
        )

    schema = {
        "tables": [
            {
                "table_name": table_name,
                "columns": columns,
            }
            for table_name, columns in grouped.items()
        ]
    }
    _schema_cache = schema
    _schema_cache_time = now
    return schema


def _format_schema_for_prompt(schema: dict) -> str:
    blocks = []
    for table in schema.get("tables", []):
        column_lines = [
            f"  {column['column_name']} {column['data_type']}{'' if column['is_nullable'] else ' NOT NULL'}"
            for column in table["columns"]
        ]
        blocks.append(f"Table: {table['table_name']}\nColumns:\n" + "\n".join(column_lines))
    return "\n\n".join(blocks)


async def generate_sql_from_question(question: str, model: str | None = None) -> tuple[str, str]:
    schema = await get_database_schema()
    if not schema.get("tables"):
        raise HTTPException(status_code=500, detail="No tables found in the connected database.")

    system_prompt = (
        "You are an expert PostgreSQL assistant. Convert natural language to a safe PostgreSQL SELECT query. "
        "Rules: output valid JSON only with keys sql and explanation. Generate only a single SELECT statement. "
        "Never use INSERT, UPDATE, DELETE, DROP, ALTER, CREATE, TRUNCATE, MERGE, GRANT, REVOKE, EXEC, or comments. "
        f"Always LIMIT results to {MAX_RESULT_ROWS} rows unless the user explicitly requests fewer. "
        "If the question cannot be answered from the schema, return sql as an empty string and explain why.\n\n"
        f"DATABASE SCHEMA:\n{_format_schema_for_prompt(schema)}"
    )

    response = await _build_llm(model).ainvoke(
        [
            SystemMessage(content=system_prompt),
            HumanMessage(content=question.strip()),
        ]
    )

    raw = response.content if isinstance(response.content, str) else "".join(
        part.get("text", "") for part in response.content if isinstance(part, dict)
    )
    try:
        payload = json.loads(_strip_code_fences(raw))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=502, detail=f"LLM returned invalid JSON: {raw}") from exc

    sql = (payload.get("sql") or "").strip()
    explanation = (payload.get("explanation") or "").strip() or "Query generated successfully."
    return sql, explanation


def validate_sql(sql: str) -> None:
    normalized = sql.strip()
    upper_sql = normalized.upper()

    if not normalized:
        raise HTTPException(status_code=400, detail="No SQL was generated for this question.")
    if not upper_sql.startswith("SELECT"):
        raise HTTPException(status_code=400, detail="Only SELECT queries are allowed.")
    if "--" in normalized or "/*" in normalized:
        raise HTTPException(status_code=400, detail="SQL comments are not allowed.")

    statements = [part.strip() for part in normalized.split(";") if part.strip()]
    if len(statements) > 1:
        raise HTTPException(status_code=400, detail="Multiple SQL statements are not allowed.")

    for keyword in FORBIDDEN_KEYWORDS:
        if f" {keyword} " in f" {upper_sql} ":
            raise HTTPException(status_code=400, detail=f"Forbidden SQL keyword detected: {keyword}")


def _normalize_value(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


async def execute_sql(sql: str) -> tuple[list[str], list[dict], int]:
    started = time.perf_counter()
    async with engine.connect() as conn:
        result = await conn.execute(text(sql))
        mappings = result.mappings().all()

    rows = [
        {key: _normalize_value(value) for key, value in row.items()}
        for row in mappings
    ]
    columns = list(rows[0].keys()) if rows else list(result.keys())
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    return columns, rows, elapsed_ms
