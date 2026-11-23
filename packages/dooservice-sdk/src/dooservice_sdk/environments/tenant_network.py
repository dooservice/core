"""A network of its own for each environment.

On one shared network every Odoo could open a connection to every other, past the proxy,
and to PostgreSQL itself. Here an environment's Odoo shares a network only with the pooler
and the proxy, which sit on all of them; Docker keeps bridges from talking to each other.

Docker's own address ranges run out at about thirty networks, so these are carved from a
range of our own, the first that overlaps nothing on the machine: a private server may
already use any of them for its office network.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
from pathlib import Path
import socket
import struct
import uuid

from docker.errors import APIError, NotFound

from dooservice_docker import DockerClient
from dooservice_models import (
    PGDOG_CONTAINER_NAME,
    TENANT_NETWORK_LABEL,
    TENANT_NETWORK_POOLS,
    TENANT_NETWORK_PREFIX,
    TENANT_SUBNET_PREFIX,
    TRAEFIK_CONTAINER_NAME,
    Environment,
)

log = logging.getLogger(__name__)

SHARED_MEMBERS = (PGDOG_CONTAINER_NAME, TRAEFIK_CONTAINER_NAME)


class HostRoutes:
    """The ranges this machine already reaches, from the kernel's own table."""

    @staticmethod
    def read(table: Path = Path("/proc/net/route")) -> list[ipaddress.IPv4Network]:
        found = []
        for line in table.read_text().splitlines()[1:]:
            fields = line.split()
            if len(fields) < 8 or int(fields[7], 16) == 0:
                continue
            address = socket.inet_ntoa(struct.pack("<L", int(fields[1], 16)))
            mask = socket.inet_ntoa(struct.pack("<L", int(fields[7], 16)))
            found.append(ipaddress.ip_network(f"{address}/{mask}", strict=False))
        return found


class SubnetPlan:
    @staticmethod
    def free(held: list[str], routes: list[ipaddress.IPv4Network]) -> str:
        """The first small range nothing holds, in the first pool the machine does not use.
        Each Docker network is also a route of the machine, and that one is not somebody else's."""
        taken = [network for text in held if (network := ipaddress.ip_network(text)).version == 4]
        pools = [ipaddress.IPv4Network(text) for text in TENANT_NETWORK_POOLS]
        foreign = [route for route in routes if route not in taken]
        for pool in pools:
            if any(pool.overlaps(route) for route in foreign):
                continue
            if any(pool.overlaps(other) and not other.subnet_of(pool) for other in taken):
                continue
            inside = {other for other in taken if other.subnet_of(pool)}
            for subnet in pool.subnets(new_prefix=TENANT_SUBNET_PREFIX):
                if subnet not in inside:
                    return str(subnet)
        raise RuntimeError("no free address range left for an environment's network")


class TenantNetworks:
    def __init__(self, docker: DockerClient) -> None:
        self.docker = docker
        self.creating = asyncio.Lock()

    @staticmethod
    def name_of(environment: Environment) -> str:
        return f"{TENANT_NETWORK_PREFIX}{environment.id.hex}"

    async def ensure(self, environment: Environment) -> str:
        """Its network, with the pooler and the proxy on it, made if it is not there."""
        name = self.name_of(environment)
        async with self.creating:
            if name not in await self.docker.networks_labelled(TENANT_NETWORK_LABEL):
                subnet = SubnetPlan.free(await self.docker.subnets(), HostRoutes.read())
                await self.docker.create_subnet_network(name, subnet, {TENANT_NETWORK_LABEL: environment.id.hex})
        await self.join_shared(name)
        return name

    async def join_shared(self, name: str) -> None:
        for container in SHARED_MEMBERS:
            if name in await self.docker.networks_of(container):
                continue
            try:
                await self.docker.connect_container(name, container)
            except NotFound:
                log.debug("%s is not on this server yet", container)

    async def names(self) -> list[str]:
        return await self.docker.networks_labelled(TENANT_NETWORK_LABEL)

    async def is_on_its_own(self, environment: Environment, container: str) -> bool:
        return self.name_of(environment) in await self.docker.networks_of(container)

    async def reconcile(self, live: set[uuid.UUID]) -> None:
        """When the agent starts: the pooler and the proxy on every network, and the networks
        of environments that are gone removed once nothing of theirs is left on them."""
        wanted = {f"{TENANT_NETWORK_PREFIX}{environment_id.hex}" for environment_id in live}
        for name in await self.names():
            try:
                if name in wanted:
                    await self.join_shared(name)
                else:
                    await self.forget(name)
            except (APIError, NotFound):
                log.warning("Could not bring the network %s up to date", name, exc_info=True)

    async def forget(self, name: str) -> None:
        members = await self.docker.members_of(name)
        if members - set(SHARED_MEMBERS):
            return
        for container in members:
            await self.docker.disconnect_container(name, container)
        await self.docker.remove_network(name)
