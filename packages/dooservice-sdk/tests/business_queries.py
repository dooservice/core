"""The reading's queries as text, for the tests that read what they ask."""

from __future__ import annotations

from dooservice_sdk.business import queries
from dooservice_sdk.business.custom_queries import CustomQueries
from dooservice_sdk.business.usage_queries import UsageQueries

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
        "account_journal",
        "sale_subscription_plan",
        "crm_team",
        "l10n_latam_document_type",
        "account_payment_term",
        "account_payment_method_line",
        "stock_picking_type",
        "project_task_type",
        "crm_stage",
        "pos_config",
        "helpdesk_stage",
        "account_followup_followup_line",
        "account_tax",
        "account_fiscal_position",
        "res_partner_category",
        "product_pricelist",
        "product_category",
        "stock_warehouse",
        "stock_location",
        "stock_route",
        "stock_warehouse_orderpoint",
        "pos_payment_method",
        "uom_uom",
    }
)
#: Business tables the reading only counts, grouped by a state, a type or a configuration reference.
COUNTED_TABLES = frozenset(
    {
        "sale_order",
        "account_move",
        "account_payment",
        "purchase_order",
        "stock_picking",
        "stock_move",
        "project_task",
        "hr_expense",
        "crm_lead",
        "pos_order",
        "mrp_production",
        "helpdesk_ticket",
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
            queries.COMPANIES,
            queries.USERS,
            queries.PAYMENTS,
            queries.MAIL_SERVERS,
            queries.INCOMING_MAIL,
            custom.automations(),
            custom.crons(),
            custom.fields(),
            custom.actions(),
            custom.groups(),
            custom.rules(),
            *(variants for _, variants in UsageQueries.dimensions() + UsageQueries.settings()),
        )
        return [sql for section in sections for sql in section]

    @staticmethod
    def tables(sql: str) -> set[str]:
        words = sql.replace("(", " ").replace(")", " ").split()
        return {words[at + 1] for at, word in enumerate(words[:-1]) if word.upper() in ("FROM", "JOIN")}
