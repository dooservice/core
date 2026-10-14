"""The brain's queries as text, for the tests that read what they ask."""

from __future__ import annotations

from dooservice_sdk.brain import queries
from dooservice_sdk.brain.custom_queries import CustomQueries

CONFIGURATION_TABLES = frozenset(
    {
        "ir_module_module",
        "ir_model",
        "pg_class",
        "base_automation",
        "ir_act_server",
        "ir_cron",
        "res_company",
        "res_currency",
        "res_partner",
        "res_country",
        "res_users",
        "payment_provider",
        "payment_acquirer",
        "ir_mail_server",
        "fetchmail_server",
        "ir_model_fields",
        "ir_model_data",
        "res_groups",
        "ir_rule",
    }
)
SECRET_WORDS = ("password", "smtp_pass", "smtp_user", "api_key", "secret", "token", "domain_force", "filter_domain")


class QueryText:
    @staticmethod
    def all() -> list[str]:
        custom = CustomQueries(["acme_sales"])
        sections = (
            queries.MODULES,
            queries.MODELS,
            queries.AUTOMATIONS,
            queries.CRONS,
            queries.COMPANIES,
            queries.USERS,
            queries.PAYMENTS,
            queries.MAIL_SERVERS,
            queries.INCOMING_MAIL,
            custom.fields(),
            custom.actions(),
            custom.groups(),
            custom.rules(),
        )
        return [sql for section in sections for sql in section]

    @staticmethod
    def tables(sql: str) -> set[str]:
        words = sql.replace("(", " ").replace(")", " ").split()
        return {words[at + 1] for at, word in enumerate(words[:-1]) if word.upper() in ("FROM", "JOIN")}
