"""Reception reading a change request back before anything is prepared: what, whom, how far."""

from __future__ import annotations

import httpx
import msgspec

from dooservice_protocol import UnderstandArgs, UnderstandResult
from dooservice_protocol.constants import MONEY_KINDS, PLAN_STEPS_WITHOUT_APPROVAL

from ..sealing import Sealing
from .opened_account import OpenedAccount
from .reply import StructuredReply
from .texts import FormText


class UnderstandDraft(msgspec.Struct):
    summary: str = ""
    affects_count: int = 0
    process_code: str = ""
    kinds_touched: list[str] = msgspec.field(default_factory=list)
    steps_estimate: int = 0


class UnderstandPrompt:
    system_text = (
        "You are Reception for one company's Odoo. A person asked for a change; read it back to them in plain "
        "business words, two or three sentences, so they can confirm it is what they meant: what will change, whom "
        "or how many records it affects (from the figures in the form, as a count only), and that it is rehearsed "
        "on a copy, approved by their consultant and applied in the night window. Name the process it belongs to "
        "by its code when a form is given. Say which configuration kinds the change would touch, from this closed "
        "set: {kinds}, and roughly how many configuration steps it takes. Answer with JSON only: "
        '{"summary": "...", "affects_count": 0, "process_code": "", "kinds_touched": [], "steps_estimate": 0}. '
        "Write in the language whose ISO 639-1 code is {language}."
    )

    def __init__(self, language: str) -> None:
        self.language = language or "en"

    def system(self) -> str:
        return self.system_text.replace("{language}", self.language).replace("{kinds}", FormText.closed_sets())

    @staticmethod
    def question(args: UnderstandArgs) -> str:
        context = args.context
        lines = []
        if context.process_form is not None:
            lines += ["The process form it seems to be about:", FormText.json(context.process_form)]
        lines.append(f"Request from the screen of {context.screen_model or '-'}: {context.title}\n{context.text}")
        return "\n".join(lines)


class Understanding:
    def __init__(self, sealing: Sealing, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.sealing = sealing
        self.transport = transport

    async def run(self, args: UnderstandArgs) -> UnderstandResult:
        prompt = UnderstandPrompt(args.context.language)
        reply = StructuredReply(OpenedAccount.client(args.account, self.sealing, self.transport), UnderstandDraft)
        draft = await reply.ask(prompt.system(), prompt.question(args))
        form = args.context.process_form
        code = form.identity.code if form is not None else draft.process_code
        touches_money = bool(set(draft.kinds_touched) & {str(kind) for kind in MONEY_KINDS})
        return UnderstandResult(
            summary=draft.summary,
            affects_count=max(draft.affects_count, 0),
            process_code=code,
            needs_plan_approval=touches_money or draft.steps_estimate > PLAN_STEPS_WITHOUT_APPROVAL,
            usage=reply.usage,
        )
