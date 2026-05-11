import json
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.ai.rag.document_processor import can_index, extract_text_chunks
from app.ai.rag.vector_store import delete_thread_collection, index_file, list_indexed_files
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.user import User
from app.schemas.chat import (
    ChatRequest,
    ImageAssetResponse,
    ImageGenerationRequest,
    ImageGenerationResponse,
    ThreadImagesResponse,
)
from app.services.auth_service import get_current_user
from app.services.chat_service import (
    generate_ai_thread_title,
    generate_image_url,
    stream_chat_response,
)
from app.services.image_asset_service import get_thread_image_assets, save_generated_image_asset
from app.services.thread_attachment_service import (
    build_attachment_context,
    get_thread_attachments,
    get_recent_thread_attachments,
)
from app.services.thread_service import (
    get_thread,
    get_recent_thread_messages,
    save_message,
    touch_thread,
    update_thread_title,
)

router = APIRouter(prefix="/api/chat", tags=["chat"])

_DOC_MIME_TO_EXT: dict[str, str] = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/msword": ".doc",
    "text/plain": ".txt",
    "text/csv": ".csv",
    "application/csv": ".csv",
    "application/vnd.ms-excel": ".xls",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
}


def _get_upload_dir() -> Path:
    base = Path(settings.UPLOAD_DIR).expanduser() if settings.UPLOAD_DIR else Path("uploads")
    base.mkdir(parents=True, exist_ok=True)
    return base


def _resolve_attachment_path(storage_url: str) -> Path | None:
    marker = "/api/uploads/"
    if marker not in storage_url:
        return None
    filename = storage_url.split(marker, 1)[1].split("?", 1)[0].strip("/")
    if not filename:
        return None
    return _get_upload_dir() / filename


def _guess_attachment_ext(original_filename: str | None, mime_type: str, storage_url: str) -> str:
    if original_filename:
        ext = Path(original_filename).suffix.lower()
        if ext:
            return ext

    path = _resolve_attachment_path(storage_url)
    if path is not None:
        ext = path.suffix.lower()
        if ext:
            return ext

    return _DOC_MIME_TO_EXT.get(mime_type.lower(), "")


def _serialize_user_message(content: str, attachments: list) -> str:
    cleaned = content.strip()
    if not attachments:
        return cleaned

    lines = [cleaned] if cleaned else []
    lines.append("\nAttached items:")
    for att in attachments:
        kind = (att.kind or "attachment").lower()
        name = att.name or kind
        lines.append(f"- {kind}: {name}")
    return "\n".join(lines)


@router.post("/{thread_id}", response_class=StreamingResponse)
async def chat(
    thread_id: uuid.UUID,
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    async def generate():
        async with SessionLocal() as db:
            await get_thread(db, thread_id, current_user.id)
            history = await get_recent_thread_messages(db, thread_id, conversation_count=5)
            attachments = await get_recent_thread_attachments(
                db,
                user_id=current_user.id,
                thread_id=thread_id,
                limit=10,
            )
            attachment_context = build_attachment_context(attachments)

            if not history:
                title = await generate_ai_thread_title(request.content, current_user.email)
                await update_thread_title(db, thread_id, title)

            user_message_for_history = _serialize_user_message(request.content, request.attachments)
            await save_message(db, thread_id, "user", user_message_for_history)

            attachment_payload = [a.model_dump() for a in request.attachments]

            full_response = ""
            async for token in stream_chat_response(
                history,
                request.content,
                current_user.email,
                model=request.model,
                thread_id=thread_id,
                attachment_context=attachment_context,
                attachments=attachment_payload,
            ):
                full_response += token
                yield f"data: {json.dumps(token)}\n\n"

            await save_message(db, thread_id, "assistant", full_response)
            await touch_thread(db, thread_id)

        yield "data: [DONE]\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


@router.post("/{thread_id}/image", response_model=ImageGenerationResponse)
async def generate_image(
    thread_id: uuid.UUID,
    request: ImageGenerationRequest,
    current_user: User = Depends(get_current_user),
) -> ImageGenerationResponse:
    prompt = request.prompt.strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="Prompt is required for image generation.")

    async with SessionLocal() as db:
        await get_thread(db, thread_id, current_user.id)
        history = await get_recent_thread_messages(db, thread_id, conversation_count=5)

        if not history:
            title = await generate_ai_thread_title(prompt, current_user.email)
            await update_thread_title(db, thread_id, title)

        user_text = f"Generate an image: {prompt}"
        await save_message(db, thread_id, "user", user_text)

        image_url, used_model = await generate_image_url(
            image_prompt=prompt,
            user_email=current_user.email,
            model=request.model,
            style=request.style,
            size=request.size,
        )
        assistant_content = (
            f"Generated image using {used_model}.\n\n"
            f"![Generated image]({image_url})"
        )

        assistant_message = await save_message(db, thread_id, "assistant", assistant_content)
        await save_generated_image_asset(
            db,
            user_id=current_user.id,
            thread_id=thread_id,
            message_id=assistant_message.id,
            storage_url=image_url,
            prompt=prompt,
        )
        await touch_thread(db, thread_id)

    return ImageGenerationResponse(
        image_url=image_url,
        prompt=prompt,
        model=used_model,
        assistant_content=assistant_content,
    )


@router.get("/{thread_id}/rag")
async def get_rag_files(
    thread_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Return the list of documents indexed in this thread's RAG context."""
    async with SessionLocal() as db:
        await get_thread(db, thread_id, current_user.id)  # ownership check

    files = await list_indexed_files(thread_id)
    return {"files": files}


@router.get("/{thread_id}/images", response_model=ThreadImagesResponse)
async def get_thread_images(
    thread_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
) -> ThreadImagesResponse:
    async with SessionLocal() as db:
        await get_thread(db, thread_id, current_user.id)  # ownership check
        images = await get_thread_image_assets(
            db,
            user_id=current_user.id,
            thread_id=thread_id,
        )

    return ThreadImagesResponse(images=[ImageAssetResponse.model_validate(i) for i in images])


@router.post("/{thread_id}/rag/reindex")
async def reindex_thread_documents(
    thread_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Rebuild the thread's RAG index from persisted uploaded documents."""
    async with SessionLocal() as db:
        await get_thread(db, thread_id, current_user.id)  # ownership check
        attachments = await get_thread_attachments(
            db,
            user_id=current_user.id,
            thread_id=thread_id,
            kind="document",
        )

    if not attachments:
        return {
            "indexed_files": 0,
            "indexed_chunks": 0,
            "skipped_files": 0,
            "files": [],
        }

    # Start clean to avoid duplicates from previous random file IDs.
    await delete_thread_collection(thread_id)

    indexed_files = 0
    indexed_chunks = 0
    skipped_files = 0

    for attachment in attachments:
        path = _resolve_attachment_path(attachment.storage_url)
        ext = _guess_attachment_ext(
            attachment.original_filename,
            attachment.mime_type,
            attachment.storage_url,
        )

        if path is None or not path.exists() or not can_index(ext):
            skipped_files += 1
            continue

        try:
            data = path.read_bytes()
        except Exception:
            skipped_files += 1
            continue

        chunks = extract_text_chunks(data, ext)
        if not chunks:
            skipped_files += 1
            continue

        try:
            await index_file(
                thread_id,
                file_id=str(attachment.id),
                filename=attachment.original_filename or path.name,
                chunks=chunks,
            )
            indexed_files += 1
            indexed_chunks += len(chunks)
        except Exception:
            skipped_files += 1

    files = await list_indexed_files(thread_id)
    return {
        "indexed_files": indexed_files,
        "indexed_chunks": indexed_chunks,
        "skipped_files": skipped_files,
        "files": files,
    }
