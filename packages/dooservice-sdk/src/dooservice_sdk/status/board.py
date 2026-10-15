"""Each address's card on disk, where the status page reads it.

A job or a maintenance holds the addresses it touches while it lasts; between them, the
round writes what each environment is. A card is only written when it says something
else, and keeps the moment its case began.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
import time

import msgspec

from .constants import CARD_MODE, CARD_SUFFIX, DIRECTORY_MODE, EXPIRED_KEPT_SECONDS, StatusCase

log = logging.getLogger(__name__)


class StatusCard(msgspec.Struct, frozen=True):
    case: StatusCase
    step: str = ""
    progress: int | None = None
    since: float = 0.0

    def same(self, other: StatusCard | None) -> bool:
        return other is not None and (self.case, self.step, self.progress) == (other.case, other.step, other.progress)


class StatusBoard:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.held: dict[str, StatusCard] = {}
        self.maintenance = False
        self.nudged = asyncio.Event()

    def hold(self, addresses: list[str], card: StatusCard) -> None:
        for address in addresses:
            self.held[address] = card
            self.write(address, card)

    def release(self, addresses: list[str]) -> None:
        for address in addresses:
            self.held.pop(address, None)
        self.nudge()

    def nudge(self) -> None:
        self.nudged.set()

    def expire(self, addresses: list[str]) -> None:
        """A temporary copy's addresses, which say so for a while after it is deleted."""
        for address in addresses:
            self.write(address, StatusCard(StatusCase.EXPIRED))

    def settle(self, live: dict[str, StatusCard]) -> None:
        """What the environments are, written where no job holds them; an address no
        environment has any more is forgotten, unless it says it expired, for a while."""
        for address, card in live.items():
            if address not in self.held:
                self.write(address, card)
        for address, card in self.written().items():
            if address in live or address in self.held:
                continue
            if card.case != StatusCase.EXPIRED or time.time() - card.since > EXPIRED_KEPT_SECONDS:
                self.path(address).unlink(missing_ok=True)

    def write(self, address: str, card: StatusCard) -> None:
        """Never fatal: a card that cannot be written leaves the proxy's own error page."""
        current = self.read(address)
        if card.same(current):
            return
        since = current.since if current is not None and current.case == card.case else time.time()
        staged = self.path(address).with_suffix(".tmp")
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            self.directory.chmod(DIRECTORY_MODE)
            staged.write_bytes(msgspec.json.encode(msgspec.structs.replace(card, since=since)))
            staged.chmod(CARD_MODE)
            staged.replace(self.path(address))
        except OSError:
            log.warning("the status card of %s could not be written", address, exc_info=True)

    def read(self, address: str) -> StatusCard | None:
        try:
            return msgspec.json.decode(self.path(address).read_bytes(), type=StatusCard)
        except (OSError, msgspec.DecodeError, msgspec.ValidationError):
            return None

    def written(self) -> dict[str, StatusCard]:
        addresses = [path.name.removesuffix(CARD_SUFFIX) for path in self.directory.glob(f"*{CARD_SUFFIX}")]
        cards = {address: self.read(address) for address in addresses}
        return {address: card for address, card in cards.items() if card is not None}

    def path(self, address: str) -> Path:
        return self.directory / f"{address.lower()}{CARD_SUFFIX}"
