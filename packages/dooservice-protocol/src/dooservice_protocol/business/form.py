"""The process form: eleven sections, the same keys for every process of every customer.

The AI always reads and writes this structure; a consultant fills it the same way whether
it came from production, a template or an interview. Every field is text a person wrote
or a count: never a record of the business.
"""

from __future__ import annotations

import msgspec

from .enums import Area, ConfigOrigin, ProcessState
from .steps import ProcessCase


class ProcessIdentity(msgspec.Struct):
    name: str
    code: str = ""
    area: str = Area.OTHER
    owner_role: str = ""
    is_core: bool = False
    state: str = ProcessState.DRAFT
    version: int = 1


class ProcessScope(msgspec.Struct):
    objective: str = ""
    trigger: str = ""
    end_condition: str = ""
    out_of_scope: str = ""
    volume: str = ""


class ProcessRole(msgspec.Struct):
    role: str
    assignee: str = ""
    duty: str = ""


class ProcessIo(msgspec.Struct):
    direction: str
    document: str
    party: str = ""


class ProcessStep(msgspec.Struct):
    order: int
    role_ref: str
    action: str
    odoo_place: str = ""
    produces: str = ""
    uses_config: list[str] = msgspec.field(default_factory=list)
    control: str = ""
    exception: str = ""
    needs_dev: bool = False


class ProcessRule(msgspec.Struct):
    rule: str
    step_ref: int = 0
    source: str = ""
    since: str = ""


class ProcessConfig(msgspec.Struct):
    kind: str
    name: str
    value: str = ""
    origin: str = ConfigOrigin.MODULE


class ProcessKpi(msgspec.Struct):
    name: str
    measure: str = ""
    target: str = ""
    value: str = ""


class ProcessLink(msgspec.Struct):
    process: str
    relation: str = ""


class ProcessQuestion(msgspec.Struct):
    question: str
    ask_to: str = ""
    status: str = "open"


class ProcessFormData(msgspec.Struct):
    identity: ProcessIdentity
    scope: ProcessScope = msgspec.field(default_factory=ProcessScope)
    roles: list[ProcessRole] = msgspec.field(default_factory=list)
    io: list[ProcessIo] = msgspec.field(default_factory=list)
    steps: list[ProcessStep] = msgspec.field(default_factory=list)
    rules: list[ProcessRule] = msgspec.field(default_factory=list)
    config: list[ProcessConfig] = msgspec.field(default_factory=list)
    cases: list[ProcessCase] = msgspec.field(default_factory=list)
    kpis: list[ProcessKpi] = msgspec.field(default_factory=list)
    links: list[ProcessLink] = msgspec.field(default_factory=list)
    questions: list[ProcessQuestion] = msgspec.field(default_factory=list)
