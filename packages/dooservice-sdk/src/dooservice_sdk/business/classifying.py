"""Reception reading a new ticket: what kind it is, how far it reaches, and which process it is about."""

from __future__ import annotations

import httpx
import msgspec

from dooservice_protocol import ClassifyArgs, ClassifyResult, TicketKind

from ..sealing import Sealing
from .opened_account import OpenedAccount
from .reply import StructuredReply


class ClassifyDraft(msgspec.Struct):
    kind: str
    level: int = 0
    process_code: str = ""
    step_order: int = 0
    duplicate_of_hint: str = ""


class ClassifyPrompt:
    system_text = (
        "You are Reception for one company's Odoo. A person opened a ticket; read it and say what it is. "
        "`kind`: question (how something is done), incident (something did not go as expected), change (the system "
        "should do something different), report (figures or a listing). `level` 0 to 3: 0 answered from the "
        "processes, 1 needs a consultant's word, 2 a configuration change, 3 development. `process_code` and "
        "`step_order` name the reviewed process and step it is about, from the list given, or stay empty. "
        "`duplicate_of_hint` is the title of an open ticket about the same thing, or empty. You see no record: "
        "only the texts people wrote and the screen they were on. Answer with JSON only: "
        '{"kind": "...", "level": 0, "process_code": "", "step_order": 0, "duplicate_of_hint": ""}.'
    )

    def system(self) -> str:
        return self.system_text

    @staticmethod
    def question(args: ClassifyArgs) -> str:
        lines = ["Reviewed processes, code | name | area | steps:"]
        lines += [f"{form.code} | {form.name} | {form.area} | {' / '.join(form.steps)}" for form in args.forms_index]
        if args.open_tickets_titles:
            lines.append("Open tickets: " + " | ".join(args.open_tickets_titles))
        context = args.context
        lines.append(
            f"Ticket #{context.number} opened as {context.kind} from the screen of {context.screen_model or '-'}"
        )
        lines.append(f"Title: {context.title}")
        lines.append(f"Text: {context.text}")
        return "\n".join(lines)


class Classifying:
    def __init__(self, sealing: Sealing, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.sealing = sealing
        self.transport = transport

    async def run(self, args: ClassifyArgs) -> ClassifyResult:
        prompt = ClassifyPrompt()
        reply = StructuredReply(OpenedAccount.client(args.account, self.sealing, self.transport), ClassifyDraft)
        draft = await reply.ask(prompt.system(), prompt.question(args))
        known = {form.code for form in args.forms_index}
        kind = draft.kind if draft.kind in TicketKind.__members__.values() else args.context.kind
        return ClassifyResult(
            kind=kind,
            level=min(max(draft.level, 0), 3),
            process_code=draft.process_code if draft.process_code in known else "",
            step_order=draft.step_order if draft.process_code in known else 0,
            duplicate_of_hint=draft.duplicate_of_hint if draft.duplicate_of_hint in args.open_tickets_titles else "",
            usage=reply.usage,
        )
