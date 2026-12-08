"""Check private object storage or remove abandoned originals after a grace period."""

import sys
import time
from datetime import timedelta

from botocore.exceptions import ClientError
from sqlalchemy import select

from app.db.session import SessionLocal
from app.domains.sources.source_models import DocumentVersion
from app.domains.sources.source_storage import S3Storage
from app.models import now


def initialize() -> None:
    store = S3Storage()
    try:
        store.client.head_bucket(Bucket=store.bucket)
    except ClientError:
        raise RuntimeError(
            "Configured private object storage bucket is unavailable or inaccessible"
        ) from None


def cleanup() -> None:
    store = S3Storage()
    cutoff = now() - timedelta(hours=24)
    paginator = store.client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=store.bucket, Prefix="originals/"):
        for item in page.get("Contents", []):
            if item["LastModified"] >= cutoff:
                continue
            with SessionLocal() as db:
                exists = db.scalar(
                    select(DocumentVersion.id).where(DocumentVersion.storage_key == item["Key"])
                )
                if exists is None:
                    store.client.delete_object(Bucket=store.bucket, Key=item["Key"])


if __name__ == "__main__":
    if "--cleanup-loop" in sys.argv:
        while True:
            try:
                cleanup()
            except Exception:
                print("Private storage cleanup unavailable", flush=True)
            time.sleep(3600)
    else:
        for attempt in range(30):
            try:
                initialize()
                break
            except Exception:
                if attempt == 29:
                    raise SystemExit("Private storage initialization failed") from None
                time.sleep(2)
