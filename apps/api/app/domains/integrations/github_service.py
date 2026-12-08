"""Read-only GitHub metadata sync into manual-compatible delivery evidence."""

import hashlib
import hmac
from datetime import UTC, datetime

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.commands import lock_write
from app.domains.integrations.github_models import GitHubConnection
from app.domains.integrations.github_schemas import GitHubConfigure, GitHubSyncIn
from app.evidence_models import ArtifactRevision, DeliveryArtifact
from app.domains.evidence.evidence_schemas import ArtifactOut
from app.models import now
from app.security import Principal, audit, project_access


def configure(
    db: Session, auth: Principal, project_id: str, body: GitHubConfigure
) -> GitHubConnection:
    lock_write(db, auth, project_id, lead=True)
    row = db.scalar(select(GitHubConnection).where(GitHubConnection.project_id == project_id))
    token_hash = hashlib.sha256(body.access_token.encode()).hexdigest()
    if row is None:
        row = GitHubConnection(project_id=project_id)
        db.add(row)
    row.owner = body.owner
    row.repository = body.repository
    row.token_hash = token_hash
    row.token_last4 = body.access_token[-4:]
    row.status = "configured"
    row.last_error = None
    row.updated_at = now()
    db.flush()
    audit(db, auth.user, "github.configured", row.id, project_id, repository=body.repository)
    db.commit()
    return row


def connection(db: Session, auth: Principal, project_id: str) -> GitHubConnection | None:
    project_access(db, auth, project_id)
    return db.scalar(select(GitHubConnection).where(GitHubConnection.project_id == project_id))


def sync(
    db: Session, auth: Principal, project_id: str, body: GitHubSyncIn
) -> tuple[GitHubConnection, int, list[str]]:
    project, _ = project_access(db, auth, project_id, write=True)
    if project.status != "active":
        raise HTTPException(403, "An active project is required to sync GitHub evidence")
    row = db.scalar(
        select(GitHubConnection).where(GitHubConnection.project_id == project_id).with_for_update()
    )
    if row is None:
        raise HTTPException(404, "GitHub repository is not configured")
    if not body.access_token:
        raise HTTPException(
            422, "Provide the access token for each manual sync; tokens are not stored"
        )
    if not hmac.compare_digest(
        hashlib.sha256(body.access_token.encode()).hexdigest(), row.token_hash
    ):
        raise HTTPException(403, "Provided GitHub token does not match the configured connection")
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {body.access_token}",
    }
    errors: list[str] = []
    synced = 0
    try:
        response = httpx.get(
            f"https://api.github.com/repos/{row.owner}/{row.repository}/pulls?state=all&per_page=50",
            headers=headers,
            timeout=15,
        )
        response.raise_for_status()
        pulls = response.json()
        if not isinstance(pulls, list):
            raise ValueError("GitHub pull request response was not a list")
        records = [("pull_request", "PR", pull) for pull in pulls[:50]]
        for endpoint, kind, prefix in [
            ("issues?state=all&per_page=50", "task", "ISSUE"),
            ("commits/HEAD/check-runs?per_page=50", "test", "CHECK"),
        ]:
            extra = httpx.get(
                f"https://api.github.com/repos/{row.owner}/{row.repository}/{endpoint}",
                headers=headers,
                timeout=15,
            )
            extra.raise_for_status()
            payload = extra.json()
            entries = (
                payload.get("check_runs", [])
                if kind == "test" and isinstance(payload, dict)
                else payload
            )
            if not isinstance(entries, list):
                raise ValueError("Invalid GitHub metadata response")
            for item in entries[:50]:
                if not isinstance(item, dict) or (kind == "task" and "pull_request" in item):
                    continue
                if kind == "test":
                    item = {
                        **item,
                        "number": item.get("id"),
                        "title": item.get("name"),
                        "body": "GitHub check on commit " + str(item.get("head_sha", "unknown")),
                        "state": item.get("conclusion") or item.get("status", "queued"),
                    }
                records.append((kind, prefix, item))
        for kind, prefix, pull in records:
            if not isinstance(pull, dict) or not pull.get("number"):
                errors.append("Skipped a malformed pull request response")
                continue
            repository_key = hashlib.sha256(f"{row.owner}/{row.repository}".encode()).hexdigest()[
                :16
            ]
            external_id = f"{repository_key}:{prefix}-{pull['number']}"
            artifact = db.scalar(
                select(DeliveryArtifact).where(
                    DeliveryArtifact.project_id == project_id,
                    DeliveryArtifact.provider == "github",
                    DeliveryArtifact.kind == kind,
                    DeliveryArtifact.external_id == external_id,
                )
            )
            state = "merged" if pull.get("merged_at") else str(pull.get("state", "open"))
            values = {
                "title": str(pull.get("title", external_id))[:300],
                "description": str(pull.get("body") or "")[:20000],
                "url": str(pull.get("html_url", ""))[:1000] or None,
                "status": state,
                "updated_at": datetime.now(UTC),
            }
            if artifact is None:
                artifact = DeliveryArtifact(
                    project_id=project_id,
                    provider="github",
                    kind=kind,
                    external_id=external_id,
                    revision=1,
                    **values,
                )
                db.add(artifact)
            else:
                if all(
                    getattr(artifact, name) == value
                    for name, value in values.items()
                    if name != "updated_at"
                ):
                    synced += 1
                    continue
                artifact.revision += 1
                for key, value in values.items():
                    setattr(artifact, key, value)
            db.flush()
            db.add(
                ArtifactRevision(
                    artifact_id=artifact.id,
                    revision=artifact.revision,
                    project_id=project_id,
                    actor_id=auth.user.id,
                    snapshot=ArtifactOut.model_validate(artifact).model_dump(mode="json"),
                )
            )
            synced += 1
        row.status = "synced"
        row.last_error = None
    except (httpx.HTTPError, ValueError):
        row.status = "error"
        row.last_error = "GitHub sync failed. Check repository access, token permissions, or quota."
        errors.append(row.last_error)
    lock_write(db, auth, project_id, lead=True)
    row.last_sync_at = datetime.now(UTC)
    row.updated_at = now()
    audit(db, auth.user, "github.synced", row.id, project_id, synced=synced)
    db.commit()
    return row, synced, errors
