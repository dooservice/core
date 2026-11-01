"""Custom domains attached to an environment."""

from __future__ import annotations

from datetime import UTC, datetime

import msgspec

from dooservice_protocol.vocabulary import DomainState


class CustomDomain(msgspec.Struct):
    domain: str
    status: DomainState = DomainState.PENDING
    expected_target: str = ""
    verification_error: str | None = None
    created_at: datetime = msgspec.field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = msgspec.field(default_factory=lambda: datetime.now(UTC))
    verified_at: datetime | None = None
    last_checked_at: datetime | None = None
