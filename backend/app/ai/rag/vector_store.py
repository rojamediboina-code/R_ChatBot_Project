"""
Per-thread ChromaDB vector store for RAG.

Each thread gets its own Chroma collection named  t_<uuid_without_hyphens>.
Documents are chunked text segments stored with metadata:
  file_id, filename, page (PDF only), chunk_index.
"""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

import chromadb

from app.ai.llm import embeddings
from app.core.config import settings

_client: chromadb.ClientAPI | None = None


def _get_client() -> chromadb.ClientAPI:
    """Return a shared PersistentClient, initialising it on first call."""
    global _client
    if _client is None:
        persist_dir = settings.CHROMA_PERSIST_DIR.strip() if settings.CHROMA_PERSIST_DIR else "chroma_db"
        Path(persist_dir).mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(path=persist_dir)
    return _client


def _collection_name(thread_id: uuid.UUID) -> str:
    # Chroma collection names: 3–63 chars, alphanumeric / underscore / hyphen.
    return f"t_{str(thread_id).replace('-', '')}"


async def index_file(
    thread_id: uuid.UUID,
    file_id: str,
    filename: str,
    chunks: list[tuple[str, dict]],
) -> int:
    """
    Embed *chunks* and upsert them into the thread's Chroma collection.

    Args:
        thread_id:  The owning thread.
        file_id:    Unique ID for the file (used to delete it later).
        filename:   Human-readable name stored in metadata.
        chunks:     List of (text, extra_metadata) produced by document_processor.

    Returns the number of chunks stored (0 if *chunks* is empty).
    """
    if not chunks:
        return 0

    texts = [c[0] for c in chunks]
    metas = [c[1] for c in chunks]

    # Embed outside the event loop to avoid blocking.
    vectors: list[list[float]] = await asyncio.to_thread(embeddings.embed_documents, texts)

    client = _get_client()
    collection = client.get_or_create_collection(
        name=_collection_name(thread_id),
        metadata={
            "hnsw:space": "cosine",
            # text-embedding-3-large produces 3072-dimensional vectors.
            # Declaring this upfront lets Chroma configure HNSW correctly.
            "dimension": 3072,
        },
    )

    ids = [f"{file_id}__{i}" for i in range(len(texts))]
    full_metas = [{"file_id": file_id, "filename": filename, **m} for m in metas]

    # upsert is idempotent – safe if the same file is uploaded twice.
    collection.upsert(documents=texts, embeddings=vectors, metadatas=full_metas, ids=ids)
    return len(texts)


async def retrieve_context(thread_id: uuid.UUID, query: str, k: int = 5) -> str:
    """
    Retrieve the most relevant document chunks for *query* from the thread's
    collection and return them as a formatted context string.

    Returns an empty string when no documents are indexed for the thread.
    """
    client = _get_client()
    coll_name = _collection_name(thread_id)

    try:
        collection = client.get_collection(name=coll_name)
    except Exception:
        return ""  # Collection doesn't exist yet.

    total = collection.count()
    if total == 0:
        return ""

    safe_k = max(1, settings.RAG_TOP_K if settings.RAG_TOP_K else k)
    max_chars = settings.RAG_MAX_CONTEXT_CHARS if settings.RAG_MAX_CONTEXT_CHARS else 30000

    # For small collections, retrieve everything so no data is missed.
    # Threshold: if the whole collection fits comfortably, skip similarity ranking.
    SMALL_COLLECTION_THRESHOLD = 30
    if total <= SMALL_COLLECTION_THRESHOLD:
        all_data = collection.get(include=["documents", "metadatas"])
        docs: list[str] = all_data.get("documents") or []
        metas: list[dict] = all_data.get("metadatas") or []
    else:
        query_vec: list[float] = await asyncio.to_thread(embeddings.embed_query, query)
        n_results = min(safe_k, total)
        results = collection.query(query_embeddings=[query_vec], n_results=n_results)
        docs = (results.get("documents") or [[]])[0]
        metas = (results.get("metadatas") or [[]])[0]

    if not docs:
        return ""

    sections: list[str] = []
    for i, (doc, meta) in enumerate(zip(docs, metas), start=1):
        filename = meta.get("filename", "document")
        page = meta.get("page")
        sheet = meta.get("sheet")
        row_start = meta.get("row_start")
        row_end = meta.get("row_end")
        label = filename
        if page:
            label += f" \u2014 page {page}"
        elif sheet:
            label += f" \u2014 sheet {sheet}"
            if row_start and row_end:
                label += f", rows {row_start}-{row_end}"
        source_id = f"S{i}"
        sections.append(f"[{source_id} | {label}]\n{doc}")

    context = (
        "The following context was extracted from documents the user has uploaded. "
        "Use it to answer their question accurately. Cite sources using their source IDs, "
        "for example [S1].\n\n"
        + "\n\n".join(sections)
    )

    if max_chars > 0 and len(context) > max_chars:
        # Truncate at a newline boundary to avoid cutting mid-row
        truncated = context[:max_chars]
        last_newline = truncated.rfind("\n")
        return truncated[:last_newline] if last_newline > max_chars // 2 else truncated
    return context


async def thread_has_documents(thread_id: uuid.UUID) -> bool:
    """Return True if the thread has at least one indexed chunk."""
    client = _get_client()
    try:
        col = client.get_collection(name=_collection_name(thread_id))
        return col.count() > 0
    except Exception:
        return False


async def list_indexed_files(thread_id: uuid.UUID) -> list[dict]:
    """
    Return a deduplicated list of { file_id, filename } dicts for all files
    indexed in the thread's collection.
    """
    client = _get_client()
    try:
        col = client.get_collection(name=_collection_name(thread_id))
        result = col.get(include=["metadatas"])
        seen: dict[str, str] = {}
        for meta in result.get("metadatas") or []:
            fid = meta.get("file_id", "")
            if fid and fid not in seen:
                seen[fid] = meta.get("filename", "unknown")
        return [{"file_id": k, "filename": v} for k, v in seen.items()]
    except Exception:
        return []


async def delete_file_from_thread(thread_id: uuid.UUID, file_id: str) -> None:
    """Remove all chunks belonging to *file_id* from the thread's collection."""
    client = _get_client()
    try:
        col = client.get_collection(name=_collection_name(thread_id))
        col.delete(where={"file_id": file_id})
    except Exception:
        pass


async def delete_thread_collection(thread_id: uuid.UUID) -> None:
    """Delete the entire Chroma collection for a thread (called on thread deletion)."""
    client = _get_client()
    try:
        client.delete_collection(name=_collection_name(thread_id))
    except Exception:
        pass
