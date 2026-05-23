import asyncio

from fastapi import APIRouter, Depends

from app.ai.llm import openai_client
from app.models.user import User
from app.services.auth_service import get_current_user

router = APIRouter(prefix="/api/models", tags=["models"])

# Models that are purely for embeddings or image generation and should not
# appear in the chat model selector.
_EXCLUDE_PREFIXES = (
    "text-embedding",
    "embedding",
    "dall-e",
    "whisper",
    "tts",
)
_EXCLUDE_SUBSTRINGS = (
    "embedding",
    "imagen",
    "image-generation",
    "redacted_thinking",
    "thinking",
    "whisper",
)


def _is_chat_model(model_id: str) -> bool:
    lower = model_id.lower()
    return (
        not any(lower.startswith(p) for p in _EXCLUDE_PREFIXES)
        and not any(part in lower for part in _EXCLUDE_SUBSTRINGS)
    )


@router.get("")
async def list_models(
    current_user: User = Depends(get_current_user),
) -> dict[str, list[str]]:
    """Return the list of chat-capable model IDs available on the LiteLLM proxy."""
    try:
        response = await asyncio.to_thread(openai_client.models.list)
        model_ids = sorted(
            m.id for m in response.data if _is_chat_model(m.id)
        )
    except Exception:
        # If the proxy is unreachable return an empty list so the UI degrades
        # gracefully without raising a 500.
        model_ids = []
    return {"models": model_ids}
