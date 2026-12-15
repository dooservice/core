"""S3-compatible storage client (MinIO / AWS S3)."""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import ClientError

from dooservice_models import DOWNLOAD_CHUNK_SIZE

from .constants import ENABLED, NO_LIFECYCLE
from .error import S3DeleteError, S3DownloadError, S3InspectError, S3MultipartError, S3UploadError


@dataclass(frozen=True)
class StoredObject:
    """An object in the bucket, as a listing gives it."""

    key: str
    size: int
    modified: datetime


@dataclass(frozen=True)
class MultipartUpload:
    """An upload begun in the bucket and not finished, with when it was begun."""

    key: str
    upload_id: str
    started: datetime


class StorageClient:
    """Async S3 client backed by boto3. All I/O is offloaded via asyncio.to_thread."""

    def __init__(
        self,
        endpoint: str,
        access_key: str,
        secret_key: str,
        bucket: str = "dooservice-backups",
        region: str = "us-east-1",
    ) -> None:
        self.bucket = bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
            config=BotoConfig(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
            ),
        )

    async def upload(self, local_path: Path | str, object_key: str | None = None) -> str:
        path = Path(local_path)
        key = object_key or path.name
        try:
            await asyncio.to_thread(self.client.upload_file, str(path), self.bucket, key)
        except ClientError as e:
            raise S3UploadError(key) from e
        return key

    async def download(self, object_key: str, local_path: Path | str) -> None:
        """Stream object to disk via get_object — avoids HeadObject."""
        dest = Path(local_path)
        dest.parent.mkdir(parents=True, exist_ok=True)

        def download_to_file() -> None:
            response = self.client.get_object(Bucket=self.bucket, Key=object_key)
            with open(dest, "wb") as fh:
                for chunk in response["Body"].iter_chunks(DOWNLOAD_CHUNK_SIZE):
                    fh.write(chunk)

        try:
            await asyncio.to_thread(download_to_file)
        except ClientError as e:
            raise S3DownloadError(object_key) from e

    async def delete(self, object_key: str) -> None:
        try:
            await asyncio.to_thread(self.client.delete_object, Bucket=self.bucket, Key=object_key)
        except ClientError as e:
            raise S3DeleteError(object_key) from e

    async def presign_download(self, object_key: str, expires_in: int = 3600) -> str:
        return await asyncio.to_thread(
            self.client.generate_presigned_url,
            "get_object",
            Params={"Bucket": self.bucket, "Key": object_key},
            ExpiresIn=expires_in,
        )

    async def exists(self, object_key: str) -> bool:
        try:
            await asyncio.to_thread(self.client.head_object, Bucket=self.bucket, Key=object_key)
            return True
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") == "404":
                return False
            raise S3InspectError(object_key) from e

    async def size(self, object_key: str) -> int:
        try:
            head = await asyncio.to_thread(self.client.head_object, Bucket=self.bucket, Key=object_key)
        except ClientError as e:
            raise S3InspectError(object_key) from e
        return head["ContentLength"]

    async def create_multipart_upload(self, object_key: str) -> str:
        try:
            response = await asyncio.to_thread(
                self.client.create_multipart_upload,
                Bucket=self.bucket,
                Key=object_key,
                ContentType="application/zip",
            )
        except ClientError as e:
            raise S3MultipartError(object_key) from e
        return response["UploadId"]

    async def presign_upload_part(
        self, object_key: str, upload_id: str, part_number: int, expires_in: int = 3600
    ) -> str:
        try:
            return await asyncio.to_thread(
                self.client.generate_presigned_url,
                "upload_part",
                Params={
                    "Bucket": self.bucket,
                    "Key": object_key,
                    "UploadId": upload_id,
                    "PartNumber": part_number,
                },
                ExpiresIn=expires_in,
            )
        except ClientError as e:
            raise S3MultipartError(object_key) from e

    async def complete_multipart_upload(self, object_key: str, upload_id: str, parts: list[dict]) -> None:
        try:
            await asyncio.to_thread(
                self.client.complete_multipart_upload,
                Bucket=self.bucket,
                Key=object_key,
                UploadId=upload_id,
                MultipartUpload={"Parts": parts},
            )
        except ClientError as e:
            raise S3MultipartError(object_key) from e

    async def abort_multipart_upload(self, object_key: str, upload_id: str) -> None:
        with contextlib.suppress(ClientError):
            await asyncio.to_thread(
                self.client.abort_multipart_upload,
                Bucket=self.bucket,
                Key=object_key,
                UploadId=upload_id,
            )

    async def open_multipart_uploads(self) -> list[MultipartUpload]:
        """Every multipart upload started and neither completed nor aborted.

        Their parts occupy the bucket without being an object anyone can list, which is
        how three and a half gigabytes went unnoticed in one of them: an upload that
        failed partway and was never told to stop.
        """

        def list_pending() -> list[MultipartUpload]:
            found: list[MultipartUpload] = []
            for page in self.client.get_paginator("list_multipart_uploads").paginate(Bucket=self.bucket):
                found += [
                    MultipartUpload(key=upload["Key"], upload_id=upload["UploadId"], started=upload["Initiated"])
                    for upload in page.get("Uploads", [])
                ]
            return found

        return await asyncio.to_thread(list_pending)

    async def expirations(self) -> dict[str, int]:
        """The days after which each prefix's objects expire, by the bucket's enabled lifecycle
        rules; empty when it has none."""

        def read() -> dict[str, int]:
            try:
                rules = self.client.get_bucket_lifecycle_configuration(Bucket=self.bucket)["Rules"]
            except ClientError as e:
                if e.response.get("Error", {}).get("Code") == NO_LIFECYCLE:
                    return {}
                raise
            return {
                str(rule.get("Filter", {}).get("Prefix", rule.get("Prefix", ""))): int(rule["Expiration"]["Days"])
                for rule in rules
                if rule.get("Status") == ENABLED and "Days" in rule.get("Expiration", {})
            }

        try:
            return await asyncio.to_thread(read)
        except ClientError as e:
            raise S3InspectError(self.bucket) from e

    async def objects(self, prefix: str = "") -> list[StoredObject]:
        """Every object under `prefix`, for comparing a bucket against what is on file."""

        def list_all() -> list[StoredObject]:
            found: list[StoredObject] = []
            for page in self.client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=prefix):
                found += [
                    StoredObject(key=entry["Key"], size=entry["Size"], modified=entry["LastModified"])
                    for entry in page.get("Contents", [])
                ]
            return found

        try:
            return await asyncio.to_thread(list_all)
        except ClientError as e:
            raise S3InspectError(prefix or "/") from e
