"""A sealed backup leaves the server as noise and comes back as the zip it was."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from unittest import mock

from dooservice_transport.sealed_backup import BackupSeal
import httpx

from dooservice_sdk.backup import orchestrated
from dooservice_sdk.backup.orchestrated import OrchestratorStorage

KEY = base64.b64encode(BackupSeal.key_for(b"m" * 32, "org-1")).decode()
PART = 1024


class Bucket:
    """Holds the parts it is sent, and gives the object back whole."""

    def __init__(self) -> None:
        self.parts: dict[int, bytes] = {}
        self.confirmed: dict = {}

    def handler(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/uploads/complete"):
            self.confirmed = json.loads(request.content)
            return httpx.Response(200, json={"status": "ok"})
        if request.url.path.endswith("/downloads"):
            return httpx.Response(200, json={"download_url": "https://bucket.test/obj", "seal_key": KEY})
        if request.method == "PUT":
            self.parts[int(request.url.params["partNumber"])] = request.content
            return httpx.Response(200, headers={"ETag": '"etag"'})
        return httpx.Response(200, content=b"".join(self.parts[number] for number in sorted(self.parts)))


def through(bucket: Bucket):
    transport = httpx.MockTransport(bucket.handler)
    real = httpx.AsyncClient

    def client(*args, **kwargs):
        kwargs["transport"] = transport
        return real(*args, **kwargs)

    return mock.patch.object(orchestrated.httpx, "AsyncClient", side_effect=client)


async def test_a_sealed_backup_goes_up_unreadable_and_comes_back_whole(tmp_path: Path) -> None:
    creds = tmp_path / "agent.creds"
    creds.write_text("creds")
    storage = OrchestratorStorage("https://orchestrator.test", creds)
    original = os.urandom(3 * PART + 100)
    (tmp_path / "night.zip").write_bytes(original)
    plan = {
        "backup_id": "b1",
        "destination": "b2",
        "upload_id": "u1",
        "part_size": PART,
        "part_urls": [f"https://bucket.test/obj?partNumber={n}" for n in range(1, 5)],
        "seal_key": KEY,
    }
    bucket = Bucket()

    with through(bucket), mock.patch.object(OrchestratorStorage, "credential", return_value="jwt"):
        assert await storage.upload(tmp_path / "night.zip", plan)
        assert await storage.download("b1", tmp_path / "back.zip")

    stored = b"".join(bucket.parts[number] for number in sorted(bucket.parts))
    assert original[:64] not in stored
    assert bucket.confirmed["size_bytes"] == len(stored) == BackupSeal.sealed_size(len(original), PART)
    assert (tmp_path / "back.zip").read_bytes() == original
