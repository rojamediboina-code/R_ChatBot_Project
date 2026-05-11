import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.rag.document_processor import can_index, extract_text_chunks
from app.ai.rag.vector_store import index_file
from app.core.config import settings
from app.db.session import get_db_session
from app.models.user import User
from app.services.auth_service import get_current_user
from app.services.image_asset_service import save_uploaded_image_asset
from app.services.thread_attachment_service import save_thread_attachment
from app.services.thread_service import get_thread

router = APIRouter(prefix="/api/upload", tags=["upload"])

# Map of allowed MIME types → canonical file extension
_ALLOWED: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "video/ogg": ".ogv",
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/msword": ".doc",
    "text/csv": ".csv",
    "application/csv": ".csv",
    "text/plain": ".txt",
    "application/vnd.ms-excel": ".xls",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
}

_KIND_BY_MIME_PREFIX: dict[str, str] = {
    "image/": "image",
    "video/": "video",
}


def _kind_for_content_type(content_type: str) -> str:
    for prefix, kind in _KIND_BY_MIME_PREFIX.items():
        if content_type.startswith(prefix):
            return kind
    return "document"


def _get_upload_dir() -> Path:
    base = Path(settings.UPLOAD_DIR).expanduser() if settings.UPLOAD_DIR else Path("uploads")
    base.mkdir(parents=True, exist_ok=True)
    return base


async def _index_in_background(
    thread_id: uuid.UUID,
    file_id: str,
    original_name: str,
    data: bytes,
    ext: str,
) -> None:
    """Extract text from the uploaded file and store embeddings in ChromaDB."""
    chunks = extract_text_chunks(data, ext)
    if chunks:
        await index_file(thread_id, file_id, original_name, chunks)


@router.post("")
async def upload_file(
    background_tasks: BackgroundTasks,
    file: UploadFile,
    thread_id: str | None = Form(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> dict:
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    ext = _ALLOWED.get(content_type)
    if ext is None:
        raise HTTPException(
            status_code=415,
            detail=(
                "Unsupported file type. Allowed: JPEG, PNG, GIF, WEBP, "
                "MP4, WEBM, OGV, PDF, DOCX, DOC, TXT, CSV, XLS, XLSX."
            ),
        )

    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    data = await file.read()
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds the {settings.MAX_UPLOAD_MB} MB limit.",
        )

    # Use a UUID filename to prevent path traversal and name collisions.
    file_id = str(uuid.uuid4())
    filename = f"{file_id}{ext}"
    dest = _get_upload_dir() / filename
    dest.write_bytes(data)

    thread_uuid: uuid.UUID | None = None
    if thread_id:
        try:
            thread_uuid = uuid.UUID(thread_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid thread_id") from exc
        await get_thread(db, thread_uuid, current_user.id)

    # If a thread context was provided and the file type is indexable, kick off
    # RAG indexing as a background task so the upload response is immediate.
    indexed = False
    if thread_uuid and can_index(ext):
        original_name = file.filename or filename
        background_tasks.add_task(
            _index_in_background, thread_uuid, file_id, original_name, data, ext
        )
        indexed = True

    if thread_uuid is not None:
        await save_thread_attachment(
            db,
            user_id=current_user.id,
            thread_id=thread_uuid,
            kind=_kind_for_content_type(content_type),
            storage_url=f"/api/uploads/{filename}",
            mime_type=content_type,
            original_filename=file.filename,
        )

    # Persist uploaded images in the database for traceability and retrieval.
    if content_type.startswith("image/"):
        await save_uploaded_image_asset(
            db,
            user_id=current_user.id,
            thread_id=thread_uuid,
            storage_url=f"/api/uploads/{filename}",
            mime_type=content_type,
            original_filename=file.filename,
        )

    return {"url": f"/api/uploads/{filename}", "indexed": indexed, "file_id": file_id}
