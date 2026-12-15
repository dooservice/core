"""What the agent asks the orchestrator for a backup made of a dump and a file list.

Signed links to put each new filestore file in every destination, to bring files back,
and the deletion of files no kept backup uses. As with every backup, the agent holds no
credentials: the orchestrator decides the keys, under this organization's prefix.
"""

from __future__ import annotations

import msgspec

from dooservice_protocol import FILES_PER_REQUEST, VaultCopy

from ..constants import PLAN_TIMEOUT_SECONDS
from ..orchestrated import OrchestratorStorage
from .place import BackupPlace, FilesPlace


class UploadPlan(msgspec.Struct):
    uploads: list[dict] = msgspec.field(default_factory=list)


class FilestorePlan(msgspec.Struct):
    """Where the files go, and whether the vault wants this backup this week: its files in
    `vault_files` when the vault takes them, else its zip."""

    incremental: bool = False
    destinations: list[dict] = msgspec.field(default_factory=list)
    vault_due: bool = False
    vault_files: FilesPlace | None = None

    @property
    def names(self) -> list[str]:
        return [entry["destination"] for entry in self.destinations] if self.incremental else []


class FilestoreRemote:
    def __init__(self, storage: OrchestratorStorage, place: BackupPlace) -> None:
        self.storage = storage
        self.place = {
            "environment_id": str(place.environment_id),
            "project_name": place.project_name,
            "environment_name": place.environment_name,
        }

    async def ask(self, path: str, payload: dict) -> dict:
        body = {"credential": self.storage.credential(), **self.place, **payload}
        return await self.storage.post(f"/agents/backup-storage{path}", body, PLAN_TIMEOUT_SECONDS)

    async def destinations(self, filename: str) -> FilestorePlan:
        """Where this environment's files go. No names when its backups have to be zips:
        nowhere to send them, or a destination that seals what it receives."""
        if self.storage.why_not_configured():
            return FilestorePlan()
        reply = await self.ask("/filestore/uploads", {"digests": [], "filename": filename})
        return msgspec.convert(reply, FilestorePlan)

    async def upload_links(self, digests: list[str], vault: FilesPlace | None = None) -> dict[str, dict[str, str]]:
        """A link per destination and file, signed a batch at a time: in every destination
        written to, or only in `vault`'s generation."""
        links: dict[str, dict[str, str]] = {}
        where = msgspec.to_builtins(vault) if vault else {}
        for start in range(0, len(digests), FILES_PER_REQUEST):
            batch = digests[start : start + FILES_PER_REQUEST]
            reply = await self.ask("/filestore/uploads", {"digests": batch, **where})
            for entry in reply.get("destinations", []):
                links.setdefault(entry["destination"], {}).update(dict(zip(batch, entry["urls"], strict=True)))
        return links

    async def download_links(self, place: FilesPlace, digests: list[str]) -> dict[str, str]:
        links: dict[str, str] = {}
        for start in range(0, len(digests), FILES_PER_REQUEST):
            batch = digests[start : start + FILES_PER_REQUEST]
            reply = await self.ask("/filestore/downloads", {**msgspec.to_builtins(place), "digests": batch})
            links.update(dict(zip(batch, reply["urls"], strict=True)))
        return links

    async def held(self, place: FilesPlace) -> dict[str, int]:
        """Every file of this environment the place holds, with its size."""
        reply = await self.ask("/filestore/listing", msgspec.to_builtins(place))
        return {str(digest): int(size) for digest, size in reply.get("files", {}).items()}

    async def forget(self, destination: str, digests: list[str]) -> list[str]:
        """Delete these files from a destination; says which are gone."""
        gone: list[str] = []
        for start in range(0, len(digests), FILES_PER_REQUEST):
            batch = digests[start : start + FILES_PER_REQUEST]
            reply = await self.ask("/filestore/deletions", {"destination": destination, "digests": batch})
            gone += reply.get("removed", [])
        return gone

    async def plan(self, backup_id: str, filename: str, size: int, sha256: str, vault: VaultCopy) -> UploadPlan:
        """Where a file of this backup goes, the vault left out or alone as `vault` says."""
        reply = await self.ask(
            "/uploads",
            {
                "backup_id": backup_id,
                "filename": filename,
                "file_size": size,
                "sha256": sha256,
                "vault": str(vault),
            },
        )
        return msgspec.convert(reply, UploadPlan)
