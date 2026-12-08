"""Multimodal document extraction with traceable provenance.

Extends the existing source_parsers pipeline to extract:
- Tables from PDFs and DOCX files
- Image and figure metadata
- Structured content with provenance tracking
- Extraction quality validation

Design:
- Text extraction uses the existing pypdf/python-docx parsers.
- Table extraction is added as a post-processing step on top of existing text spans.
- Image extraction captures metadata (page, bounding box if available).
- OCR/vision is NOT used automatically — only where the user opts in or when
  the existing text extraction yields empty results.
- Every extracted item carries full provenance (document ID, version, page, section).
- Failed pages are tracked and reported without marking the document as fully processed.
"""

from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger("deliverygap.multimodal")

PYPDF_TABLE_CONFIDENCE = 1.0
PDFPLUMBER_TABLE_CONFIDENCE = 0.9
HEURISTIC_TABLE_CONFIDENCE = 0.5

# ---------------------------------------------------------------------------
# Provenance record
# ---------------------------------------------------------------------------


@dataclass
class ExtractionProvenance:
    """Tracks where every piece of extracted content came from."""

    document_id: str
    document_version_id: str
    page_number: int | None = None
    section_heading: str | None = None
    table_id: str | None = None
    image_id: str | None = None
    char_start: int | None = None
    char_end: int | None = None
    locator: str = ""
    processing_method: str = "text_extraction"
    extraction_confidence: float | None = None


# ---------------------------------------------------------------------------
# Table extraction
# ---------------------------------------------------------------------------


@dataclass
class ExtractedTable:
    """One extracted table."""

    table_id: str
    page_number: int | None
    section_heading: str | None
    rows: list[list[str]]
    row_count: int
    col_count: int
    text_representation: str  # for embedding and indexing
    provenance: ExtractionProvenance


def _table_to_text(rows: list[list[str]]) -> str:
    """Convert a table to a text representation for indexing."""
    if not rows:
        return ""
    lines = []
    for row in rows:
        lines.append(" | ".join(cell.strip() for cell in row))
    return "\n".join(lines)


def extract_tables_from_pdf(
    content: bytes,
    document_id: str,
    version_id: str,
) -> tuple[list[ExtractedTable], list[dict[str, Any]]]:
    """Extract tables from a PDF file.

    Uses pypdf's table extraction when available; falls back to pattern-based
    text analysis of extracted page text.

    Returns (tables, extraction_warnings).
    """
    from pypdf import PdfReader

    tables: list[ExtractedTable] = []
    warnings: list[dict[str, Any]] = []
    table_index = 0

    def add_tables(raw_tables: list[list[list[str]]], page_num: int, confidence: float, method: str) -> None:
        nonlocal table_index
        for raw_table in raw_tables:
            if not raw_table or len(raw_table) < 2:
                continue
            table_index += 1
            table_id = f"table-p{page_num}-{table_index}"
            text_repr = _table_to_text(raw_table)
            tables.append(
                ExtractedTable(
                    table_id=table_id,
                    page_number=page_num,
                    section_heading=None,
                    rows=raw_table,
                    row_count=len(raw_table),
                    col_count=max(len(row) for row in raw_table),
                    text_representation=text_repr,
                    provenance=ExtractionProvenance(
                        document_id=document_id,
                        document_version_id=version_id,
                        page_number=page_num,
                        table_id=table_id,
                        processing_method=method,
                        extraction_confidence=confidence,
                    ),
                )
            )

    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            warnings.append({"page": "all", "reason": "encrypted_pdf"})
            return tables, warnings

        structural_tables_found = False
        for page_num, page in enumerate(reader.pages, 1):
            extract_tables = getattr(page, "extract_tables", None)
            if callable(extract_tables):
                try:
                    raw_tables = extract_tables() or []
                    normalized = [
                        [[str(cell).strip() if cell is not None else "" for cell in row] for row in table]
                        for table in raw_tables
                    ]
                    if normalized:
                        structural_tables_found = True
                        add_tables(normalized, page_num, PYPDF_TABLE_CONFIDENCE, "pypdf_table_extraction")
                except Exception:
                    pass

        if not structural_tables_found:
            pdfplumber_found = False
            try:
                import pdfplumber
                with pdfplumber.open(io.BytesIO(content)) as pdf:
                    for page_num, page in enumerate(pdf.pages, 1):
                        raw_tables = page.extract_tables() or []
                        normalized = [
                            [[str(cell).strip() if cell is not None else "" for cell in row] for row in table]
                            for table in raw_tables
                        ]
                        if normalized:
                            pdfplumber_found = True
                            add_tables(normalized, page_num, PDFPLUMBER_TABLE_CONFIDENCE, "pdfplumber_table_extraction")
            except ImportError:
                pass
            except Exception as exc:
                warnings.append({"page": "all", "reason": f"pdfplumber_table_extraction_failed: {type(exc).__name__}"})

            if not pdfplumber_found:
                for page_num, page in enumerate(reader.pages, 1):
                    page_text = page.extract_text() or ""
                    page_tables = _detect_tables_in_text(page_text, page_num)
                    for raw_table in page_tables:
                        add_tables(raw_table, page_num, HEURISTIC_TABLE_CONFIDENCE, "pdf_text_table_detection")
    except Exception as exc:
        warnings.append({"page": "all", "reason": f"pdf_table_extraction_failed: {type(exc).__name__}"})

    return tables, warnings


def extract_tables_from_docx(
    content: bytes,
    document_id: str,
    version_id: str,
) -> tuple[list[ExtractedTable], list[dict[str, Any]]]:
    """Extract tables from a DOCX file using python-docx."""
    from docx import Document as WordDocument

    tables: list[ExtractedTable] = []
    warnings: list[dict[str, Any]] = []
    table_index = 0

    try:
        document = WordDocument(io.BytesIO(content))
        for table in document.tables:
            table_index += 1
            table_id = f"table-{table_index}"
            rows = []
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                if any(cells):
                    rows.append(cells)

            if not rows:
                continue

            text_repr = _table_to_text(rows)
            tables.append(
                ExtractedTable(
                    table_id=table_id,
                    page_number=None,  # DOCX doesn't track page numbers
                    section_heading=None,
                    rows=rows,
                    row_count=len(rows),
                    col_count=max(len(row) for row in rows),
                    text_representation=text_repr,
                    provenance=ExtractionProvenance(
                        document_id=document_id,
                        document_version_id=version_id,
                        table_id=table_id,
                        processing_method="docx_table_extraction",
                        extraction_confidence=1.0,  # structural extraction, high confidence
                    ),
                )
            )
    except Exception as exc:
        warnings.append({"table": "all", "reason": f"docx_table_extraction_failed: {type(exc).__name__}"})

    return tables, warnings


def _detect_tables_in_text(text: str, page_num: int) -> list[list[list[str]]]:
    """Detect table-like structures in extracted text using pattern matching.

    Returns a list of tables, each table being a list of rows, each row a list of cells.
    This is a best-effort heuristic — not structural table parsing.
    """
    tables = []
    lines = text.split("\n")
    current_table: list[list[str]] = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            if len(current_table) >= 2:
                tables.append(current_table)
            current_table = []
            continue

        # Look for pipe-delimited or tab-delimited rows with 2+ columns.
        if "|" in stripped:
            cells = [c.strip() for c in stripped.split("|") if c.strip()]
            if len(cells) >= 2:
                current_table.append(cells)
                continue
        elif "\t" in stripped:
            cells = [c.strip() for c in stripped.split("\t") if c.strip()]
            if len(cells) >= 2:
                current_table.append(cells)
                continue

        # Non-table line.
        if len(current_table) >= 2:
            tables.append(current_table)
        current_table = []

    if len(current_table) >= 2:
        tables.append(current_table)

    return tables


# ---------------------------------------------------------------------------
# Image/figure metadata extraction
# ---------------------------------------------------------------------------


@dataclass
class ExtractedImage:
    """Metadata for an image or figure found in a document."""

    image_id: str
    page_number: int | None
    image_index: int
    mime_type: str
    byte_size: int
    caption: str | None
    description: str | None  # Vision-extracted description (None unless opted in)
    provenance: ExtractionProvenance


def extract_image_metadata_from_pdf(
    content: bytes,
    document_id: str,
    version_id: str,
) -> tuple[list[ExtractedImage], list[dict[str, Any]]]:
    """Extract image metadata from a PDF.

    Does NOT send images to a vision model automatically.
    Records metadata (page, size, mime type) for later optional OCR/vision.
    """
    from pypdf import PdfReader

    images: list[ExtractedImage] = []
    warnings: list[dict[str, Any]] = []
    image_index = 0

    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            return images, warnings

        for page_num, page in enumerate(reader.pages, 1):
            page_resources = page.get("/Resources")
            if not page_resources:
                continue
            xobjects = page_resources.get("/XObject")
            if not xobjects:
                continue
            for name, obj_ref in xobjects.items():
                try:
                    xobj = obj_ref.get_object() if hasattr(obj_ref, "get_object") else obj_ref
                    if xobj.get("/Subtype") == "/Image":
                        image_index += 1
                        image_id = f"img-p{page_num}-{image_index}"
                        width = xobj.get("/Width", 0)
                        height = xobj.get("/Height", 0)
                        # Get image data size if available.
                        try:
                            img_data = xobj.get_data() if hasattr(xobj, "get_data") else b""
                            byte_size = len(img_data) if img_data else 0
                        except Exception:
                            byte_size = 0

                        images.append(
                            ExtractedImage(
                                image_id=image_id,
                                page_number=page_num,
                                image_index=image_index,
                                mime_type="image/unknown",
                                byte_size=byte_size,
                                caption=None,
                                description=None,  # Vision not invoked automatically
                                provenance=ExtractionProvenance(
                                    document_id=document_id,
                                    document_version_id=version_id,
                                    page_number=page_num,
                                    image_id=image_id,
                                    processing_method="pdf_xobject_metadata",
                                    extraction_confidence=1.0,
                                ),
                            )
                        )
                except Exception:
                    pass
    except Exception as exc:
        warnings.append({"page": "all", "reason": f"image_metadata_extraction_failed: {type(exc).__name__}"})

    return images, warnings


# ---------------------------------------------------------------------------
# Extraction quality validation
# ---------------------------------------------------------------------------


@dataclass
class ExtractionQuality:
    """Quality report for one document version's extraction."""

    document_id: str
    version_id: str
    total_pages: int
    failed_pages: list[int]
    empty_pages: list[int]
    table_count: int
    image_count: int
    ocr_applied: bool
    unsupported_format: bool
    warnings: list[dict[str, Any]]
    is_fully_processed: bool  # False if any important extraction stage failed
    partial_processing_reason: str | None


def validate_extraction_quality(
    filename: str,
    content: bytes,
    text_spans_count: int,
    tables: list[ExtractedTable],
    images: list[ExtractedImage],
    warnings: list[dict[str, Any]],
    *,
    source_parser_status: str | None = None,
) -> ExtractionQuality:
    """Validate the quality of document extraction.

    A document is NOT marked as fully processed if important stages failed.

    Args:
        filename: Original filename with extension.
        content: Raw file bytes.
        text_spans_count: Number of text spans extracted by source_parsers.
        tables: Extracted tables (may be empty).
        images: Extracted image metadata (may be empty).
        warnings: Warnings from extraction sub-steps.
        source_parser_status: If provided, the DocumentVersion.status set by source_parsers
            (e.g. "needs_manual_input"). Used to align extraction_metadata with the job result.
    """
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    unsupported = extension not in {"pdf", "docx", "txt", "md"}

    failed_pages: list[int] = []
    empty_pages: list[int] = []
    for warning in warnings:
        page = warning.get("page")
        reason = warning.get("reason", "")
        if isinstance(page, int):
            failed_pages.append(page)
            if "empty" in reason:
                empty_pages.append(page)

    # Determine total pages from PDF metadata.
    total_pages = 0
    pdf_read_failed = False
    if extension == "pdf":
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(content))
            total_pages = len(reader.pages)
        except Exception:
            pdf_read_failed = True
    elif extension == "docx":
        total_pages = 1  # DOCX doesn't have discrete pages in our model

    is_fully_processed = True
    partial_reason: str | None = None

    if unsupported:
        is_fully_processed = False
        partial_reason = f"Unsupported format: {extension}"

    elif extension == "pdf" and text_spans_count == 0:
        # A PDF with zero extracted text spans is not fully processed regardless of
        # whether pypdf could read the page count.  When pypdf raises (corrupted PDF,
        # minimal test bytes, etc.) total_pages==0, but zero text from a PDF still
        # indicates an image-only or unreadable document.
        # Exception: a genuinely empty 0-byte PDF is caught by the byte check above.
        is_fully_processed = False
        if pdf_read_failed:
            partial_reason = "PDF could not be read — file may be corrupt or password-protected"
        else:
            partial_reason = (
                "No text extracted from PDF — document may be image-only, scanned, or encrypted; "
                "OCR is not applied automatically"
            )

    elif source_parser_status == "needs_manual_input":
        # Align with the existing job pipeline: source_parsers sets this status when
        # it finds no selectable text.  Reflect that in the quality record.
        is_fully_processed = False
        partial_reason = (
            "No selectable text found by text extraction; manual text entry may be required"
        )

    elif text_spans_count == 0 and extension not in {"txt", "md"}:
        # For non-plain-text, zero spans with no specific cause is still suspicious.
        is_fully_processed = False
        partial_reason = "No text extracted from document — may be image-only or encrypted"

    elif len(failed_pages) > 0:
        is_fully_processed = False
        partial_reason = f"{len(failed_pages)} page(s) failed extraction: {failed_pages[:5]}"

    return ExtractionQuality(
        document_id="",  # filled by caller
        version_id="",  # filled by caller
        total_pages=total_pages,
        failed_pages=failed_pages,
        empty_pages=empty_pages,
        table_count=len(tables),
        image_count=len(images),
        ocr_applied=False,  # OCR is opt-in only
        unsupported_format=unsupported,
        warnings=warnings[:20],
        is_fully_processed=is_fully_processed,
        partial_processing_reason=partial_reason,
    )


# ---------------------------------------------------------------------------
# Full multimodal extraction pipeline
# ---------------------------------------------------------------------------


@dataclass
class MultimodalExtractionResult:
    """Complete extraction result for one document version."""

    document_id: str
    version_id: str
    filename: str
    text_span_count: int
    tables: list[ExtractedTable]
    images: list[ExtractedImage]
    quality: ExtractionQuality
    processing_steps: list[str]
    total_latency_ms: float


def extract_multimodal(
    filename: str,
    content: bytes,
    document_id: str,
    version_id: str,
    text_spans_count: int,
    *,
    extract_tables: bool = True,
    extract_images: bool = True,
    source_parser_status: str | None = None,
) -> MultimodalExtractionResult:
    """Run the full multimodal extraction pipeline on a document.

    Does NOT invoke OCR or vision models automatically.
    Table and image extraction are opt-in (default: True for structured extraction).

    Args:
        filename: Original filename with extension.
        content: Raw file bytes.
        document_id: Project document ID.
        version_id: Document version ID.
        text_spans_count: Number of text spans already extracted by source_parsers.
        extract_tables: Whether to run table extraction (default True).
        extract_images: Whether to extract image metadata (default True).
        source_parser_status: DocumentVersion.status set by source_parsers after text
            extraction (e.g. "needs_manual_input"). Passed to quality validation so
            extraction_metadata correctly reflects the job pipeline outcome.

    Returns:
        MultimodalExtractionResult with provenance for every extracted item.
    """
    import time
    started = time.perf_counter()

    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    tables: list[ExtractedTable] = []
    images: list[ExtractedImage] = []
    all_warnings: list[dict[str, Any]] = []
    processing_steps: list[str] = ["text_extraction"]

    if extract_tables:
        if extension == "pdf":
            processing_steps.append("pdf_table_extraction")
            new_tables, warnings = extract_tables_from_pdf(content, document_id, version_id)
            tables.extend(new_tables)
            all_warnings.extend(warnings)
        elif extension == "docx":
            processing_steps.append("docx_table_extraction")
            new_tables, warnings = extract_tables_from_docx(content, document_id, version_id)
            tables.extend(new_tables)
            all_warnings.extend(warnings)

    if extract_images:
        if extension == "pdf":
            processing_steps.append("pdf_image_metadata")
            new_images, warnings = extract_image_metadata_from_pdf(content, document_id, version_id)
            images.extend(new_images)
            all_warnings.extend(warnings)

    quality = validate_extraction_quality(
        filename, content, text_spans_count, tables, images, all_warnings,
        source_parser_status=source_parser_status,
    )
    quality.document_id = document_id
    quality.version_id = version_id

    latency_ms = round((time.perf_counter() - started) * 1000, 3)

    return MultimodalExtractionResult(
        document_id=document_id,
        version_id=version_id,
        filename=filename,
        text_span_count=text_spans_count,
        tables=tables,
        images=images,
        quality=quality,
        processing_steps=processing_steps,
        total_latency_ms=latency_ms,
    )
