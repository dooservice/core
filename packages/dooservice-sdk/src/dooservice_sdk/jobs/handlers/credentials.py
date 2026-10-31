"""Receiving this agent's own NATS identity.

The orchestrator pushes a replacement before the current one expires, over the bus the
agent is already connected to. That is what keeps the fleet alive without anyone logging
into a server.

An agent with a key of its own is sent only the JWT signed for that key, and puts the
document together here with the seed it never sends. One without is sent the whole
document, until it updates. Either way the orchestrator may also say where to reach NATS
from now on, which the agent tries the next time it connects.

How the file is written is `dooservice_transport.credentials`' business, not this
handler's: the orchestrator builds the same document, and one side inventing its
own layout breaks the other in production and nowhere else.
"""

from __future__ import annotations

from dooservice_transport.credentials import CredentialsFile
from dooservice_transport.user_key import UserKey
import msgspec

from dooservice_protocol import NatsCredentialsSetArgs

from ...errors import CredentialsNotForThisKeyError, NoCredentialsSentError
from ...nats_endpoint import NatsEndpoint
from ..context import JobContext


class NatsCredentialsSet:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, NatsCredentialsSetArgs)
        config = ctx.sdk.config
        path = config.nats_creds_path
        CredentialsFile.write(path, self.document(args, UserKey(config.nats_seed_path)))
        moved = NatsEndpoint(config.nats_url_path).remember(args.nats_url) if args.nats_url else False
        return {"path": str(path), "expires_at": args.expires_at, "nats_url_changed": moved}

    @staticmethod
    def document(args: NatsCredentialsSetArgs, key: UserKey) -> str:
        if args.jwt:
            document = key.creds_for(args.jwt) if key.exists() else ""
            if not key.holds(document):
                raise CredentialsNotForThisKeyError()
            return document
        if not args.creds:
            raise NoCredentialsSentError()
        return args.creds
