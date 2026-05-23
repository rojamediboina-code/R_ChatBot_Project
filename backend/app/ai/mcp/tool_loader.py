import json
from typing import Any

from langchain_mcp_adapters.tools import load_mcp_tools
from mcp import ClientSession


async def get_arxiv_langchain_tools(session: ClientSession) -> list:
    return await load_mcp_tools(session)


async def call_mcp_tool(session: ClientSession, tool_name: str, arguments: dict) -> Any:
    result = await session.call_tool(tool_name, arguments)

    for item in getattr(result, "content", []) or []:
        text = getattr(item, "text", None)
        if isinstance(text, str) and text.strip():
            return text

        json_payload = getattr(item, "json", None)
        if json_payload is not None:
            return json.dumps(json_payload, ensure_ascii=True)

    raise ValueError(f"MCP tool returned no usable content: {tool_name}")
