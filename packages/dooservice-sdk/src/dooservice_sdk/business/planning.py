"""The Functional turning an understood change into configuration steps, each with its inverse.

It sees the request, the process form and the reading; it names every target by kind and
name, never by id. Before the plan is returned, each name is looked up on production
through the bridge: exactly one match, or the step is blocked and says why.
"""

from __future__ import annotations

import httpx
import msgspec

from dooservice_models import Environment
from dooservice_protocol import ConfigStep, PlanArgs, PlanResult, ProcessCase

from ..bridge import BridgeMode
from ..sealing import Sealing
from .bridges import BridgeOpener
from .keys import SlugKey
from .opened_account import OpenedAccount
from .reply import StructuredReply
from .resolution import InverseFilling, TargetResolution
from .texts import FactsText, FormText


class PlanDraft(msgspec.Struct):
    steps: list[ConfigStep] = msgspec.field(default_factory=list)
    new_case: ProcessCase | None = None
    needs_dev: bool = False


class PlanPrompt:
    system_text = (
        "You are the Functional consultant of one company's Odoo. Turn the confirmed change request into "
        "configuration steps, in order, each one a business sentence (`label`) and its Odoo terms: `action` is "
        "create, set_value, archive or restore; `kind` is what it touches, from the closed sets: {sets}; "
        "`target_name` is the record's name, exactly as the reading spells it for existing ones; `values` are the "
        'fields to write, where a reference to configuration is {"kind": ..., "name": ...}; `scope` is '
        '{"kind": ..., "name": ...} when the step applies to every document of a set (every partner of a category) '
        "and `kind` is then the document kind. Give every step its `inverse`, the step that undoes it; for a "
        "set_value the inverse writes the values back as the form and the reading say they are now. Write a "
        "`new_case` that proves the change, in the shape of the form's cases, when one is missing. Set `needs_dev` "
        "true and write no steps when the request needs code rather than configuration. Answer with JSON only: "
        '{"steps": [...], "new_case": {...} or null, "needs_dev": false}. '
        "Write labels in the language whose ISO 639-1 code is {language}."
    )

    def __init__(self, language: str) -> None:
        self.language = language or "en"

    def system(self) -> str:
        return self.system_text.replace("{sets}", FormText.closed_sets()).replace("{language}", self.language)

    @staticmethod
    def question(args: PlanArgs) -> str:
        lines = ["The process form:", FormText.json(args.form), *FactsText.lines(args.facts)]
        lines.append(f"Confirmed request: {args.context.title}\n{args.context.text}")
        return "\n".join(lines)


class Planning:
    def __init__(
        self, sealing: Sealing, bridges: BridgeOpener | None = None, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self.sealing = sealing
        self.bridges = bridges
        self.transport = transport

    async def resolved(self, steps: list[ConfigStep], environment: Environment | None, project_name: str) -> None:
        if self.bridges is None or environment is None:
            for step in steps:
                step.blocked_reason = "production could not be read to check the names"
                InverseFilling.complete(step)
            return
        async with self.bridges.open(environment, project_name, BridgeMode.READ) as session:
            await TargetResolution(session).resolve_all(steps)

    async def run(self, args: PlanArgs, environment: Environment | None = None, project_name: str = "") -> PlanResult:
        prompt = PlanPrompt(args.context.language)
        reply = StructuredReply(OpenedAccount.client(args.account, self.sealing, self.transport), PlanDraft)
        draft = await reply.ask(prompt.system(), prompt.question(args))
        if not draft.needs_dev:
            await self.resolved(draft.steps, environment, project_name)
        if draft.new_case is not None:
            draft.new_case.key = SlugKey.of(draft.new_case.key or draft.new_case.name, "case")
        return PlanResult(steps=draft.steps, new_case=draft.new_case, needs_dev=draft.needs_dev, usage=reply.usage)
