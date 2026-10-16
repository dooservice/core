"""Made outside a module is only what no module brought: the platform's own crons, installed
with its module, were installed, not made; Studio's work is told apart from a person's."""

from __future__ import annotations

from dooservice_protocol import ConfigOrigin
from dooservice_sdk.business.origins import FactOrigin


class TestFactOrigin:
    def test_only_what_no_module_brought_is_made_by_hand(self) -> None:
        facts = {
            "cron:7": {"kind": "cron", "name": "Dooservice: sync tickets", "modules": ["dooservice_brain"]},
            "cron:8": {"kind": "cron", "name": "Send reminders", "modules": []},
            "action:9": {"kind": "action", "name": "Exported by hand", "modules": ["__export__"]},
            "cron:10": {"kind": "cron", "name": "Mail queue", "modules": ["mail"]},
            "field:res.partner.x_zone": {"kind": "field", "name": "Zone", "modules": ["studio_customization"]},
            "model:sale.order": {"kind": "model", "name": "Sales Order", "rows": 3},
        }

        outside = FactOrigin.outside_a_module(facts)

        assert [fact_id for fact_id, _ in outside] == ["action:9", "cron:8", "field:res.partner.x_zone"]
        assert FactOrigin.of(facts["field:res.partner.x_zone"]) == ConfigOrigin.STUDIO
        assert FactOrigin.of(facts["cron:7"]) == ConfigOrigin.MODULE
