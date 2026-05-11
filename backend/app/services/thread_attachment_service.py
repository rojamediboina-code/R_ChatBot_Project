import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.thread_attachment import ThreadAttachment


async def save_thread_attachment(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    thread_id: uuid.UUID,
    kind: str,
    storage_url: str,
    mime_type: str,
    original_filename: str | None = None,
    message_id: uuid.UUID | None = None,
) -> ThreadAttachment:
    attachment = ThreadAttachment(
        user_id=user_id,
        thread_id=thread_id,
        message_id=message_id,
        kind=kind,
        storage_url=storage_url,
        mime_type=mime_type,
        original_filename=original_filename,
    )
    db.add(attachment)
    await db.commit()
    await db.refresh(attachment)
    return attachment


async def get_recent_thread_attachments(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    thread_id: uuid.UUID,
    limit: int = 10,
) -> list[ThreadAttachment]:
    result = await db.execute(
        select(ThreadAttachment)
        .where(
            ThreadAttachment.user_id == user_id,
            ThreadAttachment.thread_id == thread_id,
        )
        .order_by(ThreadAttachment.created_at.desc())
        .limit(limit)
    )
    return list(result.scalars().all())


async def get_thread_attachments(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    thread_id: uuid.UUID,
    kind: str | None = None,
) -> list[ThreadAttachment]:
    query = (
        select(ThreadAttachment)
        .where(
            ThreadAttachment.user_id == user_id,
            ThreadAttachment.thread_id == thread_id,
        )
        .order_by(ThreadAttachment.created_at.asc())
    )
    if kind:
        query = query.where(ThreadAttachment.kind == kind)

    result = await db.execute(query)
    return list(result.scalars().all())


def build_attachment_context(attachments: list[ThreadAttachment]) -> str:
    if not attachments:
        return ""

    lines = [
        "The user has uploaded the following files in this chat thread. Use them when relevant:",
    ]
    for a in attachments:
        name = a.original_filename or "file"
        lines.append(f"- [{a.kind}] {name} ({a.mime_type}) at {a.storage_url}")

    return "\n".join(lines)
