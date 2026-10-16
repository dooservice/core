"""Support answering a question or an incident from the reviewed process, and nothing else.

With no reviewed form the model is not asked. An answer that cites no step, or says the
form does not cover it, leaves the question for a consultant. The record's shape, when the
ticket came from one, is read through the bridge and shown as states and flags only.
"""

from __future__ import annotations

import httpx
import msgspec

from dooservice_models import Environment
from dooservice_protocol import HISTORY_TURNS_MAX, AnswerArgs, AnswerResult, AnswerSource, ProcessFormData

from ..bridge import BridgeMode
from ..sealing import Sealing
from .bridges import BridgeOpener
from .diagnosis import RecordDiagnosis, RecordReference
from .opened_account import OpenedAccount
from .reply import StructuredReply
from .texts import FormText


class AnswerDraft(msgspec.Struct):
    text: str = ""
    sources: list[AnswerSource] = msgspec.field(default_factory=list)
    resolved_question: bool = False


class AnswerPrompt:
    system_text = (
        "You are Support for the people who use one company's Odoo. Answer only from the reviewed process form "
        "given: the company's consultants reviewed it. You see no record; when a record's shape is given, it is "
        "only states, whether links are set, and flags: reason from it, never guess what it holds. Never answer "
        "about a particular customer, amount or document number. Plain business words, short. Cite the steps your "
        "answer stands on as sources. If the form does not answer the question, say so in one sentence, cite "
        'nothing and set resolved_question false: never guess. Answer with JSON only: {"text": "...", '
        '"sources": [{"process_code": "...", "step_order": 1, "title": "..."}], "resolved_question": true}. '
        "Write in the language whose ISO 639-1 code is {language}."
    )

    def __init__(self, language: str) -> None:
        self.language = language or "en"

    def system(self) -> str:
        return self.system_text.replace("{language}", self.language)

    @staticmethod
    def question(args: AnswerArgs, form: ProcessFormData) -> str:
        context = args.context
        lines = ["The reviewed process form:", FormText.json(form)]
        if context.record_shape:
            lines.append(
                "Shape of the record the ticket was opened from: " + msgspec.json.encode(context.record_shape).decode()
            )
        if context.history:
            lines.append("Earlier in this ticket:")
            lines += [f"{turn.author}: {turn.text}" for turn in context.history[-HISTORY_TURNS_MAX:]]
        lines.append(f"Ticket ({context.kind}): {context.title}\n{context.text}")
        return "\n".join(lines)


class Answering:
    def __init__(
        self, sealing: Sealing, bridges: BridgeOpener | None = None, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self.sealing = sealing
        self.bridges = bridges
        self.transport = transport

    async def diagnose(self, args: AnswerArgs, environment: Environment | None, project_name: str) -> None:
        reference = RecordReference(args.record_ref)
        if self.bridges is None or environment is None or reference.kind is None:
            return
        async with self.bridges.open(environment, project_name, BridgeMode.READ) as session:
            args.context.record_shape = await RecordDiagnosis(session).shape(reference)

    async def run(
        self, args: AnswerArgs, environment: Environment | None = None, project_name: str = ""
    ) -> AnswerResult:
        form = args.context.process_form
        if form is None:
            return AnswerResult(resolved_question=False)
        await self.diagnose(args, environment, project_name)
        prompt = AnswerPrompt(args.context.language)
        reply = StructuredReply(OpenedAccount.client(args.account, self.sealing, self.transport), AnswerDraft)
        draft = await reply.ask(prompt.system(), prompt.question(args, form))
        orders = {step.order: step.action for step in form.steps}
        cited = [source.step_order for source in draft.sources if source.step_order in orders]
        sources = [AnswerSource(form.identity.code, order, orders[order]) for order in cited]
        return AnswerResult(
            text=draft.text,
            sources=sources,
            diagnosis=RecordDiagnosis.summary(args.context.record_shape),
            resolved_question=draft.resolved_question and bool(sources),
            usage=reply.usage,
        )
