"""Sending the filestore files a destination does not have yet.

The agent remembers what each destination already holds, so a nightly backup sends
only the files added since the last one. A file that could not be sent after every
attempt is not written down, and the backup is not made this way: it falls back to a
zip, and the next one sends that file again.

A destination this server knows nothing of is asked first. On a server reinstalled, or
whose database was lost, that is what the bucket already has: it is not sent again,
and it is written down as used now, so the files no backup uses any more are found and
deleted later instead of staying in the bucket for good.
"""

from __future__ import annotations

from datetime import datetime

from dooservice_db_agent import FilestoreBlobRepository
from dooservice_models import Environment

from .constants import SHIP_ROUND
from .errors import IncrementalUnavailableError
from .filestore import FilestoreTools
from .output import ContainerOutput
from .place import FilesPlace
from .remote import FilestoreRemote
from .work_files import WorkFiles


class BlobShipping:
    def __init__(
        self, files: FilestoreTools, remote: FilestoreRemote, environment: Environment, work: WorkFiles
    ) -> None:
        self.files = files
        self.remote = remote
        self.environment = environment
        self.work = work

    async def ship(self, listing: dict[str, int], destinations: list[str], at: datetime) -> None:
        """Send what each destination lacks and mark every listed file as used now."""
        held = {name: await self.known(name, at) for name in destinations}
        pending = sorted({digest for name in destinations for digest in listing if digest not in held[name]})
        for start in range(0, len(pending), SHIP_ROUND):
            await self.send_round(pending[start : start + SHIP_ROUND], held, listing, at)
        for name in destinations:
            await FilestoreBlobRepository.seen(self.environment.id, name, list(listing), at)

    async def known(self, destination: str, at: datetime) -> set[str]:
        held = await FilestoreBlobRepository.held(self.environment.id, destination)
        if held:
            return held
        found = await self.remote.held(FilesPlace(destination))
        await FilestoreBlobRepository.record(self.environment.id, destination, found, at)
        return set(found)

    async def send_round(
        self, digests: list[str], held: dict[str, set[str]], listing: dict[str, int], at: datetime
    ) -> None:
        links = await self.remote.upload_links(digests)
        for name, known in held.items():
            wanted = [digest for digest in digests if digest not in known]
            if not wanted:
                continue
            signed = links.get(name, {})
            if any(digest not in signed for digest in wanted):
                raise IncrementalUnavailableError(f"{name} signed no links for some files")
            lost, result = await self.files.transfer(
                self.environment, "put", {digest: signed[digest] for digest in wanted}, self.work
            )
            missed = set(lost)
            sent = {digest: listing[digest] for digest in wanted if digest not in missed}
            await FilestoreBlobRepository.record(self.environment.id, name, sent, at)
            if result.exit_code != 0 or lost:
                raise IncrementalUnavailableError(
                    f"{len(lost)} filestore files did not reach {name}: {ContainerOutput.tail(result)}"
                )
