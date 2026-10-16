"""The closed sets of the business layer: areas, kinds and states every repo spells the same way."""

from __future__ import annotations

from enum import StrEnum


class AiProvider(StrEnum):
    ANTHROPIC = "anthropic"
    OPENAI = "openai"
    OPENAI_COMPATIBLE = "openai_compatible"


class AiTask(StrEnum):
    """What a call to a model is for, each with the model an account configures for it."""

    ANSWER = "answer"
    DRAFT = "draft"
    PLAN = "plan"


class Area(StrEnum):
    SALES = "sales"
    POS = "pos"
    INVOICING = "invoicing"
    INVENTORY = "inventory"
    PURCHASE = "purchase"
    ACCOUNTING = "accounting"
    CRM = "crm"
    PROJECT = "project"
    HR = "hr"
    MANUFACTURING = "manufacturing"
    WEBSITE = "website"
    OTHER = "other"


class ProcessState(StrEnum):
    DRAFT = "draft"
    REVIEWED = "reviewed"
    TESTED = "tested"
    #: The reading contradicts a field of a reviewed form: the proposal waits beside it.
    CHANGED = "changed"


class ProcessSource(StrEnum):
    READING = "reading"
    TEMPLATE = "template"
    INTERVIEW = "interview"


class ConfigOrigin(StrEnum):
    MODULE = "module"
    STUDIO = "studio"
    MANUAL = "manual"
    TO_CREATE = "to_create"


class ConfigKind(StrEnum):
    """What a process stands on in Odoo; each kind maps to one Odoo model in the SDK."""

    JOURNAL = "journal"
    PAYMENT_TERM = "payment_term"
    PARTNER_CATEGORY = "partner_category"
    PRICELIST = "pricelist"
    TAX = "tax"
    ACCOUNT = "account"
    FISCAL_POSITION = "fiscal_position"
    WAREHOUSE = "warehouse"
    LOCATION = "location"
    ROUTE = "route"
    REORDER_RULE = "reorder_rule"
    PICKING_TYPE = "picking_type"
    POS_CONFIG = "pos_config"
    PAYMENT_METHOD = "payment_method"
    SALES_TEAM = "sales_team"
    STAGE = "stage"
    SEQUENCE = "sequence"
    AUTOMATION = "automation"
    PRODUCT_CATEGORY = "product_category"
    UOM = "uom"
    USER_GROUP = "user_group"
    COMPANY_SETTING = "company_setting"
    #: A field made by hand or with Studio, listed in the reading as made outside a module.
    FIELD = "field"


class DocumentKind(StrEnum):
    """The documents that enter and leave a process, and that a case creates."""

    PARTNER = "partner"
    PRODUCT = "product"
    SALE_ORDER = "sale_order"
    INVOICE = "invoice"
    PAYMENT = "payment"
    PICKING = "picking"
    PURCHASE_ORDER = "purchase_order"
    POS_ORDER = "pos_order"
    CRM_LEAD = "crm_lead"
    TASK = "task"
    EMPLOYEE = "employee"
    MRP_PRODUCTION = "mrp_production"
