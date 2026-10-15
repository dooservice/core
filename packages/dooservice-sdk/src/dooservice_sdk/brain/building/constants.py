"""How a request is built: what it is called, how long each step may take, what it may touch."""

from __future__ import annotations

from string import ascii_lowercase, ascii_uppercase, digits

from dooservice_protocol import AiProvider, BrainRequestKind, FactKind

#: The module a request becomes is named after its number in the project.
MODULE_PREFIX = "dooservice_request_"
#: What the scratch database and its role add to the environment's database name.
SCRATCH_SUFFIX = "_req"
#: Postgres names are at most this long.
NAME_MAX_LENGTH = 63
#: What a name written into SQL may hold.
SQL_NAME_CHARACTERS = frozenset(ascii_lowercase + digits + "_")
#: Random bytes of the scratch role's password, made for this build and dropped with it.
PASSWORD_BYTES = 24

#: The command of the operator image that runs the AI without anybody at the keyboard.
BUILD_COMMAND = "/usr/local/bin/dooservice-build"
#: The operator's wrapper of Odoo, wired to the database it is given.
ODOO_BIN = "/usr/local/bin/odoo-bin"
#: How long the AI may take to write and test one module.
AI_TIMEOUT_SECONDS = 45 * 60
#: How long one install or test run may take.
ODOO_TIMEOUT_SECONDS = 20 * 60
#: Files larger than this are not searched for the key: nothing the AI writes for a view is.
MAX_SCANNED_BYTES = 5_000_000
#: How much of a failed step's output is kept, enough to tell what went wrong.
OUTPUT_KEPT = 2000

#: The environment variable each provider's CLI reads its key from.
KEY_VARIABLES = {
    AiProvider.ANTHROPIC: "ANTHROPIC_API_KEY",
    AiProvider.OPENAI: "OPENAI_API_KEY",
    AiProvider.OPENAI_COMPATIBLE: "OPENAI_API_KEY",
}

#: Who signs the commit of a built request.
AUTHOR_NAME = "Dooservice"
AUTHOR_EMAIL = "noreply@dooservice.sh"

#: The names of the checks a build reports, in the order they run.
CHECK_WRITTEN = "module_written"
CHECK_NO_HAND_FIELDS = "no_hand_made_fields"
CHECK_INSTALLS = "installs_on_scratch"
CHECK_TESTS = "tests_pass"
CHECK_ENVIRONMENT = "installs_on_environment"
CHECK_NO_MAIL = "no_outgoing_mail"
CHECK_QUIET = "automations_stopped"
CHECK_ADOPTED = "adopted_data_unchanged"
CHECK_CODE_RESTORED = "adopted_code_restored"
#: The prefix of fields made by hand or with Studio, which a module never defines.
HAND_FIELD_PREFIX = "x_"

#: What a request may be built as here; `build` stays in the consoles.
BUILT_KINDS = frozenset({BrainRequestKind.VIEW, BrainRequestKind.AUTOMATE, BrainRequestKind.ADOPT})
#: The kinds that change what happens on their own, checked for mail and stopped automations.
ACTING_KINDS = frozenset({BrainRequestKind.AUTOMATE, BrainRequestKind.ADOPT})
#: The table each kind of hand-made record lives in, by the first part of its fact id.
ADOPTED_TABLES = {
    FactKind.AUTOMATION: "base_automation",
    FactKind.CRON: "ir_cron",
    FactKind.ACTION: "ir_act_server",
    FactKind.GROUP: "res_groups",
    FactKind.RULE: "ir_rule",
}
#: Field types that keep no column of their own, so only their model's rows are counted.
COLUMNLESS_TYPES = frozenset({"one2many", "many2many"})
#: The models whose records run on their own, and their tables: stopped where a module is previewed.
RUNNING_ON_THEIR_OWN = {"ir.cron": "ir_cron", "base.automation": "base_automation"}
#: Columns of a definition that say who touched it and when, not what it is: left out of the AI's instructions.
DEFINITION_SKIPPED = frozenset({"create_uid", "create_date", "write_uid", "write_date"})
#: The columns of an automation or a scheduled task that point at the server action it runs.
LINKED_ACTION_COLUMNS = ("action_server_id", "ir_actions_server_id")
#: The kinds of facts that do not say which module brought them; asked of the environment when adopted.
UNOWNED_KINDS = {FactKind.AUTOMATION: "base.automation", FactKind.CRON: "ir.cron"}
#: The module of the XML ids Odoo gives to what is exported from its screens: still made by hand.
EXPORT_MODULE = "__export__"

#: What the AI is told of every request it builds; the language is named by its ISO 639-1 code.
BUILD_COMMON_RULES = (
    "Build one new Odoo {version} module named {module} in {directory}, for the request below. "
    "It changes no other module and does not change or delete records. "
    "Write its tests, install it with `dooservice install {module}` and run them with "
    "`dooservice test {module}`: the database you have holds the project's modules and no records. "
    "Do not commit and do not publish. When it is done, say in two or three sentences what you built, "
    "for the person who asked, in the language whose ISO 639-1 code is {language}. "
)
#: What each kind of request may add, told after the common rules.
BUILD_RULES = {
    BrainRequestKind.VIEW: (
        "It only adds what lets people see: list, kanban, pivot, graph or form views, search filters, "
        "groupings, menus, actions, dashboards, reports and computed fields that are not stored. "
        "It adds no automation, scheduled task or stored field. No field name starts with x_."
    ),
    BrainRequestKind.AUTOMATE: (
        "It may add notices by email or activity, automated actions, scheduled tasks and new fields on "
        "forms, with the views that show them. Every automated action and scheduled task it adds starts "
        "active only if the request asks for it to run, and none sends mail outside Odoo's own queue. "
        "It does not touch accounting, taxes or access rights. No field name starts with x_."
    ),
    BrainRequestKind.ADOPT: (
        "It takes into the module what somebody made by hand in this Odoo, listed below, exactly as it "
        "is: the same field names, x_ included, the same types and labels, and the same automated "
        "actions, scheduled tasks, server actions, groups and rules with their current content. "
        "A pre_init_hook gives the existing records and fields the module's XML ids, so they are "
        "adopted and never created twice. It adds nothing that is not listed, and no new x_ field. "
        "Code and text written by hand (server action code, domains, compute code) are given as markers "
        "that start with DOOSERVICE_ADOPTED_CODE_: write each one exactly as it is, alone, as the text of "
        'the matching field in the XML, as <field name="code">MARKER</field>, never in Python and never '
        "in an attribute. The platform puts the original back; do not guess or rewrite it."
    ),
}

#: Columns of an adopted definition that hold code or text written by hand, which may carry a
#: secret: the AI never reads them, it gets a marker and the platform puts the original back.
MASKED_COLUMNS = frozenset({"code", "filter_domain", "filter_pre_domain", "domain_force", "compute", "domain"})
#: What each marker starts with; the rest names the table, the row and the column, in capitals.
CODE_MARKER_PREFIX = "DOOSERVICE_ADOPTED_CODE_"
#: The files a marker may be left in: XML, where the original goes back as escaped text.
MARKER_FILES = (".xml",)
#: Words that, in a line of copied code, suggest it holds a secret.
SECRET_KEYWORDS = ("password", "passwd", "secret", "token", "api_key", "apikey", "bearer", "authorization")
#: The characters a key or a token is written with.
TOKEN_CHARACTERS = frozenset(ascii_lowercase + ascii_uppercase + digits + "_-+/=")
#: A string this long, mixing at least this many of lower case, upper case, digits and
#: symbols, reads like a key rather than a word or a name.
RANDOM_MIN_LENGTH = 24
RANDOM_MIN_CLASSES = 3
#: What a line of code is cut at to find an address in it: quotes, brackets and separators.
WORD_SEPARATORS = frozenset("'\"()[]{},;")
