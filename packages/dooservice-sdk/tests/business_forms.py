"""One reviewed process form and one reading, as the agents' tests hand them over."""

from __future__ import annotations

import msgspec

from dooservice_protocol import (
    Area,
    AreaReading,
    CaseStep,
    ConfigFact,
    ConfigKind,
    ConfigOrigin,
    DocumentKind,
    ProcessCase,
    ProcessConfig,
    ProcessFormData,
    ProcessIdentity,
    ProcessIo,
    ProcessRole,
    ProcessStep,
    ReadingResult,
    UsageBullet,
)


class Samples:
    @staticmethod
    def reading() -> ReadingResult:
        return ReadingResult(
            read_at="2026-10-16T03:00:00+00:00",
            odoo_version="19.0",
            areas=[
                AreaReading(
                    area=Area.SALES,
                    records=5410,
                    usage=[UsageBullet("Sales Order", 5410), UsageBullet("sales teams", 2)],
                    config=[
                        ConfigFact(ConfigKind.PARTNER_CATEGORY, "Wholesale", "", ConfigOrigin.MANUAL, 188),
                        ConfigFact(ConfigKind.PAYMENT_TERM, "Immediate Payment", "", ConfigOrigin.MODULE, 4000),
                    ],
                )
            ],
            outside=[ConfigFact(ConfigKind.PARTNER_CATEGORY, "Wholesale", "", ConfigOrigin.MANUAL)],
            models={"sale.order": 5410, "account.move": 4980, "res.partner": 2200},
        )

    @staticmethod
    def form() -> ProcessFormData:
        return ProcessFormData(
            identity=ProcessIdentity(name="Wholesale sale with down payment", code="SAL-02", area=Area.SALES),
            roles=[ProcessRole("Sales", "team Wholesale", "confirms the order")],
            io=[ProcessIo("in", DocumentKind.SALE_ORDER, "customer"), ProcessIo("out", DocumentKind.INVOICE)],
            steps=[
                ProcessStep(1, "Sales", "confirms the order", "Sales > Orders"),
                ProcessStep(2, "Invoicing", "issues a 30 % down payment", control="orders above 2000"),
            ],
            config=[ProcessConfig(ConfigKind.PARTNER_CATEGORY, "Wholesale", origin=ConfigOrigin.MANUAL)],
            cases=[
                ProcessCase(
                    key="wholesale-down-payment",
                    name="Wholesale with down payment",
                    interpretation=[
                        CaseStep("create", DocumentKind.PARTNER, {"name": "Test wholesale"}),
                        CaseStep(
                            "create",
                            DocumentKind.SALE_ORDER,
                            {"partner_id": {"kind": "partner", "name": "Test wholesale"}},
                        ),
                        CaseStep("call", DocumentKind.SALE_ORDER, method="action_confirm"),
                        CaseStep("check", DocumentKind.SALE_ORDER, expect={"state": "sale"}),
                    ],
                )
            ],
        )

    @staticmethod
    def form_json() -> dict:
        return msgspec.to_builtins(Samples.form())
