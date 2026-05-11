from pydantic import BaseModel, Field


class DatabaseQueryRequest(BaseModel):
    question: str = Field(min_length=1)
    model: str | None = None


class DatabaseQueryResult(BaseModel):
    columns: list[str]
    rows: list[dict]
    row_count: int
    execution_time_ms: int


class DatabaseQueryResponse(BaseModel):
    sql: str
    explanation: str
    results: DatabaseQueryResult | None = None
    error: str | None = None
