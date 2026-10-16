"""The business layer's limits, fixed names and closed mappings, in one place."""

from __future__ import annotations

from string import ascii_lowercase, digits

from dooservice_models import BRIDGE_CALLABLE_METHODS
from dooservice_protocol import Area, ConfigKind, DocumentKind

#: The folder of a project that holds its reading and its test copy's record, beside its environments.
BUSINESS_DIRNAME = "business"
#: How many earlier readings of the facts are kept beside the current one.
HISTORY_KEPT = 14
#: Written after a nightly reading, so a restart the same night does not read again.
NIGHTLY_MARKER_FILE = "business/last_night"
#: How often the agent looks whether tonight's reading is due.
NIGHTLY_CHECK_SECONDS = 15 * 60
#: Written beside the reading when production must restart in the window to read its odoo.conf.
RESTART_PENDING_FILE = "restart_pending"

#: The role production is read as; it can see only the columns granted below. Its name is
#: kept from the first platform that created it, so no server grants a second role.
READER_ROLE = "dooservice_brain_reader"
#: Taken before the first question, so the database refuses any write.
READ_ONLY_SESSION = "SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY"
#: Every column the reading takes, by table. A column left out is refused by Postgres.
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
    "sale_order": ["state", "is_subscription", "subscription_state", "plan_id", "team_id", "pricelist_id"],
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
    "stock_picking": ["picking_type_id", "state"],
    "stock_move": ["state"],
    "project_task": ["stage_id"],
    "hr_expense": ["state"],
    "crm_lead": ["stage_id", "team_id"],
    "pos_order": ["config_id", "state"],
    "mrp_production": ["state"],
    "helpdesk_ticket": ["stage_id"],
    "account_journal": ["id", "name", "type", "active"],
    "account_payment_term": ["id", "name", "active"],
    "account_tax": ["id", "name", "type_tax_use", "amount", "active"],
    "account_fiscal_position": ["id", "name", "active"],
    "res_partner_category": ["id", "name", "active"],
    "product_pricelist": ["id", "name", "active"],
    "product_category": ["id", "name"],
    "stock_warehouse": ["id", "name", "code", "delivery_steps", "reception_steps", "active"],
    "stock_location": ["id", "name", "usage", "active"],
    "stock_route": ["id", "name", "active"],
    "stock_warehouse_orderpoint": ["id", "name", "active"],
    "stock_picking_type": ["id", "name", "code", "active"],
    "pos_config": ["id", "name", "active"],
    "pos_payment_method": ["id", "name", "active"],
    "crm_team": ["id", "name", "active"],
    "crm_stage": ["id", "name"],
    "uom_uom": ["id", "name", "active"],
    "sale_subscription_plan": ["id", "name", "billing_period_value", "billing_period_unit", "active"],
    "l10n_latam_document_type": ["id", "name"],
    "account_payment_method_line": ["id", "name"],
    "project_task_type": ["id", "name"],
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
    ("sale.order", "sale_order", "pricelist_id", "product_pricelist", ""),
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
    ("stock.picking", "stock_picking", "state", "", ""),
    ("stock.move", "stock_move", "state", "", ""),
    ("project.task", "project_task", "stage_id", "project_task_type", ""),
    ("hr.expense", "hr_expense", "state", "", ""),
    ("crm.lead", "crm_lead", "stage_id", "crm_stage", ""),
    ("crm.lead", "crm_lead", "team_id", "crm_team", ""),
    ("pos.order", "pos_order", "config_id", "pos_config", ""),
    ("pos.order", "pos_order", "state", "", ""),
    ("mrp.production", "mrp_production", "state", "", ""),
    ("helpdesk.ticket", "helpdesk_ticket", "stage_id", "helpdesk_stage", ""),
)
#: The columns whose counts add up to all of a model's rows, so they correct the planner's estimate.
COUNTING_DIMENSIONS = frozenset({"state", "move_type", "payment_type", "stage_id", "journal_id", "picking_type_id"})
#: The configuration read whole, as settings: (model, table, the columns shown as its value,
#: the kind it is in a process form, the area it belongs to, whether the table has `active`).
SETTING_TABLES = (
    ("account.journal", "account_journal", ("type",), ConfigKind.JOURNAL, Area.INVOICING, True),
    ("account.payment.term", "account_payment_term", (), ConfigKind.PAYMENT_TERM, Area.INVOICING, True),
    ("account.tax", "account_tax", ("type_tax_use", "amount"), ConfigKind.TAX, Area.INVOICING, True),
    ("account.fiscal.position", "account_fiscal_position", (), ConfigKind.FISCAL_POSITION, Area.ACCOUNTING, True),
    ("res.partner.category", "res_partner_category", (), ConfigKind.PARTNER_CATEGORY, Area.SALES, True),
    ("product.pricelist", "product_pricelist", (), ConfigKind.PRICELIST, Area.SALES, True),
    ("product.category", "product_category", (), ConfigKind.PRODUCT_CATEGORY, Area.SALES, False),
    ("crm.team", "crm_team", (), ConfigKind.SALES_TEAM, Area.SALES, True),
    ("crm.stage", "crm_stage", (), ConfigKind.STAGE, Area.CRM, False),
    (
        "stock.warehouse",
        "stock_warehouse",
        ("delivery_steps", "reception_steps"),
        ConfigKind.WAREHOUSE,
        Area.INVENTORY,
        True,
    ),
    ("stock.location", "stock_location", ("usage",), ConfigKind.LOCATION, Area.INVENTORY, True),
    ("stock.route", "stock_route", (), ConfigKind.ROUTE, Area.INVENTORY, True),
    ("stock.warehouse.orderpoint", "stock_warehouse_orderpoint", (), ConfigKind.REORDER_RULE, Area.INVENTORY, True),
    ("stock.picking.type", "stock_picking_type", ("code",), ConfigKind.PICKING_TYPE, Area.INVENTORY, True),
    ("uom.uom", "uom_uom", (), ConfigKind.UOM, Area.INVENTORY, True),
    ("pos.config", "pos_config", (), ConfigKind.POS_CONFIG, Area.POS, True),
    ("pos.payment.method", "pos_payment_method", (), ConfigKind.PAYMENT_METHOD, Area.POS, True),
    (
        "sale.subscription.plan",
        "sale_subscription_plan",
        ("billing_period_value", "billing_period_unit"),
        ConfigKind.COMPANY_SETTING,
        Area.SALES,
        True,
    ),
    (
        "account_followup.followup.line",
        "account_followup_followup_line",
        ("delay",),
        ConfigKind.COMPANY_SETTING,
        Area.ACCOUNTING,
        False,
    ),
)
#: Internal locations are the ones a company works with; views and virtual ones are Odoo's plumbing.
LOCATION_USAGE_SHOWN = "internal"
#: The area each counted model belongs to; one not named here goes under `other`.
AREA_MODELS = {
    "sale.order": Area.SALES,
    "pos.order": Area.POS,
    "account.move": Area.INVOICING,
    "account.payment": Area.ACCOUNTING,
    "stock.picking": Area.INVENTORY,
    "stock.move": Area.INVENTORY,
    "purchase.order": Area.PURCHASE,
    "crm.lead": Area.CRM,
    "project.task": Area.PROJECT,
    "hr.expense": Area.HR,
    "mrp.production": Area.MANUFACTURING,
}
#: What a usage dimension is called when its distinct values are counted: `2 sales teams`.
DIMENSION_LABELS = {
    "team_id": "sales teams",
    "journal_id": "journals",
    "plan_id": "subscription plans",
    "pricelist_id": "pricelists",
    "l10n_latam_document_type_id": "document types",
    "invoice_payment_term_id": "payment terms",
    "payment_method_line_id": "payment methods",
    "picking_type_id": "operation types",
    "stage_id": "stages",
    "config_id": "points of sale",
    "currency_id": "currencies",
}
#: Fields every model has, which say nothing about what the customer added.
BOOKKEEPING_FIELDS = ("id", "create_uid", "create_date", "write_uid", "write_date", "display_name")
#: What a module name may hold before it is written into a query.
MODULE_NAME_CHARACTERS = frozenset(ascii_lowercase + digits + "_")
#: The module Odoo writes an XML id under when it exports a record made in its screens.
EXPORT_MODULE = "__export__"
#: The module Studio writes its customizations under.
STUDIO_MODULE = "studio_customization"
#: The kinds a person creates from Odoo's screens, listed as made outside a module.
HAND_MADE_KINDS = frozenset({"field", "automation", "cron", "action", "group", "rule", "setting"})
#: What each hand-made fact kind is called in a process form.
HAND_MADE_CONFIG_KINDS = {
    "field": ConfigKind.FIELD,
    "automation": ConfigKind.AUTOMATION,
    "cron": ConfigKind.AUTOMATION,
    "action": ConfigKind.AUTOMATION,
    "group": ConfigKind.USER_GROUP,
    "rule": ConfigKind.USER_GROUP,
}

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

#: Where each provider answers, unless the account names another address.
ANTHROPIC_URL = "https://api.anthropic.com"
OPENAI_URL = "https://api.openai.com/v1"
#: The version of Anthropic's API the requests are written for.
ANTHROPIC_VERSION = "2023-06-01"
#: Writing a whole Odoo's processes can take minutes.
MODEL_TIMEOUT_SECONDS = 600
#: Room for every process of a large Odoo in one answer, when the account names no ceiling.
MAX_OUTPUT_TOKENS = 16000
#: How much of a provider's error answer is kept, enough to tell what it said.
PROVIDER_ERROR_SHOWN = 300
#: A reply that is not the JSON asked for is asked for once more, then given up on.
REPLY_RETRIES = 1
#: How a list a model wrote where one text was asked for is joined into that text.
JOINED_TEXT_SEPARATOR = ", "
#: Keys of a model's answer that belong to the platform, by the object they sit in: whatever
#: the model writes there is dropped before the answer is read, never trusted nor a reason to fail.
PLATFORM_OWNED_KEYS = {
    "identity": frozenset({"code", "is_core", "state", "version"}),
    "cases": frozenset({"last_run"}),
    "rules": frozenset({"since"}),
}
#: The share of activity the core processes must add up to.
CORE_ACTIVITY_SHARE = 80
#: The characters of a process code or a case key.
KEY_CHARACTERS = frozenset(ascii_lowercase + digits + "-")
KEY_MAX_LENGTH = 40
#: The methods a case may call, the same list the bridge enforces.
CALLABLE_METHODS = frozenset(BRIDGE_CALLABLE_METHODS)

#: What the test copy of a production database is called.
TEST_COPY_SUFFIX = "_test"
#: A test copy older than this is made again before a rehearsal.
TEST_COPY_MAX_AGE_SECONDS = 6 * 60 * 60
#: Run on the copy right after it is made: no mail leaves, nothing runs on its own, nobody is charged.
#: A statement whose table this Odoo lacks fails alone and the rest still run.
NEUTRALISE_STATEMENTS = (
    "UPDATE ir_mail_server SET active = false",
    "UPDATE fetchmail_server SET active = false",
    "UPDATE ir_cron SET active = false",
    "UPDATE payment_provider SET state = 'disabled'",
    "UPDATE payment_acquirer SET state = 'disabled'",
    "UPDATE ir_config_parameter SET value = 'test' WHERE key = 'database.uuid'",
)
#: Where the test copy's record is kept, beside the reading.
TEST_COPY_FILE = "test_copy.json"
#: The folder the bridge's runtime is written to, under the agent's data directory.
BRIDGE_RUNTIME_DIRNAME = "bridge"
#: The kinds of a bridge's refusal that mean the step was interpreted wrong, not that Odoo failed.
INTERPRETATION_FAILURES = frozenset(
    {"not_found", "ambiguous", "unknown_model", "method_not_allowed", "bad_arguments", "withheld_model", "mismatch"}
)

#: The Odoo model behind each configuration kind; the name lookups of a plan use it.
KIND_MODELS = {
    ConfigKind.JOURNAL: "account.journal",
    ConfigKind.PAYMENT_TERM: "account.payment.term",
    ConfigKind.PARTNER_CATEGORY: "res.partner.category",
    ConfigKind.PRICELIST: "product.pricelist",
    ConfigKind.TAX: "account.tax",
    ConfigKind.ACCOUNT: "account.account",
    ConfigKind.FISCAL_POSITION: "account.fiscal.position",
    ConfigKind.WAREHOUSE: "stock.warehouse",
    ConfigKind.LOCATION: "stock.location",
    ConfigKind.ROUTE: "stock.route",
    ConfigKind.REORDER_RULE: "stock.warehouse.orderpoint",
    ConfigKind.PICKING_TYPE: "stock.picking.type",
    ConfigKind.POS_CONFIG: "pos.config",
    ConfigKind.PAYMENT_METHOD: "pos.payment.method",
    ConfigKind.SALES_TEAM: "crm.team",
    ConfigKind.STAGE: "crm.stage",
    ConfigKind.SEQUENCE: "ir.sequence",
    ConfigKind.AUTOMATION: "base.automation",
    ConfigKind.PRODUCT_CATEGORY: "product.category",
    ConfigKind.UOM: "uom.uom",
    ConfigKind.USER_GROUP: "res.groups",
    ConfigKind.COMPANY_SETTING: "res.company",
    ConfigKind.FIELD: "ir.model.fields",
}
#: The Odoo model behind each document kind.
DOCUMENT_MODELS = {
    DocumentKind.PARTNER: "res.partner",
    DocumentKind.PRODUCT: "product.product",
    DocumentKind.SALE_ORDER: "sale.order",
    DocumentKind.INVOICE: "account.move",
    DocumentKind.PAYMENT: "account.payment",
    DocumentKind.PICKING: "stock.picking",
    DocumentKind.PURCHASE_ORDER: "purchase.order",
    DocumentKind.POS_ORDER: "pos.order",
    DocumentKind.CRM_LEAD: "crm.lead",
    DocumentKind.TASK: "project.task",
    DocumentKind.EMPLOYEE: "hr.employee",
    DocumentKind.MRP_PRODUCTION: "mrp.production",
}
#: The field of a document that points at the set a step applies to: partners of a category.
SCOPE_FIELDS = {
    (DocumentKind.PARTNER, ConfigKind.PARTNER_CATEGORY): "category_id",
    (DocumentKind.PARTNER, ConfigKind.PRICELIST): "property_product_pricelist",
    (DocumentKind.PRODUCT, ConfigKind.PRODUCT_CATEGORY): "categ_id",
}
#: The fields a diagnosis may read of a document, per kind: states, links and flags, never a
#: value. A link is reported as set or empty; a state as its value; a flag as true or false.
DIAGNOSIS_FIELDS = {
    DocumentKind.INVOICE: (
        "state",
        "move_type",
        "payment_state",
        "invoice_origin",
        "partner_id",
        "invoice_payment_term_id",
        "journal_id",
        "reversed_entry_id",
    ),
    DocumentKind.SALE_ORDER: (
        "state",
        "invoice_status",
        "delivery_status",
        "partner_id",
        "pricelist_id",
        "team_id",
        "payment_term_id",
        "locked",
    ),
    DocumentKind.PICKING: ("state", "picking_type_id", "origin", "backorder_id", "sale_id", "partner_id"),
    DocumentKind.PAYMENT: (
        "state",
        "payment_type",
        "partner_type",
        "is_reconciled",
        "is_matched",
        "journal_id",
        "partner_id",
    ),
}
#: The fields of a diagnosis that hold a value or a link, reported only as set or empty.
DIAGNOSIS_LINKS = frozenset(
    {
        "partner_id",
        "invoice_payment_term_id",
        "journal_id",
        "reversed_entry_id",
        "pricelist_id",
        "team_id",
        "payment_term_id",
        "picking_type_id",
        "backorder_id",
        "sale_id",
        "invoice_origin",
        "origin",
    }
)
