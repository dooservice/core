"""Made in Odoo is only what no module brought: the assistant's own crons, installed with
the platform's module, are not something somebody made in production."""

from __future__ import annotations

from dooservice_protocol import FactKind
from dooservice_sdk.brain.diff import FactsDiff


class TestHandMade:
    def test_only_what_no_module_brought_is_made_by_hand(self) -> None:
        after = {
            "cron:7": {
                "kind": FactKind.CRON,
                "name": "Dooservice Assistant: answer questions",
                "modules": ["dooservice_brain"],
            },
            "cron:8": {"kind": FactKind.CRON, "name": "Send reminders", "modules": []},
            "action:9": {"kind": FactKind.ACTION, "name": "Exported by hand", "modules": ["__export__"]},
            "cron:10": {"kind": FactKind.CRON, "name": "Mail queue", "modules": ["mail"]},
        }

        assert FactsDiff({}, after).hand_made() == ["action:9", "cron:8"]
