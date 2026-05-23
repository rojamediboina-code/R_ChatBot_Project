#!/usr/bin/env python
"""Debug research digest MCP integration."""

import asyncio
import json
import sys

async def test_research_digest():
    """Test the research digest service."""
    from app.services.research_digest_service import run_research_digest
    
    try:
        print("Testing research digest with MCP...")
        print("-" * 60)
        
        events = []
        async for event in run_research_digest(
            topic="machine learning",
            include_pdf_reading=False,
            max_iterations=2,
            max_papers_per_iteration=3,
            model=None,
        ):
            event_type = event.get("type", "unknown")
            print(f"[{event_type}] {json.dumps(event, indent=2)[:100]}...")
            events.append(event)
            
            # Stop on first error to debug
            if event_type == "error":
                print(f"\n✗ Error event received: {event}")
                return False
        
        print("-" * 60)
        print(f"Completed research digest with {len(events)} events")
        
        # Check for error events
        error_events = [e for e in events if e.get("type") == "error"]
        if error_events:
            print(f"\nFound {len(error_events)} error events:")
            for err in error_events:
                print(f"  - {err}")
            return False
        
        # Check for papers found
        paper_events = [e for e in events if e.get("type") == "papers_found"]
        if paper_events:
            total_papers = sum(len(e.get("papers", [])) for e in paper_events)
            print(f"  Papers found: {total_papers}")
        
        return True
        
    except Exception as e:
        print(f"\nError: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    result = asyncio.run(test_research_digest())
    sys.exit(0 if result else 1)