"""Signing and deleting many small objects at once.

A filestore is tens of thousands of files, each its own object. Signing them one call
at a time would be one thread hop per file; signing is local arithmetic, so a whole
batch is signed in one hop. Deleting goes through `DeleteObjects`, a thousand at a time.
"""

from __future__ import annotations

import asyncio
import base64

from botocore.exceptions import ClientError

from .client import StorageClient
from .constants import DELETE_BATCH
from .error import S3DeleteError


class ObjectBatch:
    def __init__(self, storage: StorageClient) -> None:
        self.storage = storage

    async def signed_puts(self, keys: list[str], expires_in: int) -> list[str]:
        """A URL to write each key, in the same order."""
        return await asyncio.to_thread(self.sign, "put_object", keys, expires_in)

    async def signed_checked_puts(self, keys: list[str], sha1_digests: list[str], expires_in: int) -> list[str]:
        """A URL to write each key that only takes content whose SHA-1 is the hex digest given
        for it: the header is signed, and the bucket checks the body against it."""
        return await asyncio.to_thread(self.sign_checked, keys, sha1_digests, expires_in)

    async def signed_gets(self, keys: list[str], expires_in: int) -> list[str]:
        """A URL to read each key, in the same order."""
        return await asyncio.to_thread(self.sign, "get_object", keys, expires_in)

    def sign(self, operation: str, keys: list[str], expires_in: int) -> list[str]:
        return [
            self.storage.client.generate_presigned_url(
                operation, Params={"Bucket": self.storage.bucket, "Key": key}, ExpiresIn=expires_in
            )
            for key in keys
        ]

    def sign_checked(self, keys: list[str], sha1_digests: list[str], expires_in: int) -> list[str]:
        return [
            self.storage.client.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": self.storage.bucket,
                    "Key": key,
                    "ChecksumSHA1": base64.b64encode(bytes.fromhex(digest)).decode(),
                },
                ExpiresIn=expires_in,
            )
            for key, digest in zip(keys, sha1_digests, strict=True)
        ]

    async def removed(self, keys: list[str]) -> list[str]:
        """Delete these keys and say which are gone. A key the bucket refused stays out of
        the answer, so whoever asked keeps it on file and tries again."""
        gone: list[str] = []
        for start in range(0, len(keys), DELETE_BATCH):
            gone += await asyncio.to_thread(self.delete_batch, keys[start : start + DELETE_BATCH])
        return gone

    def delete_batch(self, keys: list[str]) -> list[str]:
        try:
            reply = self.storage.client.delete_objects(
                Bucket=self.storage.bucket,
                Delete={"Objects": [{"Key": key} for key in keys], "Quiet": True},
            )
        except ClientError as error:
            raise S3DeleteError(keys[0]) from error
        refused = {str(entry["Key"]) for entry in reply.get("Errors", [])}
        return [key for key in keys if key not in refused]
