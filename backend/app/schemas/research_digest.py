import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_serializer


class ResearchSessionCreateRequest(BaseModel):
    topic: str = Field(min_length=3)
    include_pdf_reading: bool = False
    max_iterations: int = Field(default=3, ge=1, le=6)
    max_papers_per_iteration: int = Field(default=8, ge=3, le=15)
    model: str | None = None


class ImportantPaper(BaseModel):
    title: str
    arxiv_id: str
    url: str
    published: str | None = None
    quality_score: int
    relevance_note: str


class ResearchDigestReport(BaseModel):
    executive_summary: str
    key_findings: list[str]
    important_papers: list[ImportantPaper]
    emerging_trends: list[str]
    contradictions: list[str]
    open_problems: list[str]
    future_directions: list[str]
    references: list[str]


class ResearchSessionResponse(BaseModel):
    id: uuid.UUID
    topic: str
    model: str | None
    include_pdf_reading: bool
    max_iterations: int
    max_papers_per_iteration: int
    status: str
    iterations_completed: int
    error_message: str | None
    report: ResearchDigestReport | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_serializer("created_at", "updated_at")
    def serialize_datetime(self, value: datetime) -> str:
        return value.isoformat() if value else None


class ResearchUpdateResponse(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    step_index: int
    event_type: str
    payload: dict
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_serializer("created_at")
    def serialize_datetime(self, value: datetime) -> str:
        return value.isoformat() if value else None
