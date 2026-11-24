# External sources and project readiness

## Source administration

Only a workspace Super Admin (`User.is_admin`) can connect or disconnect Jira and Drive accounts, browse and assign sources, change a Jira project mapping, or configure Jira automatic synchronization. The API enforces this policy; hiding controls in the web client is not an authorization boundary.

Project leads and members can manually synchronize assigned Jira projects and selected Drive documents. Reviewers cannot synchronize. Drive browsing and assignment changes remain tied to the administrator who authorized that Drive account.

## Removing a Drive source

Removing a selected Drive file marks its integration record unselected. The source record, imported document, provenance, and audit history are retained. The file is not synchronized again, and its imported spans are excluded from new AI retrieval and requirement extraction. Other assigned, available project sources remain usable.

Disconnecting a provider revokes local access and prevents new use of its retained snapshots until the integration is restored. Imported records are read-only and do not approve requirements or verify delivery.

## Project overview

`GET /api/v1/projects/{project_id}/readiness` returns a project-scoped aggregate for the overview: current document and requirement states, lead and team size, external source assignment/health, active synchronization count, recent failed operations, and recent project activity. It deliberately omits operation payloads and external credentials.

The overview uses these aggregates rather than loading every document and requirement page. Findings remain proposals, and evidence gaps or retrieval scores are not proof of missing implementation or probability estimates.
