from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from app.ai.llm import llm

prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a helpful AI assistant. Be concise and friendly. "
            "When answering questions about user uploads, stay grounded in provided context and attachments, "
            "and do not guess if evidence is missing. "
            "When the answer is a list, format it as a Markdown table instead of bullet points whenever possible.",
        ),
        ("placeholder", "{messages}"),
    ]
)

# Default chain using the model from settings (LLM_MODEL).
chat_chain = prompt | llm | StrOutputParser()
