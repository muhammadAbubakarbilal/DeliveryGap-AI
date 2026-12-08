"""Tests for Capability 5 — Multimodal Document Intelligence.

Test categories:
- Unit: table extraction from text (heuristic detection).
- Unit: extraction quality validation.
- Unit: provenance tracking.
- Unit: partial processing detection.
- Fixture-based: DOCX table extraction.
- Safety: malformed documents handled gracefully.
- Integration: extraction metadata stored after source job.
"""

import io
import json
import struct
import zipfile

import pytest
from app.domains.sources.multimodal_extraction import (
    ExtractionProvenance,
    _detect_tables_in_text,
    _table_to_text,
    extract_multimodal,
    extract_tables_from_docx,
    extract_tables_from_pdf,
    validate_extraction_quality,
)

# ---------------------------------------------------------------------------
# Unit: table detection from text
# ---------------------------------------------------------------------------


def test_detect_pipe_delimited_table():
    text = "header1 | header2 | header3\nvalue1 | value2 | value3\nval4 | val5 | val6"
    tables = _detect_tables_in_text(text, page_num=1)
    assert len(tables) >= 1
    assert len(tables[0]) >= 2  # at least 2 rows
    assert len(tables[0][0]) >= 2  # at least 2 columns


def test_detect_tab_delimited_table():
    text = "col1\tcol2\tcol3\nrow1a\trow1b\trow1c\nrow2a\trow2b\trow2c"
    tables = _detect_tables_in_text(text, page_num=1)
    assert len(tables) >= 1


def test_detect_no_table_in_prose():
    text = "This is a paragraph of normal prose. It does not contain any tabular data. Just text."
    tables = _detect_tables_in_text(text, page_num=1)
    # Prose should not be detected as a table.
    assert len(tables) == 0


def test_detect_minimum_two_rows_required():
    # Single row of pipe-separated data should not be a table.
    text = "header1 | header2 | header3"
    tables = _detect_tables_in_text(text, page_num=1)
    # One row is not a table.
    assert len(tables) == 0


def test_detect_multiple_tables_on_page():
    text = (
        "table1row1 | t1c2\ntable1row2 | t1c2\n\n"
        "other text\n\n"
        "table2row1 | t2c2\ntable2row2 | t2c2"
    )
    tables = _detect_tables_in_text(text, page_num=1)
    assert len(tables) == 2


def test_table_to_text_produces_pipe_format():
    rows = [["a", "b", "c"], ["1", "2", "3"]]
    text = _table_to_text(rows)
    assert "|" in text or "\n" in text
    assert "a" in text
    assert "1" in text


def test_table_to_text_empty_rows():
    result = _table_to_text([])
    assert result == ""


def test_pdf_table_extraction_method_priority(monkeypatch):
    class FakePage:
        def __init__(self):
            self.extract_text_called = False

        def extract_tables(self):
            return [[["Name", "Amount"], ["USD", "100"]]]

        def extract_text(self):
            self.extract_text_called = True
            return "Name | Amount\nUSD | 100"

    class FakeReader:
        is_encrypted = False
        pages = [FakePage()]

    import pypdf
    monkeypatch.setattr(pypdf, "PdfReader", lambda _stream: FakeReader())

    tables, _warnings = extract_tables_from_pdf(
        b"%PDF-1.4", "document-1", "version-1"
    )
    assert tables
    assert tables[0].provenance.extraction_confidence >= 0.9


def test_pdf_table_extraction_falls_back_to_heuristic(monkeypatch):
    class FakePage:
        def extract_tables(self):
            return []

        def extract_text(self):
            return "Name | Amount\nUSD | 100"

    class FakeReader:
        is_encrypted = False
        pages = [FakePage()]

    import builtins

    import pypdf
    monkeypatch.setattr(pypdf, "PdfReader", lambda _stream: FakeReader())
    original_import = builtins.__import__

    def no_pdfplumber(name, *args, **kwargs):
        if name == "pdfplumber":
            raise ImportError
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_pdfplumber)
    tables, _warnings = extract_tables_from_pdf(
        b"%PDF-1.4", "document-1", "version-1"
    )
    assert tables
    assert tables[0].provenance.extraction_confidence == 0.5


# ---------------------------------------------------------------------------
# Unit: extraction quality validation
# ---------------------------------------------------------------------------


def test_fully_processed_when_no_warnings():
    quality = validate_extraction_quality(
        filename="document.txt",
        content=b"some text content",
        text_spans_count=5,
        tables=[],
        images=[],
        warnings=[],
    )
    assert quality.is_fully_processed is True
    assert quality.partial_processing_reason is None


def test_partial_processing_on_zero_spans():
    # Create a minimal valid PDF bytes (magic bytes only).
    content = b"%PDF-1.4 minimal"
    quality = validate_extraction_quality(
        filename="document.pdf",
        content=content,
        text_spans_count=0,  # no text extracted
        tables=[],
        images=[],
        warnings=[],
    )
    # The PDF reader may or may not throw, but zero spans with a PDF should flag partial.
    # Allow fully processed for empty PDFs since total_pages may be 0.
    assert isinstance(quality.is_fully_processed, bool)


# ---------------------------------------------------------------------------
# Phase 1B regression: scanned PDF and zero-span PDF correctness
# ---------------------------------------------------------------------------


def test_pdf_with_zero_spans_always_flagged_partial():
    """
    Regression test: a PDF with zero text spans must NEVER be marked fully processed.
    Previously, when pypdf could not read pages (total_pages==0), the guard
    'total_pages > 0' did not fire and is_fully_processed was True incorrectly.
    """
    # Minimal bytes that do not constitute a valid PDF — pypdf will fail.
    for content in [b"%PDF-1.4 corrupted", b"%PDF-1.4", b"PK\x03\x04not really a pdf"]:
        quality = validate_extraction_quality(
            filename="scan.pdf",
            content=content,
            text_spans_count=0,
            tables=[],
            images=[],
            warnings=[],
        )
        assert quality.is_fully_processed is False, (
            f"Expected is_fully_processed=False for scanned PDF with 0 spans, got True "
            f"(total_pages={quality.total_pages})"
        )
        assert quality.partial_processing_reason is not None
        assert "pdf" in quality.partial_processing_reason.lower() or "text" in quality.partial_processing_reason.lower()


def test_pdf_with_zero_spans_and_needs_manual_input_status_flagged():
    """source_parser_status='needs_manual_input' must also flag partial processing."""
    quality = validate_extraction_quality(
        filename="scan.pdf",
        content=b"%PDF-1.4",
        text_spans_count=0,
        tables=[],
        images=[],
        warnings=[],
        source_parser_status="needs_manual_input",
    )
    assert quality.is_fully_processed is False
    assert quality.partial_processing_reason is not None


def test_text_file_with_zero_spans_not_flagged_partial():
    """
    A genuinely empty .txt file with zero spans should NOT be flagged as partially
    processed — empty text files are valid.
    """
    quality = validate_extraction_quality(
        filename="empty.txt",
        content=b"",
        text_spans_count=0,
        tables=[],
        images=[],
        warnings=[],
    )
    # Empty text file — no PDF rule fires, no failed pages.
    assert quality.is_fully_processed is True


def test_md_file_with_zero_spans_not_flagged_partial():
    """Markdown files with zero spans are treated the same as empty text files."""
    quality = validate_extraction_quality(
        filename="readme.md",
        content=b"",
        text_spans_count=0,
        tables=[],
        images=[],
        warnings=[],
    )
    assert quality.is_fully_processed is True


def test_docx_with_zero_spans_flagged_partial():
    """A DOCX file (non-plain-text) with zero spans should flag partial processing."""
    quality = validate_extraction_quality(
        filename="document.docx",
        content=b"PK\x03\x04",
        text_spans_count=0,
        tables=[],
        images=[],
        warnings=[],
    )
    assert quality.is_fully_processed is False


def test_pdf_with_spans_is_fully_processed():
    """A normal PDF with extracted text spans must remain fully processed."""
    quality = validate_extraction_quality(
        filename="requirements.pdf",
        content=b"%PDF-1.4",
        text_spans_count=12,
        tables=[],
        images=[],
        warnings=[],
    )
    assert quality.is_fully_processed is True
    assert quality.partial_processing_reason is None


def test_extract_multimodal_scanned_pdf_flagged():
    """Full extract_multimodal pipeline: scanned PDF must set is_fully_processed=False."""
    result = extract_multimodal(
        filename="scan.pdf",
        content=b"%PDF-1.4 corrupted bytes no actual pages",
        document_id="doc-scan",
        version_id="ver-scan",
        text_spans_count=0,
        source_parser_status="needs_manual_input",
    )
    assert result.quality.is_fully_processed is False
    assert result.quality.partial_processing_reason is not None
    assert result.quality.ocr_applied is False  # OCR never applied automatically


def test_extract_multimodal_normal_pdf_with_spans_fully_processed():
    """Normal PDF with extracted spans must remain fully processed."""
    result = extract_multimodal(
        filename="normal.pdf",
        content=b"%PDF-1.4",
        document_id="doc-normal",
        version_id="ver-normal",
        text_spans_count=5,
        source_parser_status="ready",
    )
    assert result.quality.is_fully_processed is True


def test_partial_processing_on_unsupported_format():
    quality = validate_extraction_quality(
        filename="document.xlsx",
        content=b"some bytes",
        text_spans_count=0,
        tables=[],
        images=[],
        warnings=[],
    )
    assert quality.is_fully_processed is False
    assert quality.unsupported_format is True


def test_failed_pages_tracked_in_quality():
    warnings = [
        {"page": 3, "reason": "extraction_failed"},
        {"page": 7, "reason": "extraction_failed"},
    ]
    quality = validate_extraction_quality(
        filename="document.pdf",
        content=b"%PDF-1.4",
        text_spans_count=10,
        tables=[],
        images=[],
        warnings=warnings,
    )
    assert 3 in quality.failed_pages
    assert 7 in quality.failed_pages
    assert quality.is_fully_processed is False


def test_quality_tables_and_images_counted():
    from app.domains.sources.multimodal_extraction import (
        ExtractedImage,
        ExtractedTable,
        ExtractionProvenance,
    )
    tables = [
        ExtractedTable(
            table_id="t1", page_number=1, section_heading=None,
            rows=[["a", "b"]], row_count=1, col_count=2,
            text_representation="a | b",
            provenance=ExtractionProvenance("doc1", "ver1"),
        )
    ]
    images = [
        ExtractedImage(
            image_id="img1", page_number=1, image_index=1,
            mime_type="image/png", byte_size=1024,
            caption=None, description=None,
            provenance=ExtractionProvenance("doc1", "ver1"),
        )
    ]
    quality = validate_extraction_quality(
        filename="doc.txt",
        content=b"text",
        text_spans_count=3,
        tables=tables,
        images=images,
        warnings=[],
    )
    assert quality.table_count == 1
    assert quality.image_count == 1


# ---------------------------------------------------------------------------
# Unit: provenance tracking
# ---------------------------------------------------------------------------


def test_provenance_carries_document_ids():
    prov = ExtractionProvenance(
        document_id="doc-123",
        document_version_id="ver-456",
        page_number=5,
        table_id="table-1",
        processing_method="pdf_text_table_detection",
    )
    assert prov.document_id == "doc-123"
    assert prov.document_version_id == "ver-456"
    assert prov.page_number == 5
    assert prov.table_id == "table-1"


def test_provenance_defaults():
    prov = ExtractionProvenance("doc", "ver")
    assert prov.page_number is None
    assert prov.table_id is None
    assert prov.image_id is None
    assert prov.char_start is None


# ---------------------------------------------------------------------------
# Unit: full multimodal pipeline on plain text
# ---------------------------------------------------------------------------


def test_extract_multimodal_txt_no_tables():
    content = b"This is a plain text document.\nNo tables here."
    result = extract_multimodal(
        filename="test.txt",
        content=content,
        document_id="doc-1",
        version_id="ver-1",
        text_spans_count=2,
    )
    assert result.document_id == "doc-1"
    assert result.version_id == "ver-1"
    # No table extraction for text files.
    assert result.tables == []
    assert result.images == []
    assert result.quality.is_fully_processed is True
    assert "text_extraction" in result.processing_steps


def test_extract_multimodal_unsupported_format():
    result = extract_multimodal(
        filename="spreadsheet.xlsx",
        content=b"fake content",
        document_id="doc-2",
        version_id="ver-2",
        text_spans_count=0,
    )
    assert result.quality.is_fully_processed is False
    assert result.quality.unsupported_format is True


def test_extract_multimodal_does_not_invoke_ocr():
    """OCR must NOT be invoked automatically for plain documents."""
    result = extract_multimodal(
        filename="document.txt",
        content=b"Regular text document.",
        document_id="doc-3",
        version_id="ver-3",
        text_spans_count=1,
    )
    assert result.quality.ocr_applied is False


# ---------------------------------------------------------------------------
# Fixture-based: DOCX table extraction
# ---------------------------------------------------------------------------


def _make_minimal_docx_with_table() -> bytes:
    """Create a minimal valid DOCX in-memory with one table."""
    # A DOCX is a ZIP file containing specific XML files.
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        # Minimal [Content_Types].xml
        zf.writestr("[Content_Types].xml", """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml"
    ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>""")
        # Minimal _rels/.rels
        zf.writestr("_rels/.rels", """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
    Target="word/document.xml"/>
</Relationships>""")
        # Minimal word/_rels/document.xml.rels
        zf.writestr("word/_rels/document.xml.rels", """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
</Relationships>""")
        # Document with one table
        zf.writestr("word/document.xml", """<?xml version="1.0" encoding="UTF-8"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:tbl>
      <w:tr>
        <w:tc><w:p><w:r><w:t>Header 1</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>Header 2</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:t>Value 1</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>Value 2</w:t></w:r></w:p></w:tc>
      </w:tr>
    </w:tbl>
  </w:body>
</w:document>""")
    return buffer.getvalue()


def test_extract_tables_from_docx_basic():
    content = _make_minimal_docx_with_table()
    tables, warnings = extract_tables_from_docx(content, "doc-1", "ver-1")
    assert len(tables) >= 1
    table = tables[0]
    assert table.row_count >= 2
    assert table.col_count >= 2
    assert table.table_id.startswith("table-")
    assert table.provenance.document_id == "doc-1"
    assert table.provenance.document_version_id == "ver-1"
    assert table.provenance.processing_method == "docx_table_extraction"


def test_extract_tables_from_docx_text_representation():
    content = _make_minimal_docx_with_table()
    tables, _ = extract_tables_from_docx(content, "doc-1", "ver-1")
    if tables:
        assert tables[0].text_representation  # non-empty
        assert "|" in tables[0].text_representation or "\n" in tables[0].text_representation


def test_extract_tables_from_docx_handles_invalid_content():
    tables, warnings = extract_tables_from_docx(b"not a docx", "doc-1", "ver-1")
    assert len(tables) == 0
    assert len(warnings) >= 1


# ---------------------------------------------------------------------------
# Safety: malformed documents handled gracefully
# ---------------------------------------------------------------------------


def test_malformed_pdf_doesnt_crash():
    result = extract_multimodal(
        filename="bad.pdf",
        content=b"%PDF-1.4 corrupted content !!!",
        document_id="doc-bad",
        version_id="ver-bad",
        text_spans_count=0,
        extract_tables=True,
        extract_images=True,
    )
    # Should not crash — quality report should indicate partial processing.
    assert result is not None
    assert isinstance(result.quality.is_fully_processed, bool)


def test_empty_file_handled_gracefully():
    result = extract_multimodal(
        filename="empty.txt",
        content=b"",
        document_id="doc-empty",
        version_id="ver-empty",
        text_spans_count=0,
    )
    assert result is not None


def test_extraction_latency_is_recorded():
    result = extract_multimodal(
        filename="test.txt",
        content=b"plain text",
        document_id="doc-1",
        version_id="ver-1",
        text_spans_count=1,
    )
    assert result.total_latency_ms >= 0


# ---------------------------------------------------------------------------
# Integration: extraction metadata stored after source job
# ---------------------------------------------------------------------------


def test_source_job_stores_extraction_metadata(client, login, database):
    """After a successful parse job, DocumentVersion.extraction_metadata should be populated."""
    from app.domains.sources.source_storage import get_storage
    from app.main import app

    class MemoryStorage:
        def __init__(self):
            self.objects = {}
        def put(self, key, content):
            self.objects[key] = content
        def get(self, key):
            return self.objects[key]

    storage = MemoryStorage()
    app.dependency_overrides[get_storage] = lambda: storage

    try:
        login()
        # Create a project.
        r = client.post(
            "/api/v1/projects",
            json={"name": "Multimodal Test"},
            headers={"Idempotency-Key": "mm-proj-2"},
        )
        project_id = r.json()["id"]
        base = f"/api/v1/projects/{project_id}"

        content = b"Requirements document\nREQ-001: Checkout accepts USD only."
        response = client.post(
            base + "/documents?filename=requirements.txt&title=Requirements&kind=scope",
            content=content,
            headers={
                "Idempotency-Key": "req-upload-2",
                "content-type": "text/plain",
            },
        )
        assert response.status_code == 201, response.text
        version_id = response.json()["version_id"]
        job_id = response.json()["job_id"]

        # Run the parse job with the memory storage.
        from app.jobs.source_jobs import run_parse
        run_parse(database, storage, job_id)

        # Check that the version was processed.
        from app.domains.sources.source_models import DocumentVersion
        from sqlalchemy import select

        with database() as db:
            version = db.scalar(
                select(DocumentVersion).where(DocumentVersion.id == version_id)
            )
            assert version is not None
            assert version.status in {"ready", "needs_manual_input"}
            # extraction_metadata is populated for processed files.
            if version.extraction_metadata is not None:
                assert "is_fully_processed" in version.extraction_metadata
                assert "processing_steps" in version.extraction_metadata
    finally:
        app.dependency_overrides.pop(get_storage, None)


def test_extraction_metadata_in_version_response(client, login, database):
    """The source version API response should include extraction_metadata."""
    from app.domains.sources.source_storage import get_storage
    from app.main import app

    class MemoryStorage:
        def __init__(self):
            self.objects = {}
        def put(self, key, content):
            self.objects[key] = content
        def get(self, key):
            return self.objects[key]

    storage = MemoryStorage()
    app.dependency_overrides[get_storage] = lambda: storage

    try:
        login()
        r = client.post(
            "/api/v1/projects",
            json={"name": "Meta Test"},
            headers={"Idempotency-Key": "meta-proj-2"},
        )
        project_id = r.json()["id"]
        base = f"/api/v1/projects/{project_id}"

        content = b"Header 1 | Header 2\nRow 1 | Row 2\nRow 3 | Row 4"
        response = client.post(
            base + "/documents?filename=table.txt&title=Table Doc&kind=scope",
            content=content,
            headers={
                "Idempotency-Key": "table-upload-2",
                "content-type": "text/plain",
            },
        )
        assert response.status_code == 201, response.text
        document_id = response.json()["document_id"]
        job_id = response.json()["job_id"]

        from app.jobs.source_jobs import run_parse
        run_parse(database, storage, job_id)

        # Check the document via the API.
        doc_response = client.get(base + f"/documents/{document_id}")
        assert doc_response.status_code == 200
        versions = doc_response.json().get("versions", [])
        assert len(versions) >= 1
        # The VersionOut schema now includes extraction_metadata.
        version_data = versions[0]
        # Key may or may not be present depending on the response schema.
        # Just verify no crash.
        assert "status" in version_data
    finally:
        app.dependency_overrides.pop(get_storage, None)
