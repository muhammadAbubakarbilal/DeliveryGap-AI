from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app import storage_admin
from app.config import Settings
from app.domains.sources import source_storage
from botocore.exceptions import ClientError


def test_local_settings_load_documented_neon_credentials(tmp_path, monkeypatch):
    for name in (
        "AWS_ENDPOINT_URL_S3",
        "AWS_REGION",
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "S3_ENDPOINT",
        "S3_REGION",
        "S3_ACCESS_KEY",
        "S3_SECRET_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    defaults = tmp_path / ".env"
    defaults.write_text("S3_ENDPOINT=http://localhost:9000\nS3_REGION=us-east-1\n")
    local = tmp_path / ".env.local"
    local.write_text(
        "AWS_ENDPOINT_URL_S3=https://branch.storage.example\nAWS_REGION=eu-central-1\n"
        "AWS_ACCESS_KEY_ID=synthetic-access\nAWS_SECRET_ACCESS_KEY=synthetic-secret\n"
    )
    settings = Settings(_env_file=(defaults, local))
    assert settings.s3_endpoint == "https://branch.storage.example"
    assert settings.s3_region == "eu-central-1"
    assert settings.s3_access_key == "synthetic-access"
    assert settings.s3_secret_key == "synthetic-secret"
    monkeypatch.setenv("S3_ENDPOINT", "http://minio:9000")
    assert Settings(_env_file=(defaults, local)).s3_endpoint == "http://minio:9000"


def test_s3_storage_uses_branch_endpoint_region_and_path_style(monkeypatch):
    settings = SimpleNamespace(
        s3_endpoint="https://branch.storage.example",
        s3_access_key="test-access-key",
        s3_secret_key="test-secret-key",
        s3_region="eu-central-1",
        s3_bucket="deliverygap-private",
    )
    captured = {}
    client = Mock()

    def create_client(service, **kwargs):
        captured["service"] = service
        captured.update(kwargs)
        return client

    monkeypatch.setattr(source_storage, "get_settings", lambda: settings)
    monkeypatch.setattr(source_storage.boto3, "client", create_client)

    storage = source_storage.S3Storage()

    assert storage.client is client
    assert captured["service"] == "s3"
    assert captured["endpoint_url"] == settings.s3_endpoint
    assert captured["region_name"] == settings.s3_region
    assert captured["config"].signature_version == "s3v4"
    assert captured["config"].s3["addressing_style"] == "path"


def test_storage_check_requires_preprovisioned_bucket(monkeypatch):
    client = Mock()
    monkeypatch.setattr(
        storage_admin,
        "S3Storage",
        lambda: SimpleNamespace(bucket="deliverygap-private", client=client),
    )

    storage_admin.initialize()

    client.head_bucket.assert_called_once_with(Bucket="deliverygap-private")
    client.create_bucket.assert_not_called()
    client.get_bucket_policy.assert_not_called()


def test_storage_check_reports_unavailable_bucket_without_details(monkeypatch):
    client = Mock()
    client.head_bucket.side_effect = ClientError(
        {"Error": {"Code": "403", "Message": "sensitive endpoint detail"}},
        "HeadBucket",
    )
    monkeypatch.setattr(
        storage_admin,
        "S3Storage",
        lambda: SimpleNamespace(bucket="deliverygap-private", client=client),
    )

    with pytest.raises(RuntimeError, match="bucket is unavailable or inaccessible") as error:
        storage_admin.initialize()

    assert "sensitive endpoint detail" not in str(error.value)
