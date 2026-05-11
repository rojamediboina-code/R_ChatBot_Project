import uuid
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.message import Message
from app.models.thread import Thread


def normalize_thread_title(content: str, max_words: int = 8, max_chars: int = 100) -> str:
    cleaned = " ".join(content.split()).strip()
    if not cleaned:
        return "New Chat"

    # Trim punctuation-like edges and keep the title short and readable.
    cleaned = cleaned.strip(" .,:;!?-_\"'`()[]{}")
    if not cleaned:
        return "New Chat"

    words = cleaned.split(" ")
    title = " ".join(words[:max_words])
    return title[:max_chars] or "New Chat"


def generate_auto_thread_title(content: str) -> str:
    return normalize_thread_title(content)


async def create_thread(db: AsyncSession, user_id: uuid.UUID, title: str = "New Chat") -> Thread:
    thread = Thread(user_id=user_id, title=title)
    db.add(thread)
    await db.commit()
    await db.refresh(thread)
    return thread


async def get_threads(db: AsyncSession, user_id: uuid.UUID) -> list[Thread]:
    result = await db.execute(
        select(Thread).where(Thread.user_id == user_id).order_by(Thread.updated_at.desc())
    )
    return list(result.scalars().all())


async def get_thread(db: AsyncSession, thread_id: uuid.UUID, user_id: uuid.UUID) -> Thread:
    result = await db.execute(
        select(Thread).where(Thread.id == thread_id, Thread.user_id == user_id)
    )
    thread = result.scalar_one_or_none()
    if not thread:
        raise HTTPException(
            status_code=404, detail={"error": "not_found", "message": "Thread not found"}
        )
    return thread


async def get_thread_messages(db: AsyncSession, thread_id: uuid.UUID) -> list[Message]:
    result = await db.execute(
        select(Message).where(Message.thread_id == thread_id).order_by(Message.created_at)
    )
    return list(result.scalars().all())


async def get_recent_thread_messages(
    db: AsyncSession,
    thread_id: uuid.UUID,
    conversation_count: int = 5,
) -> list[Message]:
    message_limit = max(conversation_count * 2, 0)
    if message_limit == 0:
        return []

    result = await db.execute(
        select(Message)
        .where(Message.thread_id == thread_id)
        .order_by(Message.created_at.desc())
        .limit(message_limit)
    )
    recent_messages = list(result.scalars().all())
    return list(reversed(recent_messages))


async def save_message(
    db: AsyncSession, thread_id: uuid.UUID, role: str, content: str
) -> Message:
    message = Message(thread_id=thread_id, role=role, content=content)
    db.add(message)
    await db.commit()
    await db.refresh(message)
    return message


async def update_thread_title(db: AsyncSession, thread_id: uuid.UUID, title: str) -> None:
    await db.execute(
        update(Thread)
        .where(Thread.id == thread_id)
        .values(title=title[:100], updated_at=datetime.now(timezone.utc))
    )
    await db.commit()


async def touch_thread(db: AsyncSession, thread_id: uuid.UUID) -> None:
    await db.execute(
        update(Thread)
        .where(Thread.id == thread_id)
        .values(updated_at=datetime.now(timezone.utc))
    )
    await db.commit()


async def rename_thread(
    db: AsyncSession, thread_id: uuid.UUID, user_id: uuid.UUID, title: str
) -> Thread:
    thread = await get_thread(db, thread_id, user_id)
    thread.title = normalize_thread_title(title, max_words=20)
    thread.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(thread)
    return thread


async def delete_thread(db: AsyncSession, thread_id: uuid.UUID, user_id: uuid.UUID) -> None:
    await get_thread(db, thread_id, user_id)
    await db.execute(delete(Thread).where(Thread.id == thread_id, Thread.user_id == user_id))
    await db.commit()
