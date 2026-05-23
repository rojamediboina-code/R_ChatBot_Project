#!/usr/bin/env python
"""Debug MCP response format"""
import asyncio
import json
import sys
import traceback

async def debug_mcp_response():
    from app.ai.mcp.client import arxiv_mcp_session
    from app.ai.mcp.tool_loader import call_mcp_tool
    
    print("Debugging MCP response format...")
    try:
        async with arxiv_mcp_session() as session:
            raw = await call_mcp_tool(
                session,
                "search_arxiv",
                {"query": "machine learning", "max_results": 1},
            )
            print(f"Raw type: {type(raw)}")
            print(f"Raw value:\n{raw}")
            
            # Try to parse
            try:
                parsed = json.loads(raw)
                print(f"\nParsed type: {type(parsed)}")
                print(f"Parsed keys: {list(parsed.keys()) if isinstance(parsed, dict) else 'N/A'}")
                if isinstance(parsed, dict):
                    for key, value in parsed.items():
                        if isinstance(value, list):
                            print(f"  {key}: list of {len(value)} items")
                        else:
                            print(f"  {key}: {type(value)}")
            except json.JSONDecodeError as e:
                print(f"JSON parse error: {e}")
            
            return True
    except Exception as exc:
        print(f"Error: {exc}")
        traceback.print_exc()
        return False

if __name__ == "__main__":
    result = asyncio.run(debug_mcp_response())
    sys.exit(0 if result else 1)
