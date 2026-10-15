"""The facts about how production is configured: what runs on its own, who sees what, what it talks to."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .names import OdooName

if TYPE_CHECKING:
    from .facts import FactsBuilder


class ConfigurationFacts:
    def __init__(self, builder: FactsBuilder) -> None:
        self.builder = builder

    def add_all(self) -> None:
        for row in self.builder.reading.rows("automations"):
            self.builder.add(
                f"automation:{row['id']}",
                "automation",
                OdooName.text(row.get("name")),
                model=row.get("model", ""),
                trigger=row.get("trigger", ""),
                active=bool(row.get("active")),
                modules=sorted(row.get("modules") or []),
            )
        for row in self.builder.reading.rows("crons"):
            self.builder.add(
                f"cron:{row['id']}",
                "cron",
                OdooName.text(row.get("name")),
                model=row.get("model", ""),
                every=f"{row.get('interval_number')} {row.get('interval_type')}",
                active=bool(row.get("active")),
                modules=sorted(row.get("modules") or []),
            )
        for row in self.builder.reading.rows("actions"):
            self.builder.add(
                f"action:{row['id']}",
                "action",
                OdooName.text(row.get("name")),
                model=row.get("model", ""),
                modules=sorted(row.get("modules") or []),
            )
        for row in self.builder.reading.rows("groups"):
            self.builder.add(
                f"group:{row['id']}", "group", OdooName.text(row.get("name")), modules=sorted(row.get("modules") or [])
            )
        for row in self.builder.reading.rows("rules"):
            self.builder.add(
                f"rule:{row['id']}",
                "rule",
                OdooName.text(row.get("name")),
                model=row.get("model", ""),
                is_global=bool(row.get("is_global")),
                active=bool(row.get("active")),
                modules=sorted(row.get("modules") or []),
            )
        for row in self.builder.reading.rows("companies"):
            self.builder.add(
                f"company:{row['id']}",
                "company",
                str(row.get("name") or ""),
                currency=row.get("currency") or "",
                country=row.get("country") or "",
            )
        for row in self.builder.reading.rows("payments"):
            self.builder.add(
                f"integration:payment.{row['code']}",
                "integration",
                str(row["code"]),
                channel="payment",
                state=row.get("state", ""),
            )
        for row in self.builder.reading.rows("mail_servers"):
            self.builder.add(
                f"integration:smtp.{row['id']}",
                "integration",
                str(row.get("name") or ""),
                channel="smtp",
                host=row.get("host") or "",
            )
        for row in self.builder.reading.rows("incoming_mail"):
            self.builder.add(
                f"integration:incoming.{row['id']}",
                "integration",
                str(row.get("name") or ""),
                channel="incoming_mail",
                type=row.get("type") or "",
            )
