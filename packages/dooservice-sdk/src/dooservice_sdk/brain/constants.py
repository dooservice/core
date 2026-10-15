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
}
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
UNCOMPARED_ATTRIBUTES = frozenset({"rows"})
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
NOTE_KINDS = frozenset({MemoryKind.NOTE, MemoryKind.DECISION, MemoryKind.INCIDENT})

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
