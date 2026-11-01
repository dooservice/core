"""Every address's card, made again from what each environment is now."""

from __future__ import annotations

import asyncio
import contextlib
import logging

from dooservice_db_agent import EnvironmentRepository
from dooservice_docker import DockerClient
from dooservice_models import Environment, EnvironmentState

from .addresses import EnvironmentAddresses, EnvironmentCase
from .board import StatusBoard, StatusCard
from .constants import SYNC_SECONDS, StatusCase

log = logging.getLogger(__name__)


class StatusRound:
    def __init__(self, docker: DockerClient, board: StatusBoard) -> None:
        self.docker = docker
        self.board = board

    async def run(self) -> None:
        live: dict[str, StatusCard] = {}
        for environment in await EnvironmentRepository.list_all():
            live.update(await self.cards_of(environment))
        self.board.settle(live)

    async def cards_of(self, environment: Environment) -> dict[str, StatusCard]:
        case = EnvironmentCase.of(environment, await self.health_of(environment))
        if case is None:
            return {}
        if self.board.maintenance:
            case = StatusCase.MAINTENANCE
        cards = {address: StatusCard(case) for address in EnvironmentAddresses.of(environment)}
        verifying = EnvironmentAddresses.verifying(environment)
        if verifying:
            cards[verifying] = StatusCard(StatusCase.VERIFYING_DOMAIN)
        return cards

    async def health_of(self, environment: Environment) -> str:
        if environment.runtime_state != EnvironmentState.RUNNING or not environment.container_id:
            return ""
        return await self.docker.health_of(environment.container_id)

    async def forever(self) -> None:
        while True:
            try:
                await self.run()
            except Exception:
                log.warning("the status cards could not be written this round", exc_info=True)
            self.board.nudged.clear()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self.board.nudged.wait(), SYNC_SECONDS)
