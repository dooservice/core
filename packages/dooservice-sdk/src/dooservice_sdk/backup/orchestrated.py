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

import base64
import json
import logging
from pathlib import Path
import time
from urllib.parse import urlparse

from dooservice_transport.credentials import CredentialsFile
from dooservice_transport.request_signature import RequestSignature
from dooservice_transport.sealed_backup import BackupOpener
import httpx

from dooservice_protocol import VaultCopy

from .constants import DOWNLOAD_TIMEOUT_SECONDS, PART_TIMEOUT_SECONDS, PLAN_TIMEOUT_SECONDS
from .downloaded import Downloaded
from .failure import Failure
from .parts import PartUpload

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

    def signature(self, url: str, body: bytes) -> dict[str, str]:
        """The request signed with the seed of the key the JWT names, which is what proves
        the one asking holds it: the JWT itself travels in every connection."""
        seed = CredentialsFile.read_seed(self.creds_path.read_text())
        if seed is None:
            return {}
        return RequestSignature.headers(seed, "POST", urlparse(url).path, body, int(time.time()))

    async def post(self, path: str, payload: dict, timeout: int) -> dict:
        url = f"{self.orchestrator_url}/api/v2{path}"
        body = json.dumps(payload).encode()
        headers = {"Content-Type": "application/json", **self.signature(url, body)}
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(url, content=body, headers=headers)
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
        vault: VaultCopy = VaultCopy.WITH,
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
                    "vault": str(vault),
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

    async def upload(self, local_path: Path, plan: dict, confirm: str = "/uploads/complete") -> bool:
        """Push one file to one destination, part by part. True if it landed.

        Only the few parts in flight are held in memory: a backup is measured in
        gigabytes and this runs on a server that is also serving Odoo.

        Each part is retried on its own. A six-gigabyte backup is a hundred and twenty
        parts, and the upload used to be thrown away whole when any one of them met a
        dropped connection: small backups always landed, large ones almost never did,
        and every one that failed stayed on the server's disk as its only copy — ninety
        gigabytes of them on one machine.

        An upload that fails anyway is aborted, so the parts already sent do not sit in
        the bucket as storage nobody can see, and the orchestrator forgets the copy it
        was told to expect.
        """
        try:
            async with httpx.AsyncClient(timeout=PART_TIMEOUT_SECONDS) as client:
                parts, sent = await PartUpload(local_path, plan, client).sent()
        except Exception as error:
            log.error("Upload to %s failed: %s", plan["destination"], Failure(error))
            await self.abort(plan)
            return False

        try:
            await self.post(
                f"/agents/backup-storage{confirm}",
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

    async def download(self, backup_id: str, local_path: Path, origin: str = "") -> Downloaded | None:
        """Pull a backup back, for a restore. `origin` names the kind of place it comes
        from, `primary` or `vault`; empty lets the orchestrator take the first that has it.

        Says which copy came: the vault keeps a backup as a zip even when the others
        keep it as a dump and a file list, and each copy has its own fingerprint.
        """
        if not self.configured:
            return None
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
            return None
        return Downloaded(object_key=reply.get("object_key", ""), sha256=reply.get("sha256", ""))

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
