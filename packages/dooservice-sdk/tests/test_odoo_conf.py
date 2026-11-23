"""What goes into an environment's odoo.conf, and how its container is checked.

Odoo keeps an option it does not know in the file, warns once and carries on, so a
misspelled option is invisible until somebody reads the log of a server that has been
running for months. That is exactly what happened with the database filter.
"""

from __future__ import annotations

import configparser
import uuid

from dooservice_models.environment import Environment, EnvironmentConfig, EnvironmentMode
from dooservice_sdk.environments.odoo import OdooContainer
from dooservice_sdk.environments.odoo_conf import OdooConf


def environment(**config) -> Environment:
    return Environment(
        id=uuid.uuid4(),
        name="demo",
        project_id=uuid.uuid4(),
        mode=EnvironmentMode.DEVELOPMENT,
        odoo_version="20.0",
        config=EnvironmentConfig(pg_db_name="demo_db", pg_db_user="demo", pg_db_password="secret", **config),
    )


def options(**config) -> dict[str, str]:
    parsed = configparser.ConfigParser(interpolation=None)
    parsed.read_string(OdooConf.render(environment(**config), ["/mnt/extra-addons"]))
    return dict(parsed["options"])


def test_one_database_is_served_without_a_filter() -> None:
    """A filter beside `db_name` makes Odoo list every database on each request without a session."""
    written = options()

    assert written["db_name"] == "demo_db"
    assert written["list_db"] == "False"
    assert "dbfilter" not in written
    assert "db_filter" not in written


def test_only_options_odoo_knows_are_written() -> None:
    known = {
        "db_host",
        "db_port",
        "db_user",
        "db_password",
        "db_name",
        "list_db",
        "addons_path",
        "limit_time_cpu",
        "limit_time_real",
        "http_interface",
        "proxy_mode",
        "unaccent",
        "data_dir",
        "admin_passwd",
        "db_maxconn",
        "workers",
        "gevent_port",
        "db_maxconn_gevent",
        "max_cron_threads",
        "limit_time_worker_cron",
        "websocket_keep_alive_timeout",
        "websocket_rate_limit_burst",
        "websocket_rate_limit_delay",
        "limit_memory_soft",
        "limit_memory_hard",
        "dooservice_environment_id",
        "limit_request",
    }

    assert set(options(base_workers=2)) <= known


def test_the_master_password_is_a_hash_nobody_knows_and_a_rewrite_keeps_it(tmp_path) -> None:
    """Without it Odoo answers to `admin`, the first word every scanner tries."""
    path = tmp_path / "odoo.conf"
    OdooConf.write(path, environment(), ["/mnt/extra-addons"])
    sealed = OdooConf.kept(path)["admin_passwd"]
    OdooConf.write(path, environment(), ["/mnt/extra-addons"])

    assert sealed.startswith("$pbkdf2-sha512$")
    assert OdooConf.kept(path)["admin_passwd"] == sealed


def test_a_single_worker_environment_leaves_out_the_evented_port() -> None:
    assert "gevent_port" not in options()
    assert options(base_workers=1)["gevent_port"]


def test_odoo_listens_on_every_interface_of_its_container() -> None:
    """Odoo 20 defaults to loopback, where the proxy in front of it cannot reach it: an
    environment that does not say this answers 502 while looking perfectly healthy."""
    assert options()["http_interface"] == "0.0.0.0"


def test_the_healthcheck_asks_the_address_the_proxy_uses() -> None:
    """Against loopback it passes even when Odoo is unreachable from outside, which is how
    an environment answering 502 kept reporting itself healthy."""
    spec = OdooContainer.build_spec(environment(base_workers=1))

    assert spec.healthcheck is not None
    assert spec.healthcheck.test == ["CMD-SHELL", "curl -f http://$(hostname):8069/web/health"]
    assert not any("localhost" in part for part in spec.healthcheck.test)
