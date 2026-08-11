"""Receiving this agent's own NATS identity.

The orchestrator mints credentials and pushes them down the bus the agent is
already connected to. That is deliberate: an agent enrolled before operator mode
existed has no other way to prove who it is, and this way the whole fleet can be
handed identities without touching a single server by hand.

It only works while the current channel is still trusted, which is true right up
until the first customer-owned agent joins. The fleet has to be carrying
credentials before that happens, not after.
"""

from __future__ import annotations

import os
from pathlib import Path

import msgspec

from dooservice_protocol import NatsCredentialsSetArgs

from ..context import JobContext

CREDS_MODE = 0o600


class NatsCredentialsSet:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, NatsCredentialsSetArgs)
        path = ctx.sdk.config.nats_creds_path
        _write_private(path, args.creds)
        return {"path": str(path), "expires_at": args.expires_at}


def _write_private(path: Path, contents: str) -> None:
    """Write so the file is never briefly readable, and never briefly truncated.

    An agent interrupted mid-write would otherwise be left holding half a
    credentials file, which is an agent that cannot reconnect and cannot be
    reached to be fixed.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    staged = path.with_name(f"{path.name}.new")
    descriptor = os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, CREDS_MODE)
    try:
        with os.fdopen(descriptor, "w") as handle:
            handle.write(contents)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        staged.unlink(missing_ok=True)
        raise
    os.replace(staged, path)
