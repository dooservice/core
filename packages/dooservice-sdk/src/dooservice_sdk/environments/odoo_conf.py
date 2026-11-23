"""Generate and update odoo.conf — the single source of truth for Odoo runtime.

`http_interface` is written out rather than left to Odoo: 20.0 changed its default from
`0.0.0.0` to `127.0.0.1`, so an environment that did not say it served only itself and the
proxy in front of it got a connection refused. Written for every version — in 18 and 19 it
is what they default to anyway, and it silences their deprecation warning.

There is no `dbfilter`, on purpose. One environment is one database, and `db_name` alone
already makes Odoo serve only that one. With a filter beside it, Odoo lists the server's
databases — a connection to `postgres` — on every request that comes without a session:
bots, `/`, static files, the health check. The pooler gives each environment three of
those, and an Odoo running without workers waits for the fourth with every request behind
it, frozen fifteen seconds at a time. Only with `db_name` and no filter does Odoo skip the
listing.
"""

from __future__ import annotations

import configparser
from io import StringIO
from pathlib import Path

from dooservice_models import ODOO_DATA_DIR, ODOO_GEVENT_PORT, ODOO_VIRTUAL_HARD_MB, ODOO_VIRTUAL_SOFT_MB, Environment

from .conf_file import ConfFile
from .constants import (
    CONNECT_KEY_FILE,
    CONNECT_KEY_OPTION,
    CONNECT_SERVER_WIDE,
    CONNECTIONS_PER_PROCESS,
    CONNECTIONS_PER_WORKER,
    ENVIRONMENT_OPTION,
    GEVENT_CONNECTIONS,
    KEPT_OPTIONS,
    LIMIT_REQUEST,
    MASTER_OPTION,
    MEGABYTE,
    ODOO_BUILTIN_ADDONS,
    PLATFORM_ADDONS,
    RESERVED_FOR_MAINTENANCE,
    SERVER_WIDE_OPTION,
)
from .master_password import MasterPassword


class OdooConf:
    """An environment's odoo.conf, written and read back."""

    @staticmethod
    def render(
        env: Environment, addons_paths: list[str], pool_size: int = 0, kept: dict[str, str] | None = None
    ) -> str:
        cfg = configparser.ConfigParser(interpolation=None)
        options: dict[str, str] = {
            "db_host": env.config.pg_db_host,
            "db_port": str(env.config.pg_db_port),
            "db_user": env.config.pg_db_user,
            "db_password": env.config.pg_db_password,
            "db_name": env.config.pg_db_name,
            "list_db": "False",
            "addons_path": ",".join([ODOO_BUILTIN_ADDONS, *addons_paths, PLATFORM_ADDONS]),
            "limit_time_cpu": "600",
            "limit_time_real": "600",
            # Written even when it is Odoo's own default: without the line there are two, and
            # each one holds its `LISTEN cron_trigger` for as long as the container lives.
            "max_cron_threads": "1",
            "limit_time_worker_cron": "1800",
            "http_interface": "0.0.0.0",
            "proxy_mode": "True",
            "unaccent": "True",
            "data_dir": ODOO_DATA_DIR,
            MASTER_OPTION: MasterPassword.sealed(),
            ENVIRONMENT_OPTION: str(env.id),
        }
        total_workers = env.config.base_workers + env.config.extra_workers
        options["db_maxconn"] = str(OdooConf.how_many_connections(total_workers, pool_size))
        if total_workers >= 1:
            options["workers"] = str(total_workers)
            options["limit_memory_soft"] = str(ODOO_VIRTUAL_SOFT_MB * MEGABYTE)
            options["limit_memory_hard"] = str(ODOO_VIRTUAL_HARD_MB * MEGABYTE)
            options["limit_request"] = str(LIMIT_REQUEST)
            options["gevent_port"] = str(ODOO_GEVENT_PORT)
            # There is one websocket process, it serves with gevent and it holds the bus's
            # listen: it needs no extra connections per HTTP worker standing beside it.
            options["db_maxconn_gevent"] = str(GEVENT_CONNECTIONS)
            options["websocket_keep_alive_timeout"] = "3600"
            options["websocket_rate_limit_burst"] = "10"
            options["websocket_rate_limit_delay"] = "0.2"
        options |= kept or {}
        cfg["options"] = options
        out = StringIO()
        cfg.write(out)
        return out.getvalue()

    @staticmethod
    def how_many_connections(workers: int, pool_size: int) -> int:
        """How many connections each process of this Odoo may ask for.

        Asking for more than the pooler can give does not get them: in session mode a client
        connection holds a server one for as long as it lasts, so an Odoo whose `db_maxconn`
        is above the pool size fills the pool by itself and shuts everything else out. A dump
        waited its turn for the ten seconds of `checkout_timeout` and found it closed.

        With workers, each process takes `CONNECTIONS_PER_WORKER` and the pool is sized from
        the same number, so it always fits.
        """
        if workers >= 1:
            return CONNECTIONS_PER_WORKER
        if pool_size <= 0:
            return CONNECTIONS_PER_PROCESS
        return max(4, min(CONNECTIONS_PER_PROCESS, pool_size - RESERVED_FOR_MAINTENANCE))

    @staticmethod
    def write(path: Path, env: Environment, addons_paths: list[str], pool_size: int = 0) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        ConfFile.replace(path, OdooConf.render(env, addons_paths, pool_size, OdooConf.kept(path)))

    @staticmethod
    def kept(path: Path) -> dict[str, str]:
        """What the platform wrote into this file on its own, carried into the next one."""
        kept = OdooConf.remembered(path)
        if not ConfFile.present(path):
            return kept
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read_string(ConfFile.text(path))
        return kept | {name: cfg.get("options", name) for name in KEPT_OPTIONS if cfg.has_option("options", name)}

    @staticmethod
    def remembered(path: Path) -> dict[str, str]:
        """Connect's key, from the file the agent keeps beside the projects directory, so a
        new environment's first odoo.conf already has it. `<projects>/<project>/<env>/config/odoo.conf`."""
        if len(path.parents) < 5:
            return {}
        stored = path.parents[4] / CONNECT_KEY_FILE
        key = stored.read_text().strip() if stored.is_file() else ""
        return {CONNECT_KEY_OPTION: key, SERVER_WIDE_OPTION: CONNECT_SERVER_WIDE} if key else {}

    @staticmethod
    def read_addons_path(path: Path) -> list[str]:
        if not ConfFile.present(path):
            return []
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read_string(ConfFile.text(path))
        raw = cfg.get("options", "addons_path", fallback="")
        items = [p.strip() for p in raw.split(",") if p.strip()]
        return [p for p in items if p != ODOO_BUILTIN_ADDONS]

    @staticmethod
    def read_project_paths(path: Path) -> list[str]:
        """The project's own addons paths, without Odoo's and the platform's, as a scan finds them."""
        return [p for p in OdooConf.read_addons_path(path) if p != PLATFORM_ADDONS]
