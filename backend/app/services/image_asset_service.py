import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.image_asset import ImageAsset


async def save_uploaded_image_asset(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    storage_url: str,
    mime_type: str,
    original_filename: str | None = None,
    thread_id: uuid.UUID | None = None,
    message_id: uuid.UUID | None = None,
) -> ImageAsset:
    asset = ImageAsset(
        user_id=user_id,
        thread_id=thread_id,
        message_id=message_id,
        source="uploaded",
        storage_url=storage_url,
        mime_type=mime_type,
        original_filename=original_filename,
    )
    db.add(asset)
    await db.commit()
    await db.refresh(asset)
    return asset


async def save_generated_image_asset(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    thread_id: uuid.UUID,
    message_id: uuid.UUID | None,
    storage_url: str,
    prompt: str,
    mime_type: str = "image/png",
) -> ImageAsset:
    asset = ImageAsset(
        user_id=user_id,
        thread_id=thread_id,
        message_id=message_id,
        source="generated",
        storage_url=storage_url,
        mime_type=mime_type,
        prompt=prompt,
    )
    db.add(asset)
    await db.commit()
    await db.refresh(asset)
    return asset


async def get_thread_image_assets(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    thread_id: uuid.UUID,
) -> list[ImageAsset]:
    result = await db.execute(
        select(ImageAsset)
        .where(ImageAsset.user_id == user_id, ImageAsset.thread_id == thread_id)
        .order_by(ImageAsset.created_at.desc())
    )
    return list(result.scalars().all())
