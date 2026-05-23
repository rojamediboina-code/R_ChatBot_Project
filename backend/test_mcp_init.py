#!/usr/bin/env python
"""Quick test to verify MCP server initialization"""
import asyncio
import sys
import traceback

async def test_mcp():
    from app.ai.mcp.client import arxiv_mcp_session
    
    print("Testing MCP server initialization...")
    try:
        async with arxiv_mcp_session() as session:
            print("✓ MCP session initialized successfully!")
            
            # Try a simple tool call
            from app.ai.mcp.tool_loader import call_mcp_tool
            result = await call_mcp_tool(session, "search_arxiv", {"query": "machine learning", "max_results": 1})
            print(f"✓ MCP search_arxiv tool works!")
            print(f"  Found {len(result) if isinstance(result, list) else 'unknown'} results")
            return True
    except Exception as exc:
        print(f"✗ MCP initialization failed:")
        print(f"  {exc}")
        traceback.print_exc()
        return False

if __name__ == "__main__":
    result = asyncio.run(test_mcp())
    sys.exit(0 if result else 1)
