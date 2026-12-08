from fastapi import APIRouter, HTTPException

from app.models import Member
from app.domains.prompts.prompt_schemas import PromptTemplateCreate, PromptTemplateOut
from app.domains.prompts.prompt_service import activate_prompt, create_prompt, list_prompts
from app.security import DB, Auth, project_access

router = APIRouter(prefix="/api/v1/projects/{project_id}", tags=["Prompt templates"])


@router.get("/prompt-templates", response_model=list[PromptTemplateOut])
def prompt_templates(project_id: str, auth: Auth, db: DB) -> list[PromptTemplateOut]:
    project_access(db, auth, project_id)
    return [PromptTemplateOut.model_validate(row) for row in list_prompts(db, project_id)]


@router.post("/prompt-templates", response_model=PromptTemplateOut, status_code=201)
def create_prompt_template(
    project_id: str,
    body: PromptTemplateCreate,
    auth: Auth,
    db: DB,
) -> PromptTemplateOut:
    project_access(db, auth, project_id)
    if not auth.user.is_admin:
        membership = db.get(Member, (project_id, auth.user.id))
        if membership is None or membership.role != "lead":
            raise HTTPException(403, "Only admins or project leads can manage prompt templates")
    try:
        row = create_prompt(db, project_id, body)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return PromptTemplateOut.model_validate(row)


@router.post("/prompt-templates/{prompt_id}/activate", response_model=PromptTemplateOut)
def activate_prompt_template(
    project_id: str,
    prompt_id: str,
    auth: Auth,
    db: DB,
) -> PromptTemplateOut:
    project_access(db, auth, project_id)
    if not auth.user.is_admin:
        membership = db.get(Member, (project_id, auth.user.id))
        if membership is None or membership.role != "lead":
            raise HTTPException(403, "Only admins or project leads can manage prompt templates")
    row = activate_prompt(db, project_id, prompt_id)
    if row is None:
        raise HTTPException(404, "Prompt template not found")
    return PromptTemplateOut.model_validate(row)
