import json
import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.db.session import SessionLocal
from app.models.user import User
from app.schemas.chat import ChatRequest
from app.services.auth_service import get_current_user
from app.services.chat_service import generate_ai_thread_title, stream_chat_response
from app.services.thread_service import (
    get_thread,
    get_thread_messages,
    save_message,
    touch_thread,
    update_thread_title,
)

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("/{thread_id}", response_class=StreamingResponse)
async def chat(
    thread_id: uuid.UUID,
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    async def generate():
        async with SessionLocal() as db:
            await get_thread(db, thread_id, current_user.id)
            history = await get_thread_messages(db, thread_id)

            if not history:
                title = await generate_ai_thread_title(request.content, current_user.email)
                await update_thread_title(db, thread_id, title)

            await save_message(db, thread_id, "user", request.content)

            full_response = ""
            async for token in stream_chat_response(
                history, request.content, current_user.email
            ):
                full_response += token
                yield f"data: {json.dumps(token)}\n\n"

            await save_message(db, thread_id, "assistant", full_response)
            await touch_thread(db, thread_id)

        yield "data: [DONE]\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")
