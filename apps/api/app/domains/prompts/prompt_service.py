"""Persistent prompt-template catalog and immutable version history."""

import hashlib

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domains.sources.extraction import PROMPT as EXTRACTION_PROMPT
from app.grounded_analysis import DECOMPOSITION_PROMPT
from app.grounded_analysis import PROMPT as ANALYSIS_PROMPT
from app.models import PromptTemplate
from app.domains.prompts.prompt_schemas import PromptTemplateCreate


def ensure_builtin_prompts(db: Session, project_id: str) -> None:
    builtins = (
        PromptTemplate(
            project_id=project_id,
            name="analysis",
            version="analysis-v1",
            purpose="Evidence-grounded change classification",
            template=ANALYSIS_PROMPT,
            template_sha256=hashlib.sha256(ANALYSIS_PROMPT.encode()).hexdigest(),
            model_compatibility=["gemini-2.5-flash"],
            active=True,
            change_description="Initial grounded analysis prompt.",
        ),
        PromptTemplate(
            project_id=project_id,
            name="request-decomposition",
            version="request-decomposition-v2-exact-span",
            purpose="Bounded exact-span request decomposition",
            template=DECOMPOSITION_PROMPT,
            template_sha256=hashlib.sha256(DECOMPOSITION_PROMPT.encode()).hexdigest(),
            model_compatibility=["gemini-2.5-flash"],
            active=True,
            change_description="Initial exact-span decomposition prompt.",
        ),
        PromptTemplate(
            project_id=project_id,
            name="extraction",
            version="extract-v2",
            purpose="Supported-text requirement extraction",
            template=EXTRACTION_PROMPT,
            template_sha256=hashlib.sha256(EXTRACTION_PROMPT.encode()).hexdigest(),
            model_compatibility=["gemini-2.5-flash"],
            active=True,
            change_description="Initial extraction prompt.",
        ),
    )
    for template in builtins:
        exists = db.scalar(
            select(PromptTemplate).where(
                PromptTemplate.project_id == project_id,
                PromptTemplate.name == template.name,
                PromptTemplate.version == template.version,
            )
        )
        if exists is None:
            db.add(template)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()


def list_prompts(db: Session, project_id: str) -> list[PromptTemplate]:
    ensure_builtin_prompts(db, project_id)
    return list(
        db.scalars(
            select(PromptTemplate)
            .where(PromptTemplate.project_id == project_id)
            .order_by(
                PromptTemplate.created_at.desc(),
                PromptTemplate.id,
            )
        )
    )


def create_prompt(db: Session, project_id: str, body: PromptTemplateCreate) -> PromptTemplate:
    template_sha = hashlib.sha256(body.template.encode()).hexdigest()
    existing = db.scalar(
        select(PromptTemplate).where(
            PromptTemplate.project_id == project_id,
            PromptTemplate.name == body.name,
            PromptTemplate.version == body.version,
        )
    )
    if existing is not None:
        if existing.template_sha256 != template_sha:
            raise ValueError("The same prompt name and version require an identical template")
        return existing
    row = PromptTemplate(
        project_id=project_id,
        name=body.name,
        version=body.version,
        purpose=body.purpose,
        template=body.template,
        template_sha256=template_sha,
        model_compatibility=body.model_compatibility,
        active=body.active,
        change_description=body.change_description,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def activate_prompt(db: Session, project_id: str, prompt_id: str) -> PromptTemplate | None:
    row = db.scalar(
        select(PromptTemplate).where(
            PromptTemplate.id == prompt_id,
            PromptTemplate.project_id == project_id,
        )
    )
    if row is None:
        return None
    db.execute(
        update(PromptTemplate)
        .where(
            PromptTemplate.project_id == project_id,
            PromptTemplate.name == row.name,
        )
        .values(active=False)
    )
    row.active = True
    db.commit()
    db.refresh(row)
    return row
