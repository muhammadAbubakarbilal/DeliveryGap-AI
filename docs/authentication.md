# Workspace authentication

FastAPI owns signup, password verification, sessions, and authorization. The login page uses one email/password form; there is no external identity provider.

- Sign up requests create inactive, non-administrator accounts. A super admin enables them in **People & access**, then assigns project memberships.
- Workspace administrators can create active accounts directly, enable/disable members, reset passwords, and access all projects with the existing audit trail.
- Passwords require at least 12 characters and are stored as Argon2 hashes. Password resets revoke all of the target user's sessions and clear that account's login throttle.
- Self-service recovery sends a single-use link that expires after 30 minutes. Only the token hash is persisted; requesting another link invalidates previous outstanding links. Configure `EMAIL_SMTP_HOST`, `EMAIL_SMTP_PORT`, `EMAIL_SMTP_USERNAME`, `EMAIL_SMTP_PASSWORD`, `EMAIL_FROM_ADDRESS`, `EMAIL_SMTP_USE_SSL`, and `EMAIL_SMTP_STARTTLS` in the API environment. Remote SMTP servers must use SSL or STARTTLS; plaintext is allowed only for a local development SMTP server. The forgot-password UI remains available but the API returns a configuration error until SMTP host and sender are set.
- Recovery responses do not disclose whether an account exists. Requests are rate-limited per normalized email and client address; reset tokens are not logged and are placed in the email URL fragment so browsers do not send them in HTTP requests or referrers.
- Resetting your own password signs you out. Disabling accounts revokes their sessions; last-project-lead protections still apply.
- Existing `is_admin` accounts are the super admins. Signup cannot grant that role. Bootstrap a super admin with `python -m app.seed` and the `SEED_ADMIN_EMAIL`, `SEED_ADMIN_NAME`, and `SEED_ADMIN_PASSWORD` environment variables.
- Existing users and project data are preserved. The legacy `neon_subject` database column remains for migration compatibility but has no authentication authority.
- Signup is limited to five valid requests per connecting address per 15 minutes. Behind the Next.js proxy, addresses may share this limit. Login retains its per-account attempt limit.
- Sessions use HttpOnly, SameSite cookies, server-side expiry/revocation, and CSRF plus Origin checks. HTTPS deployments require `COOKIE_SECURE=true` and the correct `APP_ORIGIN`.

This user-requested approval-based signup replaces the earlier admin-created-only onboarding scope. Signup verification emails are not sent; SMTP is used only for password recovery.

Authentication uses the same FastAPI endpoints in every runtime. Application user, session, and project data are stored in the configured Neon PostgreSQL database; the SQLite demo launcher is retired. See [Neon setup](neon-setup.md) for the required pooled and direct URLs.

Neon Auth endpoints, SDK, proxy, and identity-linking scripts have been removed. Neon PostgreSQL and the optional AI provider are independent of authentication and remain supported.

The cross-project management assistant has an additional, explicit grant. A user must be both a workspace administrator (`is_admin`) and have their email listed in the API environment variable `PORTFOLIO_ADMIN_EMAILS`. The workspace-admin role alone does not grant portfolio-assistant access; ordinary project roles cannot grant it. See [the management assistant guide](management-assistant.md) for scope, consent, data-source, and limitation details.

## Project roles and dashboard scope

The application remains a single workspace. `is_admin` is the platform/super-admin flag; project memberships use only `lead`, `member`, and `reviewer`. Project ownership is a separate `owner_id` attribute, not another role. A project owner must still have project membership to delete or restore their project; workspace admins can administer all projects. The creator is normally made a project lead.

| Existing role / attribute | View and work scope | Administrative boundary |
| --- | --- | --- |
| Workspace admin (`is_admin`) | All non-deleted projects and workspace user/access records | Can manage projects, owners, memberships, and external source assignments; deleted projects can be recovered. |
| Project lead (`project_members.role = lead`) | Projects where the user is a member | Can manage project membership and lead-authorized delivery decisions; cannot grant workspace-admin rights or connect/reassign Jira and Drive sources. |
| Project member (`role = member`) | Projects where the user is a member | Can perform contributor actions allowed by each project endpoint; cannot manage membership, ownership, or external source assignments. |
| Project reviewer (`role = reviewer`) | Projects where the user is a member | Read-only except for explicitly authorized review/annotation workflows. |
| Project owner (`projects.owner_id`) | The owned project, subject to current project membership | Ownership is a project attribute, not a role; it allows project deletion/recovery only while project access remains and does not confer workspace-wide administration. |

`GET /workspace/overview` derives its project scope from current membership (or the explicit workspace-admin bypass), excludes soft-deleted projects, and returns assigned tasks only from that scope. Review queues are further limited to projects where the user is a lead. `GET /admin/dashboard` separately requires `is_admin` and reports workspace counts plus paginated recoverable projects; it never returns integration tokens or raw provider errors. The project list continues to show active, completed, and archived non-deleted projects. Integration connection and source assignment controls remain project-scoped and backend-restricted to workspace admins. AI diagnostic routes require workspace-admin or project-lead access; evaluation catalog access is limited to admins, leads, and reviewers.

The global sidebar is role-specific and project navigation hides evaluation tools from ordinary members and AI diagnostics from reviewers. The admin overview currently reports API/database readiness and counts of failed project operations and integration errors. Worker, object-storage, and AI-provider health are not exposed by the existing monitoring endpoints; there is no global audit-log or integration-history screen, so those capabilities are not represented as available dashboard destinations. Portfolio AI remains separately allowlisted.
