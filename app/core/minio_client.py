"""MinIO S3 storage client and bucket initialization utility."""

from __future__ import annotations

import io
from pathlib import Path
from typing import BinaryIO

from minio import Minio
from minio.error import S3Error

from app.core.config import Settings, get_settings


class MinioStorageClient:
    """Wrapper client for MinIO object storage operations."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.client = Minio(
            endpoint=self.settings.MINIO_ENDPOINT,
            access_key=self.settings.MINIO_ACCESS_KEY,
            secret_key=self.settings.MINIO_SECRET_KEY,
            secure=self.settings.MINIO_SECURE,
        )

    def ensure_buckets_exist(self) -> None:
        """Create required buckets idempotently if they do not exist."""
        buckets = [self.settings.MINIO_BUCKET_DOCS, self.settings.MINIO_BUCKET_TEMP]
        for bucket in buckets:
            try:
                if not self.client.bucket_exists(bucket):
                    self.client.make_bucket(bucket)
            except S3Error as exc:
                raise RuntimeError(f"Failed to verify or create bucket '{bucket}': {exc}") from exc

    def upload_file(
        self,
        bucket_name: str,
        object_name: str,
        file_path: Path | str,
        content_type: str = "application/octet-stream",
    ) -> str:
        """Upload a file from disk into a MinIO bucket.

        Returns:
            The object_name stored in the bucket.
        """
        path = Path(file_path)
        if not path.is_file():
            raise FileNotFoundError(f"File not found on disk: {path}")

        self.client.fput_object(
            bucket_name=bucket_name,
            object_name=object_name,
            file_path=str(path),
            content_type=content_type,
        )
        return object_name

    def upload_bytes(
        self,
        bucket_name: str,
        object_name: str,
        data: bytes | BinaryIO,
        content_type: str = "image/png",
    ) -> str:
        """Upload in-memory bytes or stream into a MinIO bucket.

        Returns:
            The object_name stored in the bucket.
        """
        if isinstance(data, bytes):
            stream = io.BytesIO(data)
            length = len(data)
        else:
            stream = data
            data.seek(0, io.SEEK_END)
            length = data.tell()
            data.seek(0)

        self.client.put_object(
            bucket_name=bucket_name,
            object_name=object_name,
            data=stream,
            length=length,
            content_type=content_type,
        )
        return object_name

    def get_presigned_url(
        self,
        bucket_name: str,
        object_name: str,
        expires_seconds: int = 3600,
    ) -> str:
        """Generate a presigned GET URL for secure asset retrieval."""
        return self.client.presigned_get_object(
            bucket_name=bucket_name,
            object_name=object_name,
            expires=expires_seconds,
        )


def get_minio_client() -> MinioStorageClient:
    """Return a configured MinIO client instance."""
    return MinioStorageClient()

