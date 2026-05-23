#!/usr/bin/env python
"""Test MCP search_arxiv call like research_digest_service does"""
import asyncio
import json
import sys
import traceback
from datetime import datetime, timezone

async def test_search_arxiv():
    from app.ai.mcp.client import arxiv_mcp_session
    from app.ai.mcp.tool_loader import call_mcp_tool
    from app.services.research_digest_service import _normalize_mcp_papers
    
    print("Testing _search_arxiv pattern...")
    try:
        async with arxiv_mcp_session() as session:
            print("✓ MCP session opened")
            
            # Call search_arxiv like the service does
            raw = await call_mcp_tool(
                session,
                "search_arxiv",
                {"query": "machine learning", "max_results": 2},
            )
            print(f"✓ Got raw response: {type(raw)}")
            
            # Parse like the service does
            papers_payload = json.loads(raw)
            print(f"✓ Parsed JSON, type={type(papers_payload).__name__}")
            
            # Normalize papers
            normalized = _normalize_mcp_papers(papers_payload, source="arxiv")
            print(f"✓ Normalized to list of {len(normalized)} papers")
            
            if normalized and len(normalized) > 0:
                paper = normalized[0]
                print(f"  - First paper: {paper.get('title', 'N/A')[:60]}...")
            
            return True
    except Exception as exc:
        print(f"✗ Error: {exc}")
        traceback.print_exc()
        return False

if __name__ == "__main__":
    result = asyncio.run(test_search_arxiv())
    sys.exit(0 if result else 1)
