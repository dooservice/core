"""Receiving this server's domain and TLS settings.

The orchestrator owns the platform domain, so it is the one that decides what this
proxy answers on. It sends that down here at enrollment and again whenever it
changes, over the bus the agent is already connected to — the same route a NATS
identity takes, and for the same reason: it reaches a server nobody is logged into.

What does not arrive is a credential. The orchestrator keeps the DNS provider token
and creates every record itself, so this payload is public by construction and
Traefik answers an HTTP-01 challenge with nothing to authenticate.
"""

from __future__ import annotations

import msgspec

from dooservice_protocol import ProxyCertificateArgs, ProxyCertificateRequestArgs, ProxyConfigureArgs

from ...proxy.certificates import CertificateStore
from ..context import JobContext


class ProxyConfigure:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, ProxyConfigureArgs)
        proxy_config = await ctx.sdk.bootstrap.configure(
            base_domain=args.base_domain,
            secondary_domains=args.secondary_domains,
            acme_email=args.acme_email,
            staging=args.staging,
            dashboard_enabled=args.dashboard_enabled,
            dashboard_domain=args.dashboard_domain,
            server_ip=args.server_ip,
            tls_mode=args.tls_mode,
        )
        # Traefik reads its domain and certificate resolver from the command line it
        # was created with, so a changed domain means a replaced container. Doing it
        # here rather than leaving it for the next restart is the difference between
        # a change that takes effect and one that looks like it did.
        await ctx.sdk.bootstrap.proxy.destroy()
        await ctx.sdk.bootstrap.proxy.ensure_running()
        return {"base_domain": proxy_config.base_domain, "tls_enabled": proxy_config.tls.enabled}


class ProxyCertificateRequest:
    """Make the key, if it is not there yet, and hand back a signing request.

    The key stays on this server for good: renewals reuse it, and nothing that
    leaves here would let anyone impersonate it.
    """

    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, ProxyCertificateRequestArgs)
        store = CertificateStore(ctx.sdk.config.certificates_dir)
        return {"csr": await store.signing_request(args.domains)}


class ProxyCertificate:
    """Serve the certificate that was issued for those names, without a restart."""

    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, ProxyCertificateArgs)
        store = CertificateStore(ctx.sdk.config.certificates_dir)
        store.install(args.certificate)
        return {"domains": args.domains, "expires_at": args.expires_at}
