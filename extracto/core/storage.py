"""MinIO object storage client — stores uploaded invoices.

Files are stored by extraction ID so each extraction run has its
original document available for re-processing or audit.
"""

from __future__ import annotations

import io

import structlog
from minio import Minio

from extracto.core.config import Settings

logger = structlog.get_logger()

_client: Minio | None = None


def init_storage(settings: Settings) -> Minio:
    """Initialize MinIO client and ensure bucket exists."""
    global _client
    _client = Minio(
        settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        secure=settings.minio_use_ssl,
    )
    if not _client.bucket_exists(settings.minio_bucket):
        _client.make_bucket(settings.minio_bucket)
        logger.info("minio_bucket_created", bucket=settings.minio_bucket)
    return _client


def get_storage() -> Minio:
    assert _client is not None, "MinIO not initialized — call init_storage() first"
    return _client


def upload_file(
    bucket: str, object_name: str, data: bytes, content_type: str
) -> str:
    """Upload bytes to MinIO, return the object name."""
    client = get_storage()
    client.put_object(
        bucket,
        object_name,
        io.BytesIO(data),
        length=len(data),
        content_type=content_type,
    )
    return object_name


def download_file(bucket: str, object_name: str) -> bytes:
    """Download an object from MinIO as bytes."""
    client = get_storage()
    response = client.get_object(bucket, object_name)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()
