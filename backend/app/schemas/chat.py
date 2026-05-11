import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_serializer


class ChatAttachment(BaseModel):
    kind: str
    url: str | None = None
    name: str | None = None
    mime_type: str | None = None


class ChatRequest(BaseModel):
    content: str
    model: str | None = None
    attachments: list[ChatAttachment] = []


class ImageGenerationRequest(BaseModel):
    prompt: str
    model: str | None = None
    style: str | None = None
    size: str | None = None


class ImageGenerationResponse(BaseModel):
    image_url: str
    prompt: str
    model: str
    assistant_content: str


class ImageAssetResponse(BaseModel):
    id: uuid.UUID
    thread_id: uuid.UUID | None
    message_id: uuid.UUID | None
    source: str
    storage_url: str
    mime_type: str
    original_filename: str | None
    prompt: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_serializer("created_at")
    def serialize_datetime(self, value: datetime) -> str:
        return value.isoformat() if value else None


class ThreadImagesResponse(BaseModel):
    images: list[ImageAssetResponse]
