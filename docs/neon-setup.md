# Neon PostgreSQL and AI services

Authentication is now handled entirely by FastAPI. See [workspace authentication](authentication.md) for login, signup approval, super-admin management, and password resets. Old Neon Auth environment variables are ignored; no Neon account is needed to sign in.

Neon PostgreSQL is the required application database, not an optional backend.
The runtime rejects SQLite and non-Neon PostgreSQL URLs. The pooled
`DATABASE_URL` is used for application traffic; `DATABASE_URL_UNPOOLED` must be
a direct (non-pooler) Neon connection for Alembic migrations.

Keep both values in the ignored `.env.local` file. The API settings loader
reads `.env` and then `.env.local`, so Neon values take precedence. For Compose,
pass both files in that order:

```powershell
docker compose --env-file .env --env-file .env.local up --build -d
```

The Compose application stack has no local PostgreSQL or MinIO service. Redis
runs locally; application records and uploaded originals use the selected
Neon branch's PostgreSQL and Object Storage. Migrations are not part of
ordinary startup. Review the selected Neon branch and schema history before
explicitly running the `migrate` profile; do not reconcile or stamp a mismatched
shared schema without a separately reviewed migration plan.

SQLite is permitted only in disposable unit/browser tests. The legacy
`scripts/start-local.ps1` SQLite demo launcher is retired.

## Neon Object Storage for uploaded documents

The application reuses its existing boto3 S3 client. Compose passes Neon's
standard AWS variables into the existing backend settings; the API, parsing
worker, dispatcher, and storage cleanup process all receive the same private
branch endpoint and credentials. The client explicitly uses path-style
addressing and the configured storage region as required by Neon.

Neon Object Storage is currently available only in project regions
`aws-us-east-2`, `aws-us-east-1`, `aws-eu-central-1`, and
`aws-ap-southeast-1`. Check the project's region before setting it up.

### Configure the branch in Neon

1. In the Neon Console, select the project and the branch the application will
   use, then open **Object storage** and create a bucket named
   `deliverygap-private` with access level **private**. Bucket access level is
   managed in the Console or Neon API, not through S3 bucket-policy writes.
2. In the Console's **Connect** dialog, open **Storage**, select **Parameters
   only** (or **Python**), and copy the branch's endpoint, region, access key,
   and secret key. Create/use credentials with both `storage:read` and
   `storage:write`; the secret is shown once. A credential is branch-scoped and
   works on that branch and its descendants.
3. Put these values in the ignored `.env.local` file (never in source control):

   ```dotenv
   AWS_ENDPOINT_URL_S3=<branch-storage-endpoint>
   AWS_REGION=<branch-region>
   AWS_ACCESS_KEY_ID=<branch-storage-access-key>
   AWS_SECRET_ACCESS_KEY=<branch-storage-secret-key>
   ```

   `S3_BUCKET` remains `deliverygap-private` in the Compose configuration.
   The database URL and object-storage endpoint/credentials must target the
   same Neon project branch.
4. Start Compose with both env files, in this order:

   ```powershell
   docker compose --env-file .env --env-file .env.local up --build -d
   ```

The startup storage check only verifies that the configured bucket is
reachable; it does not create buckets or change access policy. Neon requires
path-style S3 requests. The current backend operations are `HeadBucket`,
`PutObject`, `GetObject`, `ListObjectsV2`, and `DeleteObject`; Neon documents
these operations. Bucket ACL/policy writes are unsupported, so the bucket
must be set to **private** in the Console. Conditional `PutObject` with
`If-None-Match: *` protects immutable originals in this application, but Neon
does not explicitly document that conditional header in its compatibility
table; verify it on a disposable branch before production cutover.

### Existing MinIO originals and safe cutover

`document_versions` stores the object key, SHA-256, byte size, and version
metadata, but does not store a provider name. The existing key format
`originals/{project_id}/{version_id}` is retained. If the selected Neon
database has source-version rows whose originals live in MinIO, those objects
must be copied to the Neon bucket at exactly the same keys before changing the
runtime endpoint; otherwise original downloads and queued parsing jobs will
fail.

No inventory or copy was run as part of this change. Do not remove the old
MinIO volume or credentials. Before cutover, an authorized operator should:

1. Freeze uploads, parsing workers, dispatch, and storage cleanup.
2. Inventory `storage_key`, `sha256`, and `byte_size` from
   `document_versions` on the intended Neon branch.
3. Copy only database-referenced originals from the old MinIO bucket to the
   new private Neon bucket, preserving every key. Verify each source object's
   size and SHA-256 against its row before copying, then download and verify
   each destination object. Do not overwrite an existing destination object;
   abort on any mismatch.
4. Keep MinIO intact and retain its endpoint/credentials for rollback. Switch
   the runtime to the Neon endpoint only after every referenced object has
   verified. Smoke-test authorized downloads and background parsing, then
   retain MinIO through the agreed rollback period.

The repository does not yet include an automated MinIO-to-Neon copy utility.
Do not treat `aws s3 sync` alone as checksum verification. If you cannot
complete and verify this inventory/copy, keep existing application traffic on
its current storage endpoint and postpone cutover. No object or database row
should be deleted or rewritten during migration.

The optional Neon AI Gateway remains separate from login. Its variables are listed in [.env.example](../.env.example), and [test_neon_gateway.py](../scripts/test_neon_gateway.py) provides an operator probe. Prior verification encountered HTTP 403 due to gateway plan/access restrictions; removing Neon Auth does not resolve gateway access.

No cloud resources or existing database records were deleted as part of the authentication change. Historical Neon Auth browser checks no longer describe the supported login workflow.
