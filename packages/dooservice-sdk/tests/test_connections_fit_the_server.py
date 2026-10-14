"""The connections the platform can ask for have to fit in the ones there are.

A pooler in session mode does not multiplex: each client connection holds one of the
server's for as long as it lasts. The declared pools added up to four times
`max_connections`, so the server filled with idle connections and the next one to ask
—installing a module, a backup— got `FATAL 53300`, which Odoo turned into a network error
on the customer's screen.

And two connections per environment cannot be recycled: the websocket bus's —`LISTEN
imbus`, on the `postgres` database— and each cron worker's. They sit idle for hours
because their job is to wait, and closing them for their age silences notifications
without anything saying so.
"""

from __future__ import annotations

from datetime import timedelta
import uuid

from dooservice_models import Environment, EnvironmentMode
from dooservice_sdk.bootstrap.pgdog import PgDogConfig
from dooservice_sdk.config import PgDogSettings, PostgresSettings
from dooservice_sdk.environments import odoo_conf
from dooservice_sdk.environments.odoo_conf import OdooConf

#: What fits today on one of our servers, with room for the next one.
ENVIRONMENTS = 23


def pooler() -> PgDogConfig:
    settings = PgDogSettings()
    config = PgDogConfig.__new__(PgDogConfig)
    config.default_pool_size = settings.default_pool_size
    config.maintenance_pool_size = settings.maintenance_pool_size
    return config


def an_environment(workers: int = 2) -> Environment:
    environment = Environment(
        id=uuid.uuid4(),
        name="ventas",
        project_id=uuid.uuid4(),
        mode=EnvironmentMode.PRODUCTION,
    )
    environment.config.base_workers = workers
    return environment


def test_every_environment_fits_in_the_server_they_share() -> None:
    config = pooler()
    postgres = PostgresSettings()

    asked = ENVIRONMENTS * (config.pool_size_for_workers(2) + config.maintenance_pool_size)

    assert asked + postgres.superuser_reserved_connections <= postgres.max_connections


def test_the_bus_and_the_cron_are_not_recycled() -> None:
    """An hour of `server_lifetime` brought them down once an hour, every hour."""
    settings = PgDogSettings()

    assert timedelta(milliseconds=settings.server_lifetime) >= timedelta(days=1)
    assert timedelta(milliseconds=settings.idle_timeout) >= timedelta(hours=12)
    assert settings.pooler_mode == "session", "el LISTEN es estado de la sesión"


def test_an_environment_says_how_many_cron_threads_it_wants() -> None:
    """Sin decirlo son dos, y cada uno retiene su escucha mientras viva el contenedor."""
    written = OdooConf.render(an_environment(), addons_paths=[])

    assert "max_cron_threads = 1" in written


def test_the_websocket_process_has_its_own_connections() -> None:
    written = OdooConf.render(an_environment(), addons_paths=[])

    assert f"db_maxconn_gevent = {odoo_conf.GEVENT_CONNECTIONS}" in written
    assert "websocket_keep_alive_timeout = 3600" in written
