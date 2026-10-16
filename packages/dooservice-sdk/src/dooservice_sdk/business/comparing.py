"""The Cartographer comparing a template with a new customer's production.

What the company already does fits; what is missing is configured through change tickets;
what configuration cannot do is noted as development.
"""

from __future__ import annotations

import httpx

from dooservice_protocol import CompareArgs, CompareResult

from ..sealing import Sealing
from .opened_account import OpenedAccount
from .reply import StructuredReply
from .texts import FactsText, FormText


class ComparePrompt:
    system_text = (
        "You are the Cartographer. A consultant wants to bring a template process to a new company whose "
        "production was just read. Compare the template with the reading and sort every step, rule and case of "
        "the template into three lists of short business sentences: `fits` for what this company already does and "
        "has configured, `configure` for what needs configuration that does not exist yet (name the configuration "
        "kind), `development` for what cannot be done by configuration and needs code. Stand only on the reading; "
        "never guess what the company does. Answer with JSON only: "
        '{"fits": ["..."], "configure": ["..."], "development": ["..."]}. '
        "Write in the language whose ISO 639-1 code is {language}."
    )

    def __init__(self, language: str) -> None:
        self.language = language or "en"

    def system(self) -> str:
        return self.system_text.replace("{language}", self.language)

    @staticmethod
    def question(args: CompareArgs) -> str:
        return "\n".join(["The template:", FormText.json(args.template), *FactsText.lines(args.facts)])


class Comparing:
    def __init__(self, sealing: Sealing, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.sealing = sealing
        self.transport = transport

    async def run(self, args: CompareArgs) -> CompareResult:
        prompt = ComparePrompt(args.language)
        reply = StructuredReply(OpenedAccount.client(args.account, self.sealing, self.transport), CompareResult)
        result = await reply.ask(prompt.system(), prompt.question(args))
        result.usage = reply.usage
        return result
