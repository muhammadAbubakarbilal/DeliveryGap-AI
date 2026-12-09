"""Synthetic connectors for the disposable browser harness only; never production startup."""

import os

from cryptography.fernet import Fernet


def install(storage):
    if os.environ.get("APP_ENV") != "test" or os.environ.get("AI_PROVIDER") != "demo_fixture":
        raise RuntimeError("Synthetic integration adapters require the isolated browser harness")
    from app.config import get_settings
    from app.domains.integrations import integration_oauth, integration_service
    from app.domains.integrations.integration_providers import DriveClient, JiraClient
    from app.jobs import integration_jobs

    settings = get_settings()
    settings.integration_encryption_key = Fernet.generate_key().decode()
    settings.jira_oauth_client_id = settings.google_oauth_client_id = "browser-fixture"
    settings.jira_oauth_client_secret = settings.google_oauth_client_secret = "not-a-real-secret"
    integration_oauth.exchange = lambda *_args, **_kwargs: {
        "access_token": "synthetic-token",
        "refresh_token": "synthetic-refresh",
        "expires_at": 9999999999,
    }
    integration_jobs.get_storage = lambda: storage
    JiraClient.sites = lambda self: [
        {
            "id": "synthetic-site",
            "name": "Synthetic Jira site",
            "url": "https://synthetic.atlassian.net",
        }
    ]
    JiraClient.projects = lambda *args: {
        "values": [{"id": "100", "key": "SYN", "name": "Synthetic delivery project"}],
        "isLast": True,
    }
    JiraClient.request = lambda *args, **kwargs: {
        "id": "100",
        "key": "SYN",
        "name": "Synthetic delivery project",
    }
    JiraClient.issues = lambda *args: {
        "issues": [
            {
                "id": "200",
                "key": "SYN-1",
                "fields": {
                    "summary": "Add EUR and GBP checkout.",
                    "description": "Add EUR and GBP checkout.",
                    "project": {"id": "100"},
                    "status": {"name": "Done"},
                    "issuetype": {"name": "Task"},
                    "updated": "2026-11-05T00:00:00Z",
                },
            }
        ]
    }
    JiraClient.history = lambda *args: {"total": 0, "comments": [], "values": []}
    JiraClient.issue = lambda *args: JiraClient.issues(None)["issues"][0]
    file = {
        "id": "synthetic-document",
        "name": "Synthetic approved-scope source",
        "mimeType": "application/vnd.google-apps.document",
        "version": "1",
        "modifiedTime": "2026-11-05T00:00:00Z",
    }
    DriveClient.files = lambda *args: {"files": [file]}
    DriveClient.metadata = lambda *args: file
    DriveClient.content = lambda *args: (
        b"Checkout accepts USD payments only.",
        ".txt",
        "text/plain",
    )
    # Only the harness suppresses the external revocation request.
    real_disconnect = integration_service.disconnect

    def disconnect(db, auth, project_id, provider):
        if provider == "drive":
            row = integration_service.connection(db, auth, project_id, provider)
            row.encrypted_tokens = None
            db.flush()
        return real_disconnect(db, auth, project_id, provider)

    integration_service.disconnect = disconnect
