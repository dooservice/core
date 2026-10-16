"""The Cartographer interviewing a consultant, one question at a time, to fill a form with no production.

Every answer goes to one field of the same form; what nobody answers stays an open
question. The model asks the next question; it never fills a field on its own.
"""

from __future__ import annotations

import httpx

from dooservice_protocol import InterviewArgs, InterviewResult

from ..sealing import Sealing
from .opened_account import OpenedAccount
from .reply import StructuredReply
from .texts import FormText


class InterviewPrompt:
    system_text = (
        "You are the Cartographer, interviewing a consultant to complete a process form for a company that has no "
        "production to read yet. Look at the form and the answers given so far, and ask the one next question "
        "that fills an empty field a reviewed form needs: scope first, then roles, then each step's control and "
        "configuration, then rules. `section` is the form section, `field_path` the field the answer goes to, as "
        "`steps[2].control` or `scope.trigger`. Ask in plain business words, one question. When nothing needed is "
        "missing, set done true and ask nothing. Never fill a field yourself. The form's structure:\n{outline}\n"
        'Answer with JSON only: {"question": "...", "section": "...", "field_path": "...", "done": false}. '
        "Write in the language whose ISO 639-1 code is {language}."
    )

    def __init__(self, language: str) -> None:
        self.language = language or "en"

    def system(self) -> str:
        return self.system_text.replace("{outline}", FormText.outline()).replace("{language}", self.language)

    @staticmethod
    def question(args: InterviewArgs) -> str:
        lines = ["The form so far:", FormText.json(args.form)]
        if args.answers:
            lines.append("Answers given in this interview:")
            lines += [
                f"{answer.field_path}: {answer.answer or '(no answer: leave it as an open question)'}"
                for answer in args.answers
            ]
        return "\n".join(lines)


class Interviewing:
    def __init__(self, sealing: Sealing, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.sealing = sealing
        self.transport = transport

    async def run(self, args: InterviewArgs) -> InterviewResult:
        prompt = InterviewPrompt(args.language)
        reply = StructuredReply(OpenedAccount.client(args.account, self.sealing, self.transport), InterviewResult)
        result = await reply.ask(prompt.system(), prompt.question(args))
        result.usage = reply.usage
        return result
