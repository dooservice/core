"""One round of the collector: what is due, whether the server is free, and what goes.

A whole round every six hours, or when somebody asks; certificates once a day in the
maintenance window. A server running any other job waits for the next round, so nothing
being made or moved is taken for a leftover. A round that would take away too much of the
server stops before taking anything.
"""

from __future__ import annotations

import time
from uuid import UUID

from dooservice_db_agent import DeploymentRepository
from dooservice_protocol import CollectorReport, CollectorWanted, LeftoverKind, Removed

from ..console.history import ConversationHistory
from ..jobs.journal import JobJournal
from ..platform.inventory import ImageInventory
from ..platform.schedule import ScheduleFile, UpdateClock
from ..sdk import DooServiceSDK
from .certificates import CertificateLeftovers
from .constants import HALT_BUSY, HALT_MINIMUM, HALT_SHARE, HALT_TOO_MANY
from .containers import ContainerLeftovers
from .databases import DatabaseLeftovers
from .folders import FolderLeftovers
from .images import ImageLeftovers
from .owners import Owners
from .state import CollectorState


class Collector:
    def __init__(self, sdk: DooServiceSDK, journal: JobJournal | None, job_id: str) -> None:
        self.sdk = sdk
        self.journal = journal
        self.job_id = job_id

    @staticmethod
    def too_many(present: set[str], owned: set[str]) -> bool:
        """More than half of the server's environments at once, three or more, is a mistake."""
        leftover = present - owned
        return len(leftover) >= HALT_MINIMUM and len(leftover) > HALT_SHARE * len(present)

    def busy(self) -> bool:
        return self.journal is not None and any(job != self.job_id for job in self.journal.open_jobs())

    async def run(self, wanted: CollectorWanted) -> CollectorReport:
        config, now = self.sdk.config, time.time()
        state = CollectorState.read(config.data_dir)
        whole = wanted.now or state.round_due(now)
        certificates = UpdateClock(ScheduleFile(config.data_dir).read()).in_maintenance() and state.certificates_due(
            now
        )
        if not (whole or certificates):
            return CollectorReport()
        if self.busy():
            return CollectorReport(halted=HALT_BUSY)
        proxy = self.sdk.bootstrap.proxy_config
        own = [proxy.dashboard_host() or ""] if proxy.dashboard_enabled else []
        owners = await Owners.gather(wanted, config.consoles_dir, own)
        removed: list[Removed] = []
        if whole:
            databases = DatabaseLeftovers(self.sdk.services.pg, self.sdk.pgdog)
            present = await databases.present()
            if self.too_many(present, owners.shorts):
                return CollectorReport(halted=HALT_TOO_MANY, environment_ids=sorted(owners.local_ids))
            removed += await ContainerLeftovers(self.sdk.docker).collect(owners)
            removed += await databases.collect(owners)
            removed += await FolderLeftovers(config.projects_dir, ConversationHistory(config.data_dir).root).collect(
                owners
            )
            removed += await ImageLeftovers(self.sdk.docker, ImageInventory(self.sdk.docker, self.sdk.pins)).collect()
            kept = {UUID(hexed) for hexed in owners.environment_ids}
            removed += [
                Removed(kind=LeftoverKind.RECORD, name=f"deployments {gone}")
                for gone in await DeploymentRepository.forget_all_but(kept)
            ]
            state.round_at = now
        if certificates:
            store = CertificateLeftovers(self.sdk.docker, config.letsencrypt_dir, proxy.container_name)
            removed += await store.collect(owners)
            state.certificates_at = now
        state.write(config.data_dir)
        return CollectorReport(ran=True, removed=removed, environment_ids=sorted(owners.local_ids))
