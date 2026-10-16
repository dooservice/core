"""The Cartographer proposing the cases of a process, each with how it is rehearsed.

A case is written in business words and, under it, interpreted as steps in Odoo's terms:
create a document, call one of the allowed methods on it, set a value, check a field. A
step that names a document or a method the bridge does not know drops its case.
"""

from __future__ import annotations

import httpx
import msgspec

from dooservice_protocol import CasesArgs, CasesResult, CaseStepKind, DocumentKind, ProcessCase

from ..sealing import Sealing
from .constants import CALLABLE_METHODS
from .keys import SlugKey
from .opened_account import OpenedAccount
from .reply import StructuredReply
from .texts import FormText


class CasesDraft(msgspec.Struct):
    cases: list[ProcessCase] = msgspec.field(default_factory=list)


class CaseSteps:
    @staticmethod
    def valid(case: ProcessCase) -> bool:
        if not case.interpretation:
            return False
        for step in case.interpretation:
            if (
                step.kind not in CaseStepKind.__members__.values()
                or step.document not in DocumentKind.__members__.values()
            ):
                return False
            if step.kind == CaseStepKind.CALL and step.method not in CALLABLE_METHODS:
                return False
            if step.kind == CaseStepKind.CHECK and not step.expect:
                return False
        return True


class CasesPrompt:
    system_text = (
        "You are the Cartographer. For the reviewed process form below, propose the cases that prove it works as "
        "the company works: the usual flow, each exception the steps name, and each rule. Each case has `name`, "
        "`given` (what exists before), `when` (what is done), `then` (what must be true after), in plain business "
        "words, and an `interpretation`: the same case as steps in Odoo's terms, without code. A step is "
        '{"kind": "create", "document": "<document kind>", "values": {field: value}} to create a test record, '
        '{"kind": "call", "document": ..., "method": "<method>"} to run one of these methods on the last record '
        "of that document: {methods}; "
        '{"kind": "set_value", "document": ..., "values": {...}} to change the last record of that document; '
        '{"kind": "check", "document": ..., "expect": {"<field>": <value>}} to check fields of the last record. '
        "Document kinds: {documents}. A value that names configuration is written as "
        '{"kind": "<configuration kind>", "name": "<its name>"} using names from the form\'s `config` only. '
        "Every case creates its own test records; amounts are round figures you choose, never real ones. "
        'Answer with JSON only: {"cases": [{"name": ..., "given": ..., "when": ..., "then": ..., '
        '"interpretation": [...]}]}. Write in the language whose ISO 639-1 code is {language}.'
    )

    def __init__(self, language: str) -> None:
        self.language = language or "en"

    def system(self) -> str:
        return (
            self.system_text.replace("{methods}", ", ".join(sorted(CALLABLE_METHODS)))
            .replace("{documents}", ", ".join(DocumentKind))
            .replace("{language}", self.language)
        )

    @staticmethod
    def question(args: CasesArgs) -> str:
        return "The process form:\n" + FormText.json(args.form)


class Casing:
    def __init__(self, sealing: Sealing, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.sealing = sealing
        self.transport = transport

    async def run(self, args: CasesArgs) -> CasesResult:
        prompt = CasesPrompt(args.language)
        reply = StructuredReply(OpenedAccount.client(args.account, self.sealing, self.transport), CasesDraft)
        draft = await reply.ask(prompt.system(), prompt.question(args))
        cases = []
        for case in draft.cases:
            if CaseSteps.valid(case):
                case.key = SlugKey.of(case.key or case.name, "case")
                case.last_run = ""
                cases.append(case)
        return CasesResult(cases=cases, usage=reply.usage)
