from io import BytesIO

from minio import Minio
from minio.error import S3Error

from ai_osm_platform.core.config import (
    MINIO_ACCESS_KEY,
    MINIO_BUCKET,
    MINIO_ENDPOINT,
    MINIO_SECRET_KEY,
    MINIO_SECURE,
)


class StorageError(Exception):
    pass


def _client() -> Minio:
    if not MINIO_ENDPOINT or not MINIO_BUCKET or not MINIO_ACCESS_KEY or not MINIO_SECRET_KEY:
        raise StorageError(
            "MinIO is not configured. Set its endpoint, access key, and secret key."
        )
    return Minio(
        MINIO_ENDPOINT,
        access_key=MINIO_ACCESS_KEY,
        secret_key=MINIO_SECRET_KEY,
        secure=MINIO_SECURE,
    )


def _ensure_bucket(client: Minio) -> None:
    try:
        if not client.bucket_exists(MINIO_BUCKET):
            client.make_bucket(MINIO_BUCKET)
    except S3Error as error:
        if error.code != "BucketAlreadyOwnedByYou":
            raise StorageError("MinIO could not prepare the upload bucket.") from error


def store_object(object_key: str, data: bytes, content_type: str) -> None:
    client = _client()
    try:
        _ensure_bucket(client)
        client.put_object(
            MINIO_BUCKET,
            object_key,
            BytesIO(data),
            length=len(data),
            content_type=content_type,
        )
    except S3Error as error:
        raise StorageError("MinIO could not store the uploaded file.") from error


def read_object(object_key: str) -> bytes:
    client = _client()
    try:
        response = client.get_object(MINIO_BUCKET, object_key)
    except S3Error as error:
        raise StorageError("MinIO could not read the stored file.") from error
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()


def remove_object(object_key: str) -> None:
    client = _client()
    try:
        client.remove_object(MINIO_BUCKET, object_key)
    except S3Error as error:
        raise StorageError("MinIO could not remove the stored file.") from error
