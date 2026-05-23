from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app.core.config import settings

logger = logging.getLogger(__name__)


@asynccontextmanager
async def arxiv_mcp_session() -> AsyncIterator[ClientSession]:
    server_params = StdioServerParameters(
        command=sys.executable,
        args=[settings.MCP_ARXIV_SERVER_SCRIPT],
    )

    try:
        async with stdio_client(server_params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                yield session
    except Exception as exc:
        logger.error(f"MCP arxiv server initialization failed: {type(exc).__name__}: {exc}", exc_info=True)
        raise RuntimeError(f"MCP arxiv server failed to initialize: {exc}") from exc
