"""
Extract text from uploaded files and split into overlapping chunks for RAG indexing.
Supported formats: PDF (.pdf), Word (.docx, .doc), CSV (.csv), Excel (.xls, .xlsx), and Text (.txt).
"""

from __future__ import annotations

import csv
import io

CHUNK_SIZE = 2500      # characters per chunk
CHUNK_OVERLAP = 300    # character overlap between consecutive chunks
ROWS_PER_CHUNK = 60    # rows per chunk for tabular data (CSV/XLSX/XLS)

# Extensions that can be indexed
INDEXABLE_EXTENSIONS = {".pdf", ".docx", ".doc", ".csv", ".xls", ".xlsx", ".txt"}


def can_index(ext: str) -> bool:
    """Return True if the file extension is supported for RAG indexing."""
    return ext.lower() in INDEXABLE_EXTENSIONS


def _chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Split *text* into overlapping chunks of at most *chunk_size* characters."""
    text = text.strip()
    if not text:
        return []

    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(text):
            break
        start = end - overlap
    return chunks


def _extract_pdf(data: bytes) -> list[tuple[str, dict]]:
    """Return (text_chunk, metadata) pairs extracted from PDF bytes."""
    try:
        from pypdf import PdfReader
    except ImportError:
        return []

    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception:
        return []

    if getattr(reader, "is_encrypted", False):
        try:
            reader.decrypt("")
        except Exception:
            return []

    results: list[tuple[str, dict]] = []
    for page_num, page in enumerate(reader.pages, start=1):
        try:
            page_text = page.extract_text() or ""
        except Exception:
            page_text = ""

        # Some PDFs extract poorly in default mode; try layout mode as fallback.
        if not page_text.strip():
            try:
                page_text = page.extract_text(extraction_mode="layout") or ""
            except Exception:
                page_text = ""

        for chunk_idx, chunk in enumerate(_chunk_text(page_text)):
            results.append((chunk, {"page": page_num, "chunk_index": chunk_idx}))
    return results


def _extract_docx(data: bytes) -> list[tuple[str, dict]]:
    """Return (text_chunk, metadata) pairs extracted from DOCX bytes."""
    try:
        import docx  # python-docx
    except ImportError:
        return []

    doc = docx.Document(io.BytesIO(data))
    full_text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    results: list[tuple[str, dict]] = []
    for chunk_idx, chunk in enumerate(_chunk_text(full_text)):
        results.append((chunk, {"chunk_index": chunk_idx}))
    return results


def _extract_csv(data: bytes) -> list[tuple[str, dict]]:
    """Return (text_chunk, metadata) pairs extracted from CSV bytes.

    Uses row-boundary chunking so rows are never split mid-way, and prepends
    the header row to every chunk so each chunk is self-contained.
    """
    text = data.decode("utf-8", errors="ignore")
    reader = csv.reader(io.StringIO(text))
    all_rows = [row for row in reader if any(cell.strip() for cell in row)]

    if not all_rows:
        return []

    header_row = all_rows[0]
    header_str = ", ".join(cell.strip() for cell in header_row)
    data_rows = all_rows[1:]

    # Tiny file — no data rows, return header only
    if not data_rows:
        return [(f"Headers: {header_str}", {"chunk_index": 0})]

    results: list[tuple[str, dict]] = []
    for chunk_idx, start in enumerate(range(0, len(data_rows), ROWS_PER_CHUNK)):
        group = data_rows[start : start + ROWS_PER_CHUNK]
        row_lines = [
            ", ".join(str(cell).strip() for cell in row if str(cell).strip())
            for row in group
        ]
        row_lines = [line for line in row_lines if line]
        if not row_lines:
            continue
        chunk_text = f"Headers: {header_str}\n" + "\n".join(row_lines)
        results.append((
            chunk_text,
            {"chunk_index": chunk_idx, "row_start": start + 2, "row_end": start + len(group) + 1},
        ))
    return results


def _extract_xlsx(data: bytes) -> list[tuple[str, dict]]:
    """Return (text_chunk, metadata) pairs extracted from XLSX bytes.

    Uses row-boundary chunking per sheet, with the header row prepended to
    every chunk so each chunk is self-contained.
    """
    try:
        from openpyxl import load_workbook
    except ImportError:
        return []

    workbook = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    results: list[tuple[str, dict]] = []
    chunk_idx = 0

    for sheet in workbook.worksheets:
        all_rows: list[list[str]] = []
        for row in sheet.iter_rows(values_only=True):
            values = [str(v).strip() for v in row if v is not None and str(v).strip()]
            if values:
                all_rows.append(values)

        if not all_rows:
            continue

        header_row = all_rows[0]
        header_str = ", ".join(header_row)
        data_rows = all_rows[1:]

        if not data_rows:
            results.append((
                f"[Sheet: {sheet.title}]\nHeaders: {header_str}",
                {"sheet": sheet.title, "chunk_index": chunk_idx},
            ))
            chunk_idx += 1
            continue

        for start in range(0, len(data_rows), ROWS_PER_CHUNK):
            group = data_rows[start : start + ROWS_PER_CHUNK]
            row_lines = [", ".join(row) for row in group if row]
            if not row_lines:
                continue
            chunk_text = f"[Sheet: {sheet.title}]\nHeaders: {header_str}\n" + "\n".join(row_lines)
            results.append((
                chunk_text,
                {"sheet": sheet.title, "chunk_index": chunk_idx,
                 "row_start": start + 2, "row_end": start + len(group) + 1},
            ))
            chunk_idx += 1

    return results


def _extract_xls(data: bytes) -> list[tuple[str, dict]]:
    """Return (text_chunk, metadata) pairs extracted from XLS bytes."""
    try:
        import xlrd
    except ImportError:
        return []

    workbook = xlrd.open_workbook(file_contents=data, on_demand=True)
    results: list[tuple[str, dict]] = []
    chunk_idx = 0

    for sheet in workbook.sheets():
        all_rows: list[list[str]] = []
        for row_idx in range(sheet.nrows):
            values = [
                str(sheet.cell_value(row_idx, col_idx)).strip()
                for col_idx in range(sheet.ncols)
                if sheet.cell_value(row_idx, col_idx)
            ]
            if values:
                all_rows.append(values)

        if not all_rows:
            continue

        header_row = all_rows[0]
        header_str = ", ".join(header_row)
        data_rows = all_rows[1:]

        if not data_rows:
            results.append((
                f"[Sheet: {sheet.name}]\nHeaders: {header_str}",
                {"sheet": sheet.name, "chunk_index": chunk_idx},
            ))
            chunk_idx += 1
            continue

        for start in range(0, len(data_rows), ROWS_PER_CHUNK):
            group = data_rows[start : start + ROWS_PER_CHUNK]
            row_lines = [", ".join(row) for row in group if row]
            if not row_lines:
                continue
            chunk_text = f"[Sheet: {sheet.name}]\nHeaders: {header_str}\n" + "\n".join(row_lines)
            results.append((
                chunk_text,
                {"sheet": sheet.name, "chunk_index": chunk_idx,
                 "row_start": start + 2, "row_end": start + len(group) + 1},
            ))
            chunk_idx += 1

    return results


def _extract_txt(data: bytes) -> list[tuple[str, dict]]:
    """Return (text_chunk, metadata) pairs extracted from TXT bytes."""
    text = data.decode("utf-8", errors="ignore")
    results: list[tuple[str, dict]] = []
    for chunk_idx, chunk in enumerate(_chunk_text(text)):
        results.append((chunk, {"chunk_index": chunk_idx}))
    return results


def _extract_doc(data: bytes) -> list[tuple[str, dict]]:
    """Return (text_chunk, metadata) pairs extracted from DOC bytes.
    
    Note: Legacy Microsoft Word 97-2003 (.doc) format is complex to parse
    without external tools. This attempts using python-docx and falls back
    gracefully. For best results, convert .doc to .docx.
    """
    try:
        import docx
    except ImportError:
        return []

    try:
        doc = docx.Document(io.BytesIO(data))
        full_text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        results: list[tuple[str, dict]] = []
        for chunk_idx, chunk in enumerate(_chunk_text(full_text)):
            results.append((chunk, {"chunk_index": chunk_idx}))
        return results
    except Exception:
        return []


_EXTRACTORS = {
    ".pdf": _extract_pdf,
    ".docx": _extract_docx,
    ".doc": _extract_doc,
    ".csv": _extract_csv,
    ".xls": _extract_xls,
    ".xlsx": _extract_xlsx,
    ".txt": _extract_txt,
}


def extract_text_chunks(data: bytes, ext: str) -> list[tuple[str, dict]]:
    """
    Extract and chunk text from *data* for the given file extension.
    Returns a list of (text_chunk, metadata_dict) pairs.
    Returns an empty list for unsupported extensions.
    """
    extractor = _EXTRACTORS.get(ext.lower())
    if extractor is None:
        return []
    return extractor(data)
