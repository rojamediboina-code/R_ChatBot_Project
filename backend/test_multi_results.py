#!/usr/bin/env python
"""Test with multiple results to see if list is returned"""
import asyncio
import json
import sys

async def test_multiple_results():
    from app.ai.mcp.client import arxiv_mcp_session
    from app.ai.mcp.tool_loader import call_mcp_tool
    
    print("Testing with max_results=5...")
    try:
        async with arxiv_mcp_session() as session:
            raw = await call_mcp_tool(
                session,
                "search_arxiv",
                {"query": "machine learning", "max_results": 5},
            )
            print(f"Raw type: {type(raw)}")
            
            parsed = json.loads(raw)
            print(f"Parsed type: {type(parsed)}")
            
            if isinstance(parsed, list):
                print(f"✓ Got list with {len(parsed)} items")
            elif isinstance(parsed, dict):
                print(f"✗ Got single dict (expected list)")
            
            return True
    except Exception as exc:
        print(f"Error: {exc}")
        return False

if __name__ == "__main__":
    asyncio.run(test_multiple_results())
