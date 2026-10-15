"""The brain's limits and fixed names, in one place."""

from __future__ import annotations

from string import ascii_lowercase, digits

from dooservice_protocol import FactKind, MemoryKind

#: The folder of a project that holds its brain, beside its environments.
BRAIN_DIRNAME = "brain"
#: How many earlier readings of the facts are kept beside the current one.
HISTORY_KEPT = 14
#: Written after a nightly reading, so a restart the same night does not read again.
NIGHTLY_MARKER_FILE = "brain/last_night"
#: How often the agent looks whether tonight's reading is due.
NIGHTLY_CHECK_SECONDS = 15 * 60

#: The role production is read as; it can see only the columns granted below.
BRAIN_READER_ROLE = "dooservice_brain_reader"
#: Taken before the first question, so the database refuses any write.
READ_ONLY_SESSION = "SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY"
#: Every column the brain reads, by table. A column left out is refused by Postgres.
READABLE_COLUMNS = {
    "ir_module_module": ["name", "latest_version", "application", "shortdesc", "state"],
    "ir_model": ["id", "model", "name", "state", "transient"],
    "ir_model_fields": ["id", "model", "model_id", "name", "ttype", "relation", "field_description", "state"],
    "ir_model_data": ["model", "res_id", "module", "name"],
    "base_automation": ["id", "name", "model_id", "trigger", "active", "action_server_id"],
    "ir_act_server": ["id", "name", "model_id", "usage"],
    "ir_cron": ["id", "cron_name", "interval_number", "interval_type", "active", "ir_actions_server_id"],
    "res_groups": ["id", "name"],
    "ir_rule": ["id", "name", "model_id", "global", "active"],
    "res_company": ["id", "name", "currency_id", "partner_id"],
    "res_currency": ["id", "name"],
    "res_partner": ["id", "country_id"],
    "res_country": ["id", "code"],
    "res_users": ["share", "active"],
    "payment_provider": ["code", "state"],
    "payment_acquirer": ["provider", "state"],
    "ir_mail_server": ["id", "name", "smtp_host", "active"],
    "fetchmail_server": ["id", "name", "server_type", "active"],
    "sale_order": ["state", "is_subscription", "subscription_state", "plan_id", "team_id"],
    "account_move": [
        "move_type",
        "state",
        "journal_id",
        "l10n_latam_document_type_id",
        "payment_state",
        "currency_id",
        "invoice_payment_term_id",
    ],
    "account_payment": ["payment_type", "journal_id", "payment_method_line_id"],
    "purchase_order": ["state"],
    "stock_picking": ["picking_type_id"],
    "project_task": ["stage_id"],
    "hr_expense": ["state"],
    "crm_lead": ["stage_id"],
    "pos_order": ["config_id"],
    "mrp_production": ["state"],
    "helpdesk_ticket": ["stage_id"],
    "account_journal": ["id", "name", "type"],
    "sale_subscription_plan": ["id", "name", "billing_period_value", "billing_period_unit"],
    "crm_team": ["id", "name"],
    "l10n_latam_document_type": ["id", "name"],
    "account_payment_term": ["id", "name"],
    "account_payment_method_line": ["id", "name"],
    "stock_picking_type": ["id", "name"],
    "project_task_type": ["id", "name"],
    "crm_stage": ["id", "name"],
    "pos_config": ["id", "name"],
    "helpdesk_stage": ["id", "name"],
    "account_followup_followup_line": ["id", "name", "delay"],
}
#: How the records of a business table are spread: `count(*)` grouped by one column that is
#: a state, a type or a reference to configuration, never a person, an amount or a date.
#: (model, table, column, configuration table its name is read from, condition).
USAGE_DIMENSIONS = (
    ("sale.order", "sale_order", "state", "", ""),
    ("sale.order", "sale_order", "subscription_state", "", "t.is_subscription"),
    ("sale.order", "sale_order", "plan_id", "sale_subscription_plan", "t.is_subscription"),
    ("sale.order", "sale_order", "team_id", "crm_team", ""),
    ("account.move", "account_move", "move_type", "", "t.state = 'posted'"),
    ("account.move", "account_move", "journal_id", "account_journal", "t.state = 'posted'"),
    ("account.move", "account_move", "l10n_latam_document_type_id", "l10n_latam_document_type", "t.state = 'posted'"),
    ("account.move", "account_move", "payment_state", "", "t.state = 'posted' AND t.move_type = 'out_invoice'"),
    ("account.move", "account_move", "currency_id", "res_currency", "t.state = 'posted'"),
    ("account.move", "account_move", "invoice_payment_term_id", "account_payment_term", "t.move_type = 'out_invoice'"),
    ("account.payment", "account_payment", "payment_type", "", ""),
    ("account.payment", "account_payment", "journal_id", "account_journal", ""),
    ("account.payment", "account_payment", "payment_method_line_id", "account_payment_method_line", ""),
    ("purchase.order", "purchase_order", "state", "", ""),
    ("stock.picking", "stock_picking", "picking_type_id", "stock_picking_type", ""),
    ("project.task", "project_task", "stage_id", "project_task_type", ""),
    ("hr.expense", "hr_expense", "state", "", ""),
    ("crm.lead", "crm_lead", "stage_id", "crm_stage", ""),
    ("pos.order", "pos_order", "config_id", "pos_config", ""),
    ("mrp.production", "mrp_production", "state", "", ""),
    ("helpdesk.ticket", "helpdesk_ticket", "stage_id", "helpdesk_stage", ""),
)
#: The columns whose counts add up to all of a model's rows, so they correct the planner's estimate.
COUNTING_DIMENSIONS = frozenset({"state", "move_type", "payment_type", "stage_id", "journal_id", "picking_type_id"})
#: The configuration read whole, as settings: (model, table, its columns besides id and name).
SETTING_TABLES = (
    ("account.journal", "account_journal", ("type",)),
    ("sale.subscription.plan", "sale_subscription_plan", ("billing_period_value", "billing_period_unit")),
    ("account_followup.followup.line", "account_followup_followup_line", ("delay",)),
)
#: Fields every model has, which say nothing about what the customer added.
BOOKKEEPING_FIELDS = ("id", "create_uid", "create_date", "write_uid", "write_date", "display_name")
#: What a module name may hold before it is written into a query.
MODULE_NAME_CHARACTERS = frozenset(ascii_lowercase + digits + "_")

#: Folders of a checkout that never hold a module.
SKIPPED_PARTS = frozenset({".git", "node_modules", "__pycache__"})
#: Files larger than this are not read: no hand-written model is this big.
MAX_SOURCE_BYTES = 1_000_000
#: XML files larger than this are data, not views or reports, and are not read.
MAX_XML_BYTES = 2_000_000
#: The record models of an XML file that are a view and a report.
VIEW_MODEL = "ir.ui.view"
REPORT_MODEL = "ir.actions.report"
#: The language a translated name is read in when the company's is missing.
FALLBACK_LANGUAGE = "en_US"

#: Attributes that move on their own and do not make a fact different.
UNCOMPARED_ATTRIBUTES = frozenset({"rows", "usage"})
#: The kinds a person creates from Odoo's screens, worth a line in the memory when one appears by hand.
HAND_MADE_KINDS = frozenset(
    {FactKind.FIELD, FactKind.AUTOMATION, FactKind.CRON, FactKind.ACTION, FactKind.GROUP, FactKind.RULE}
)
#: The kinds the console's index lists by name, and how many of each.
INDEX_KINDS = (
    FactKind.FIELD,
    FactKind.AUTOMATION,
    FactKind.CRON,
    FactKind.ACTION,
    FactKind.GROUP,
    FactKind.RULE,
    FactKind.INTEGRATION,
)
INDEX_FACTS_PER_KIND = 60
#: Per module of the customer's, how many of the models it defines the index names.
INDEX_DEFINES_SHOWN = 10
#: The latest memory entries the index carries.
INDEX_MEMORY_SHOWN = 15
#: How many facts of each kind the model is shown when drafting, the biggest models first.
DRAFT_FACTS_PER_KIND = 250
#: What a process holds that a review may change.
PROCESS_CONTENT_KEYS = ("name", "areas", "summary", "steps")
#: The characters of a process key, built from its name.
PROCESS_KEY_CHARACTERS = frozenset(ascii_lowercase + digits + "-")
PROCESS_KEY_MAX_LENGTH = 60
#: The most memory entries shown at once; the file keeps every one.
MEMORY_ENTRIES_SHOWN = 200
#: How many models the model is shown to read a request back, the biggest first.
UNDERSTAND_MODELS_SHOWN = 300
#: The latest memory entries the AI reads to propose improvements.
PROPOSE_MEMORY_SHOWN = 120
#: Random bytes behind a proposal's id.
PROPOSAL_ID_BYTES = 6
#: What of the memory a proposal can stand on: what people asked, built, decided and changed.
PROPOSE_MEMORY_KINDS = frozenset(
    {
        MemoryKind.UNANSWERED,
        MemoryKind.REQUEST,
        MemoryKind.FACT_CHANGED,
        MemoryKind.DECISION,
        MemoryKind.INCIDENT,
        MemoryKind.NOTE,
    }
)
#: What a person may write into the memory by hand.
NOTE_KINDS = frozenset({MemoryKind.NOTE, MemoryKind.DECISION, MemoryKind.INCIDENT, MemoryKind.FEEDBACK})

#: Where each provider answers, unless the account names another address.
ANTHROPIC_URL = "https://api.anthropic.com"
OPENAI_URL = "https://api.openai.com/v1"
#: The version of Anthropic's API the requests are written for.
ANTHROPIC_VERSION = "2023-06-01"
#: Drafting a whole Odoo's processes can take minutes.
MODEL_TIMEOUT_SECONDS = 600
#: Room for every process of a large Odoo in one answer, when the account names no ceiling.
MAX_OUTPUT_TOKENS = 16000
#: How much of a provider's error answer is kept, enough to tell what it said.
PROVIDER_ERROR_SHOWN = 300

#: The module Odoo writes an XML id under when it exports a record made in its screens.
EXPORT_MODULE = "__export__"

#: How much an answer's pieces may hold: the customer's Odoo draws them as they come.
CARDS_MAX = 3
CARD_OPTIONS_MIN = 2
CARD_OPTIONS_MAX = 6
CARD_TABLE_ROWS_MAX = 8
CARD_TABLE_COLUMNS_MAX = 4
CARD_ID_MAX = 40
CARD_LABEL_MAX = 80
CARD_HINT_MAX = 140
CARD_TEXT_MAX = 600
#: What a chart may count: rows, and nothing else, so no amount reaches the model's words.
CHART_MEASURE = "__count"
#: The characters of a field or model name a chart may group by.
NAME_CHARACTERS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_.")
#: How many models, those with the most rows, an answer is offered to chart.
CHARTABLE_MODELS_MAX = 40
