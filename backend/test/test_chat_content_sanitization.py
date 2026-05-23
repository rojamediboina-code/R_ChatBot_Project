from app.api.models import _is_chat_model
from app.services.chat_service import _content_to_text, _sanitize_chat_content


def test_content_to_text_drops_provider_internal_blocks() -> None:
    content = [
        {"type": "text", "text": "Visible answer."},
        {"type": "redacted_thinking", "data": "provider-private"},
        {"type": "thinking", "text": "hidden reasoning"},
        {"type": "reasoning", "content": "hidden reasoning"},
    ]

    assert _content_to_text(content) == "Visible answer."


def test_sanitize_chat_content_keeps_only_supported_blocks() -> None:
    content = [
        {"type": "text", "text": "Look at this:"},
        {"type": "redacted_thinking", "data": "provider-private"},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64,abc"}},
    ]

    assert _sanitize_chat_content(content, allow_images=True) == [
        {"type": "text", "text": "Look at this:"},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64,abc"}},
    ]


def test_model_filter_hides_non_chat_and_thinking_models() -> None:
    assert _is_chat_model("gpt-4o")
    assert not _is_chat_model("text-embedding-3-large")
    assert not _is_chat_model("gemini/imagen-4.0-fast-generate-001")
    assert not _is_chat_model("claude-3-7-sonnet-thinking")
