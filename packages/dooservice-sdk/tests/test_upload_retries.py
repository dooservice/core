"""A large backup reaching the bucket despite a connection that drops now and then.

The upload used to be thrown away whole when any one part failed. A six-gigabyte backup
is a hundred and twenty parts, so small backups always landed and large ones almost
never did — and each one that failed stayed on the server's disk as its only copy,
ninety gigabytes of them on one machine. These run the real upload against a bucket
that misbehaves on purpose.
"""

from __future__ import annotations

from pathlib import Path
from unittest import mock

import httpx
import pytest

from dooservice_sdk.backup import orchestrated, parts
from dooservice_sdk.backup.orchestrated import OrchestratorStorage


class FlakyBucket:
    """Answers part uploads, failing the ones it was told to fail, a given number of times."""

    def __init__(self, failures: dict[int, int]) -> None:
        self.failures = dict(failures)
        self.received: list[int] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        number = int(request.url.params["partNumber"])
        if self.failures.get(number, 0) > 0:
            self.failures[number] -= 1
            raise httpx.ConnectError("connection reset by peer", request=request)
        self.received.append(number)
        return httpx.Response(200, headers={"ETag": f'"etag-{number}"'})


def a_plan(parts: int) -> dict:
    return {
        "backup_id": "b1",
        "destination": "backups-1",
        "upload_id": "u1",
        "part_size": 4,
        "part_urls": [f"https://bucket.test/obj?partNumber={n}" for n in range(1, parts + 1)],
    }


@pytest.fixture
def storage(tmp_path: Path) -> OrchestratorStorage:
    creds = tmp_path / "agent.creds"
    creds.write_text("creds")
    return OrchestratorStorage("https://orchestrator.test", creds)


@pytest.fixture
def no_waiting():
    with mock.patch.object(parts.asyncio, "sleep", new=mock.AsyncMock()):
        yield


def through(bucket: FlakyBucket):
    """Route the part uploads to the fake bucket and keep a real client for everything else."""
    transport = httpx.MockTransport(bucket.handler)
    real = httpx.AsyncClient

    def client(*args, **kwargs):
        kwargs["transport"] = transport
        return real(*args, **kwargs)

    return mock.patch.object(orchestrated.httpx, "AsyncClient", side_effect=client)


async def test_a_part_that_fails_is_tried_again_and_the_upload_lands(
    storage: OrchestratorStorage, tmp_path: Path, no_waiting
) -> None:
    backup = tmp_path / "backup.zip"
    backup.write_bytes(b"x" * 20)
    bucket = FlakyBucket({3: 2})
    told: list[str] = []

    async def post(path, payload, timeout):
        told.append(path)
        return {}

    with (
        through(bucket),
        mock.patch.object(storage, "post", side_effect=post),
        mock.patch.object(storage, "credential", return_value="c"),
    ):
        landed = await storage.upload(backup, a_plan(5))

    assert landed, "two dropped connections on one part are not a failed backup"
    assert sorted(bucket.received) == [1, 2, 3, 4, 5]
    assert told == ["/agents/backup-storage/uploads/complete"]


async def test_a_part_that_keeps_failing_aborts_the_upload(
    storage: OrchestratorStorage, tmp_path: Path, no_waiting
) -> None:
    """Given up on, the upload is aborted: the parts already sent do not sit in the bucket
    as storage nobody can see, and the orchestrator stops expecting the copy."""
    backup = tmp_path / "backup.zip"
    backup.write_bytes(b"x" * 20)
    bucket = FlakyBucket({2: 99})
    told: list[str] = []

    async def post(path, payload, timeout):
        told.append(path)
        return {}

    with (
        through(bucket),
        mock.patch.object(storage, "post", side_effect=post),
        mock.patch.object(storage, "credential", return_value="c"),
    ):
        landed = await storage.upload(backup, a_plan(5))

    assert not landed, "so the file stays on the server, which is its only copy"
    assert told == ["/agents/backup-storage/uploads/abort"]
    assert 2 not in bucket.received, "the part that would not go never landed"
