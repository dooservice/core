"""The sections of the facts that only matter for what the customer added: by module, or by hand.

A row is the customer's when one of their modules brought it, or when it was made in
Odoo's screens, which leaves it no XML id or an `__export__` one.
"""

from __future__ import annotations

from .constants import BOOKKEEPING_FIELDS, MODULE_NAME_CHARACTERS


class CustomQueries:
    def __init__(self, modules: list[str]) -> None:
        names = sorted({name for name in modules if name and set(name) <= MODULE_NAME_CHARACTERS})
        self.bookkeeping = ", ".join(f"'{name}'" for name in BOOKKEEPING_FIELDS)
        self.modules = "ARRAY[" + ",".join(f"'{name}'" for name in names) + "]::text[]"

    def owned(self, model: str, table: str, alias: str) -> str:
        """`modules` of a row, and whether it is the customer's: from one of their modules,
        or made in Odoo, which leaves no XML id or an `__export__` one."""
        return (
            f"array_remove(array_agg(DISTINCT d.module), NULL) AS modules FROM {table} {alias} "
            f"LEFT JOIN ir_model_data d ON d.model = '{model}' AND d.res_id = {alias}.id "
        )

    def having(self) -> str:
        return (
            f"HAVING bool_or(d.module = ANY({self.modules})) OR bool_and(d.module IS NULL OR d.module = '__export__')"
        )

    def fields(self) -> tuple[str, ...]:
        return (
            "SELECT f.model, f.name, f.ttype AS type, f.relation, to_jsonb(f.field_description) AS label, f.state, "
            + self.owned("ir.model.fields", "ir_model_fields", "f")
            + "JOIN ir_model m ON m.id = f.model_id AND m.transient IS NOT TRUE "
            + f"WHERE f.name NOT IN ({self.bookkeeping}) GROUP BY f.id "
            + f"HAVING f.state = 'manual' OR bool_or(d.module = ANY({self.modules}))",
        )

    def crons(self) -> tuple[str, ...]:
        """Every scheduled action, with the modules that brought it: one no module brought was made in Odoo."""
        joined = (
            "FROM ir_cron c JOIN ir_act_server s ON s.id = c.ir_actions_server_id JOIN ir_model m ON m.id = s.model_id "
            "LEFT JOIN ir_model_data d ON d.model = 'ir.cron' AND d.res_id = c.id GROUP BY c.id, s.id, m.model"
        )
        modules = "array_remove(array_agg(DISTINCT d.module), NULL) AS modules "
        return (
            "SELECT c.id, to_jsonb(c.cron_name) AS name, m.model, c.interval_number, c.interval_type, c.active, "
            + modules
            + joined,
            "SELECT c.id, to_jsonb(s.name) AS name, m.model, c.interval_number, c.interval_type, c.active, "
            + modules
            + joined,
        )

    def automations(self) -> tuple[str, ...]:
        """Every automation rule, with the modules that brought it, as the scheduled actions."""
        modules = "array_remove(array_agg(DISTINCT d.module), NULL) AS modules "
        data = "LEFT JOIN ir_model_data d ON d.model = 'base.automation' AND d.res_id = b.id "
        return (
            "SELECT b.id, to_jsonb(b.name) AS name, m.model, b.trigger, b.active, "
            + modules
            + "FROM base_automation b JOIN ir_model m ON m.id = b.model_id "
            + data
            + "GROUP BY b.id, m.model",
            "SELECT b.id, to_jsonb(s.name) AS name, m.model, b.trigger, b.active, "
            + modules
            + "FROM base_automation b JOIN ir_act_server s ON s.id = b.action_server_id "
            + "JOIN ir_model m ON m.id = s.model_id "
            + data
            + "GROUP BY b.id, s.id, m.model",
        )

    def actions(self) -> tuple[str, ...]:
        return (
            "SELECT s.id, to_jsonb(s.name) AS name, min(m.model) AS model, "
            + self.owned("ir.actions.server", "ir_act_server", "s")
            + "JOIN ir_model m ON m.id = s.model_id WHERE s.usage = 'ir_actions_server' GROUP BY s.id "
            + self.having(),
        )

    def groups(self) -> tuple[str, ...]:
        return (
            "SELECT g.id, to_jsonb(g.name) AS name, min(d.name) AS xml_name, "
            + self.owned("res.groups", "res_groups", "g")
            + "GROUP BY g.id "
            + self.having(),
        )

    def rules(self) -> tuple[str, ...]:
        return (
            "SELECT r.id, r.name, min(m.model) AS model, bool_and(r.global) AS is_global, "
            "bool_and(r.active) AS active, "
            + self.owned("ir.rule", "ir_rule", "r")
            + "JOIN ir_model m ON m.id = r.model_id GROUP BY r.id "
            + self.having(),
        )
