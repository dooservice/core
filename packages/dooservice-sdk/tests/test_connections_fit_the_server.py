"""Las conexiones que la plataforma puede pedir tienen que caber en las que hay.

Un pooler en modo sesión no multiplexa: cada conexión de cliente ocupa una del servidor
mientras dure. Los pools declarados sumaban cuatro veces `max_connections`, así que el
servidor se llenaba de conexiones ociosas y el siguiente que pedía una —instalar un
módulo, una copia de seguridad— recibía `FATAL 53300` y Odoo lo traducía a un error de
red en la pantalla del cliente.

Y hay dos conexiones por entorno que no se pueden reciclar: la del bus de websockets
—`LISTEN imbus`, sobre la base `postgres`— y la de cada worker de cron. Están ociosas
durante horas porque su trabajo es esperar, y cerrarlas por antigüedad apaga los avisos
sin que nada lo diga.
"""

from __future__ import annotations

from datetime import timedelta
import uuid

from dooservice_models import Environment, EnvironmentMode
from dooservice_sdk.bootstrap.pgdog import PgDogConfig
from dooservice_sdk.config import PgDogSettings, PostgresSettings
from dooservice_sdk.environments import odoo_conf

#: Los que caben hoy en un servidor de los nuestros, con margen para el que venga.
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
    """Una hora de `server_lifetime` los tumbaba una vez por hora, cada hora."""
    settings = PgDogSettings()

    assert timedelta(milliseconds=settings.server_lifetime) >= timedelta(days=1)
    assert timedelta(milliseconds=settings.idle_timeout) >= timedelta(hours=12)
    assert settings.pooler_mode == "session", "el LISTEN es estado de la sesión"


def test_an_environment_says_how_many_cron_threads_it_wants() -> None:
    """Sin decirlo son dos, y cada uno retiene su escucha mientras viva el contenedor."""
    written = odoo_conf.render(an_environment(), addons_paths=[])

    assert "max_cron_threads = 1" in written


def test_the_websocket_process_has_its_own_connections() -> None:
    written = odoo_conf.render(an_environment(), addons_paths=[])

    assert f"db_maxconn_gevent = {odoo_conf.GEVENT_CONNECTIONS}" in written
    assert "websocket_keep_alive_timeout = 3600" in written
