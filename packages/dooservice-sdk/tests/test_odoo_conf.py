"""What goes into an environment's odoo.conf.

Odoo keeps an option it does not know in the file, warns once and carries on, so a
misspelled option is invisible until somebody reads the log of a server that has been
running for months. That is exactly what happened with the database filter.
"""

from __future__ import annotations

import configparser
import uuid

from dooservice_models.environment import Environment, EnvironmentConfig, EnvironmentMode
from dooservice_sdk.environments import odoo_conf


def environment(**config) -> Environment:
    return Environment(
        id=uuid.uuid4(),
        name="demo",
        project_id=uuid.uuid4(),
        mode=EnvironmentMode.DEVELOPMENT,
        odoo_version="20.0",
        config=EnvironmentConfig(
            pg_db_name="demo_db", pg_db_user="demo", pg_db_password="secret", **config
        ),
    )


def options(**config) -> dict[str, str]:
    parsed = configparser.ConfigParser(interpolation=None)
    parsed.read_string(odoo_conf.render(environment(**config), ["/mnt/extra-addons"]))
    return dict(parsed["options"])


def test_the_database_filter_uses_the_name_odoo_understands() -> None:
    """`dbfilter` is the option; `db_filter` is silently ignored."""
    written = options()

    assert written["dbfilter"] == "^demo_db$"
    assert "db_filter" not in written


def test_only_options_odoo_knows_are_written() -> None:
    known = {
        "db_host", "db_port", "db_user", "db_password", "db_name", "dbfilter", "list_db",
        "addons_path", "limit_time_cpu", "limit_time_real", "proxy_mode", "unaccent",
        "data_dir", "db_maxconn", "workers", "gevent_port", "db_maxconn_gevent",
    }

    assert set(options(base_workers=2)) <= known


def test_a_single_worker_environment_leaves_out_the_evented_port() -> None:
    assert "gevent_port" not in options()
    assert options(base_workers=1)["gevent_port"]
