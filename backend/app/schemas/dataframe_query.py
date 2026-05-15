from pydantic import BaseModel, Field


class DataFrameQueryResponse(BaseModel):
    answer: str
    source_type: str
    source_name: str
    row_count: int
    column_count: int
    columns: list[str]
    error: str | None = None


class DataFrameQueryInput(BaseModel):
    question: str = Field(min_length=1)
    model: str | None = None
    google_sheet_id: str | None = None
    google_sheet_url: str | None = None
    worksheet: str | None = None
