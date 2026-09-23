"""Generate and update odoo.conf — the single source of truth for Odoo runtime.

`http_interface` is written out rather than left to Odoo: 20.0 changed its default from
`0.0.0.0` to `127.0.0.1`, so an environment that did not say it served only itself and the
proxy in front of it got a connection refused. Written for every version — in 18 and 19 it
is what they default to anyway, and it silences their deprecation warning.

The option is `dbfilter`, not `db_filter`. Odoo keeps an unknown option in the file
and warns instead of failing, so for a long time every environment was written a filter
that Odoo never applied: it only served one database because `db_name` says so, not
because the filter said it.
"""

from __future__ import annotations

import configparser
from io import StringIO
from pathlib import Path

from dooservice_models import ODOO_DATA_DIR, ODOO_GEVENT_PORT, Environment

ODOO_BUILTIN_ADDONS = "/usr/lib/python3/dist-packages/odoo/addons"
ODOO_CONFIG_FILE    = "/etc/odoo/odoo.conf"


def render(env: Environment, addons_paths: list[str], pool_size: int = 0) -> str:
    cfg = configparser.ConfigParser(interpolation=None)
    options: dict[str, str] = {
        "db_host":      env.config.pg_db_host,
        "db_port":      str(env.config.pg_db_port),
        "db_user":      env.config.pg_db_user,
        "db_password":  env.config.pg_db_password,
        "db_name":      env.config.pg_db_name,
        "dbfilter":     f"^{env.config.pg_db_name}$",
        "list_db":      "False",
        "addons_path":  ",".join([ODOO_BUILTIN_ADDONS, *addons_paths]),
        "limit_time_cpu":   "600",
        "limit_time_real":  "600",
        # Escrito aunque sea el valor de Odoo en solitario: sin la línea son dos, y cada
        # uno retiene su `LISTEN cron_trigger` mientras viva el contenedor.
        "max_cron_threads": "1",
        "limit_time_worker_cron": "1800",
        "http_interface":   "0.0.0.0",
        "proxy_mode":       "True",
        "unaccent":         "True",
        "data_dir":         ODOO_DATA_DIR,
    }
    total_workers = env.config.base_workers + env.config.extra_workers
    options["db_maxconn"] = str(how_many_connections(total_workers, pool_size))
    if total_workers >= 1:
        options["workers"]           = str(total_workers)
        options["gevent_port"]       = str(ODOO_GEVENT_PORT)
        # El proceso de websockets es uno, atiende con gevent y sostiene la escucha del
        # bus: no necesita más conexiones por cada worker HTTP que haya al lado.
        options["db_maxconn_gevent"] = str(GEVENT_CONNECTIONS)
        options["websocket_keep_alive_timeout"] = "3600"
        options["websocket_rate_limit_burst"]   = "10"
        options["websocket_rate_limit_delay"]   = "0.2"
    cfg["options"] = options
    out = StringIO()
    cfg.write(out)
    return out.getvalue()


#: Lo que se le deja al pooler para lo que no es este Odoo: volcar la base, restaurarla,
#: crearla. Son tareas cortas, pero si no cabe ninguna no ocurren.
RESERVED_FOR_MAINTENANCE = 2

#: Conexiones del proceso que atiende los websockets, el del puerto gevent.
GEVENT_CONNECTIONS = 6

#: Techo del pool de cada proceso de Odoo, que no es una reserva: un worker atiende una
#: petición a la vez y usa una o dos conexiones. Se multiplica por cuantos procesos haya
#: —los workers, el cron y el master—, así que ponerlo por encima de lo que el pooler da
#: no consigue nada y esconde el dimensionado.
CONNECTIONS_PER_PROCESS = 8


def how_many_connections(workers: int, pool_size: int) -> int:
    """Cuántas conexiones puede pedir cada proceso de este Odoo.

    Pedir más de las que el pooler puede dar no las consigue: en modo sesión una conexión
    de cliente ocupa una del servidor mientras dure, así que un Odoo con `db_maxconn` por
    encima del tamaño del pool lo llena él solo y deja fuera a todo lo demás. Un volcado
    esperaba su turno los diez segundos del `checkout_timeout` y se lo encontraba cerrado.
    """
    if pool_size <= 0:
        return CONNECTIONS_PER_PROCESS
    return max(4, min(CONNECTIONS_PER_PROCESS, pool_size - RESERVED_FOR_MAINTENANCE))


def write(path: Path, env: Environment, addons_paths: list[str], pool_size: int = 0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(render(env, addons_paths, pool_size))
    tmp.replace(path)


def read_addons_path(path: Path) -> list[str]:
    if not path.exists():
        return []
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(path)
    raw = cfg.get("options", "addons_path", fallback="")
    items = [p.strip() for p in raw.split(",") if p.strip()]
    return [p for p in items if p != ODOO_BUILTIN_ADDONS]
