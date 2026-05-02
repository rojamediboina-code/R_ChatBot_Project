from typing import AsyncIterator

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from app.ai.chains.chat_chain import chat_chain
from app.ai.llm import llm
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


async def stream_chat_response(
    history: list[Message],
    new_content: str,
    user_email: str,
) -> AsyncIterator[str]:
    lc_messages = []
    for msg in history:
        if msg.role == "user":
            lc_messages.append(HumanMessage(content=msg.content))
        else:
            lc_messages.append(AIMessage(content=msg.content))
    lc_messages.append(HumanMessage(content=new_content))

    async for token in chat_chain.astream(
        {"messages": lc_messages},
        config={
            "metadata": {
                "user_email": user_email,
                "application": settings.APP_NAME,
                "environment": settings.ENVIRONMENT,
            }
        },
    ):
        yield token
