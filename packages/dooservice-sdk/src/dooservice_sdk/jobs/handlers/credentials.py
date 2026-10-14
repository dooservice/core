"""Receiving this agent's own NATS identity.

The orchestrator pushes a replacement every week, well before the current one
expires, over the bus the agent is already connected to. That is what keeps the
fleet alive without anyone logging into a server.

How the file is written is `dooservice_transport.credentials`' business, not this
handler's: the orchestrator builds the same document, and one side inventing its
own layout breaks the other in production and nowhere else.
"""

from __future__ import annotations

from dooservice_transport.credentials import CredentialsFile
import msgspec

from dooservice_protocol import NatsCredentialsSetArgs

from ..context import JobContext


class NatsCredentialsSet:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, NatsCredentialsSetArgs)
        path = ctx.sdk.config.nats_creds_path
        CredentialsFile.write(path, args.creds)
        return {"path": str(path), "expires_at": args.expires_at}
