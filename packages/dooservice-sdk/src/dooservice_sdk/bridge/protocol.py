"""The wire between the agent and a bridge: one JSON object per line, in each direction.

A bridge answers exactly one request at a time, in the order they arrive, so the id on a
response is a check rather than a router: a reply that does not carry the id just asked for
means the stream is out of step and the session is no longer trustworthy.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

import msgspec


class BridgeMode(StrEnum):
    """What a bridge is allowed to do, decided when it starts and never after.

    A bridge in `READ` mode has no write verb in its table, so a request for one is
    refused by the bridge itself rather than by the caller's good manners. `TEST` runs
    inside a transaction that is always rolled back, and `APPLY` commits one operation
    at a time.
    """

    READ = "read"
    TEST = "test"
    APPLY = "apply"


class BridgeRequest(msgspec.Struct):
    id: int
    verb: str
    args: dict[str, Any] = msgspec.field(default_factory=dict)


class BridgeFailure(msgspec.Struct):
    kind: str = ""
    message: str = ""


class BridgeResponse(msgspec.Struct):
    """Both what a call returns and what a bridge says when it is ready.

    The first line a bridge writes carries `ready`, the Odoo version it booted and the
    verbs it loaded, which is how the caller learns what this session can do without
    asking for a verb to find out.
    """

    id: int = 0
    ok: bool = False
    result: Any = None
    error: BridgeFailure | None = None
    ready: bool = False
    odoo_version: str = ""
    database: str = ""
    mode: str = ""
    verbs: list[str] = msgspec.field(default_factory=list)


class BridgeCodec:
    encoder = msgspec.json.Encoder()
    decoder = msgspec.json.Decoder(BridgeResponse)

    @classmethod
    def request(cls, request: BridgeRequest) -> bytes:
        return cls.encoder.encode(request) + b"\n"

    @classmethod
    def response(cls, line: bytes) -> BridgeResponse:
        return cls.decoder.decode(line)
