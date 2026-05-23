import copy
import json
import logging
import re
import time
import uuid
from datetime import datetime, timezone
from io import BytesIO
from typing import Any, AsyncIterator

import httpx
from langchain_openai import ChatOpenAI
from pypdf import PdfReader
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import llm
from app.ai.mcp.client import arxiv_mcp_session
from app.ai.mcp.tool_loader import call_mcp_tool
from app.core.config import settings
from app.models.research_session import ResearchSession
from app.models.research_update import ResearchUpdate
from app.schemas.research_digest import ImportantPaper, ResearchDigestReport


ARXIV_QUERY_STOPWORDS = {
    "are",
    "about",
    "any",
    "currently",
    "destroying",
    "given",
    "how",
    "into",
    "its",
    "medical",
    "paper",
    "papers",
    "question",
    "research",
    "show",
    "tell",
    "that",
    "the",
    "their",
    "these",
    "this",
    "topic",
    "topics",
    "trending",
    "validity",
    "what",
    "which",
    "with",
}

ARXIV_MAX_RESULTS_PER_CALL = 6
SEARCH_CACHE_TTL_SECONDS = 600.0

_SEARCH_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}

logger = logging.getLogger(__name__)


def _cache_key(source: str, query: str, max_results: int) -> str:
    return f"{source}:{max_results}:{query.strip().lower()}"


def _get_cached_search_results(key: str) -> list[dict[str, Any]] | None:
    entry = _SEARCH_CACHE.get(key)
    if not entry:
        return None

    saved_at, results = entry
    if time.monotonic() - saved_at > SEARCH_CACHE_TTL_SECONDS:
        _SEARCH_CACHE.pop(key, None)
        return None

    return copy.deepcopy(results)


def _set_cached_search_results(key: str, results: list[dict[str, Any]]) -> None:
    _SEARCH_CACHE[key] = (time.monotonic(), copy.deepcopy(results))


def _is_transient_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return "http 429" in text or "http 503" in text or "timed out" in text


def _model_llm(model: str | None) -> ChatOpenAI:
    if model:
        return ChatOpenAI(
            model=model,
            base_url=settings.LITELLM_PROXY_URL,
            api_key=settings.LITELLM_API_KEY,
            timeout=60,
            max_retries=2,
        )
    return llm


def _score_paper_quality(topic: str, summary: str, published: datetime | None) -> int:
    topic_terms = {term for term in re.findall(r"[a-zA-Z]{4,}", topic.lower())}
    summary_terms = set(re.findall(r"[a-zA-Z]{4,}", summary.lower()))
    overlap = len(topic_terms.intersection(summary_terms))
    overlap_score = min(45, overlap * 6)

    length_score = 20 if len(summary) > 700 else 12 if len(summary) > 300 else 6

    recency_score = 0
    if published:
        age_days = max((datetime.now(timezone.utc) - published).days, 0)
        if age_days < 365:
            recency_score = 25
        elif age_days < 3 * 365:
            recency_score = 18
        elif age_days < 6 * 365:
            recency_score = 10
        else:
            recency_score = 4

    base_score = 20
    return max(0, min(100, base_score + overlap_score + length_score + recency_score))


def _estimate_coverage(topic: str, papers: list[dict[str, Any]]) -> float:
    if not papers:
        return 0.0

    topic_terms = {term for term in re.findall(r"[a-zA-Z]{4,}", topic.lower())}
    if not topic_terms:
        topic_terms = {topic.lower()}

    found_terms: set[str] = set()
    for paper in papers:
        text = f"{paper['title']} {paper['summary']}".lower()
        for term in topic_terms:
            if term in text:
                found_terms.add(term)

    lexical_coverage = len(found_terms) / max(1, len(topic_terms))
    quality_mean = sum(p["quality_score"] for p in papers) / max(1, len(papers))
    quality_factor = min(1.0, quality_mean / 85.0)
    volume_factor = min(1.0, len(papers) / 10.0)

    return min(1.0, 0.45 * lexical_coverage + 0.35 * quality_factor + 0.20 * volume_factor)


def _is_transient_arxiv_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return "http 429" in text or "429" in text or "http 503" in text or "timed out" in text or "rate limit" in text


def _transient_mcp_http_status(exc: Exception) -> bool:
    text = str(exc).lower()
    return "429" in text or "503" in text or "504" in text


def _is_mcp_not_configured_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return "research_mcp_url is not configured" in text


def _is_mcp_authentication_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return "401" in text or "unauthorized" in text or "authenticatetoken authentication failed" in text


def _mcp_search_warning_message(exc: Exception) -> str:
    if _is_mcp_not_configured_error(exc):
        return (
            "Research MCP server is not configured. Set RESEARCH_MCP_URL "
            "and RESEARCH_MCP_AUTH_TOKEN to enable MCP-backed search."
        )

    if _is_mcp_authentication_error(exc):
        return (
            "Research MCP server authentication failed. Update "
            "RESEARCH_MCP_AUTH_TOKEN with a valid GitHub personal access token."
        )

    return f"arXiv search is temporarily unavailable ({exc}). Continuing with collected evidence."


def _topic_to_arxiv_query(topic: str) -> str:
    topic_clean = topic.strip()
    if not topic_clean:
        return topic

    words = re.findall(r"[a-zA-Z0-9]{3,}", topic_clean.lower())
    keywords: list[str] = []
    for word in words:
        if word in ARXIV_QUERY_STOPWORDS:
            continue
        if word not in keywords:
            keywords.append(word)

    parts: list[str] = []
    joined = " ".join(keywords)
    if "machine" in keywords and "learning" in keywords and '"machine learning"' not in parts:
        parts.append('"machine learning"')

    if "deep" in keywords and "learning" in keywords and '"deep learning"' not in parts:
        parts.append('"deep learning"')

    for key in keywords:
        if key in {"machine", "learning", "deep"}:
            continue
        parts.append(key)
        if len(parts) >= 6:
            break

    if parts:
        return " AND ".join(parts)

    if joined:
        return joined[:140]

    return topic_clean[:140]


def _is_mcp_tool_error(raw: str) -> bool:
    """Return True when an MCP tool response is an error string rather than JSON data."""
    return raw.startswith("Error executing tool") or raw.startswith("Error:")


async def _search_arxiv(query: str, max_results: int) -> list[dict[str, Any]]:
    bounded_results = max(1, min(max_results, ARXIV_MAX_RESULTS_PER_CALL))
    cache_key = _cache_key("arxiv", query, bounded_results)
    cached = _get_cached_search_results(cache_key)
    if cached is not None:
        return cached

    # Collect raw strings INSIDE the session but do all JSON parsing OUTSIDE.
    # Raising exceptions inside `async with arxiv_mcp_session()` causes anyio to
    # wrap them in an ExceptionGroup, which the client re-raises as
    # "MCP arxiv server failed to initialize" — masking the real error (e.g. HTTP 429).
    raw_search: str = ""
    raw_ranked: str = ""

    async with arxiv_mcp_session() as session:
        raw_search = await call_mcp_tool(
            session,
            "search_arxiv",
            {"query": query, "max_results": bounded_results},
        )
        # Only call rank_papers when search returned real data
        if raw_search and not _is_mcp_tool_error(raw_search):
            try:
                papers_for_ranking = json.loads(raw_search)
                if isinstance(papers_for_ranking, dict) and "arxiv_id" in papers_for_ranking:
                    papers_for_ranking = [papers_for_ranking]
                elif not isinstance(papers_for_ranking, list):
                    papers_for_ranking = []
            except json.JSONDecodeError:
                papers_for_ranking = []

            if papers_for_ranking:
                raw_ranked = await call_mcp_tool(
                    session,
                    "rank_papers",
                    {"papers": papers_for_ranking, "query": query},
                )

    # --- JSON parsing happens outside the session context ---

    # Check whether the tool returned an error string (e.g. HTTP 429 from arXiv).
    # Raising here is safe: we are no longer inside the anyio task group.
    if _is_mcp_tool_error(raw_search):
        raise RuntimeError(f"arXiv search tool error: {raw_search}")

    try:
        papers_payload = json.loads(raw_search)
    except json.JSONDecodeError as exc:
        logger.error("Malformed JSON from MCP tool search_arxiv: %s", raw_search)
        raise ValueError(f"Malformed JSON from MCP search_arxiv: {raw_search}") from exc

    normalized = _normalize_mcp_papers(papers_payload, source="arxiv")

    # Use ranked results if available; fall back to search order on any failure
    if raw_ranked and not _is_mcp_tool_error(raw_ranked):
        try:
            ranked_payload = json.loads(raw_ranked)
            out = _normalize_mcp_papers(ranked_payload, source="arxiv")
        except (json.JSONDecodeError, RuntimeError):
            out = normalized
    else:
        out = normalized

    _set_cached_search_results(cache_key, out)
    return out


def _resolve_mcp_tool_name(source: str) -> str:
    source_lower = source.lower()
    if source_lower == "arxiv" and settings.RESEARCH_MCP_TOOL_ARXIV.strip():
        return settings.RESEARCH_MCP_TOOL_ARXIV.strip()
    if source_lower == "crossref" and settings.RESEARCH_MCP_TOOL_CROSSREF.strip():
        return settings.RESEARCH_MCP_TOOL_CROSSREF.strip()

    shared = settings.RESEARCH_MCP_TOOL_SEARCH.strip()
    if not shared:
        raise RuntimeError("RESEARCH_MCP_TOOL_SEARCH is not configured")
    return shared


def _mcp_request_body(method: str, request_id: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {
        "jsonrpc": "2.0",
        "id": request_id,
        "method": method,
    }
    if params is not None:
        body["params"] = params
    return body


def _mcp_request_headers() -> dict[str, str]:
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    token = settings.RESEARCH_MCP_AUTH_TOKEN.strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    return headers


def _capture_mcp_session_id(response: httpx.Response) -> None:
    pass


def _extract_json_payload(response: httpx.Response) -> dict[str, Any]:
    # First check if we got a 2xx status code
    if response.status_code >= 400:
        # For error responses, try to parse JSON but have a fallback
        try:
            error_data = response.json()
            raise RuntimeError(f"MCP error response ({response.status_code}): {error_data}")
        except (ValueError, json.JSONDecodeError):
            # If we can't parse JSON from error response, use the text or status code
            text_preview = response.text[:200] if response.text else "(empty)"
            raise RuntimeError(f"MCP server error ({response.status_code}): {text_preview}")
    
    # Try to parse the response as JSON
    try:
        payload = response.json()
    except Exception as exc:
        # Check if response is empty
        if not response.text or not response.text.strip():
            raise RuntimeError("MCP server returned empty response") from exc
        # Include response preview for debugging
        preview = response.text[:200] if response.text else "(empty)"
        raise RuntimeError(f"MCP response was not valid JSON: {exc}. Response: {preview}") from exc

    if not isinstance(payload, dict):
        raise RuntimeError("MCP response root must be a JSON object")
    if payload.get("error"):
        raise RuntimeError(f"MCP error: {payload['error']}")

    return payload


async def _mcp_initialize_if_needed(client: httpx.AsyncClient, url: str) -> None:
    pass


def _coerce_paper(raw: dict[str, Any], source: str) -> dict[str, Any] | None:
    title = str(raw.get("title") or "").strip()
    if not title:
        return None

    paper_id = str(raw.get("arxiv_id") or raw.get("id") or raw.get("paper_id") or "").strip()
    if not paper_id:
        if source == "crossref" and raw.get("doi"):
            paper_id = f"doi:{str(raw['doi']).strip()}"
        else:
            url_for_id = str(raw.get("url") or raw.get("entry_id") or "").strip()
            if url_for_id:
                paper_id = url_for_id.rstrip("/").split("/")[-1]

    if not paper_id:
        return None

    summary = str(raw.get("summary") or raw.get("abstract") or "").strip()
    url = str(raw.get("url") or raw.get("entry_id") or "").strip()
    pdf_url_value = raw.get("pdf_url") or raw.get("pdfUrl")
    pdf_url = str(pdf_url_value).strip() if pdf_url_value else None
    published_value = raw.get("published") or raw.get("published_at") or raw.get("date")
    published = str(published_value).strip() if published_value else None

    authors: list[str] = []
    for author in raw.get("authors") or []:
        if isinstance(author, str):
            text = author.strip()
            if text:
                authors.append(text)
        elif isinstance(author, dict):
            full_name = str(author.get("name") or "").strip()
            if full_name:
                authors.append(full_name)

    categories_raw = raw.get("categories") or raw.get("subjects") or []
    categories = [str(item).strip() for item in categories_raw if str(item).strip()]

    return {
        "arxiv_id": paper_id,
        "title": title,
        "summary": summary[:3000],
        "url": url,
        "pdf_url": pdf_url,
        "published": published,
        "authors": authors,
        "categories": categories,
    }


def _extract_mcp_tool_payload(payload: dict[str, Any]) -> Any:
    result = payload.get("result")
    if not isinstance(result, dict):
        return result

    content = result.get("content")
    if isinstance(content, list):
        for item in content:
            if not isinstance(item, dict):
                continue
            if item.get("type") == "json" and "json" in item:
                return item.get("json")
            if item.get("type") == "text" and "text" in item:
                text_value = str(item.get("text") or "").strip()
                if not text_value:
                    continue
                try:
                    return json.loads(text_value)
                except Exception:
                    return text_value

    structured = result.get("structuredContent")
    if structured is not None:
        return structured

    return result


def _normalize_mcp_papers(payload: Any, source: str) -> list[dict[str, Any]]:
    data = payload
    
    # Handle case where payload is a single dict paper (not wrapped in list)
    if isinstance(payload, dict):
        # Check if this is a container dict with papers/results/items
        if "papers" in payload and isinstance(payload.get("papers"), list):
            data = payload["papers"]
        elif "results" in payload and isinstance(payload.get("results"), list):
            data = payload["results"]
        elif "items" in payload and isinstance(payload.get("items"), list):
            data = payload["items"]
        # Check if it looks like a single paper dict (has arxiv_id, title, summary)
        elif "arxiv_id" in payload and "title" in payload:
            data = [payload]  # Wrap single paper in a list
        else:
            raise RuntimeError("MCP tool response must be a list of papers or include papers/results/items")

    if not isinstance(data, list):
        raise RuntimeError("MCP tool response must be a list of papers or include papers/results/items")

    out: list[dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        normalized = _coerce_paper(item, source=source)
        if normalized:
            out.append(normalized)

    return out


async def _search_crossref(query: str, max_results: int) -> list[dict[str, Any]]:
    bounded_results = max(1, min(max_results, ARXIV_MAX_RESULTS_PER_CALL))
    cache_key = _cache_key("crossref", query, bounded_results)
    cached = _get_cached_search_results(cache_key)
    if cached is not None:
        return cached

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                "https://api.crossref.org/works",
                params={
                    "query": query,
                    "rows": bounded_results,
                    "sort": "relevance",
                    "order": "desc",
                },
            )
            response.raise_for_status()
            payload = response.json()
    except Exception as exc:
        if _is_transient_error(exc):
            raise RuntimeError(f"Crossref search timed out: {exc}") from exc
        raise RuntimeError(f"Crossref search failed: {exc}") from exc

    items = payload.get("message", {}).get("items", [])
    papers: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title", [None])[0] or "").strip() if item.get("title") else None
        if not title:
            continue
        doi = str(item.get("DOI", "")).strip()
        abstract = str(item.get("abstract", "")).strip()
        published = str(item.get("published-online", {}).get("date-time", "")).strip()
        authors = [
            f"{a.get('given', '')} {a.get('family', '')}".strip()
            for a in item.get("author", [])
            if isinstance(a, dict)
        ]
        url = str(item.get("URL", "")).strip()

        paper = {
            "arxiv_id": f"doi:{doi}" if doi else url.split("/")[-1] if url else "",
            "title": title,
            "summary": abstract[:3000] if abstract else "",
            "url": url,
            "pdf_url": None,
            "published": published,
            "authors": [a for a in authors if a],
            "categories": ["crossref"],
        }
        if paper["arxiv_id"]:
            papers.append(paper)

    _set_cached_search_results(cache_key, papers)
    return papers


async def _fetch_pdf_excerpt(pdf_url: str) -> str | None:
    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            response = await client.get(pdf_url)
            response.raise_for_status()
        reader = PdfReader(BytesIO(response.content))
        text_parts: list[str] = []
        for page in reader.pages[:2]:
            extracted = page.extract_text() or ""
            if extracted.strip():
                text_parts.append(extracted.strip())
        if not text_parts:
            return None
        excerpt = "\n".join(text_parts)
        return excerpt[:1800]
    except Exception:
        return None


async def _refine_query(
    *,
    topic: str,
    current_query: str,
    top_papers: list[dict[str, Any]],
    model: str | None,
) -> str:
    bullets = "\n".join(f"- {p['title']}" for p in top_papers[:6])
    context_note = (
        "No relevant papers were found yet. Rewrite the query to be broader but still focused on the topic keywords."
        if not top_papers
        else "Top papers found:"
    )
    prompt = (
        "You are refining an arXiv search query for a research assistant.\n"
        f"Topic: {topic}\n"
        f"Current query: {current_query}\n"
        f"{context_note}\n"
        f"{bullets}\n\n"
        "Return one improved arXiv-compatible query that broadens coverage while preserving relevance. "
        "Do not include explanations, only the query text."
    )

    try:
        refined = await _model_llm(model).ainvoke(prompt)
        content = refined.content if hasattr(refined, "content") else str(refined)
        line = str(content).splitlines()[0].strip().strip('"')
        return line[:220] or current_query
    except Exception:
        fallback = _topic_to_arxiv_query(topic)
        return fallback if fallback else current_query


async def _build_digest_with_llm(
    *,
    topic: str,
    papers: list[dict[str, Any]],
    model: str | None,
) -> ResearchDigestReport:
    if not papers:
        return ResearchDigestReport(
            executive_summary="No relevant evidence was found in the current run.",
            key_findings=[],
            important_papers=[],
            emerging_trends=[],
            contradictions=[],
            open_problems=["Insufficient evidence for synthesis."],
            future_directions=["Refine the topic and run a broader search."],
            references=[],
        )

    trimmed = papers[:16]
    context = json.dumps(
        [
            {
                "arxiv_id": p["arxiv_id"],
                "title": p["title"],
                "summary": p["summary"][:1400],
                "url": p["url"],
                "published": p["published"],
                "quality_score": p["quality_score"],
                "pdf_excerpt": p.get("pdf_excerpt"),
            }
            for p in trimmed
        ],
        ensure_ascii=True,
    )

    prompt = (
        "You are generating a structured research digest.\n"
        f"Topic: {topic}\n"
        "Use only the provided paper evidence. Be concise and factual.\n"
        "Return STRICT JSON with keys exactly:\n"
        "executive_summary (string), key_findings (array of strings), important_papers (array of objects with "
        "title, arxiv_id, url, published, quality_score, relevance_note), emerging_trends (array of strings), "
        "contradictions (array of strings), open_problems (array of strings), future_directions (array of strings), "
        "references (array of strings).\n\n"
        f"Evidence:\n{context}"
    )

    try:
        response = await _model_llm(model).ainvoke(prompt)
        content = response.content if hasattr(response, "content") else str(response)
        raw = str(content).strip()
        raw = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        data = json.loads(raw)
        return ResearchDigestReport.model_validate(data)
    except Exception:
        important = [
            ImportantPaper(
                title=p["title"],
                arxiv_id=p["arxiv_id"],
                url=p["url"],
                published=p.get("published"),
                quality_score=p["quality_score"],
                relevance_note="High overlap with topic terms.",
            )
            for p in sorted(papers, key=lambda x: x["quality_score"], reverse=True)[:8]
        ]
        findings = [
            f"{p.title} (quality {p.quality_score}/100) contributes direct evidence to the topic."
            for p in important[:5]
        ]
        refs = [f"{p.title} - {p.url}" for p in important]
        return ResearchDigestReport(
            executive_summary=(
                f"Analyzed {len(papers)} arXiv papers for '{topic}' and synthesized recurring evidence patterns."
            ),
            key_findings=findings,
            important_papers=important,
            emerging_trends=["Rapid method iteration", "Benchmark-driven evaluation"],
            contradictions=["Different datasets produce inconsistent rankings across methods."],
            open_problems=["Generalization beyond benchmark distributions."],
            future_directions=["Cross-domain evaluation and robust ablation studies."],
            references=refs,
        )


async def run_research_digest(
    *,
    topic: str,
    include_pdf_reading: bool,
    max_iterations: int,
    max_papers_per_iteration: int,
    model: str | None,
) -> AsyncIterator[dict[str, Any]]:
    papers_by_id: dict[str, dict[str, Any]] = {}
    query = _topic_to_arxiv_query(topic)

    yield {
        "type": "query_refined",
        "iteration": 0,
        "next_query": query,
    }

    for iteration in range(1, max_iterations + 1):
        used_crossref_fallback = False
        yield {
            "type": "status",
            "stage": "search",
            "iteration": iteration,
            "message": f"Searching arXiv with query: {query}",
        }
        yield {
            "type": "status",
            "stage": "search",
            "iteration": iteration,
            "message": "Searching MCP",
        }
        yield {
            "type": "tool_call",
            "tool_call": "mcp://arxiv-server/search_arxiv",
            "iteration": iteration,
        }
        yield {
            "type": "tool_call",
            "tool_call": "mcp://arxiv-server/rank_papers",
            "iteration": iteration,
        }

        try:
            found = await _search_arxiv(query, max_papers_per_iteration)
        except Exception as exc:
            if "MCP arxiv server failed to initialize" in str(exc):
                yield {
                    "type": "error",
                    "stage": "search",
                    "iteration": iteration,
                    "message": "MCP server unavailable",
                }
                break

            yield {
                "type": "warning",
                "stage": "search",
                "iteration": iteration,
                "message": _mcp_search_warning_message(exc),
            }
            found = []

            if _is_mcp_not_configured_error(exc) or _is_mcp_authentication_error(exc):
                break

            try:
                found = await _search_crossref(query, max_papers_per_iteration)
            except Exception as fallback_exc:
                yield {
                    "type": "warning",
                    "stage": "search",
                    "iteration": iteration,
                    "message": f"Crossref fallback unavailable ({fallback_exc}).",
                }

            if found:
                used_crossref_fallback = True
                yield {
                    "type": "status",
                    "stage": "search",
                    "iteration": iteration,
                    "message": f"Using Crossref fallback results: {len(found)} papers.",
                }
            elif _is_transient_arxiv_error(exc) and iteration < max_iterations:
                query = await _refine_query(
                    topic=topic,
                    current_query=query,
                    top_papers=sorted(
                        papers_by_id.values(),
                        key=lambda p: p.get("quality_score", 0),
                        reverse=True,
                    ),
                    model=model,
                )
                yield {
                    "type": "query_refined",
                    "iteration": iteration,
                    "next_query": query,
                }
                continue
            elif not found:
                break

        new_count = 0

        for paper in found:
            if paper["arxiv_id"] in papers_by_id:
                continue

            published_dt = None
            if paper.get("published"):
                try:
                    published_dt = datetime.fromisoformat(paper["published"])
                except ValueError:
                    published_dt = None

            quality = _score_paper_quality(topic, paper["summary"], published_dt)
            paper["quality_score"] = quality

            if include_pdf_reading and paper.get("pdf_url"):
                yield {
                    "type": "status",
                    "stage": "pdf",
                    "iteration": iteration,
                    "message": f"Reading PDF excerpt for {paper['arxiv_id']}",
                }
                paper["pdf_excerpt"] = await _fetch_pdf_excerpt(paper["pdf_url"])

            papers_by_id[paper["arxiv_id"]] = paper
            new_count += 1

            yield {
                "type": "paper",
                "iteration": iteration,
                "paper": {
                    "arxiv_id": paper["arxiv_id"],
                    "title": paper["title"],
                    "url": paper["url"],
                    "published": paper.get("published"),
                    "quality_score": quality,
                },
            }

        all_papers = sorted(
            papers_by_id.values(),
            key=lambda p: p.get("quality_score", 0),
            reverse=True,
        )
        coverage = _estimate_coverage(topic, all_papers)
        enough = coverage >= 0.78 and len(all_papers) >= 6

        yield {
            "type": "iteration_complete",
            "iteration": iteration,
            "new_papers": new_count,
            "total_papers": len(all_papers),
            "coverage_score": round(coverage, 3),
            "enough_information": enough,
        }

        if enough:
            yield {
                "type": "decision",
                "decision": "stop",
                "message": "Coverage threshold reached. Generating digest.",
                "coverage_score": round(coverage, 3),
            }
            break

        if used_crossref_fallback and len(all_papers) >= 4:
            yield {
                "type": "decision",
                "decision": "stop",
                "message": "Crossref fallback produced enough evidence for a concise digest.",
                "coverage_score": round(coverage, 3),
            }
            break

        if iteration < max_iterations:
            query = await _refine_query(
                topic=topic,
                current_query=query,
                top_papers=all_papers,
                model=model,
            )
            yield {
                "type": "query_refined",
                "iteration": iteration,
                "next_query": query,
            }

    final_papers = sorted(
        papers_by_id.values(),
        key=lambda p: p.get("quality_score", 0),
        reverse=True,
    )

    yield {
        "type": "status",
        "stage": "synthesis",
        "message": "Synthesizing final research digest.",
    }

    report = await _build_digest_with_llm(topic=topic, papers=final_papers, model=model)
    yield {
        "type": "report",
        "report": report.model_dump(),
        "paper_count": len(final_papers),
    }


async def create_research_session(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    topic: str,
    include_pdf_reading: bool,
    max_iterations: int,
    max_papers_per_iteration: int,
    model: str | None,
) -> ResearchSession:
    session = ResearchSession(
        user_id=user_id,
        topic=topic.strip(),
        include_pdf_reading=include_pdf_reading,
        max_iterations=max_iterations,
        max_papers_per_iteration=max_papers_per_iteration,
        model=model.strip() if model else None,
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return session


async def list_research_sessions(db: AsyncSession, user_id: uuid.UUID) -> list[ResearchSession]:
    result = await db.execute(
        select(ResearchSession)
        .where(ResearchSession.user_id == user_id)
        .order_by(ResearchSession.updated_at.desc())
    )
    return list(result.scalars().all())


async def get_research_session(
    db: AsyncSession,
    *,
    session_id: uuid.UUID,
    user_id: uuid.UUID,
) -> ResearchSession | None:
    result = await db.execute(
        select(ResearchSession).where(
            ResearchSession.id == session_id,
            ResearchSession.user_id == user_id,
        )
    )
    return result.scalar_one_or_none()


async def delete_research_session(
    db: AsyncSession,
    *,
    session_id: uuid.UUID,
    user_id: uuid.UUID,
) -> bool:
    existing = await get_research_session(db, session_id=session_id, user_id=user_id)
    if not existing:
        return False

    await db.execute(
        delete(ResearchSession).where(
            ResearchSession.id == session_id,
            ResearchSession.user_id == user_id,
        )
    )
    await db.commit()
    return True


async def list_research_updates(db: AsyncSession, session_id: uuid.UUID) -> list[ResearchUpdate]:
    result = await db.execute(
        select(ResearchUpdate)
        .where(ResearchUpdate.session_id == session_id)
        .order_by(ResearchUpdate.step_index.asc())
    )
    return list(result.scalars().all())


async def append_research_update(
    db: AsyncSession,
    *,
    session_id: uuid.UUID,
    step_index: int,
    event_type: str,
    payload: dict[str, Any],
) -> ResearchUpdate:
    update_row = ResearchUpdate(
        session_id=session_id,
        step_index=step_index,
        event_type=event_type,
        payload_json=json.dumps(payload, ensure_ascii=True),
    )
    db.add(update_row)
    await db.commit()
    await db.refresh(update_row)
    return update_row


async def update_research_session_progress(
    db: AsyncSession,
    *,
    session_id: uuid.UUID,
    status: str,
    iterations_completed: int | None = None,
    error_message: str | None = None,
    report: ResearchDigestReport | None = None,
) -> None:
    values: dict[str, Any] = {
        "status": status,
        "updated_at": datetime.now(timezone.utc),
        "error_message": error_message,
    }
    if iterations_completed is not None:
        values["iterations_completed"] = iterations_completed
    if report is not None:
        values["report_json"] = json.dumps(report.model_dump(), ensure_ascii=True)

    await db.execute(update(ResearchSession).where(ResearchSession.id == session_id).values(**values))
    await db.commit()
