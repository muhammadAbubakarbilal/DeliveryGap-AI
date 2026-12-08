from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class InspectorRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    kind: str
    status: str
    error: str | None
    attempts: int
    created_at: datetime
    provenance: dict[str, object]


class RagSearchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    baseline_id: str
    query: str
    top_k: int = Field(default=5, ge=1, le=40)
    candidate_limit: int = Field(default=40, ge=1, le=40)
    rrf_k: int = Field(default=60, ge=1, le=100)


class RagChunkOut(BaseModel):
    chunk_id: str
    span_id: str
    document_id: str
    document_version_id: str
    document_title: str
    filename: str
    locator: str
    char_start: int
    char_end: int
    text: str


class RagCandidateOut(BaseModel):
    requirement_version_id: str
    requirement_code: str
    title: str
    source_span_id: str | None
    source_document_id: str | None
    source_document_version_id: str | None
    source_document_title: str | None
    filename: str | None
    locator: str | None
    bm25_score: float | None
    cosine_similarity: float | None
    lexical_rank: int | None
    semantic_rank: int | None
    rrf_score: float | None
    fused_rank: int | None


class RagSearchOut(BaseModel):
    trace_id: str
    project_id: str
    baseline_id: str
    original_query: str
    normalized_query: str
    retrieval_configuration: dict[str, object]
    rankings: dict[str, list[RagCandidateOut]]
    selected_context: list[RagCandidateOut]
    excluded_evidence: list[RagCandidateOut]
    chunks: list[RagChunkOut]
    retrieval_latency_ms: float
