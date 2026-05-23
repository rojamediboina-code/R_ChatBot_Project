import asyncio
import base64
import mimetypes
import re
import uuid
from pathlib import Path
from typing import AsyncIterator

from fastapi import HTTPException
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from app.ai.chains.chat_chain import chat_chain, prompt
from app.ai.llm import llm, openai_client
from app.ai.rag.vector_store import retrieve_context
from app.core.config import settings
from app.models.message import Message
from app.services.thread_service import generate_auto_thread_title, normalize_thread_title


thread_title_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Generate a concise thread title for the user's first message. "
            "Rules: 2 to 5 words, title case, no emojis, no trailing punctuation, "
            "no quotes, no markdown, no prefixes like Title:. "
            "Style guidance: {style_instruction}. "
            "Return only the title text.",
        ),
        ("human", "{message}"),
    ]
)

thread_title_chain = thread_title_prompt | llm | StrOutputParser()

DEFAULT_IMAGE_MODEL = "gemini/gemini-2.5-flash-image-preview"
ALLOWED_IMAGE_SIZES = {"1024x1024", "1536x1024", "1024x1536"}
_PROVIDER_INTERNAL_BLOCK_TYPES = {
    "reasoning",
    "redacted_thinking",
    "thinking",
}


def get_thread_title_style_instruction() -> str:
    style = settings.THREAD_TITLE_STYLE.strip().lower()
    if style == "formal":
        return "Use professional enterprise wording"
    if style == "technical":
        return "Prefer specific technical terminology when useful"
    return "Keep wording simple and direct"


async def generate_ai_thread_title(first_message: str, user_email: str) -> str:
    fallback = generate_auto_thread_title(first_message)

    try:
        generated = await thread_title_chain.ainvoke(
            {
                "message": first_message,
                "style_instruction": get_thread_title_style_instruction(),
            },
            config={
                "metadata": {
                    "user_email": user_email,
                    "application": settings.APP_NAME,
                    "environment": settings.ENVIRONMENT,
                    "purpose": "thread_title",
                    "title_style": settings.THREAD_TITLE_STYLE,
                }
            },
        )

        if not isinstance(generated, str):
            return fallback

        first_line = generated.splitlines()[0] if generated else ""
        cleaned = first_line.strip().strip("\"'`")
        # Guard against models returning labels like "Title: ...".
        if ":" in cleaned and cleaned.lower().startswith("title"):
            cleaned = cleaned.split(":", 1)[1].strip()

        title = normalize_thread_title(cleaned, max_words=5)
        return title or fallback
    except Exception:
        return fallback


def _build_chain(model: str | None):
    """Return a LangChain chain for the requested model (or the default chain)."""
    if not model or model == settings.LLM_MODEL:
        return chat_chain
    per_request_llm = ChatOpenAI(
        model=model,
        base_url=settings.LITELLM_PROXY_URL,
        api_key=settings.LITELLM_API_KEY,
        timeout=30,
        max_retries=2,
    )
    return prompt | per_request_llm | StrOutputParser()


def _resolve_upload_path(url: str) -> Path | None:
    marker = "/api/uploads/"
    if marker not in url:
        return None
    filename = url.split(marker, 1)[1].split("?", 1)[0].strip("/")
    if not filename:
        return None
    return _get_upload_dir() / filename


def _guess_mime_type(url: str, declared_mime: str | None = None) -> str:
    if declared_mime:
        return declared_mime
    guessed, _ = mimetypes.guess_type(url)
    return guessed or "image/png"


def _content_to_text(content: object) -> str:
    """Extract user-visible text and drop provider-private content blocks."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return "" if content is None else str(content)

    parts: list[str] = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
            continue
        if not isinstance(block, dict):
            continue

        block_type = str(block.get("type") or "").lower()
        if block_type in _PROVIDER_INTERNAL_BLOCK_TYPES:
            continue

        text = block.get("text")
        if text is None:
            text = block.get("content")
        if text is not None:
            parts.append(str(text))

    return "".join(parts)


def _sanitize_chat_content(content: object, *, allow_images: bool = False) -> str | list[dict]:
    """Keep only content block shapes accepted by OpenAI-compatible chat APIs."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return _content_to_text(content)

    blocks: list[dict] = []
    for block in content:
        if isinstance(block, str):
            if block:
                blocks.append({"type": "text", "text": block})
            continue
        if not isinstance(block, dict):
            continue

        block_type = str(block.get("type") or "").lower()
        if block_type in _PROVIDER_INTERNAL_BLOCK_TYPES:
            continue

        if block_type in {"text", "input_text", "output_text"}:
            blocks.append({"type": "text", "text": str(block.get("text") or "")})
            continue

        if allow_images and block_type in {"image_url", "input_image"}:
            image_url = block.get("image_url")
            if isinstance(image_url, dict) and image_url.get("url"):
                blocks.append({"type": "image_url", "image_url": {"url": str(image_url["url"])}})
                continue
            if isinstance(image_url, str):
                blocks.append({"type": "image_url", "image_url": {"url": image_url}})
                continue
            if block.get("url"):
                blocks.append({"type": "image_url", "image_url": {"url": str(block["url"])}})
                continue

        text = block.get("text") or block.get("content")
        if text:
            blocks.append({"type": "text", "text": str(text)})

    if not blocks:
        return ""
    if all(block["type"] == "text" for block in blocks):
        return "".join(block["text"] for block in blocks)
    return blocks


def _build_current_user_content(
    text: str,
    attachments: list[dict] | None = None,
) -> str | list[dict]:
    content_text = text.strip()
    if not attachments:
        return content_text

    blocks: list[dict] = [{"type": "text", "text": content_text}]
    for att in attachments:
        if (att.get("kind") or "").lower() != "image":
            continue
        url = att.get("url")
        if not url:
            continue

        image_url = url
        local_path = _resolve_upload_path(url)
        if local_path is not None and local_path.exists():
            mime_type = _guess_mime_type(url, att.get("mime_type"))
            b64 = base64.b64encode(local_path.read_bytes()).decode("ascii")
            image_url = f"data:{mime_type};base64,{b64}"

        blocks.append({"type": "image_url", "image_url": {"url": image_url}})

    # If no usable image blocks were added, keep plain text.
    if len(blocks) == 1:
        return content_text
    return _sanitize_chat_content(blocks, allow_images=True)


def _extract_source_ids_from_context(rag_context: str) -> set[str]:
    return set(re.findall(r"\[(S\d+)\s\|", rag_context))


def _extract_source_ids_from_text(text: str) -> set[str]:
    return set(re.findall(r"\[(S\d+)\]", text))


def _extract_sources_line_ids(text: str) -> set[str]:
    match = re.search(r"(?im)^sources:\s*(.+)$", text)
    if not match:
        return set()
    return set(re.findall(r"S\d+", match.group(1)))


def _is_citation_valid(answer: str, allowed_source_ids: set[str]) -> bool:
    if not allowed_source_ids:
        return True
    cited_inline = _extract_source_ids_from_text(answer)
    cited_line = _extract_sources_line_ids(answer)
    if not cited_inline or not cited_line:
        return False
    if not cited_inline.issubset(allowed_source_ids):
        return False
    if not cited_line.issubset(allowed_source_ids):
        return False
    return cited_inline == cited_line


def _chunk_for_streaming(text: str, chunk_size: int = 64) -> list[str]:
    if not text:
        return []
    return [text[i:i + chunk_size] for i in range(0, len(text), chunk_size)]


async def stream_chat_response(
    history: list[Message],
    new_content: str,
    user_email: str,
    model: str | None = None,
    thread_id: uuid.UUID | None = None,
    attachment_context: str | None = None,
    attachments: list[dict] | None = None,
) -> AsyncIterator[str]:
    # Retrieve relevant document context for this thread (empty string if none).
    rag_context = ""
    if thread_id is not None:
        try:
            rag_context = await retrieve_context(thread_id, new_content)
        except Exception:
            rag_context = ""

    lc_messages = []

    # Inject RAG context as an extra system message before the conversation history.
    if rag_context:
        lc_messages.append(SystemMessage(content=rag_context))
    if attachment_context:
        lc_messages.append(SystemMessage(content=attachment_context))
    base_instruction = (
        "Answer only from provided conversation, uploaded document context, and attached images. "
        "If the evidence is insufficient, say you don't have enough information and ask a concise "
        "follow-up. Do not guess."
    )
    if rag_context:
        base_instruction += (
            " When using document context, include inline citations like [S1] tied to source IDs "
            "from context and end with a 'Sources:' line listing only the cited source IDs."
        )
    lc_messages.append(SystemMessage(content=base_instruction))

    for msg in history:
        if msg.role == "user":
            lc_messages.append(HumanMessage(content=_sanitize_chat_content(msg.content)))
        else:
            lc_messages.append(AIMessage(content=_content_to_text(msg.content)))
    lc_messages.append(HumanMessage(content=_build_current_user_content(new_content, attachments)))

    chain = _build_chain(model)
    config = {
        "metadata": {
            "user_email": user_email,
            "application": settings.APP_NAME,
            "environment": settings.ENVIRONMENT,
            "model": model or settings.LLM_MODEL,
        }
    }

    enforce_citations = bool(rag_context) and bool(settings.RAG_ENFORCE_CITATIONS)
    if not enforce_citations:
        async for token in chain.astream({"messages": lc_messages}, config=config):
            if not isinstance(token, str):
                token = _content_to_text(token)
            yield token
        return

    first_answer = await chain.ainvoke({"messages": lc_messages}, config=config)
    if not isinstance(first_answer, str):
        first_answer = _content_to_text(first_answer)

    allowed_source_ids = _extract_source_ids_from_context(rag_context)
    final_answer = first_answer

    if not _is_citation_valid(first_answer, allowed_source_ids):
        repair_messages = [
            *lc_messages,
            AIMessage(content=first_answer),
            HumanMessage(
                content=(
                    "Rewrite the previous answer to be strictly source-grounded. "
                    "Rules: add inline citations like [S1] for every factual claim from documents, "
                    "and end with exactly one line: Sources: Sx, Sy. "
                    "Only use source IDs that exist in context."
                )
            ),
        ]
        repaired = await chain.ainvoke({"messages": repair_messages}, config=config)
        if isinstance(repaired, str):
            final_answer = repaired
        else:
            final_answer = _content_to_text(repaired)

    if not _is_citation_valid(final_answer, allowed_source_ids):
        final_answer = (
            "I couldn't produce a citation-grounded answer from the current retrieved context. "
            "Please refine your question or re-index files and try again.\n\n"
            "Sources: " + (", ".join(sorted(allowed_source_ids)) if allowed_source_ids else "none")
        )

    for token in _chunk_for_streaming(final_answer):
        yield token


def _get_upload_dir() -> Path:
    base = Path(settings.UPLOAD_DIR).expanduser() if settings.UPLOAD_DIR else Path("uploads")
    base.mkdir(parents=True, exist_ok=True)
    return base


def _select_image_model(request_model: str | None) -> str:
    configured = settings.IMAGE_GEN_MODEL.strip() if settings.IMAGE_GEN_MODEL else ""
    return (request_model or configured or DEFAULT_IMAGE_MODEL).strip()


def _persist_b64_image(b64_data: str) -> str:
    image_bytes = base64.b64decode(b64_data)
    filename = f"{uuid.uuid4()}.png"
    path = _get_upload_dir() / filename
    path.write_bytes(image_bytes)
    return f"/api/uploads/{filename}"


async def generate_image_url(
    image_prompt: str,
    user_email: str,
    model: str | None = None,
    style: str | None = None,
    size: str | None = None,
) -> tuple[str, str]:
    selected_model = _select_image_model(model)
    selected_size = size if size in ALLOWED_IMAGE_SIZES else "1024x1024"

    # Keep style in the natural language prompt so it works consistently across
    # OpenAI-compatible gateways and Gemini providers.
    enhanced_prompt = image_prompt
    if style:
        enhanced_prompt = f"{image_prompt}\nStyle: {style}"

    def _call_images_api():
        return openai_client.images.generate(
            model=selected_model,
            prompt=enhanced_prompt,
            size=selected_size,
        )

    try:
        result = await asyncio.to_thread(_call_images_api)
        data = result.data[0] if getattr(result, "data", None) else None
        if data is None:
            raise HTTPException(status_code=502, detail="No image returned by model.")

        if getattr(data, "url", None):
            return data.url, selected_model
        if getattr(data, "b64_json", None):
            return _persist_b64_image(data.b64_json), selected_model

        raise HTTPException(status_code=502, detail="Unsupported image response format.")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Image generation failed: {exc}",
        ) from exc
