from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.modules.files.limits import DOWNLOAD_URL_TTL_SECONDS

if TYPE_CHECKING:
    from mypy_boto3_s3.client import S3Client


class PrivateFileStorage(Protocol):
    async def put(self, key: str, payload: bytes) -> None: ...

    async def delete(self, key: str) -> None: ...

    async def presign_download(self, key: str) -> str: ...


class StorageUnavailable(Exception):
    pass


class S3PrivateFileStorage:
    def __init__(self, settings: Settings) -> None:
        self.bucket = settings.file_storage_bucket
        self._private_client: S3Client = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id=settings.file_storage_access_key,
            aws_secret_access_key=settings.file_storage_secret_key,
            config=Config(s3={"addressing_style": "path"}, signature_version="s3v4"),
            endpoint_url=settings.file_storage_endpoint_url,
        )
        self._public_client: S3Client = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id=settings.file_storage_access_key,
            aws_secret_access_key=settings.file_storage_secret_key,
            config=Config(s3={"addressing_style": "path"}, signature_version="s3v4"),
            endpoint_url=settings.file_storage_public_endpoint_url,
        )

    async def put(self, key: str, payload: bytes) -> None:
        await run_in_threadpool(self._put, key, payload)

    async def delete(self, key: str) -> None:
        await run_in_threadpool(self._delete, key)

    async def presign_download(self, key: str) -> str:
        return await run_in_threadpool(self._presign_download, key)

    def _ensure_bucket(self) -> None:
        try:
            self._private_client.head_bucket(Bucket=self.bucket)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code")
            if code not in {"404", "NoSuchBucket", "NotFound"}:
                raise StorageUnavailable from exc
            try:
                self._private_client.create_bucket(Bucket=self.bucket)
            except (BotoCoreError, ClientError) as create_error:
                code = (
                    create_error.response.get("Error", {}).get("Code")
                    if isinstance(create_error, ClientError)
                    else None
                )
                if code not in {"BucketAlreadyExists", "BucketAlreadyOwnedByYou"}:
                    raise StorageUnavailable from create_error
        except BotoCoreError as exc:
            raise StorageUnavailable from exc

    def _put(self, key: str, payload: bytes) -> None:
        try:
            self._ensure_bucket()
            self._private_client.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=payload,
                ContentType="application/pdf",
                ContentDisposition='attachment; filename="resume.pdf"',
                CacheControl="private, no-store",
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageUnavailable from exc

    def _delete(self, key: str) -> None:
        try:
            self._private_client.delete_object(Bucket=self.bucket, Key=key)
        except (BotoCoreError, ClientError) as exc:
            raise StorageUnavailable from exc

    def _presign_download(self, key: str) -> str:
        try:
            return str(
                self._public_client.generate_presigned_url(
                    "get_object",
                    Params={
                        "Bucket": self.bucket,
                        "Key": key,
                        "ResponseContentType": "application/pdf",
                        "ResponseContentDisposition": (
                            'attachment; filename="resume.pdf"'
                        ),
                        "ResponseCacheControl": "private, no-store",
                    },
                    ExpiresIn=DOWNLOAD_URL_TTL_SECONDS,
                )
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageUnavailable from exc
