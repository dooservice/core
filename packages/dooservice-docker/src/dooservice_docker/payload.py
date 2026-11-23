"""Translate domain specs to docker-py payloads, and back."""

from __future__ import annotations

from dooservice_models import (
    ContainerSpec,
    Healthcheck,
)

from .constants import CONFINED_OPTIONS, NANO_CPUS_PER_CORE, NANOSECONDS_PER_SECOND, READ_ONLY


class ContainerPayload:
    """A container spec, as the Docker API wants it."""

    @staticmethod
    def healthcheck_to_payload(healthcheck: Healthcheck) -> dict:
        return {
            "test": healthcheck.test,
            "interval": healthcheck.interval_seconds * NANOSECONDS_PER_SECOND,
            "timeout": healthcheck.timeout_seconds * NANOSECONDS_PER_SECOND,
            "retries": healthcheck.retries,
            "start_period": healthcheck.start_period_seconds * NANOSECONDS_PER_SECOND,
        }

    @staticmethod
    def ports_to_payload(ports: dict[int, int], udp_ports: dict[int, int] | None = None) -> dict[str, int]:
        published = {f"{container_port}/tcp": host_port for container_port, host_port in ports.items()}
        return published | {
            f"{container_port}/udp": host_port for container_port, host_port in (udp_ports or {}).items()
        }

    @staticmethod
    def volumes_to_payload(volumes: dict[str, str]) -> dict[str, dict[str, str]]:
        """Host path to container path, read-write unless the container path ends in `:ro`."""
        return {
            host_path: {
                "bind": container_path.removesuffix(READ_ONLY),
                "mode": "ro" if container_path.endswith(READ_ONLY) else "rw",
            }
            for host_path, container_path in volumes.items()
        }

    @staticmethod
    def container_spec_to_kwargs(spec: ContainerSpec) -> dict:
        kwargs: dict = {
            "image": spec.image,
            "name": spec.name,
            "environment": spec.env,
            "ports": ContainerPayload.ports_to_payload(spec.ports, spec.udp_ports),
            "volumes": ContainerPayload.volumes_to_payload(spec.volumes),
            "labels": spec.labels,
            "restart_policy": {"Name": spec.restart_policy.value},
            "detach": True,
        }
        if spec.network:
            kwargs["network"] = spec.network
        if spec.command:
            kwargs["command"] = spec.command
        if spec.entrypoint:
            kwargs["entrypoint"] = spec.entrypoint
        if spec.working_dir:
            kwargs["working_dir"] = spec.working_dir
        if spec.healthcheck:
            kwargs["healthcheck"] = ContainerPayload.healthcheck_to_payload(spec.healthcheck)
        if spec.mem_limit:
            kwargs["mem_limit"] = spec.mem_limit
        if spec.memswap_limit:
            kwargs["memswap_limit"] = spec.memswap_limit
        if spec.cpu_shares:
            kwargs["cpu_shares"] = spec.cpu_shares
        if spec.cpus:
            kwargs["nano_cpus"] = int(spec.cpus * NANO_CPUS_PER_CORE)
        if spec.shm_size:
            kwargs["shm_size"] = spec.shm_size
        if spec.oom_score_adj is not None:
            kwargs["oom_score_adj"] = spec.oom_score_adj
        if spec.log_options:
            kwargs["log_config"] = {"type": "json-file", "config": dict(spec.log_options)}
        if spec.confined:
            kwargs |= CONFINED_OPTIONS
        if spec.pids_limit:
            kwargs["pids_limit"] = spec.pids_limit
        return kwargs
