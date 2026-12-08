"""Claim-level verification storage.

ClaimVerification — per-finding verification result (one row per Finding).
ClaimFeedback — human reviewer feedback on individual claims.

Append-only decisions: feedback rows are never deleted or updated in place.
"""

from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models import new_id, now


class ClaimVerification(Base):
    """Stores the full claim-extraction + verification result for one Finding."""

    __tablename__ = "claim_verifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    finding_id: Mapped[str] = mapped_column(String(36), ForeignKey("findings.id"))
    run_id: Mapped[str] = mapped_column(String(36), index=True)

    # Verification status: completed | skipped | no_claims_found | error
    status: Mapped[str] = mapped_column(String(32), default="pending")

    # Number of claims extracted and verified.
    claim_count: Mapped[int] = mapped_column(Integer, default=0)

    # Aggregate verdicts.
    supported_count: Mapped[int] = mapped_column(Integer, default=0)
    contradicted_count: Mapped[int] = mapped_column(Integer, default=0)
    unsupported_count: Mapped[int] = mapped_column(Integer, default=0)

    # True if any claim was contradicted by evidence.
    has_contradiction: Mapped[bool] = mapped_column(default=False)

    # Policy warning applied by apply_grounded_policy().
    policy_warning: Mapped[str | None] = mapped_column(Text)

    # Full structured result (claims list, latencies, assessment_note).
    # Stored as JSON; raw LLM responses are never stored here.
    result: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    __table_args__ = (
        UniqueConstraint("project_id", "finding_id", name="uq_claim_verification_finding"),
        CheckConstraint(
            "status IN ('pending','completed','skipped','no_claims_found','error')",
            name="ck_claim_verification_status",
        ),
    )


class ClaimFeedback(Base):
    """Append-only human reviewer feedback on a specific claim within a ClaimVerification.

    Feedback is stored as evaluation data.
    It never automatically modifies the historical verification result.
    """

    __tablename__ = "claim_feedback"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    verification_id: Mapped[str] = mapped_column(String(36), ForeignKey("claim_verifications.id"), index=True)

    # Index into ClaimVerification.result["claims"].
    claim_index: Mapped[int] = mapped_column(Integer)

    # The reviewer's assessment of whether the automated verdict was correct.
    reviewer_verdict: Mapped[str] = mapped_column(String(32))

    # Free-text rationale (optional, max 500 chars).
    rationale: Mapped[str | None] = mapped_column(String(500))

    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    __table_args__ = (
        CheckConstraint(
            "reviewer_verdict IN "
            "('correct','incorrect','partially_correct','unable_to_assess')",
            name="ck_claim_feedback_verdict",
        ),
        CheckConstraint("claim_index >= 0", name="ck_claim_feedback_index"),
    )
