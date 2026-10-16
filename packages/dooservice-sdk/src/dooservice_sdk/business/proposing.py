"""The Cartographer writing the process forms of a company from the reading of its production.

It sees counts, configuration names and origins; never a record. Each form it writes
carries the share of the company's activity it covers, which decides which are core.
"""

from __future__ import annotations

import httpx
import msgspec

from dooservice_protocol import ProcessFormData, ProposeArgs, ProposeResult

from ..sealing import Sealing
from .core_marking import CoreMarking, FormCodes, FormEvidence
from .opened_account import OpenedAccount
from .reply import StructuredReply
from .texts import FactsText, FormText


class ProposedForm(msgspec.Struct):
    share: int
    form: ProcessFormData


class ProposeDraft(msgspec.Struct):
    forms: list[ProposedForm] = msgspec.field(default_factory=list)


class ProposePrompt:
    system_text = (
        "You are the Cartographer of one company's way of working in its Odoo, writing for the consultants who "
        "look after it. From the reading of production below — counts, configuration names and where each came "
        "from — write one process form per real flow of work, from where it starts to where it ends (the sale to "
        "the money received, the purchase to the goods in stock), not one per Odoo application. Fewer accurate "
        "processes rather than many. Describe only what the reading shows this company does: a flow with no "
        "records is not a process of this company. Every step says something only this company has: a figure "
        "from the usage, the name of one of its journals, teams, categories or terms. Plain business words; the "
        "names of the company's own configuration are welcome, technical names of models and fields are not, "
        "except in `document` and `kind`, which are closed sets. The `config` section lists the configuration a "
        "process stands on, by kind and name, only from the reading. What the reading does not show stays empty "
        "and becomes a question in `questions`; never invent roles, people, rules or figures. Leave `code`, "
        "`is_core`, `state`, `version`, `cases`, `last_run` and `since` alone. "
        "Every form is this structure, with exactly these keys:\n{outline}\nClosed sets: {sets} "
        "Give each form its `share`: the percent of the company's activity it carries, all forms adding to 100. "
        'Answer with JSON only: {"forms": [{"share": 38, "form": {...}}]}. '
        "Write in the language whose ISO 639-1 code is {language}."
    )

    def __init__(self, language: str) -> None:
        self.language = language or "en"

    def system(self) -> str:
        return (
            self.system_text.replace("{outline}", FormText.outline())
            .replace("{sets}", FormText.closed_sets())
            .replace("{language}", self.language)
        )

    @staticmethod
    def question(args: ProposeArgs) -> str:
        return "\n".join(FactsText.lines(args.facts))


class Proposing:
    def __init__(self, sealing: Sealing, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.sealing = sealing
        self.transport = transport

    async def run(self, args: ProposeArgs) -> ProposeResult:
        prompt = ProposePrompt(args.language)
        reply = StructuredReply(OpenedAccount.client(args.account, self.sealing, self.transport), ProposeDraft)
        draft = await reply.ask(prompt.system(), prompt.question(args))
        evidence = FormEvidence(args.facts)
        standing = [(item.share, item.form) for item in draft.forms if evidence.stands(item.form)]
        dropped = [item.form.identity.name for item in draft.forms if not evidence.stands(item.form)]
        forms = CoreMarking.mark(standing)
        FormCodes.assign(forms)
        shares = {form.identity.code: share for share, form in standing}
        return ProposeResult(forms=forms, dropped=dropped, shares=shares, usage=reply.usage)
