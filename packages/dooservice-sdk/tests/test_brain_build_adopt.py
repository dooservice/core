"""An adoption takes only what was made by hand, travels whole to the AI, and changes no data.

A field a module brought, a record with a module's XML id or an id the reading never
found is left out. The AI is given each definition, since it has no brain tools. What was
there before must read the same after the module is installed, or nothing is committed.
"""

from __future__ import annotations

from typing import Any

from dooservice_sdk.brain.building.adopted import AdoptedFacts, AdoptedModels
from dooservice_sdk.brain.building.details import AdoptedDetails
from dooservice_sdk.brain.building.fingerprint import AdoptedFingerprint
from dooservice_sdk.brain.building.prompt import BuildPrompt

from .brain_reading import ScriptedReading
from .test_brain_build_pieces import arguments

FACTS = {
    "field:sale.order.x_channel": {
        "kind": "field",
        "name": "Channel",
        "model": "sale.order",
        "type": "char",
        "manual": True,
    },
    "field:sale.order.note": {"kind": "field", "name": "Note", "model": "sale.order", "type": "text", "manual": False},
    "automation:7": {"kind": "automation", "name": "Notify", "model": "sale.order"},
    "automation:8": {"kind": "automation", "name": "Module's", "model": "sale.order"},
    "rule:3": {"kind": "rule", "name": "Own orders", "model": "sale.order", "modules": ["sale"]},
}


async def test_only_what_was_made_by_hand_is_adopted() -> None:
    reading: Any = ScriptedReading.of(owned={8})
    wanted = [
        "field:sale.order.x_channel",
        "field:sale.order.note",
        "automation:7",
        "automation:8",
        "rule:3",
        "cron:99",
    ]

    adopted = await AdoptedFacts(FACTS).confirmed(wanted, reading)

    assert sorted(adopted) == ["automation:7", "field:sale.order.x_channel"]
    assert AdoptedModels.field_names(adopted) == {"x_channel"}
    assert AdoptedModels.of(adopted) == ["sale.order"]


async def test_each_adopted_thing_travels_with_its_definition_and_its_code_as_a_marker() -> None:
    reading: Any = ScriptedReading.of(
        {
            "FROM ir_model_fields f": ['{"id": 41, "ttype": "selection", "write_date": "2026-10-01"}'],
            "relname = 'ir_model_fields_selection'": ["1"],
            "FROM ir_model_fields_selection": ["web = Web", "shop = Shop"],
            "FROM base_automation r": ['{"id": 7, "trigger": "on_create", "action_server_id": 12}'],
            "FROM ir_act_server s": ['{"id": 12, "state": "code", "code": "record.message_post(body=1)"}'],
        }
    )
    adopted = {"field:sale.order.x_channel": FACTS["field:sale.order.x_channel"], "automation:7": FACTS["automation:7"]}

    completed = await AdoptedDetails(reading).complete(adopted)

    field = completed["field:sale.order.x_channel"]["definition"]
    assert field == {"id": 41, "ttype": "selection", "selection_options": ["web = Web", "shop = Shop"]}
    automation = completed["automation:7"]["definition"]
    marker = "DOOSERVICE_ADOPTED_CODE_IR_ACT_SERVER_12_CODE"
    assert automation["action_server_id_definition"]["code"] == marker
    prompt = BuildPrompt(arguments(), "dooservice_request_12", "/mnt/addons", "19.0", completed).text()
    assert "shop = Shop" in prompt
    assert marker in prompt
    assert "record.message_post" not in prompt, "hand-written code never reaches the AI"


async def test_nothing_adopted_may_read_differently_after_the_install() -> None:
    adopted = {"field:sale.order.x_channel": FACTS["field:sale.order.x_channel"], "automation:7": FACTS["automation:7"]}
    before = await AdoptedFingerprint(
        ScriptedReading.of({"FROM sale_order": ["120:abc"], "base_automation": ["1:4"]}), adopted
    ).take()
    same = await AdoptedFingerprint(
        ScriptedReading.of({"FROM sale_order": ["120:abc"], "base_automation": ["1:4"]}), adopted
    ).take()
    changed = await AdoptedFingerprint(
        ScriptedReading.of({"FROM sale_order": ["120:abd"], "base_automation": ["1:5"]}), adopted
    ).take()

    assert AdoptedFingerprint.compare(before, same).passed
    result = AdoptedFingerprint.compare(before, changed)
    assert not result.passed
    assert result.output == "automation:7, field:sale.order.x_channel"


def test_a_name_that_is_not_clean_is_never_written_into_a_query() -> None:
    reading: Any = ScriptedReading.of()
    fingerprint = AdoptedFingerprint(reading, {})

    assert fingerprint.query("field:sale.order.x_a;drop", {"type": "char"}) == ""
    assert fingerprint.query("automation:7 or 1=1", {}) == ""
    assert fingerprint.query("company:1", {}) == ""


async def test_a_value_that_could_not_be_read_counts_as_changed() -> None:
    assert not AdoptedFingerprint.compare({"field:sale.order.x_channel": ""}, {"field:sale.order.x_channel": ""}).passed
