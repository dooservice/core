"""Neutralization has to be told where the custom modules are.

Odoo applies a module's `neutralize.sql` only when it can find that module on disk, and
it drops any `addons_path` entry that is not a real directory with a warning instead of
an error. So an environment could neutralize "successfully" and still leave every OCA
and custom module untouched — no failure anywhere, just production credentials living
in a staging database.

Two things have to hold, and both are asserted here rather than in the container: the
option is present, and it sits before the subcommand. `odoo db load` parses its own
arguments and answers `unrecognized arguments: --addons-path` if it comes after.
"""

from __future__ import annotations

import uuid

from dooservice_models import Environment, EnvironmentMode
from dooservice_sdk.environments import odoo
from dooservice_sdk.environments.odoo_conf import ODOO_BUILTIN_ADDONS, how_many_connections

ADDONS = ["/mnt/extra-addons", "/mnt/extra-addons/oca"]


def un_entorno() -> Environment:
    return Environment(
        id=uuid.uuid4(),
        name="ventas-staging",
        project_id=uuid.uuid4(),
        mode=EnvironmentMode.DEVELOPMENT,
    )


def test_neutralize_names_every_addons_directory() -> None:
    cmd = odoo.build_db_neutralize_cmd(un_entorno(), ADDONS)
    assert f"--addons-path={ODOO_BUILTIN_ADDONS},/mnt/extra-addons,/mnt/extra-addons/oca" in cmd


def test_neutralize_puts_the_option_before_the_subcommand() -> None:
    cmd = odoo.build_db_neutralize_cmd(un_entorno(), ADDONS)
    assert cmd.index("--addons-path=" + ",".join([ODOO_BUILTIN_ADDONS, *ADDONS])) < cmd.index("neutralize")


def test_neutralize_without_addons_is_unchanged() -> None:
    """An environment with no repository still neutralizes, with no empty option."""
    cmd = odoo.build_db_neutralize_cmd(un_entorno(), [])
    assert not [arg for arg in cmd if arg.startswith("--addons-path")]
    assert cmd[:2] == ["odoo", "neutralize"]


def test_load_with_neutralize_names_the_addons_before_db() -> None:
    cmd = odoo.build_load_cmd(un_entorno(), "/backups/x.zip", neutralize=True, addons_paths=ADDONS)
    option = "--addons-path=" + ",".join([ODOO_BUILTIN_ADDONS, *ADDONS])
    assert option in cmd
    assert cmd.index(option) < cmd.index("db")
    assert "--neutralize" in cmd


def test_load_without_neutralize_does_not_name_addons() -> None:
    """A restore in place keeps the source's credentials, so it needs no module scan."""
    cmd = odoo.build_load_cmd(un_entorno(), "/backups/x.zip", neutralize=False, addons_paths=ADDONS)
    assert not [arg for arg in cmd if arg.startswith("--addons-path")]


def test_a_dump_talks_to_the_database_where_the_environment_talks_to_it() -> None:
    """Es decir: por el pooler, no por la puerta de atrás.

    El volcado iba directo al PostgreSQL con el nombre escrito a mano, y en un servidor
    cuyo `max_connections` está bajo a propósito —porque el pooler reparte— eso es pedir
    una conexión cruda que el pooler ya tiene tomada. La copia previa de cada despliegue
    moría con "remaining connection slots are reserved for roles with the SUPERUSER
    attribute".
    """
    environment = un_entorno()

    dump = odoo.build_dump_cmd(environment, "/backups/x.zip")
    load = odoo.build_load_cmd(environment, "/backups/x.zip", neutralize=False, addons_paths=[])
    init = odoo.build_db_init_command(environment)

    for cmd in (dump, load, init):
        assert f"--db_host={environment.config.pg_db_host}" in cmd
        assert f"--db_port={environment.config.pg_db_port}" in cmd
        assert not any("dooservice-postgres-backend" in part for part in cmd)


def test_an_odoo_never_asks_for_more_connections_than_the_pooler_can_give() -> None:
    """En modo sesión el pooler no multiplexa: una conexión de cliente ocupa una del
    servidor mientras dure. Un Odoo con `db_maxconn` por encima del tamaño del pool lo
    llena él solo, y el volcado de la copia previa esperaba su turno los diez segundos
    del `checkout_timeout` para encontrárselo cerrado.

    `db_maxconn` es el techo de cada proceso y no una reserva, así que no crece con los
    workers: son ellos los que se multiplican, cada uno con su pool.
    """
    assert how_many_connections(workers=4, pool_size=12) == 8, "el techo por proceso"
    assert how_many_connections(workers=1, pool_size=64) == 8, "que no depende del pool cuando cabe"
    assert how_many_connections(workers=8, pool_size=6) == 4, "y baja con un pool que no da para tanto"
    assert how_many_connections(workers=4, pool_size=0) == 8, "sin pooler, el mismo techo"
