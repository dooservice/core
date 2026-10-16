"""Tickets and plan answers the agents' tests share."""

from __future__ import annotations

from dooservice_protocol import TicketContext

from .business_forms import Samples


def ticket(kind: str = "incident", with_form: bool = True) -> TicketContext:
    return TicketContext(
        number=5,
        kind=kind,
        title="Wholesale at 30 days",
        text="Wholesale customers should pay at 30 days; management approved it.",
        screen_model="res.partner",
        language="es",
        process_form=Samples.form() if with_form else None,
        user_can_request=True,
    )


def plan_answer() -> dict:
    return {
        "steps": [
            {
                "order": 1,
                "action": "create",
                "kind": "payment_term",
                "target_name": "30 days",
                "values": {"name": "30 days"},
                "label": "Create the payment term «30 days»",
            },
            {
                "order": 2,
                "action": "set_value",
                "kind": "partner",
                "target_name": "Wholesale",
                "scope": {"kind": "partner_category", "name": "Wholesale"},
                "values": {"property_payment_term_id": {"kind": "payment_term", "name": "30 days"}},
                "inverse": {
                    "order": 2,
                    "action": "set_value",
                    "kind": "partner",
                    "target_name": "Wholesale",
                    "scope": {"kind": "partner_category", "name": "Wholesale"},
                    "values": {"property_payment_term_id": {"kind": "payment_term", "name": "Immediate Payment"}},
                },
                "label": "Term «30 days» on the customers of that category",
            },
        ],
        "new_case": {"key": "", "name": "Wholesale pays at 30 days", "interpretation": []},
        "needs_dev": False,
    }
