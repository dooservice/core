"""The bridge against a real Odoo 19, which is the only place the guarantee is real.

Everything else about a bridge can be tested with a fake. Two things cannot: that Odoo's
registry boots inside a hardened container from its own image, and that a read session is
read only because Postgres says so. Both are asked here of an Odoo that was installed for
the occasion and is thrown away after.

Opt in with `uv run pytest -m docker`.
"""

from __future__ import annotations

import pytest

from dooservice_sdk.bridge import BridgeMode, BridgeSession
from dooservice_sdk.errors import BridgeVerbFailedError

from .conftest import Odoo19

pytestmark = [pytest.mark.docker, pytest.mark.asyncio(loop_scope="session")]

async def test_a_read_bridge_boots_odoo_and_says_which_version(odoo: Odoo19) -> None:
    session = await BridgeSession.start(odoo.docker, odoo.spec(BridgeMode.READ))
    try:
        assert session.odoo_version.startswith("19.")
        assert await session.call("ping") == {"pong": True}
    finally:
        await session.close()


async def test_a_read_bridge_cannot_write_because_postgres_refuses(odoo: Odoo19) -> None:
    """The invariant the whole design rests on, asked of the database itself."""
    session = await BridgeSession.start(odoo.docker, odoo.spec(BridgeMode.READ))
    try:
        probe = await session.call("probe_write")
        assert probe["refused"] is True
        assert "read-only" in probe["detail"].lower()
    finally:
        await session.close()


async def test_a_read_bridge_has_no_write_verb_to_offer(odoo: Odoo19) -> None:
    session = await BridgeSession.start(odoo.docker, odoo.spec(BridgeMode.READ))
    try:
        assert "create" not in session.verbs
        assert "install_modules" not in session.verbs
        assert "search_read" in session.verbs
    finally:
        await session.close()


async def test_reading_through_the_orm_returns_what_odoo_would_show(odoo: Odoo19) -> None:
    session = await BridgeSession.start(odoo.docker, odoo.spec(BridgeMode.READ))
    try:
        companies = await session.call("search_read", model="res.company", fields=["name", "currency_id"])
        described = await session.call("fields", model="res.company")
    finally:
        await session.close()

    assert companies["total"] == 1
    assert companies["rows"][0]["name"]
    assert any(field["name"] == "currency_id" and field["type"] == "many2one" for field in described["rows"])


async def test_a_credential_field_never_comes_back(odoo: Odoo19) -> None:
    session = await BridgeSession.start(odoo.docker, odoo.spec(BridgeMode.READ))
    try:
        users = await session.call("search_read", model="res.users", fields=["login", "password"], limit=1)
        described = await session.call("fields", model="res.users")
    finally:
        await session.close()

    assert "password" not in users["rows"][0]
    assert all(field["name"] != "password" for field in described["rows"])


async def test_an_apply_bridge_writes_and_the_write_stays(odoo: Odoo19) -> None:
    session = await BridgeSession.start(odoo.docker, odoo.spec(BridgeMode.APPLY))
    try:
        created = await session.call("create", model="res.partner", values={"name": "Bridge Apply"})
        assert created["id"]
        changed = await session.call(
            "write", model="res.partner", key={"name": "Bridge Apply"}, values={"ref": "APPLIED"}
        )
        assert changed["before"] == {"ref": False}
        assert changed["after"] == {"ref": "APPLIED"}
    finally:
        await session.close()

    reader = await BridgeSession.start(odoo.docker, odoo.spec(BridgeMode.READ))
    try:
        found = await reader.call("search_read", model="res.partner", domain=[["ref", "=", "APPLIED"]], fields=["name"])
    finally:
        await reader.close()

    assert found["total"] == 1


async def test_a_test_script_leaves_nothing_behind(odoo: Odoo19) -> None:
    """The reason the same script can be run against a customer's production."""
    session = await BridgeSession.start(odoo.docker, odoo.spec(BridgeMode.TEST))
    try:
        async with session.script():
            await session.call("create", model="res.partner", values={"name": "Bridge Test", "ref": "TESTED"})
            inside = await session.call(
                "expect_count", model="res.partner", domain=[["ref", "=", "TESTED"]], equals=1
            )
            assert inside["ok"] is True

        after = await session.call("expect_count", model="res.partner", domain=[["ref", "=", "TESTED"]], equals=0)
        assert after["ok"] is True
    finally:
        await session.close()


async def test_a_natural_key_that_matches_two_records_refuses_on_a_real_database(odoo: Odoo19) -> None:
    session = await BridgeSession.start(odoo.docker, odoo.spec(BridgeMode.APPLY))
    try:
        await session.call("create", model="res.partner", values={"name": "Twice Over"})
        await session.call("create", model="res.partner", values={"name": "Twice Over"})
        with pytest.raises(BridgeVerbFailedError) as raised:
            await session.call("resolve_key", model="res.partner", key={"name": "Twice Over"})
    finally:
        await session.close()

    assert "ambiguous" in str(raised.value)


async def test_an_archived_record_is_found_again_and_restored(odoo: Odoo19) -> None:
    """The rollback of an archive, against a database where archiving really hides a row.

    An ordinary search stops seeing the record the moment it is archived, so a rollback
    that looked for it the usual way would report that the thing it just archived does
    not exist.
    """
    session = await BridgeSession.start(odoo.docker, odoo.spec(BridgeMode.APPLY))
    try:
        await session.call("create", model="res.partner", values={"name": "Bridge Archive"})
        await session.call("archive", model="res.partner", key={"name": "Bridge Archive"})

        peeked = await session.call("peek", model="res.partner", key={"name": "Bridge Archive"}, fields=["ref"])
        assert peeked["found"] is True
        assert peeked["values"]["active"] is False

        restored = await session.call("restore", model="res.partner", key={"name": "Bridge Archive"})
        assert restored["restored"] is True

        again = await session.call("peek", model="res.partner", key={"name": "Bridge Archive"}, fields=["ref"])
        assert again["values"]["active"] is True
    finally:
        await session.close()


async def test_a_peek_reports_the_value_that_is_there_now(odoo: Odoo19) -> None:
    """What a drift check asks of production before writing a single row."""
    session = await BridgeSession.start(odoo.docker, odoo.spec(BridgeMode.APPLY))
    try:
        await session.call("create", model="res.partner", values={"name": "Bridge Peek", "ref": "ONE"})

        peeked = await session.call("peek", model="res.partner", key={"name": "Bridge Peek"}, fields=["ref"])
        assert peeked["values"]["ref"] == "ONE"

        missing = await session.call("peek", model="res.partner", key={"name": "Nobody Here"}, fields=["ref"])
        assert missing == {"found": False, "reason": "not_found", "values": {}}
    finally:
        await session.close()
