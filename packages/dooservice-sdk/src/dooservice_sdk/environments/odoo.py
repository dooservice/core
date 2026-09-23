"""Odoo container spec builder."""

from __future__ import annotations

import math
from pathlib import Path

from dooservice_models import (
    DOOSERVICE_NETWORK_NAME,
    LABEL_ENVIRONMENT_ID,
    LABEL_MANAGED,
    LABEL_PROJECT_ID,
    LABEL_TYPE,
    ODOO_ADDONS_MOUNT,
    ODOO_CPU_SHARES_PER_WORKER,
    ODOO_DATA_DIR,
    ODOO_EXTRA_ADDONS_MOUNT,
    ODOO_IMAGE,
    ODOO_MEMORY_SAFETY,
    ODOO_WORKER_BASE_MB,
    ODOO_WORKER_SIZE_MB,
    ContainerSpec,
    Environment,
    Healthcheck,
    RestartPolicy,
)

from ..proxy.labels import OdooRoutingLabels
from .odoo_conf import ODOO_BUILTIN_ADDONS

ODOO_CONFIG_DIR  = "/etc/odoo"
ODOO_CONFIG_FILE = f"{ODOO_CONFIG_DIR}/odoo.conf"


class OdooResourceLimits:
    """Docker resource limits for an Odoo container based on worker count.

    Zero workers is a development environment: Odoo runs as one threaded process.
    Production runs with at least one.

    Memory: hard cap — container is killed if it exceeds the limit. In megabytes, not
            rounded up to a whole gigabyte: on a small server that rounding is the
            difference between an environment fitting and not.
    Swap:   disabled (memswap = mem_limit) — prevents latency spikes from swap.
    CPU:    soft weight via cpu_shares — no hard cap, ensures fair scheduling
            across all instances on the VPS without blocking idle CPU capacity.
    """

    @staticmethod
    def megabytes(workers: int) -> int:
        """What the orchestrator reserves on the server for this container, to the megabyte."""
        return math.ceil((ODOO_WORKER_BASE_MB + max(0, workers) * ODOO_WORKER_SIZE_MB) * ODOO_MEMORY_SAFETY)

    @staticmethod
    def memory(workers: int) -> str:
        return f"{OdooResourceLimits.megabytes(workers)}m"

    @staticmethod
    def memswap(workers: int) -> str:
        return OdooResourceLimits.memory(workers)

    @staticmethod
    def cpu_shares(workers: int) -> int:
        """At least one worker's weight: Docker reads zero as its default, which is more
        than a single-worker production instance gets."""
        return max(1, workers) * ODOO_CPU_SHARES_PER_WORKER


def container_name(environment: Environment) -> str:
    """Cómo se llama el contenedor de este entorno.

    Derivado del entorno y no guardado en ninguna parte: el identificador que Docker le
    da cambia cada vez que se rehace el contenedor, y una fila que se quedó con el
    anterior sigue encontrándolo por el nombre.
    """
    return f"odoo_{environment.id.hex}"


def build_spec(
    environment: Environment,
    *,
    tls_enabled: bool = False,
    certificates_from_file: bool = False,
    addons_dir: Path | None = None,
    extra_addons_dir: Path | None = None,
    config_dir: Path | None = None,
) -> ContainerSpec:
    labels = {
        LABEL_MANAGED: "true",
        LABEL_PROJECT_ID: str(environment.project_id),
        LABEL_ENVIRONMENT_ID: str(environment.id),
        LABEL_TYPE: "odoo",
    }
    proxy_network = environment.config.proxy_network_name or DOOSERVICE_NETWORK_NAME
    labels.update(OdooRoutingLabels(
        environment, proxy_network, tls_enabled=tls_enabled, certificates_from_file=certificates_from_file,
    ).build())

    volumes: dict[str, str] = {f"odoo_data_{environment.id.hex}": ODOO_DATA_DIR}
    if addons_dir is not None:
        volumes[str(addons_dir)] = ODOO_ADDONS_MOUNT
    if extra_addons_dir is not None:
        volumes[str(extra_addons_dir)] = ODOO_EXTRA_ADDONS_MOUNT
    if config_dir is not None:
        volumes[str(config_dir)] = ODOO_CONFIG_DIR

    total_workers = environment.config.base_workers + environment.config.extra_workers
    limits = OdooResourceLimits
    return ContainerSpec(
        image=f"{ODOO_IMAGE}:{environment.odoo_version}",
        name=container_name(environment),
        env={
            "TZ": environment.config.timezone,
            # Odoo cierra sus conexiones ociosas al cumplir esto y las devuelve al pooler:
            # con diez minutos, un entorno poco usado retenía su sitio media mañana.
            "ODOO_DB_MAX_IDLE_TIMEOUT": "300",
        },
        command=build_cmd(),
        labels=labels,
        volumes=volumes,
        network=DOOSERVICE_NETWORK_NAME,
        healthcheck=Healthcheck(
            test=["CMD-SHELL", "curl -f http://$(hostname):8069/web/health"],
            interval_seconds=10,
            timeout_seconds=5,
            retries=5,
            start_period_seconds=30,
        ),
        restart_policy=RestartPolicy.UNLESS_STOPPED,
        mem_limit=limits.memory(total_workers),
        memswap_limit=limits.memswap(total_workers),
        cpu_shares=limits.cpu_shares(total_workers),
    )


def build_cmd() -> list[str]:
    return ["odoo", "-c", ODOO_CONFIG_FILE]


def where_the_database_is(environment: Environment) -> list[str]:
    """Por dónde habla con la base todo lo que se ejecuta para un entorno.

    Por donde habla el propio entorno: el pooler. El volcado y la restauración iban
    directos al PostgreSQL con el nombre escrito a mano, y eso, en un servidor cuyo
    `max_connections` está bajo a propósito porque el pooler reparte, significa pedir una
    conexión cruda que el pooler ya tiene tomada. La copia previa de un despliegue moría
    con "remaining connection slots are reserved for roles with the SUPERUSER attribute",
    que es lo que dice PostgreSQL cuando se le acaban.
    """
    config = environment.config
    return [f"--db_host={config.pg_db_host}", f"--db_port={config.pg_db_port}"]


def build_dump_cmd(environment: Environment, container_path: str, *, with_filestore: bool = True) -> list[str]:
    config = environment.config
    cmd = [
        "odoo", "db",
        *where_the_database_is(environment),
        f"--db_user={config.pg_db_user}",
        f"--db_password={config.pg_db_password}",
        f"--data-dir={ODOO_DATA_DIR}",
        "dump", config.pg_db_name, container_path,
        "--format", "zip",
    ]
    if not with_filestore:
        cmd.append("--no-filestore")
    return cmd


def build_load_cmd(
    environment: Environment,
    container_path: str,
    *,
    neutralize: bool = False,
    addons_paths: list[str] | None = None,
) -> list[str]:
    """Load a dump, optionally neutralizing it on the way in.

    `--addons-path` is a global option and has to sit before the `db` subcommand: the
    subcommand's own parser rejects it as an unrecognized argument. Without it the
    restore neutralizes only the built-in modules, because this command never reads an
    `odoo.conf` and so has no other way to learn where the custom addons are.
    """
    config = environment.config
    cmd = ["odoo"]
    if neutralize and addons_paths:
        cmd.append(build_addons_path_option(addons_paths))
    cmd += [
        "db",
        *where_the_database_is(environment),
        f"--db_user={config.pg_db_user}",
        f"--db_password={config.pg_db_password}",
        f"--data-dir={ODOO_DATA_DIR}",
        "load", "--force",
    ]
    if neutralize:
        cmd.append("--neutralize")
    cmd += [config.pg_db_name, container_path]
    return cmd


def build_addons_path_option(addons_paths: list[str]) -> str:
    return f"--addons-path={','.join([ODOO_BUILTIN_ADDONS, *addons_paths])}"


def build_db_neutralize_cmd(environment: Environment, addons_paths: list[str] | None = None) -> list[str]:
    """Neutralize a database, telling Odoo where every module lives.

    Odoo applies a module's `neutralize.sql` only if it can find that module on disk,
    and it drops any entry of `addons_path` that is not a real directory without
    failing. Relying on the mounted `odoo.conf` alone was therefore silent: it named
    the custom addons, the ephemeral container did not mount them, and neutralization
    covered the built-in modules only.
    """
    cmd = ["odoo"]
    if addons_paths:
        cmd.append(build_addons_path_option(addons_paths))
    cmd += [
        "neutralize",
        "-c", ODOO_CONFIG_FILE,
        "-d", environment.config.pg_db_name,
    ]
    return cmd


def build_db_init_command(environment: Environment) -> list[str]:
    config = environment.config
    return [
        "odoo", "db",
        *where_the_database_is(environment),
        f"--db_user={config.pg_db_user}",
        f"--db_password={config.pg_db_password}",
        "init", config.pg_db_name,
        f"--username={config.admin_email or 'admin'}",
        f"--password={config.admin_password or 'admin'}",
        f"--language={config.language}",
    ]
