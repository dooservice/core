"""Sending a backup's filestore files to the vault, into its generation's folder.

The vault expires each object by its age and nobody may delete from it, so a file is
shared only within a generation: the first backup of a generation sends every file,
the next ones only what the folder lacks. The bucket is asked what the folder holds
each time, so nothing this server remembers can disagree with it.
"""

from __future__ import annotations

from enum import StrEnum
import logging

from dooservice_models import Environment

from .constants import SHIP_ROUND
from .errors import IncrementalUnavailableError
from .filestore import FilestoreTools
from .output import ContainerOutput
from .place import FilesPlace
from .remote import FilestoreRemote
from .work_files import WorkFiles

log = logging.getLogger(__name__)


class VaultStep(StrEnum):
    """What the vault gets of a backup: nothing, the zip made for it, or the backup itself,
    its files already in the vault."""

    NONE = "none"
    ZIP = "zip"
    WITH_FILES = "with-files"


class VaultShipping:
    def __init__(
        self, files: FilestoreTools, remote: FilestoreRemote, environment: Environment, work: WorkFiles
    ) -> None:
        self.files = files
        self.remote = remote
        self.environment = environment
        self.work = work

    async def ship(self, listing: dict[str, int], place: FilesPlace) -> bool:
        """Says whether every file is in the generation's folder. When one is not, the backup
        does not go to the vault this time, and the next nightly one tries again."""
        try:
            held = await self.remote.held(place)
            pending = sorted(digest for digest in listing if digest not in held)
            for start in range(0, len(pending), SHIP_ROUND):
                await self.send_round(pending[start : start + SHIP_ROUND], place)
        except Exception:
            log.exception("The filestore of %s could not reach the vault", self.environment.name)
            return False
        return True

    async def send_round(self, digests: list[str], place: FilesPlace) -> None:
        signed = (await self.remote.upload_links(digests, place)).get(place.destination, {})
        if any(digest not in signed for digest in digests):
            raise IncrementalUnavailableError(f"{place.destination} signed no links for some files")
        lost, result = await self.files.transfer(self.environment, "put", signed, self.work)
        if result.exit_code != 0 or lost:
            raise IncrementalUnavailableError(
                f"{len(lost)} filestore files did not reach {place.destination}: {ContainerOutput.tail(result)}"
            )
