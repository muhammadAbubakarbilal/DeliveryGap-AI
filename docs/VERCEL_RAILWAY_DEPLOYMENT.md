# Vercel and Railway deployment

This repository is designed to deploy the Next.js frontend to Vercel and the
FastAPI API, RQ worker, and dispatcher to Railway. PostgreSQL, private source
storage, and the Redis queue remain external or independently provisioned.

## Backend: one Railway API service

1. Create a Railway project and add a Redis database.
2. Add a private or public PostgreSQL service only if you are not using the
   existing Neon requirement. The application production configuration
   requires direct and pooled Neon PostgreSQL URLs.
3. Create a GitHub-connected Railway service for the API.
4. Set the Dockerfile path to `infrastructure/api.Dockerfile`.
5. Use `railway.json` as the API deployment configuration.
6. Configure these environment variables on the API service:

```text
APP_ENV=production
APP_ORIGIN=https://your-vercel-project.vercel.app
COOKIE_SECURE=true
DATABASE_URL=postgresql://...-pooler.neon.tech/...
DATABASE_URL_UNPOOLED=postgresql://...neon.tech/...
REDIS_URL=redis://...
SOURCE_STORAGE_BACKEND=s3
AWS_ENDPOINT_URL_S3=https://your-neon-object-storage-endpoint
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
AWS_REGION=us-east-1
S3_BUCKET=deliverygap-private
INTEGRATION_ENCRYPTION_KEY=<persistent shared Fernet key>
AI_PROVIDER=demo_fixture
PORTFOLIO_ADMIN_EMAILS=
```

For live AI, set `AI_PROVIDER=neon` plus the Neon gateway URL/token and models.
Do not enable live provider calls until consent and provider credentials are
verified.

Apply migrations once the selected Neon branch and migration revision have
been reviewed:

```sh
uv sync --frozen
alembic upgrade head
```

Run that command from the API service shell or a Railway one-off task with the
same production environment variables. Railway deploys do not auto-apply
database migrations; this prevents an unreviewed schema change from being
silent.

The API health endpoints are:

```text
/api/v1/health/live
/api/v1/health/ready
```

### Production error logs

Use the Railway API service's deploy logs to diagnose failed requests. Each
response includes a request ID; match it to `request_complete`,
`auth_login_rejected`, `database_operation_failed`, or `request_failed` log
entries. Logs include the request method/path and status, safe login failure
reasons (`account_not_found`, `invalid_password`, or `account_inactive`),
database driver error type, SQLSTATE when available, and a classified database
failure category. Unexpected server errors include stack locations without
exception messages or local variables.

Credentials, emails, cookies, and raw exception messages are intentionally
omitted. A login response remains generic to avoid revealing whether an
account exists or is active.

## Backend: Railway worker and dispatcher

Create separate Railway services for:

- RQ worker:
  - Dockerfile: `infrastructure/api.Dockerfile`
  - Start command: `/app/.venv/bin/rq worker --url $REDIS_URL sources`
  - Config reference: `railway.worker.json`
- Dispatcher:
  - Dockerfile: `infrastructure/api.Dockerfile`
  - Start command: `/app/.venv/bin/python -m app.jobs.source_jobs`
  - Config reference: `railway.dispatcher.json`

The worker and dispatcher require the same `DATABASE_URL`,
`DATABASE_URL_UNPOOLED`, `REDIS_URL`, private-storage credentials,
`APP_ORIGIN`, and `INTEGRATION_ENCRYPTION_KEY` values as the API. Do not deploy
either without private storage and Redis configured.

## Frontend: Vercel

Create a Vercel project for this repository and set **Root Directory** to
`apps/web`. Keep **Include files outside the root directory** enabled so the
pnpm workspace manifest, root lockfile, and shared configuration remain
available to the app.

Set the environment variable:

```text
INTERNAL_API_URL=https://your-railway-api-service.example
NEXT_TELEMETRY_DISABLED=1
```

The app's `vercel.json` uses:

- the pinned pnpm version and frozen workspace install
- `pnpm build` from the web app root
- Next.js's default `.next` output directory

The Next.js proxy in `apps/web/next.config.ts` sends browser `/api/v1/*`
requests to `INTERNAL_API_URL`. This keeps browser cookies and CSRF origin
handling same-origin at Vercel. Set Railway `APP_ORIGIN` to the exact Vercel
production HTTPS origin, for example `https://deliverygap.vercel.app`.

If Vercel preview deployments are enabled, create a separate preview
`APP_ORIGIN` is not practical because the API rejects origins outside that
exact value. Either disable preview deployments for protected production
sessions or add a controlled preview origin and corresponding secure cookie
configuration. Do not use wildcard origins.

## CORS and cookies

The normal Vercel-to-Railway integration does not require browser CORS: Vercel
proxies `/api/v1/*` server-side and the browser sees the Vercel origin.

Keep these settings:

```text
COOKIE_SECURE=true
APP_ORIGIN=https://your-vercel-project.vercel.app
```

Do not set `APP_ORIGIN` to the Railway API hostname. It must be the browser
frontend origin.

## Release sequence

1. Create Neon database, direct URL, pooled URL, and private object storage.
2. Configure Railway API and worker services.
3. Review migrations, then run `alembic upgrade head`.
4. Verify `/api/v1/health/ready` on Railway.
5. Configure Vercel `INTERNAL_API_URL` and deploy.
6. Verify login, CSRF mutations, logout, project isolation, source status,
   queued operations, and report downloads.
7. Test one preview or production browser session with the new deployment.
