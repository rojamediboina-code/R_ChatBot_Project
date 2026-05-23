from __future__ import annotations

from datetime import timezone
from typing import Any

import arxiv
import httpx


def _normalize_arxiv_result(result: arxiv.Result) -> dict[str, Any]:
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


async def search_arxiv(query: str, max_results: int) -> list[dict[str, Any]]:
    bounded = max(1, min(int(max_results), 25))
    search = arxiv.Search(
        query=query,
        max_results=bounded,
        sort_by=arxiv.SortCriterion.Relevance,
    )
    client = arxiv.Client(page_size=min(100, bounded), delay_seconds=0.0, num_retries=2)
    return [_normalize_arxiv_result(result) for result in client.results(search)]


async def search_crossref(query: str, max_results: int) -> list[dict[str, Any]]:
    bounded = max(1, min(int(max_results), 25))
    params = {
        "query": query,
        "rows": bounded,
        "select": "DOI,title,abstract,URL,author,subject,created",
    }

    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        response = await client.get("https://api.crossref.org/works", params=params)
        response.raise_for_status()
        payload = response.json()

    items = payload.get("message", {}).get("items", [])
    out: list[dict[str, Any]] = []
    for item in items:
        title_candidates = item.get("title") or []
        title = str(title_candidates[0]).strip() if title_candidates else ""
        if not title:
            continue

        doi = str(item.get("DOI") or "").strip()
        url = str(item.get("URL") or "").strip()
        abstract = str(item.get("abstract") or "").strip()

        authors: list[str] = []
        for author in item.get("author") or []:
            if not isinstance(author, dict):
                continue
            given = str(author.get("given") or "").strip()
            family = str(author.get("family") or "").strip()
            full_name = f"{given} {family}".strip()
            if full_name:
                authors.append(full_name)

        subjects = item.get("subject") or []
        categories = [str(subject).strip() for subject in subjects if str(subject).strip()]

        created = item.get("created") or {}
        date_parts = created.get("date-parts") or []
        published = None
        if date_parts and isinstance(date_parts, list) and date_parts[0]:
            parts = [str(p) for p in date_parts[0][:3]]
            published = "-".join(parts)

        out.append(
            {
                "arxiv_id": f"doi:{doi}" if doi else (url.rstrip("/").split("/")[-1] if url else ""),
                "title": title,
                "summary": abstract,
                "url": url,
                "pdf_url": None,
                "published": published,
                "authors": authors,
                "categories": categories,
            }
        )

    return [paper for paper in out if paper.get("arxiv_id")]
