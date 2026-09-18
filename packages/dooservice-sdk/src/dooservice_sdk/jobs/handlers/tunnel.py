"""Opening and closing this server's way out to a relay.

Three jobs, and the order between them is the whole exchange: the orchestrator
asks this server for its public key, gives that key to a relay, and then tells
this server where to dial. Nothing secret moves in either direction — both
halves of a WireGuard peering are public, and each private key stays on the
machine that made it.
"""

from __future__ import annotations

import msgspec

from dooservice_protocol import TunnelConnectArgs

from ..context import JobContext


class TunnelKey:
    """This server's public key, made on the first ask and kept afterwards."""

    async def run(self, ctx: JobContext) -> dict:
        return {"public_key": await ctx.sdk.tunnel.public_key()}


class TunnelConnect:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, TunnelConnectArgs)
        return await ctx.sdk.tunnel.connect(args.relay_public_key, args.endpoint, args.tunnel_ip)


class TunnelDisconnect:
    async def run(self, ctx: JobContext) -> dict:
        return await ctx.sdk.tunnel.disconnect()


class QueryTunnel:
    async def run(self, ctx: JobContext) -> dict:
        return await ctx.sdk.tunnel.status()
