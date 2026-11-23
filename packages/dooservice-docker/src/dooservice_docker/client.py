"""Docker daemon adapter — async wrapper over docker-py."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import contextlib
import os

import docker
from docker.errors import APIError, ImageNotFound, NotFound
from docker.models.containers import Container
from docker.types import IPAMConfig, IPAMPool
from docker.utils import parse_host

from dooservice_models import (
    ContainerInfo,
    ContainerSpec,
    ContainerState,
    ContainerVitals,
    ExecResult,
    ExecStatus,
)

from .constants import EPHEMERAL_CPU_SHARES, SEALED_OPTIONS, UNIX_SCHEME
from .errors import CommandGaveNoResultError, DockerError, DockerSocketUnavailableError, ImagePullFailedError
from .images import ContainerImages
from .payload import ContainerPayload
from .stream import ExecStream, LogStream


class DockerClient(ContainerImages):
    def __init__(self, docker_client: docker.DockerClient | None = None) -> None:
        self.docker = docker_client or docker.from_env()
        self.aliases: Callable[[], dict[str, str]] = dict

    async def ensure_image(self, image: str, reference: str = "") -> None:
        """Make sure an image is here, and is the one pinned, before a container uses it.

        A pinned image is pulled by its name — the dated tag it was built with, which the
        registry never moves — and kept only if it is the digest the platform signed; if it
        is not, the digest is pulled and given the name. Pulled by name, an image goes by
        one name on the server and not by its digest besides. Anything not pinned is pulled
        when it is not here.
        """
        reference = reference or self.aliases().get(image, "")
        if not reference:
            if not await self.image_id(image):
                await self.pull_image(image)
            return
        if await self.carries(image, reference):
            return
        previous = await self.image_id(image)
        with contextlib.suppress(DockerError, APIError):
            await self.pull_image(image)
        if not await self.carries(image, reference):
            await self.pull_image(reference)
            await self.tag_image(reference, image)
        if previous and previous != await self.image_id(image):
            await self.remove_unused(previous)

    async def pull_image(self, image: str) -> None:
        """Downloads an image, and says why when it cannot.

        The progress stream is read rather than ignored: that is where the daemon puts
        the reason —no route to the registry, a name that does not resolve, a tag that
        is not there— before answering, unhelpfully, that the image does not exist.
        """
        await asyncio.to_thread(self.pull_and_report, image)

    def pull_and_report(self, image: str) -> None:
        """By digest when the image names one, `repository@sha256:…`; by tag otherwise."""
        repository, _, tag = image.rpartition(":")
        if "@" in image:
            repository, _, tag = image.partition("@")
        for line in self.docker.api.pull(repository or image, tag=tag or "latest", stream=True, decode=True):
            reason = line.get("error")
            if reason:
                raise ImagePullFailedError(image, str(reason))

    async def create_container(self, spec: ContainerSpec) -> str:
        await self.ensure_image(spec.image)
        kwargs = ContainerPayload.container_spec_to_kwargs(spec)
        container = await asyncio.to_thread(self.docker.containers.create, **kwargs)
        for name in spec.more_networks:
            await self.connect_container(name, container.attrs["Id"])
        return container.attrs["Id"]

    async def start_container(self, container_id: str) -> None:
        container = await self.fetch_container(container_id)
        await asyncio.to_thread(container.start)

    async def stop_container(self, container_id: str, timeout: int = 10) -> None:
        """Idempotent: returns silently if the container does not exist."""
        try:
            container = await self.fetch_container(container_id)
        except NotFound:
            return
        await asyncio.to_thread(container.stop, timeout=timeout)

    async def restart_container(self, container_id: str, timeout: int = 10) -> None:
        container = await self.fetch_container(container_id)
        await asyncio.to_thread(container.restart, timeout=timeout)

    async def remove_container(self, container_id: str, force: bool = False, volumes: bool = True) -> None:
        """Idempotent: returns silently if the container does not exist.

        `volumes` sweeps the anonymous volumes that came with it — right when the
        environment is going away, wrong when the container is being replaced by
        another one that will mount the same data.
        """
        try:
            container = await self.fetch_container(container_id)
        except NotFound:
            return
        await asyncio.to_thread(container.remove, force=force, v=volumes)

    async def container_present(self, container_id: str) -> bool:
        """Whether the daemon knows this container, by id or by name."""
        try:
            await self.fetch_container(container_id)
        except NotFound:
            return False
        return True

    async def container_running(self, container_id: str) -> bool:
        """Whether this container exists and runs, which is what a command run inside it needs."""
        try:
            container = await self.fetch_container(container_id)
        except NotFound:
            return False
        return container.status == ContainerState.RUNNING

    async def mounts_of(self, container_id: str) -> set[str]:
        """Where this container has things mounted, as paths inside it.

        Empty when there is no such container. It answers one question: whether a
        container that is already running was built with the mounts today's code
        expects — a directory that appears later under a mount that was never made is
        a directory the program inside will never see.
        """
        try:
            container = await self.fetch_container(container_id)
        except NotFound:
            return set()
        described = await asyncio.to_thread(lambda: container.attrs)
        return {mount.get("Destination", "") for mount in described.get("Mounts", [])}

    async def remove_volume(self, name: str) -> None:
        """Idempotent: returns silently if the volume does not exist."""
        try:
            volume = await asyncio.to_thread(self.docker.volumes.get, name)
            await asyncio.to_thread(volume.remove, force=True)
        except NotFound:
            pass

    async def run_command(
        self, container_id: str, command: list[str], environment: dict[str, str] | None = None
    ) -> ExecResult:
        """`environment` reaches the process only: it is not in the container's own settings."""
        container = await self.fetch_container(container_id)
        result = await asyncio.to_thread(container.exec_run, command, environment=environment)
        if result.exit_code is None or not isinstance(result.output, bytes):
            raise CommandGaveNoResultError(container_id, command)
        return ExecResult(exit_code=result.exit_code, output=result.output.decode("utf-8", errors="replace"))

    async def run_ephemeral(
        self,
        image: str,
        command: list[str],
        *,
        env: dict[str, str] | None = None,
        network: str | None = None,
        volumes: dict[str, str] | None = None,
    ) -> ExecResult:
        """Spawn a one-shot container, wait for it, return exit + logs, remove it.

        Dumps, restores and builds run this way, beside instances serving people: they get
        a quarter of an instance's weight of CPU, which only matters when CPU is short."""
        return await self.one_shot(image, command, env, volumes, {"network": network})

    async def run_sealed(
        self, image: str, command: list[str], *, env: dict[str, str], volumes: dict[str, str]
    ) -> ExecResult:
        """The same for content nobody vouches for: it reaches nothing outside itself."""
        return await self.one_shot(image, command, env, volumes, SEALED_OPTIONS)

    async def one_shot(
        self, image: str, command: list[str], env: dict[str, str] | None, volumes: dict[str, str] | None, options: dict
    ) -> ExecResult:
        await self.ensure_image(image)
        volume_bindings = ContainerPayload.volumes_to_payload(volumes or {})
        container = await asyncio.to_thread(
            self.docker.containers.run,
            image,
            command=command,
            environment=env or {},
            volumes=volume_bindings or None,
            detach=True,
            cpu_shares=EPHEMERAL_CPU_SHARES,
            **options,
        )
        try:
            wait_result = await asyncio.to_thread(container.wait)
            logs = await asyncio.to_thread(container.logs)
            return ExecResult(
                exit_code=wait_result.get("StatusCode", -1),
                output=logs.decode("utf-8", errors="replace"),
            )
        finally:
            await asyncio.to_thread(container.remove, force=True, v=True)

    async def create_exec(
        self, container_id: str, command: list[str], environment: dict[str, str], tty: bool = True
    ) -> str:
        """Prepare an interactive process. Nothing runs until it is opened.

        A terminal is what a person needs and what a protocol cannot use: with `tty`
        Docker merges the two output streams and rewrites what passes through them, so a
        process answering in lines of JSON asks for `tty=False` and gets them framed and
        apart from whatever it wrote to stderr.
        """
        created = await asyncio.to_thread(
            self.docker.api.exec_create,
            container_id,
            command,
            stdin=True,
            tty=tty,
            environment=environment,
        )
        return created["Id"]

    async def open_exec_stream(self, exec_id: str, tty: bool = True) -> ExecStream:
        return await ExecStream.start(self.socket_path(), self.docker.api.api_version, exec_id, tty)

    async def resize_exec(self, exec_id: str, cols: int, rows: int) -> None:
        """Only valid once the exec has started: before that there is no terminal to size."""
        await asyncio.to_thread(self.docker.api.exec_resize, exec_id, height=rows, width=cols)

    async def inspect_exec(self, exec_id: str) -> ExecStatus:
        state = await asyncio.to_thread(self.docker.api.exec_inspect, exec_id)
        return ExecStatus(running=bool(state.get("Running")), exit_code=state.get("ExitCode"))

    @staticmethod
    def socket_path() -> str:
        """The daemon's unix socket, from the same `DOCKER_HOST` docker-py connects with."""
        host = str(parse_host(os.environ.get("DOCKER_HOST", ""), False))
        if not host.startswith(UNIX_SCHEME):
            raise DockerSocketUnavailableError(host)
        return host.removeprefix(UNIX_SCHEME)

    async def open_log_stream(self, container_id: str, tail: int, follow: bool) -> LogStream:
        return await LogStream.open(self.socket_path(), self.docker.api.api_version, container_id, tail, follow)

    async def image_present(self, image: str) -> bool:
        try:
            await asyncio.to_thread(self.docker.images.get, image)
        except ImageNotFound:
            return False
        return True

    async def create_network(self, name: str, labels: dict[str, str]) -> None:
        """A bridge of its own. Not internal: whatever joins it can still reach the internet."""
        await asyncio.to_thread(self.docker.networks.create, name=name, driver="bridge", labels=labels)

    async def run_hardened(
        self,
        image: str,
        name: str,
        *,
        user: str,
        environment: dict[str, str],
        volumes: dict[str, dict[str, str]],
        network: str,
        labels: dict[str, str],
        tmpfs: dict[str, str],
        mem_limit: str,
        nano_cpus: int,
        pids_limit: int,
        working_dir: str,
        command: list[str] | None = None,
    ) -> str:
        """A long-lived container with nothing a process inside could escalate with.

        No capabilities, no new privileges, a read-only root with its writable places in
        memory, and limits on memory, CPU and processes — so the worst a runaway or hostile
        process can do is to its own container.
        """
        await self.ensure_image(image)
        container = await asyncio.to_thread(
            self.docker.containers.run,
            image,
            command=command,
            name=name,
            detach=True,
            user=user,
            environment=environment,
            volumes=volumes,
            network=network,
            labels=labels,
            tmpfs=tmpfs,
            mem_limit=mem_limit,
            memswap_limit=mem_limit,
            nano_cpus=nano_cpus,
            pids_limit=pids_limit,
            working_dir=working_dir,
            read_only=True,
            cap_drop=["ALL"],
            security_opt=["no-new-privileges"],
            privileged=False,
            init=False,
        )
        return container.attrs["Id"]

    async def find_containers(self, label: str) -> list[tuple[str, dict[str, str]]]:
        """Every container carrying a label, running or not, with all its labels."""
        found = await asyncio.to_thread(self.docker.containers.list, all=True, filters={"label": label})
        return [(container.attrs["Id"], dict(container.labels)) for container in found]

    async def logs_since(self, container_id: str, since: int, until: int) -> str:
        """What the container wrote to its standard output between those two Unix times."""
        container = await self.fetch_container(container_id)
        output = await asyncio.to_thread(container.logs, stdout=True, stderr=False, since=since, until=until)
        return output.decode("utf-8", errors="replace")

    async def read_logs(self, container_id: str, tail: int = 100) -> str:
        container = await self.fetch_container(container_id)
        output = await asyncio.to_thread(container.logs, tail=tail)
        return output.decode("utf-8", errors="replace")

    async def fetch_container(self, container_id: str) -> Container:
        return await asyncio.to_thread(self.docker.containers.get, container_id)

    async def inspect_container(self, container_id: str) -> ContainerInfo:
        container = await self.fetch_container(container_id)
        return ContainerInfo(
            id=container.attrs["Id"],
            name=container.attrs["Name"].lstrip("/"),
            image=container.image.tags[0] if container.image and container.image.tags else "",
            state=ContainerState(container.status),
            status=container.status,
        )

    async def vitals_of(self, container_id: str) -> ContainerVitals | None:
        """None when there is no such container."""
        try:
            container = await self.fetch_container(container_id)
        except NotFound:
            return None
        attrs = container.attrs
        state = attrs.get("State") or {}
        return ContainerVitals(
            id=attrs.get("Id", ""),
            status=state.get("Status", ""),
            health=(state.get("Health") or {}).get("Status", ""),
            restart_count=int(attrs.get("RestartCount") or 0),
            oom_killed=bool(state.get("OOMKilled")),
            memory_limit_bytes=int((attrs.get("HostConfig") or {}).get("Memory") or 0),
        )

    async def ensure_network(self, name: str) -> None:
        existing = await asyncio.to_thread(self.docker.networks.list, names=[name])
        if not existing:
            await asyncio.to_thread(self.docker.networks.create, name=name)

    async def ensure_internal_network(self, name: str) -> None:
        """A bridge with no way out: only what is joined to it can talk over it."""
        existing = await asyncio.to_thread(self.docker.networks.list, names=[name])
        if not existing:
            await asyncio.to_thread(self.docker.networks.create, name=name, driver="bridge", internal=True)

    async def create_subnet_network(self, name: str, subnet: str, labels: dict[str, str]) -> None:
        """A bridge on the addresses given, where Docker's own ranges would run out."""
        ipam = IPAMConfig(pool_configs=[IPAMPool(subnet=subnet)])
        await asyncio.to_thread(self.docker.networks.create, name=name, driver="bridge", ipam=ipam, labels=labels)

    async def networks_labelled(self, label: str) -> list[str]:
        found = await asyncio.to_thread(self.docker.networks.list, filters={"label": label})
        return [network.name for network in found if network.name]

    async def subnets(self) -> list[str]:
        """Every range a Docker network holds on this machine."""
        found = await asyncio.to_thread(self.docker.networks.list)
        return [
            entry["Subnet"]
            for network in found
            for entry in (network.attrs.get("IPAM") or {}).get("Config") or []
            if entry.get("Subnet")
        ]

    async def networks_of(self, container_id: str) -> set[str]:
        """The networks a container is on; none when there is no such container."""
        try:
            container = await asyncio.to_thread(self.docker.containers.get, container_id)
        except NotFound:
            return set()
        return set((container.attrs.get("NetworkSettings") or {}).get("Networks") or {})

    async def members_of(self, network_name: str) -> set[str]:
        network = await asyncio.to_thread(self.docker.networks.get, network_name)
        await asyncio.to_thread(network.reload)
        return {entry["Name"] for entry in (network.attrs.get("Containers") or {}).values()}

    async def remove_network(self, name: str) -> None:
        try:
            network = await asyncio.to_thread(self.docker.networks.get, name)
        except NotFound:
            return
        await asyncio.to_thread(network.remove)

    async def connect_container(self, network_name: str, container_id: str) -> None:
        network = await asyncio.to_thread(self.docker.networks.get, network_name)
        await asyncio.to_thread(network.connect, container_id)

    async def disconnect_container(self, network_name: str, container_id: str) -> None:
        network = await asyncio.to_thread(self.docker.networks.get, network_name)
        await asyncio.to_thread(network.disconnect, container_id)

    def close(self) -> None:
        self.docker.close()
