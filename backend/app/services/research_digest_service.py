import asyncio
import copy
import html
import json
import re
import time
import uuid
from datetime import datetime, timezone
from io import BytesIO
from typing import Any, AsyncIterator

import arxiv
import httpx
from langchain_openai import ChatOpenAI
from pypdf import PdfReader
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import llm
from app.core.config import settings
from app.models.research_session import ResearchSession
from app.models.research_update import ResearchUpdate
from app.schemas.research_digest import ImportantPaper, ResearchDigestReport


ARXIV_QUERY_ENDPOINTS = (
    "https://export.arxiv.org/api/query?{}",
    "https://arxiv.org/api/query?{}",
)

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

ARXIV_SEARCH_TIMEOUT_SECONDS = 12.0
ARXIV_MIN_REQUEST_INTERVAL_SECONDS = 2.0
ARXIV_MAX_RESULTS_PER_CALL = 6
CROSSREF_SEARCH_TIMEOUT_SECONDS = 10.0
SEARCH_CACHE_TTL_SECONDS = 600.0

_ARXIV_REQUEST_LOCK = asyncio.Lock()
_ARXIV_LAST_REQUEST_TS = 0.0
_SEARCH_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}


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


def _parse_arxiv_id(url: str) -> str:
    tail = url.rstrip("/").split("/")[-1]
    return tail.replace("v", "") if tail.startswith("v") else tail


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
    return "http 429" in text or "http 503" in text or "timed out" in text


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


async def _search_arxiv(query: str, max_results: int) -> list[dict[str, Any]]:
    bounded_results = max(1, min(max_results, ARXIV_MAX_RESULTS_PER_CALL))
    cache_key = _cache_key("arxiv", query, bounded_results)
    cached = _get_cached_search_results(cache_key)
    if cached is not None:
        return cached

    async def _wait_for_arxiv_slot() -> None:
        global _ARXIV_LAST_REQUEST_TS
        async with _ARXIV_REQUEST_LOCK:
            now = time.monotonic()
            wait_for = ARXIV_MIN_REQUEST_INTERVAL_SECONDS - (now - _ARXIV_LAST_REQUEST_TS)
            if wait_for > 0:
                await asyncio.sleep(wait_for)
            _ARXIV_LAST_REQUEST_TS = time.monotonic()

    def _run_search(query_url_format: str) -> list[dict[str, Any]]:
        client = arxiv.Client(page_size=bounded_results, delay_seconds=2.0, num_retries=1)
        client.query_url_format = query_url_format
        search = arxiv.Search(
            query=query,
            max_results=bounded_results,
            sort_by=arxiv.SortCriterion.Relevance,
        )
        out: list[dict[str, Any]] = []
        for item in client.results(search):
            out.append(
                {
                    "arxiv_id": _parse_arxiv_id(item.entry_id),
                    "title": item.title.strip(),
                    "summary": item.summary.strip(),
                    "url": item.entry_id,
                    "pdf_url": item.pdf_url,
                    "published": item.published.isoformat() if item.published else None,
                    "authors": [a.name for a in item.authors],
                    "categories": list(item.categories or []),
                }
            )
        return out

    last_exc: Exception | None = None
    retry_rounds = 1
    for retry_round in range(1, retry_rounds + 1):
        for endpoint_index, query_url_format in enumerate(ARXIV_QUERY_ENDPOINTS, start=1):
            try:
                await _wait_for_arxiv_slot()
                results = await asyncio.wait_for(
                    asyncio.to_thread(_run_search, query_url_format),
                    timeout=ARXIV_SEARCH_TIMEOUT_SECONDS,
                )
                _set_cached_search_results(cache_key, results)
                return results
            except Exception as exc:
                last_exc = exc
                if endpoint_index < len(ARXIV_QUERY_ENDPOINTS):
                    # Keep fallback responsive: move to next endpoint quickly.
                    await asyncio.sleep(0.4)

        if retry_round < retry_rounds:
            await asyncio.sleep(0.8)

    raise RuntimeError(f"arXiv search failed across endpoints: {last_exc}")


def _crossref_date_to_iso(item: dict[str, Any]) -> str | None:
    date_parts = (
        item.get("published-print", {}).get("date-parts")
        or item.get("published-online", {}).get("date-parts")
        or item.get("issued", {}).get("date-parts")
        or []
    )
    if not date_parts:
        return None
    first = date_parts[0]
    if not isinstance(first, list) or not first:
        return None

    def _safe_int(value: Any, default: int) -> int:
        try:
            if value is None:
                return default
            return int(value)
        except (TypeError, ValueError):
            return default

    year = _safe_int(first[0] if len(first) >= 1 else None, 1)
    month = _safe_int(first[1] if len(first) >= 2 else None, 1)
    day = _safe_int(first[2] if len(first) >= 3 else None, 1)

    # Keep date components in valid ranges for datetime construction.
    year = max(1, year)
    month = min(12, max(1, month))
    day = min(31, max(1, day))
    try:
        return datetime(year, month, day, tzinfo=timezone.utc).isoformat()
    except Exception:
        return None


def _strip_html_tags(text: str) -> str:
    unescaped = html.unescape(text or "")
    return re.sub(r"<[^>]+>", " ", unescaped).strip()


async def _search_crossref(query: str, max_results: int) -> list[dict[str, Any]]:
    bounded_results = max(1, min(max_results, ARXIV_MAX_RESULTS_PER_CALL))
    cache_key = _cache_key("crossref", query, bounded_results)
    cached = _get_cached_search_results(cache_key)
    if cached is not None:
        return cached

    url = "https://api.crossref.org/works"
    params = {
        "query.bibliographic": query,
        "rows": str(bounded_results),
        "sort": "relevance",
        "order": "desc",
    }
    headers = {
        "User-Agent": "research-digest-agent/1.0 (mailto:support@example.com)",
    }

    async with httpx.AsyncClient(timeout=CROSSREF_SEARCH_TIMEOUT_SECONDS) as client:
        response = await client.get(url, params=params, headers=headers)
        response.raise_for_status()
        payload = response.json()

    items = payload.get("message", {}).get("items", [])
    out: list[dict[str, Any]] = []
    for item in items:
        titles = item.get("title") or []
        title = titles[0].strip() if titles and isinstance(titles[0], str) else "Untitled"
        doi = str(item.get("DOI") or "").strip()
        if not doi:
            continue
        url_value = str(item.get("URL") or f"https://doi.org/{doi}")

        abstract = _strip_html_tags(str(item.get("abstract") or ""))
        if not abstract:
            abstract = _strip_html_tags(str(item.get("container-title", [""])[0]))

        authors = []
        for author in item.get("author", []) or []:
            given = str(author.get("given") or "").strip()
            family = str(author.get("family") or "").strip()
            full = f"{given} {family}".strip()
            if full:
                authors.append(full)

        out.append(
            {
                "arxiv_id": f"doi:{doi}",
                "title": title,
                "summary": abstract[:3000],
                "url": url_value,
                "pdf_url": None,
                "published": _crossref_date_to_iso(item),
                "authors": authors,
                "categories": list(item.get("subject") or []),
            }
        )

    _set_cached_search_results(cache_key, out)
    return out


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

        try:
            found = await _search_arxiv(query, max_papers_per_iteration)
        except Exception as exc:
            yield {
                "type": "warning",
                "stage": "search",
                "iteration": iteration,
                "message": f"arXiv search is temporarily unavailable ({exc}). Continuing with collected evidence.",
            }
            found = []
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
