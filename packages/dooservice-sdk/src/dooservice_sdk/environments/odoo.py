"""Odoo container spec builder."""

from __future__ import annotations

import os
from pathlib import Path
import shlex

from dooservice_models import (
    CONTAINER_LOG_OPTIONS,
    LABEL_ENVIRONMENT_ID,
    LABEL_MANAGED,
    LABEL_PROJECT_ID,
    LABEL_TYPE,
    ODOO_ADDONS_MOUNT,
    ODOO_CPU_SHARES_PER_WORKER,
    ODOO_CPUS_PER_WORKER,
    ODOO_DATA_DIR,
    ODOO_DATA_VOLUME_PREFIX,
    ODOO_DEVELOPMENT_MB,
    ODOO_IMAGE,
    ODOO_PIDS_LIMIT,
    ODOO_PROCESS_HARD_MB,
    ODOO_PROCESS_SOFT_MB,
    ODOO_SHARED_MB,
    ContainerSpec,
    Environment,
    Healthcheck,
    RestartPolicy,
)

from ..proxy.labels import OdooRoutingLabels
from .admin_password import AdminPassword
from .constants import ODOO_BUILTIN_ADDONS, ODOO_CONFIG_FILE, ODOO_CONFIG_MOUNT
from .tenant_network import TenantNetworks


class OdooResourceLimits:
    """Docker resource limits for an Odoo container based on worker count.

    Zero workers is a development environment: Odoo runs as one threaded process.
    Production runs with at least one.

    Memory: every Odoo process (the workers and the cron) at the size Odoo recycles it at,
            one of them at the size Odoo kills a request at, and the master and the
            websocket process. Odoo's own limits act first; the container's is the last
            resort, so the kernel never kills the master of a busy instance.
    Swap:   disabled (memswap = mem_limit) — prevents latency spikes from swap.
    CPU:    a weight via cpu_shares, and a ceiling of two cores a worker, never above the
            server's own: one instance in a loop cannot take every core.
    """

    @staticmethod
    def megabytes(workers: int) -> int:
        """What the orchestrator reserves on the server for this container, to the megabyte."""
        if workers <= 0:
            return ODOO_DEVELOPMENT_MB
        processes = workers + 1
        return processes * ODOO_PROCESS_SOFT_MB + (ODOO_PROCESS_HARD_MB - ODOO_PROCESS_SOFT_MB) + ODOO_SHARED_MB

    @staticmethod
    def cpus(workers: int) -> float:
        return min(max(1, workers) * ODOO_CPUS_PER_WORKER, float(os.cpu_count() or 1))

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


class OdooContainer:
    """An Odoo environment's container and the commands it runs."""

    @staticmethod
    def data_volume(environment: Environment) -> str:
        return f"{ODOO_DATA_VOLUME_PREFIX}{environment.id.hex}"

    @staticmethod
    def container_name(environment: Environment) -> str:
        """What this environment's container is called.

        Derived from the environment and stored nowhere: the id Docker gives it changes every
        time the container is rebuilt, and a row left holding the old one still finds it by
        name.
        """
        return f"odoo_{environment.id.hex}"

    @staticmethod
    def build_spec(
        environment: Environment,
        *,
        tls_enabled: bool = False,
        certificates_from_file: bool = False,
        addons_dir: Path | None = None,
        config_dir: Path | None = None,
        image: str = "",
        failure_page: bool = False,
        network: str = "",
    ) -> ContainerSpec:
        labels = {
            LABEL_MANAGED: "true",
            LABEL_PROJECT_ID: str(environment.project_id),
            LABEL_ENVIRONMENT_ID: str(environment.id),
            LABEL_TYPE: "odoo",
        }
        proxy_network = network or TenantNetworks.name_of(environment)
        labels.update(
            OdooRoutingLabels(
                environment,
                proxy_network,
                tls_enabled=tls_enabled,
                certificates_from_file=certificates_from_file,
                failure_page=failure_page,
            ).build()
        )

        volumes: dict[str, str] = {OdooContainer.data_volume(environment): ODOO_DATA_DIR}
        if addons_dir is not None:
            volumes[str(addons_dir)] = ODOO_ADDONS_MOUNT
        if config_dir is not None:
            volumes[str(config_dir)] = ODOO_CONFIG_MOUNT

        total_workers = environment.config.base_workers + environment.config.extra_workers
        limits = OdooResourceLimits
        return ContainerSpec(
            image=image or f"{ODOO_IMAGE}:{environment.odoo_version}",
            name=OdooContainer.container_name(environment),
            env={
                "TZ": environment.config.timezone,
                # Odoo closes its idle connections when this is reached and hands them back to
                # the pooler: at ten minutes, a quiet environment held its place all morning.
                "ODOO_DB_MAX_IDLE_TIMEOUT": "300",
            },
            command=OdooContainer.build_cmd(),
            labels=labels,
            volumes=volumes,
            network=proxy_network,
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
            cpus=limits.cpus(total_workers),
            log_options=dict(CONTAINER_LOG_OPTIONS),
            confined=True,
            pids_limit=ODOO_PIDS_LIMIT,
        )

    @staticmethod
    def build_cmd() -> list[str]:
        return ["odoo", "-c", ODOO_CONFIG_FILE]

    @staticmethod
    def where_the_database_is(environment: Environment) -> list[str]:
        """Where everything run for an environment reaches its database.

        Through the same door the environment itself uses: the pooler. Dumping and restoring
        went straight to PostgreSQL with the host written by hand, and on a server whose
        `max_connections` is deliberately low because the pooler shares them out, that means
        asking for a raw connection the pooler already holds. A deployment's safety backup
        died with "remaining connection slots are reserved for roles with the SUPERUSER
        attribute", which is what PostgreSQL says when it runs out.
        """
        config = environment.config
        return [f"--db_host={config.pg_db_host}", f"--db_port={config.pg_db_port}"]

    @staticmethod
    def build_dump_cmd(environment: Environment, container_path: str, *, with_filestore: bool = True) -> list[str]:
        config = environment.config
        cmd = [
            "odoo",
            "db",
            *OdooContainer.where_the_database_is(environment),
            f"--db_user={config.pg_db_user}",
            f"--db_password={config.pg_db_password}",
            f"--data-dir={ODOO_DATA_DIR}",
            "dump",
            config.pg_db_name,
            container_path,
            "--format",
            "zip",
        ]
        if not with_filestore:
            cmd.append("--no-filestore")
        return cmd

    @staticmethod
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
            cmd.append(OdooContainer.build_addons_path_option(addons_paths))
        cmd += [
            "db",
            *OdooContainer.where_the_database_is(environment),
            f"--db_user={config.pg_db_user}",
            f"--db_password={config.pg_db_password}",
            f"--data-dir={ODOO_DATA_DIR}",
            "load",
            "--force",
        ]
        if neutralize:
            cmd.append("--neutralize")
        cmd += [config.pg_db_name, container_path]
        return cmd

    @staticmethod
    def keeping_the_filestore(environment: Environment, load_command: list[str]) -> list[str]:
        """A load that leaves the environment's filestore where it was.

        `load --force` deletes the filestore along with the database; a dump made without
        one has nothing to put back. The filestore is moved aside first and returned after
        the load, whether the load worked or not.
        """
        filestore = f"{ODOO_DATA_DIR}/filestore/{environment.config.pg_db_name}"
        kept = f"{filestore}.kept"
        script = (
            f"set -u; fs={shlex.quote(filestore)}; kept={shlex.quote(kept)}; "
            'if [ -d "$fs" ]; then rm -rf "$kept"; mv "$fs" "$kept"; fi; '
            f"{shlex.join(load_command)}; status=$?; "
            'if [ -d "$kept" ]; then rm -rf "$fs"; mv "$kept" "$fs"; fi; '
            "exit $status"
        )
        return ["sh", "-c", script]

    @staticmethod
    def build_addons_path_option(addons_paths: list[str]) -> str:
        return f"--addons-path={','.join([ODOO_BUILTIN_ADDONS, *addons_paths])}"

    @staticmethod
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
            cmd.append(OdooContainer.build_addons_path_option(addons_paths))
        cmd += [
            "neutralize",
            "-c",
            ODOO_CONFIG_FILE,
            "-d",
            environment.config.pg_db_name,
        ]
        return cmd

    @staticmethod
    def build_connected_neutralize_cmd(environment: Environment, addons_paths: list[str]) -> list[str]:
        """Neutralize a database told where it is, for one that has no `odoo.conf` yet:
        a clone neutralizes the built-in modules as soon as its data is in."""
        config = environment.config
        cmd = ["odoo"]
        if addons_paths:
            cmd.append(OdooContainer.build_addons_path_option(addons_paths))
        cmd += [
            "neutralize",
            *OdooContainer.where_the_database_is(environment),
            f"--db_user={config.pg_db_user}",
            f"--db_password={config.pg_db_password}",
            "-d",
            config.pg_db_name,
        ]
        return cmd

    @staticmethod
    def build_db_init_command(environment: Environment) -> list[str]:
        config = environment.config
        return [
            "odoo",
            "db",
            *OdooContainer.where_the_database_is(environment),
            f"--db_user={config.pg_db_user}",
            f"--db_password={config.pg_db_password}",
            "init",
            config.pg_db_name,
            f"--username={config.admin_email or 'admin'}",
            f"--password={AdminPassword.given_or_random(config.admin_password)}",
            f"--language={config.language}",
        ]
