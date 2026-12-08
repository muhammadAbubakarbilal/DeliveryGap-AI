from datetime import timedelta
from pathlib import Path

import pytest
from app.domains.sources.source_storage import FilesystemStorage
from app.models import now
from app.operation_models import Operation
from test_foundation import create_project

from scripts.local_worker import recover_expired_operations


def test_filesystem_storage_preserves_originals_and_reads_bytes(tmp_path: Path):
    storage = FilesystemStorage(tmp_path / "objects")
    storage.put("project/version/original.txt", b"immutable")

    assert storage.get("project/version/original.txt") == b"immutable"
    with pytest.raises(FileExistsError):
        storage.put("project/version/original.txt", b"replacement")
    assert storage.get("project/version/original.txt") == b"immutable"


@pytest.mark.parametrize(
    "key",
    ["", "../outside", "a/../outside", "/absolute", "a\\..\\outside", "C:/outside", "a:b"],
)
def test_filesystem_storage_rejects_unsafe_keys(tmp_path: Path, key: str):
    storage = FilesystemStorage(tmp_path / "objects")

    with pytest.raises(ValueError, match="Invalid private-storage object key"):
        storage.put(key, b"content")


def test_filesystem_storage_rejects_symlink_escape(tmp_path: Path):
    storage = FilesystemStorage(tmp_path / "objects")
    outside = tmp_path / "outside"
    outside.mkdir()
    try:
        (storage.root / "escape").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Directory symlinks are unavailable on this Windows account")

    with pytest.raises(ValueError, match="outside the configured root"):
        storage.put("escape/original.txt", b"content")


def test_filesystem_storage_rejects_oversized_object(tmp_path: Path, monkeypatch):
    storage = FilesystemStorage(tmp_path / "objects")
    (storage.root / "original.txt").write_bytes(b"12345")
    monkeypatch.setenv("MAX_UPLOAD_BYTES", "4")
    from app.config import get_settings

    get_settings.cache_clear()
    try:
        with pytest.raises(ValueError, match="exceeds limit"):
            storage.get("original.txt")
    finally:
        get_settings.cache_clear()


def test_local_worker_recovers_only_scoped_expired_operations(client, login, database):
    login()
    project = create_project(client)
    unrelated_project = create_project(client, name="Unrelated project")
    with database() as db:
        scoped_operation = Operation(
            project_id=project["id"],
            actor_id="admin",
            kind="report",
            status="running",
            payload={},
            attempts=1,
            dispatched_at=now() - timedelta(minutes=30),
            lease_until=now() - timedelta(seconds=1),
            fence="expired-fence",
        )
        unrelated_operation = Operation(
            project_id=unrelated_project["id"],
            actor_id="admin",
            kind="report",
            status="running",
            payload={},
            attempts=1,
            dispatched_at=now() - timedelta(minutes=30),
            lease_until=now() - timedelta(seconds=1),
            fence="unrelated-expired-fence",
        )
        db.add_all([scoped_operation, unrelated_operation])
        db.commit()
        scoped_operation_id = scoped_operation.id
        unrelated_operation_id = unrelated_operation.id

    assert recover_expired_operations(database, project["id"]) == [scoped_operation_id]

    with database() as db:
        scoped = db.get_one(Operation, scoped_operation_id)
        assert scoped.status == "queued"
        assert scoped.fence is None
        assert scoped.lease_until is None
        assert scoped.dispatched_at is None
        unrelated = db.get_one(Operation, unrelated_operation_id)
        assert unrelated.status == "running"
        assert unrelated.fence == "unrelated-expired-fence"


def test_local_worker_requires_explicit_project_scope(monkeypatch):
    from scripts.local_worker import main

    monkeypatch.delenv("LOCAL_WORKER_PROJECT_ID", raising=False)

    with pytest.raises(SystemExit, match="LOCAL_WORKER_PROJECT_ID is required"):
        main()


def test_local_worker_only_executes_queued_operations_for_selected_project(
    client, login, database, monkeypatch
):
    from scripts import local_worker

    login()
    scoped_project = create_project(client)
    unrelated_project = create_project(client, name="Unrelated project")
    with database() as db:
        scoped_operation = Operation(
            project_id=scoped_project["id"],
            actor_id="admin",
            kind="report",
            status="queued",
            payload={},
        )
        unrelated_operation = Operation(
            project_id=unrelated_project["id"],
            actor_id="admin",
            kind="report",
            status="queued",
            payload={},
        )
        db.add_all([scoped_operation, unrelated_operation])
        db.commit()
        scoped_operation_id = scoped_operation.id
        unrelated_operation_id = unrelated_operation.id

    observed_scopes = []
    executed_ids = []
    monkeypatch.setattr(
        local_worker,
        "dispatch_sources",
        lambda _factory, _enqueue, *, project_id: observed_scopes.append(project_id),
    )
    monkeypatch.setattr(
        local_worker,
        "enqueue_due_jira_syncs",
        lambda _factory, *, project_id: observed_scopes.append(project_id),
    )
    monkeypatch.setattr(
        local_worker,
        "recover_expired_operations",
        lambda _factory, project_id: observed_scopes.append(project_id) or [],
    )
    monkeypatch.setattr(
        local_worker,
        "execute_with",
        lambda _factory, operation_id: executed_ids.append(operation_id),
    )

    worked = local_worker.process_once(
        database,
        lambda: None,
        project_id=scoped_project["id"],
    )

    assert worked == 1
    assert observed_scopes == [scoped_project["id"]] * 3
    assert executed_ids == [scoped_operation_id]
    assert unrelated_operation_id not in executed_ids
