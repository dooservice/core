"""Every step of a removal runs, and the ones that failed are told at the end."""

from __future__ import annotations

from collections.abc import Awaitable
import logging

from ..errors import RemovalIncompleteError

log = logging.getLogger(__name__)


class RemovalSteps:
    """Runs each step of a removal even when an earlier one failed, and keeps what failed.

    A removal that stops at its first failure leaves the rest behind for good: the local
    record stays active and every nightly backup goes on asking for a database that is gone.
    """

    def __init__(self, subject: str) -> None:
        self.subject = subject
        self.failures: list[str] = []

    async def run(self, name: str, step: Awaitable[object]) -> None:
        try:
            await step
        except Exception as error:
            log.warning("Removing %s: %s failed", self.subject, name, exc_info=True)
            self.failures.append(f"{name} ({error})")

    def conclude(self) -> None:
        """Fails once every step has had its turn, naming each one that did not finish."""
        if self.failures:
            raise RemovalIncompleteError(self.subject, self.failures)
