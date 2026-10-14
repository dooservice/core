"""Asking the orchestrator where to put a backup, and putting it there.

This server holds the file and no credentials; the orchestrator holds the credentials
and no file. What crosses between them is a URL that expires, which is what lets a
customer's machine upload into a bucket it could never authenticate against.

Over HTTP rather than NATS for one reason: the scheduled backup runs at three in the
morning with nobody watching, so asking has to be something the agent can start by
itself. It is the same path credential renewal already takes, and it authenticates the
same way — with the identity this orchestrator signed for this agent.
"""

from __future__ import annotations

import asyncio
import base64
import logging
from pathlib import Path

from dooservice_transport.credentials import CredentialsFile
from dooservice_transport.sealed_backup import BackupOpener
import httpx

from .constants import DOWNLOAD_TIMEOUT_SECONDS, PART_ATTEMPTS, PART_TIMEOUT_SECONDS, PLAN_TIMEOUT_SECONDS
from .failure import Failure
from .sealing import PartSealer

log = logging.getLogger(__name__)


class OrchestratorStorage:
    """The agent's half of the storage conversation.

    Every method degrades rather than raises. A backup whose destinations cannot be
    reached stays on this server's disk, which is worse than being replicated and far
    better than not existing — and the next backup will try again.
    """

    def __init__(self, orchestrator_url: str, creds_path: Path) -> None:
        self.orchestrator_url = orchestrator_url.rstrip("/")
        self.creds_path = creds_path

    @property
    def configured(self) -> bool:
        return bool(self.orchestrator_url) and self.creds_path.exists()

    def why_not_configured(self) -> str:
        """Why this agent has nobody to ask. Empty when it does.

        Worth naming rather than inferring: a backup that quietly stays on the server
        looks exactly like a backup that was meant to, and the difference only shows
        up when somebody tries to download one.
        """
        if not self.orchestrator_url:
            return "no orchestrator_url is set in agent.toml"
        if not self.creds_path.exists():
            return f"no NATS identity at {self.creds_path} to prove who this server is"
        return ""

    def credential(self) -> str:
        """The JWT half of this agent's identity. The seed never leaves the machine."""
        return CredentialsFile.read_jwt(self.creds_path.read_text()) or ""

    async def post(self, path: str, payload: dict, timeout: int) -> dict:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(f"{self.orchestrator_url}/api/v2{path}", json=payload)
        response.raise_for_status()
        return response.json()

    async def plan_upload(
        self,
        backup_id: str,
        environment_id: str,
        project_name: str,
        environment_name: str,
        filename: str,
        file_size: int,
        sha256: str = "",
    ) -> list[dict]:
        """Where this backup should go. An empty list means: keep it here.

        The orchestrator decides the object key — it knows which organization this
        server belongs to, and that is what the key starts with — so what goes up is
        the names it needs to build one, never a path.

        That is a real answer, not a failure — an organization whose plan keeps
        backups on its own server gets exactly this, and so does an install with no
        storage configured at all.
        """
        reason = self.why_not_configured()
        if reason:
            log.warning("Backup %s stays on this server: %s", backup_id, reason)
            return []
        try:
            reply = await self.post(
                "/agents/backup-storage/uploads",
                {
                    "credential": self.credential(),
                    "backup_id": backup_id,
                    "environment_id": environment_id,
                    "project_name": project_name,
                    "environment_name": environment_name,
                    "filename": filename,
                    "file_size": file_size,
                    "sha256": sha256,
                },
                PLAN_TIMEOUT_SECONDS,
            )
        except Exception as error:
            log.error("Could not ask where to put backup %s, so it stays here: %s", backup_id, error)
            return []

        uploads = reply.get("uploads", [])
        if uploads:
            log.info("Backup %s goes to %s", backup_id, ", ".join(entry["destination"] for entry in uploads))
        else:
            log.info("Backup %s stays on this server: the orchestrator offered no destinations", backup_id)
        return uploads

    async def upload(self, local_path: Path, plan: dict) -> bool:
        """Push one file to one destination, part by part. True if it landed.

        The parts are read one at a time rather than held in memory: a backup is
        measured in gigabytes and this runs on a server that is also serving Odoo.

        Each part is retried on its own. A six-gigabyte backup is a hundred and twenty
        parts, and the upload used to be thrown away whole when any one of them met a
        dropped connection: small backups always landed, large ones almost never did,
        and every one that failed stayed on the server's disk as its only copy — ninety
        gigabytes of them on one machine.

        An upload that fails anyway is aborted, so the parts already sent do not sit in
        the bucket as storage nobody can see, and the orchestrator forgets the copy it
        was told to expect.
        """
        part_size = plan["part_size"]
        sealer = PartSealer(plan["seal_key"], part_size, len(plan["part_urls"])) if plan.get("seal_key") else None
        parts: list[dict] = []
        sent = 0
        try:
            async with httpx.AsyncClient(timeout=PART_TIMEOUT_SECONDS) as client:
                with local_path.open("rb") as handle:
                    for number, url in enumerate(plan["part_urls"], start=1):
                        chunk = handle.read(part_size)
                        if not chunk:
                            break
                        body = sealer.part(number, chunk) if sealer else chunk
                        parts.append({"PartNumber": number, "ETag": await self.put_part(client, url, body)})
                        sent += len(body)
        except Exception as error:
            log.error("Upload to %s failed after %d parts: %s", plan["destination"], len(parts), Failure(error))
            await self.abort(plan)
            return False

        try:
            await self.post(
                "/agents/backup-storage/uploads/complete",
                {
                    "credential": self.credential(),
                    "backup_id": plan["backup_id"],
                    "destination": plan["destination"],
                    "upload_id": plan["upload_id"],
                    "parts": parts,
                    "size_bytes": sent,
                },
                PLAN_TIMEOUT_SECONDS,
            )
        except Exception as error:
            log.error("Uploaded to %s but could not confirm it: %s", plan["destination"], error)
            return False
        return True

    @staticmethod
    async def put_part(client: httpx.AsyncClient, url: str, chunk: bytes) -> str:
        """Send one part, trying again after a pause that grows, and return its ETag.

        A part URL is signed for twelve hours, so waiting costs nothing but time; giving
        up costs the whole upload.
        """
        for attempt in range(1, PART_ATTEMPTS):
            try:
                return await OrchestratorStorage.sent(client, url, chunk)
            except (httpx.TransportError, httpx.HTTPStatusError) as error:
                log.warning("Part upload failed (attempt %d of %d): %s", attempt, PART_ATTEMPTS, Failure(error))
                await asyncio.sleep(2**attempt)
        return await OrchestratorStorage.sent(client, url, chunk)

    @staticmethod
    async def sent(client: httpx.AsyncClient, url: str, chunk: bytes) -> str:
        response = await client.put(url, content=chunk)
        response.raise_for_status()
        return response.headers["ETag"]

    async def abort(self, plan: dict) -> None:
        """Tell the orchestrator this upload is not coming. Never fatal."""
        try:
            await self.post(
                "/agents/backup-storage/uploads/abort",
                {
                    "credential": self.credential(),
                    "backup_id": plan["backup_id"],
                    "destination": plan["destination"],
                    "upload_id": plan["upload_id"],
                },
                PLAN_TIMEOUT_SECONDS,
            )
        except Exception as error:
            log.error("Could not abort the upload to %s: %s", plan["destination"], error)

    async def download(self, backup_id: str, local_path: Path, origin: str = "") -> bool:
        """Pull a backup back, for a restore. `origin` names the kind of place it comes
        from, `primary` or `vault`; empty lets the orchestrator take the first that has it."""
        if not self.configured:
            return False
        try:
            reply = await self.post(
                "/agents/backup-storage/downloads",
                {"credential": self.credential(), "backup_id": backup_id, "origin": origin},
                PLAN_TIMEOUT_SECONDS,
            )
            opener = BackupOpener(base64.b64decode(reply["seal_key"])) if reply.get("seal_key") else None
            async with (
                httpx.AsyncClient(timeout=DOWNLOAD_TIMEOUT_SECONDS) as client,
                client.stream("GET", reply["download_url"]) as response,
            ):
                response.raise_for_status()
                with local_path.open("wb") as handle:
                    async for chunk in response.aiter_bytes():
                        handle.write(opener.feed(chunk) if opener else chunk)
                    if opener:
                        handle.write(opener.finish())
        except Exception as error:
            log.error("Could not fetch backup %s: %s", backup_id, Failure(error))
            return False
        return True

    async def forget(self, backup_id: str) -> bool:
        """Ask for every copy to be removed. True only when the orchestrator says they are.

        Never raises, and never pretends. A backup used to be marked retired whatever the
        answer, so a copy that could not be deleted stayed in the bucket with nothing on
        file pointing at it. Now the caller keeps the record and the next round asks
        again.
        """
        if not self.configured:
            return False
        try:
            await self.post(
                "/agents/backup-storage/deletions",
                {"credential": self.credential(), "backup_id": backup_id},
                PLAN_TIMEOUT_SECONDS,
            )
        except Exception as error:
            log.error("Could not remove the stored copies of %s: %s", backup_id, Failure(error))
            return False
        return True
