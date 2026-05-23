import os
import re
import sys
from datetime import datetime, timezone
from typing import Any

import arxiv
from mcp.server.fastmcp import FastMCP

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

mcp = FastMCP("arxiv-server")


def _paper_to_dict(result: arxiv.Result) -> dict[str, Any]:
    published = None
    if result.published:
        published = result.published.astimezone(timezone.utc).isoformat()

    return {
        "arxiv_id": (result.entry_id or "").rstrip("/").split("/")[-1],
        "title": (result.title or "").strip(),
        "summary": (result.summary or "").strip(),
        "url": result.entry_id,
        "pdf_url": result.pdf_url,
        "published": published,
        "authors": [a.name for a in (result.authors or []) if getattr(a, "name", "").strip()],
        "categories": list(result.categories or []),
    }


def _relevance_score(paper: dict[str, Any], query: str) -> int:
    terms = {t for t in re.findall(r"[a-zA-Z0-9]{3,}", query.lower())}
    if not terms:
        return 0

    haystack = f"{paper.get('title', '')} {paper.get('summary', '')}".lower()
    return sum(1 for term in terms if term in haystack)


@mcp.tool()
async def search_arxiv(query: str, max_results: int = 10) -> list[dict[str, Any]]:
    """Search arXiv for papers sorted by relevance. Returns list of paper objects."""
    bounded = max(1, min(int(max_results), 25))
    search = arxiv.Search(
        query=query,
        max_results=bounded,
        sort_by=arxiv.SortCriterion.Relevance,
    )
    client = arxiv.Client(page_size=min(100, bounded), delay_seconds=0.0, num_retries=2)
    return [_paper_to_dict(result) for result in client.results(search)]


@mcp.tool()
async def fetch_latest(topic: str, max_results: int = 5) -> list[dict[str, Any]]:
    """Fetch most recently submitted arXiv papers on a topic."""
    bounded = max(1, min(int(max_results), 25))
    search = arxiv.Search(
        query=topic,
        max_results=bounded,
        sort_by=arxiv.SortCriterion.SubmittedDate,
    )
    client = arxiv.Client(page_size=min(100, bounded), delay_seconds=0.0, num_retries=2)
    return [_paper_to_dict(result) for result in client.results(search)]


@mcp.tool()
async def rank_papers(papers: list[dict[str, Any]], query: str) -> list[dict[str, Any]]:
    """Re-rank a list of paper objects by relevance to the query."""
    ranked = sorted(papers, key=lambda p: _relevance_score(p, query), reverse=True)
    return ranked


if __name__ == "__main__":
    mcp.run(transport="stdio")
