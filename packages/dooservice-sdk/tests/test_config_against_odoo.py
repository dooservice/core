"""A photograph, a change made the way a consultant makes it, and the diff that comes out.

This is the acceptance test of the whole capture idea: nobody describes what they did, and
what comes out has to be exactly what was done — no more, which is what makes it reviewable,
and no less, which is what makes it safe.
"""

from __future__ import annotations

import pytest

from dooservice_sdk.bridge import BridgeMode, BridgeSession
from dooservice_sdk.configuration import ConfigCatalog, ConfigSnapshotReader, DiffBuilder, ScriptRunner

from .conftest import Odoo19

pytestmark = [pytest.mark.docker, pytest.mark.asyncio(loop_scope="session")]


async def photograph(odoo: Odoo19):
    bridge = await BridgeSession.start(odoo.docker, odoo.spec(BridgeMode.READ))
    try:
        return await ConfigSnapshotReader(bridge).take()
    finally:
        await bridge.close()


async def configure(odoo: Odoo19, work) -> None:
    bridge = await BridgeSession.start(odoo.docker, odoo.spec(BridgeMode.APPLY))
    try:
        await work(bridge)
    finally:
        await bridge.close()


def diff_of(before, after):
    return DiffBuilder(ConfigCatalog.for_version(before.odoo_version)).between(before, after)


async def test_a_photograph_of_a_real_odoo_holds_its_configuration(odoo: Odoo19) -> None:
    snapshot = await photograph(odoo)

    assert snapshot.odoo_version.startswith("19.")
    assert "account" in snapshot.modules
    assert snapshot.models["res.company"].rows[0]["name"]
    assert snapshot.models["account.journal"].rows
    assert snapshot.records > 10


async def test_two_photographs_of_an_untouched_environment_differ_in_nothing(odoo: Odoo19) -> None:
    """The one that would ruin the product if it failed: a diff full of noise is a diff
    nobody reads, and a digest that moves on its own is a session that never closes clean."""
    before = await photograph(odoo)
    after = await photograph(odoo)

    assert before.digest == after.digest
    assert diff_of(before, after).empty


async def test_what_was_configured_is_what_comes_out_including_what_odoo_did_by_itself(odoo: Odoo19) -> None:
    """Creating a journal also creates the account it posts to. Nobody typed that, and a
    pass that left it out would work on the clone and fail in production."""
    before = await photograph(odoo)

    async def work(bridge: BridgeSession) -> None:
        await bridge.call(
            "create",
            model="account.journal",
            values={"name": "Petty cash", "code": "PTTY", "type": "cash"},
        )
        await bridge.call(
            "write", model="res.company", key={"xml_id": "base.main_company"}, values={"phone": "+51 1 555 0000"}
        )

    await configure(odoo, work)
    after = await photograph(odoo)
    diff = diff_of(before, after)

    by_model = {operation.model: operation for operation in diff.operations}
    assert set(by_model) == {"res.company", "account.journal", "account.account"}
    assert by_model["account.journal"].operation == "create"
    assert by_model["account.journal"].key["code"] == "PTTY"
    assert by_model["account.journal"].values["name"] == "Petty cash"
    assert by_model["account.account"].operation == "create"
    assert by_model["res.company"].operation == "update"
    assert by_model["res.company"].values == {"phone": "+51 1 555 0000"}
    assert by_model["res.company"].previous["phone"] in (False, None, "")


async def test_the_plan_is_ordered_so_that_nothing_needs_what_is_not_there_yet(odoo: Odoo19) -> None:
    """The account the journal points at has to exist before the journal does."""
    before = await photograph(odoo)

    async def work(bridge: BridgeSession) -> None:
        await bridge.call(
            "create", model="account.journal", values={"name": "Ordered", "code": "ORDR", "type": "cash"}
        )

    await configure(odoo, work)
    after = await photograph(odoo)
    diff = diff_of(before, after)

    ordered = sorted(diff.operations, key=lambda operation: operation.order)
    assert [operation.model for operation in ordered].index("account.account") < [
        operation.model for operation in ordered
    ].index("account.journal")


async def test_a_journal_carries_its_company_by_name_and_not_by_id(odoo: Odoo19) -> None:
    """What makes the operation repeatable on a database where ids are different."""
    before = await photograph(odoo)

    async def work(bridge: BridgeSession) -> None:
        await bridge.call(
            "create", model="account.journal", values={"name": "Second bank", "code": "BNK2", "type": "bank"}
        )

    await configure(odoo, work)
    after = await photograph(odoo)
    diff = diff_of(before, after)

    created = next(operation for operation in diff.operations if operation.model == "account.journal")
    assert created.key["company_id"]["lookup"]["model"] == "res.company"
    assert created.key["company_id"]["lookup"]["key"] == {"xml_id": "base.main_company"}


async def test_archiving_in_odoo_comes_out_as_archiving_and_not_as_a_deletion(odoo: Odoo19) -> None:
    async def work(bridge: BridgeSession) -> None:
        await bridge.call(
            "create", model="account.journal", values={"name": "Temporary", "code": "TMPJ", "type": "cash"}
        )

    await configure(odoo, work)
    middle = await photograph(odoo)

    async def archive(bridge: BridgeSession) -> None:
        await bridge.call("archive", model="account.journal", key={"code": "TMPJ"})

    await configure(odoo, archive)
    after = await photograph(odoo)
    diff = diff_of(middle, after)

    archived = [operation for operation in diff.operations if operation.model == "account.journal"]
    assert [operation.operation for operation in archived] == ["archive"]
    assert archived[0].key["code"] == "TMPJ"


async def test_a_script_written_as_steps_runs_and_leaves_nothing_behind(odoo: Odoo19) -> None:
    """The acceptance test of the test language: a consultant writes steps, not code, and
    what those steps make disappears when the script ends."""
    bridge = await BridgeSession.start(odoo.docker, odoo.spec(BridgeMode.TEST))
    try:
        report = await ScriptRunner(bridge).run(
            {
                "name": "A customer and the journal it pays into",
                "steps": [
                    {"given": {"model": "res.partner", "as": "customer", "values": {"name": "Scripted customer"}}},
                    {"do": {"model": "res.partner", "write": {"ref": "SCRIPTED"}, "on": "customer"}},
                    {"expect": {"model": "res.partner", "of": "customer", "field": "ref", "equals": "SCRIPTED"}},
                    {"expect_count": {"model": "res.partner", "domain": [["ref", "=", "SCRIPTED"]], "equals": 1}},
                ],
            }
        )
        assert report.passed is True
        assert [step.kind for step in report.steps] == ["given", "do", "expect", "expect_count"]

        left = await bridge.call("expect_count", model="res.partner", domain=[["ref", "=", "SCRIPTED"]], equals=0)
        assert left["ok"] is True
    finally:
        await bridge.close()


async def test_a_script_that_asks_for_the_wrong_number_fails_where_it_failed(odoo: Odoo19) -> None:
    bridge = await BridgeSession.start(odoo.docker, odoo.spec(BridgeMode.TEST))
    try:
        report = await ScriptRunner(bridge).run(
            {
                "name": "A company that is not called this",
                "steps": [
                    {"expect": {"model": "res.company", "key": {"xml_id": "base.main_company"}, "field": "name",
                                "equals": "Not this company"}},
                    {"expect_count": {"model": "res.company", "equals": 1}},
                ],
            }
        )
    finally:
        await bridge.close()

    assert report.passed is False
    assert report.failed_at == 1
    assert len(report.steps) == 1
    assert report.steps[0].actual


async def test_the_identity_of_the_database_stays_out_of_the_photograph(odoo: Odoo19) -> None:
    """Against a real database, because the exclusion is a domain Odoo has to honour.

    This is what made the first real comparison unreadable: a clone against the environment
    it came from differed in its secret, its uuid, the date it was created, the address it
    answers on and the flag the neutraliser left — five changes nobody made, and two of
    them dangerous to repeat anywhere.
    """
    snapshot = await photograph(odoo)
    parameters = snapshot.models["ir.config_parameter"]

    keys = {row["key"] for row in parameters.rows}

    assert keys
    assert not keys & {"database.uuid", "database.secret", "web.base.url", "database.is_neutralized"}
