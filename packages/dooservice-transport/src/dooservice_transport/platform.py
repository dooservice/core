"""What a server runs besides the agent, pinned in the same signed manifest.

An image is named by its digest, never by its tag: a tag is a pointer anybody with push
rights can move, and moving one has changed what servers ran without anybody deciding it.
The tag stays beside the digest only so that a person can tell what it is.

The rings are how far a platform has gone. `internal` and `canary` are servers named by
id, `early` the servers whose owners asked to go first, and `all` everybody else, by the
share in `rollout_percent`. A platform spends at least `minimum_hours` in a ring before the
hourly rollout moves it on, if nothing went wrong there.
"""

from __future__ import annotations

from enum import StrEnum

import msgspec


class Ring(StrEnum):
    INTERNAL = "internal"
    CANARY = "canary"
    EARLY = "early"
    ALL = "all"

    @property
    def order(self) -> int:
        return list(Ring).index(self)

    def includes(self, other: Ring) -> bool:
        """Whether a platform that got as far as this ring has reached `other` too."""
        return self.order >= other.order

    def next(self) -> Ring:
        rings = list(Ring)
        return rings[min(self.order + 1, len(rings) - 1)]

    @property
    def minimum_hours(self) -> int:
        return RING_MINIMUM_HOURS[self]


RING_MINIMUM_HOURS = {Ring.INTERNAL: 2, Ring.CANARY: 24, Ring.EARLY: 48, Ring.ALL: 0}


class PinnedImage(msgspec.Struct, frozen=True):
    repository: str
    tag: str
    digest: str

    @property
    def reference(self) -> str:
        """What a container is created from: exactly these bytes, whatever the tag says now."""
        return f"{self.repository}@{self.digest}"

    @property
    def label(self) -> str:
        return f"{self.repository}:{self.tag}"


class PlatformImages(msgspec.Struct):
    """`infrastructure` by component — `postgres`, `pgdog`, `traefik` — and the Odoo and
    console images by Odoo version, of which a server only fetches the ones it uses."""

    infrastructure: dict[str, PinnedImage] = msgspec.field(default_factory=dict)
    odoo: dict[str, PinnedImage] = msgspec.field(default_factory=dict)
    operator: dict[str, PinnedImage] = msgspec.field(default_factory=dict)

    @property
    def empty(self) -> bool:
        return not (self.infrastructure or self.odoo or self.operator)
