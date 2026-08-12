"""Reading and changing what this agent runs on.

`agent.toml` seeds these the first time the agent boots; after that they live in its
own database and the dashboard is what changes them. That is the difference between
a dedicated server, which its owner configures from a screen, and a pool machine,
which the platform configures in the file and never exposes.

Secrets go out masked. A screen needs to show whether a key is set, not what it is,
and a value that travelled once has no reason to travel again.
"""

from __future__ import annotations

import msgspec

from dooservice_db_agent import AgentSettingsRepository
from dooservice_protocol import AgentSettingsSetArgs

from ..context import JobContext

SECRET_FIELDS = frozenset(
    {
        "secret_key",
        "cloudflare_api_token",
        "cloudflare_global_key",
        "route53_secret_access_key",
        "digitalocean_api_token",
        "hetzner_api_key",
        "linode_token",
        "godaddy_api_secret",
        "namecheap_api_key",
    }
)


class QueryAgentSettings:
    async def run(self, ctx: JobContext) -> dict:
        return {"settings": masked(await AgentSettingsRepository.get())}


class AgentSettingsSet:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, AgentSettingsSetArgs)
        stored = await AgentSettingsRepository.get()

        for section in ("proxy", "dns", "s3"):
            given = getattr(args, section)
            if given is not None:
                # A secret left blank keeps what is stored: the screen never showed
                # it, so it cannot be expected to send it back to save anything else.
                stored[section] = keeping_secrets(stored.get(section, {}), given)

        await AgentSettingsRepository.save(stored)
        ctx.sdk.config.apply(stored)

        # A server an organization owns installs without infrastructure, because
        # Traefik cannot ask for a certificate for a domain nobody has named yet.
        # Naming it is this. Bringing the stack up on the next restart instead would
        # leave someone staring at a dashboard that says everything is configured and
        # a server that hosts nothing.
        brought_up = await self.bring_up(ctx, stored)
        return {"settings": masked(stored), "infrastructure": brought_up}

    @staticmethod
    async def bring_up(ctx: JobContext, settings: dict) -> str:
        """Applies the new settings to the running stack.

        Skipped without a base domain: there is nothing to serve yet, and configuring
        a proxy for no domain fails in a way that reads as the save having failed.
        """
        if not settings.get("proxy", {}).get("base_domain"):
            return "waiting for a domain"
        await ctx.sdk.bootstrap.configure()
        await ctx.sdk.bootstrap.ensure_running()
        return "running"


def keeping_secrets(stored: dict, given: dict) -> dict:
    merged = dict(given)
    for field in SECRET_FIELDS & given.keys():
        if not given[field]:
            merged[field] = stored.get(field, "")
    return merged


def masked(settings: dict) -> dict:
    """Says whether a secret is set, not what it is."""
    return {
        section: {
            key: ("••••••••" if key in SECRET_FIELDS and value else value)
            for key, value in values.items()
        }
        for section, values in settings.items()
    }
