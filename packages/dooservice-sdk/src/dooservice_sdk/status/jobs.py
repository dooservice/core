"""The addresses a job touches say what it is doing, with its step and percentage, while it lasts."""

from __future__ import annotations

from uuid import UUID

from dooservice_db_agent import EnvironmentRepository
from dooservice_models import EnvironmentNotFoundError

from .addresses import EnvironmentAddresses
from .board import StatusBoard, StatusCard
from .constants import JOB_CASES


class JobStatus:
    def __init__(self, board: StatusBoard, kind: str, args: dict) -> None:
        self.board = board
        self.case = JOB_CASES.get(kind)
        self.args = args
        self.addresses: list[str] = []

    async def begin(self) -> None:
        if self.case is None:
            return
        self.addresses = await self.touched()
        self.board.hold(self.addresses, StatusCard(self.case))

    async def progress(self, step: str, percentage: int) -> None:
        if self.case is not None and self.addresses:
            self.board.hold(self.addresses, StatusCard(self.case, step, percentage))

    def end(self) -> None:
        self.board.release(self.addresses)

    async def touched(self) -> list[str]:
        """A new environment's address comes with its job; any other is the environment's own."""
        primary = str(self.args.get("primary_domain") or "")
        if primary:
            return [primary.lower()]
        try:
            environment = await EnvironmentRepository.get(UUID(str(self.args.get("environment_id"))))
        except (ValueError, EnvironmentNotFoundError):
            return []
        return EnvironmentAddresses.of(environment)
