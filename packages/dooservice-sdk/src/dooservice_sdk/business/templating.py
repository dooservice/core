"""A reviewed form made into a template for the library: the customer's names become placeholders.

The model replaces proper names, figures and the names of this customer's configuration
with placeholders such as «the wholesale journal» or «an amount», and lists what it
replaced, so a person can check that nothing of the customer stays before it is saved.
"""

from __future__ import annotations

import httpx
import msgspec

from dooservice_protocol import ProcessFormData, TemplateArgs, TemplateResult

from ..sealing import Sealing
from .opened_account import OpenedAccount
from .reply import StructuredReply
from .texts import FormText


class TemplateDraft(msgspec.Struct):
    form: ProcessFormData
    replaced: list[str] = msgspec.field(default_factory=list)


class TemplatePrompt:
    system_text = (
        "You are the Cartographer, turning one company's reviewed process form into a template any company of its "
        "kind could start from. Keep the structure, the steps, the rules and the cases. Replace every proper name "
        "— the company, its people, its journals, categories, teams, warehouses, terms and products — with a "
        "placeholder in angle brackets that says what it is: «<the wholesale sales journal>», «<the wholesale "
        "customer category>». Replace every figure of this company — amounts, percentages, counts — with a "
        "placeholder such as «<an amount>» or «<a percentage>». Set every `config` origin to to_create, empty "
        "`assignee` in roles and `value` in kpis, and clear `code`, `volume`, `last_run` and `since`. List in "
        "`replaced` every proper name and figure you replaced, exactly as it was written. Answer with JSON only: "
        '{"form": {...}, "replaced": ["..."]}. Write in the language whose ISO 639-1 code is {language}.'
    )

    def __init__(self, language: str) -> None:
        self.language = language or "en"

    def system(self) -> str:
        return self.system_text.replace("{language}", self.language)

    @staticmethod
    def question(args: TemplateArgs) -> str:
        return "The process form:\n" + FormText.json(args.form)


class Templating:
    def __init__(self, sealing: Sealing, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.sealing = sealing
        self.transport = transport

    @staticmethod
    def still_named(form: ProcessFormData, replaced: list[str]) -> list[str]:
        """What the model said it replaced but still appears in the template, for the reviewer to see."""
        text = FormText.json(form)
        return [name for name in replaced if name and name in text]

    async def run(self, args: TemplateArgs) -> TemplateResult:
        prompt = TemplatePrompt(args.language)
        reply = StructuredReply(OpenedAccount.client(args.account, self.sealing, self.transport), TemplateDraft)
        draft = await reply.ask(prompt.system(), prompt.question(args))
        draft.form.identity.code = ""
        draft.form.identity.is_core = False
        replaced = [name for name in draft.replaced if name not in self.still_named(draft.form, draft.replaced)]
        return TemplateResult(form=draft.form, replaced=replaced, usage=reply.usage)
