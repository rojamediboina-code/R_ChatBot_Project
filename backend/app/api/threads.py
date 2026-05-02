import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session
from app.models.user import User
from app.schemas.thread import (
    MessageResponse,
    ThreadCreateRequest,
    ThreadResponse,
    ThreadUpdateRequest,
)
from app.services.auth_service import get_current_user
from app.services.thread_service import (
    create_thread,
    delete_thread,
    get_thread,
    get_thread_messages,
    get_threads,
    rename_thread,
)

router = APIRouter(prefix="/api/threads", tags=["threads"])


@router.get("", response_model=list[ThreadResponse])
async def list_threads(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> list[ThreadResponse]:
    threads = await get_threads(db, current_user.id)
    return [ThreadResponse.model_validate(t) for t in threads]


@router.post("", response_model=ThreadResponse)
async def create_new_thread(
    body: ThreadCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> ThreadResponse:
    title = body.title[:100].strip() or "New Chat"
    thread = await create_thread(db, current_user.id, title)
    return ThreadResponse.model_validate(thread)


@router.patch("/{thread_id}", response_model=ThreadResponse)
async def update_thread(
    thread_id: uuid.UUID,
    body: ThreadUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> ThreadResponse:
    thread = await rename_thread(db, thread_id, current_user.id, body.title)
    return ThreadResponse.model_validate(thread)


@router.delete("/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_thread(
    thread_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> Response:
    await delete_thread(db, thread_id, current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{thread_id}/messages", response_model=list[MessageResponse])
async def get_messages(
    thread_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> list[MessageResponse]:
    await get_thread(db, thread_id, current_user.id)
    messages = await get_thread_messages(db, thread_id)
    return [MessageResponse.model_validate(m) for m in messages]
