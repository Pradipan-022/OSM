"""MinIO object-storage service implemented through the S3-compatible boto3 API."""

from collections.abc import Iterator
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import boto3
from botocore.client import BaseClient
from botocore.config import Config as BotoConfig
from botocore.exceptions import ClientError

from ..config import Settings


class MinioStorageService:
    """Store and retrieve document objects in a configured MinIO bucket."""

    def __init__(self, config: Settings) -> None:
        """Create a boto3 S3 client using the supplied MinIO settings."""

        parsed_endpoint = urlsplit(config.MINIO_ENDPOINT)
        scheme = "https" if config.MINIO_SECURE else "http"
        if parsed_endpoint.netloc:
            endpoint_url = urlunsplit(
                (
                    scheme,
                    parsed_endpoint.netloc,
                    parsed_endpoint.path.rstrip("/"),
                    "",
                    "",
                )
            )
        else:
            endpoint_url = f"{scheme}://{config.MINIO_ENDPOINT.rstrip('/')}"

        self.bucket = config.MINIO_BUCKET
        self.presigned_url_expiry = config.PRESIGNED_URL_EXPIRY
        self.client: BaseClient = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=config.MINIO_ACCESS_KEY.get_secret_value(),
            aws_secret_access_key=config.MINIO_SECRET_KEY.get_secret_value(),
            use_ssl=config.MINIO_SECURE,
            config=BotoConfig(signature_version="s3v4"),
        )

    @staticmethod
    def raw_key(doc_id: str, filename: str) -> str:
        """Build the deterministic object key for an original uploaded file."""

        return f"{doc_id}/raw/{filename}"

    @staticmethod
    def page_key(doc_id: str, page_number: int, ext: str = "png") -> str:
        """Build the deterministic object key for a rendered page image."""

        return f"{doc_id}/pages/page_{page_number:03d}.{ext}"

    @staticmethod
    def crop_key(doc_id: str, page_number: int, block_index: int) -> str:
        """Build the deterministic object key for a cropped page block."""

        return f"{doc_id}/crops/page_{page_number:03d}_block_{block_index}.png"

    def ensure_bucket_exists(self) -> None:
        """Create the configured bucket if it is not already present."""

        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError as error:
            error_code = str(error.response.get("Error", {}).get("Code", ""))
            if error_code not in {"404", "NoSuchBucket", "NotFound"}:
                raise
            self.client.create_bucket(Bucket=self.bucket)

    def upload_bytes(self, key: str, data: bytes, content_type: str) -> str:
        """Upload bytes to the configured bucket and return their object key."""

        self.client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
        return key

    def download_bytes(self, key: str) -> bytes:
        """Download an object and return its complete byte content."""

        response = self.client.get_object(Bucket=self.bucket, Key=key)
        body = response["Body"]
        try:
            return body.read()
        finally:
            body.close()

    def get_presigned_url(self, key: str, expires_in: int | None = None) -> str:
        """Generate a temporary GET URL for an object in the configured bucket."""

        expiry = self.presigned_url_expiry if expires_in is None else expires_in
        if expiry <= 0:
            raise ValueError("Presigned URL expiry must be a positive number of seconds.")
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=expiry,
        )

    def delete_document_folder(self, doc_id: str) -> None:
        """Delete all objects stored under a document's key prefix."""

        paginator = self.client.get_paginator("list_objects_v2")
        pages: Iterator[dict[str, Any]] = iter(
            paginator.paginate(Bucket=self.bucket, Prefix=f"{doc_id}/")
        )
        for page in pages:
            contents = page.get("Contents", [])
            keys = [{"Key": item["Key"]} for item in contents if "Key" in item]
            for start in range(0, len(keys), 1000):
                result = self.client.delete_objects(
                    Bucket=self.bucket,
                    Delete={"Objects": keys[start : start + 1000], "Quiet": True},
                )
                errors = result.get("Errors", [])
                if errors:
                    raise RuntimeError(
                        f"Failed to delete {len(errors)} object(s) under "
                        f"document prefix {doc_id!r}: {errors}"
                    )
