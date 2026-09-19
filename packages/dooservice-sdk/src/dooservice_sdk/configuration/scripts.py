"""A test written as steps rather than as code, run through the bridge.

A consultant does not program, so a test is a list of three kinds of step: what has to be
there before, what is done, and what should then be true. The runner turns each one into
a verb of the bridge and writes down what came back.

The whole script runs inside a transaction that is rolled back however it ends, so the
same steps can be run against a clone to prove a pass works and against production after
applying it, without leaving a record behind either time.
"""

from __future__ import annotations

import msgspec

from ..errors import BridgeVerbFailedError, ScriptStepError

GIVEN = "given"
DO = "do"
EXPECT = "expect"
EXPECT_COUNT = "expect_count"
STEP_KINDS = (GIVEN, DO, EXPECT, EXPECT_COUNT)


class StepReport(msgspec.Struct):
    position: int
    kind: str
    detail: str = ""
    ok: bool = True
    actual: object = None
    expected: dict = msgspec.field(default_factory=dict)
    error: str = ""


class ScriptReport(msgspec.Struct):
    name: str = ""
    passed: bool = False
    steps: list[StepReport] = msgspec.field(default_factory=list)
    failed_at: int = 0
    error: str = ""

    @property
    def failures(self) -> list[StepReport]:
        return [step for step in self.steps if not step.ok]


class ScriptRunner:
    """Runs one script and reports every step, stopping at the first that does not hold.

    Stopping matters: a script is a story — a customer, an order, a total — and once one
    line of it is false the rest is noise.
    """

    def __init__(self, bridge) -> None:
        self.bridge = bridge
        self.aliases: dict[str, dict] = {}

    async def run(self, script: dict) -> ScriptReport:
        report = ScriptReport(name=script.get("name", ""))
        steps = script.get("steps") or []
        async with self.bridge.script():
            for position, step in enumerate(steps, start=1):
                done = await self.step(position, step)
                report.steps.append(done)
                if not done.ok:
                    report.failed_at = position
                    report.error = done.error or "an expectation did not hold"
                    return report
        report.passed = True
        return report

    async def step(self, position: int, step: dict) -> StepReport:
        kind = next((name for name in STEP_KINDS if name in step), "")
        if not kind:
            raise ScriptStepError(position, f"a step has to be one of {', '.join(STEP_KINDS)}")
        body = dict(step[kind])
        try:
            match kind:
                case "given" | "do":
                    return await self.act(position, kind, body)
                case "expect":
                    return await self.expect(position, body)
                case _:
                    return await self.count(position, body)
        except BridgeVerbFailedError as error:
            return StepReport(position=position, kind=kind, ok=False, error=str(error), detail=self.describe(body))

    async def act(self, position: int, kind: str, body: dict) -> StepReport:
        model = body["model"]
        alias = body.pop("as", "")
        if "create" in body or "values" in body:
            values = self.resolved(body.get("create") or body.get("values") or {})
            answer = await self.bridge.call("create", model=model, values=values)
            self.remember(alias, model, answer["id"])
            return StepReport(position=position, kind=kind, detail=f"create {model}")
        if "write" in body:
            target = self.target(model, body)
            await self.bridge.call("write", model=model, values=self.resolved(body["write"]), **target)
            return StepReport(position=position, kind=kind, detail=f"write {model}")
        if "call" in body:
            target = self.target(model, body)
            await self.bridge.call("call", model=model, method=body["call"], args=body.get("args") or [], **target)
            return StepReport(position=position, kind=kind, detail=f"{body['call']} on {model}")
        raise ScriptStepError(position, "a step that does something has to create, write or call")

    async def expect(self, position: int, body: dict) -> StepReport:
        model = body["model"]
        target = self.target(model, body)
        answer = await self.bridge.call(
            "expect",
            model=model,
            field=body["field"],
            equals=body.get("equals"),
            contains=body.get("contains"),
            at_least=body.get("at_least"),
            at_most=body.get("at_most"),
            tolerance=body.get("tolerance", 0.0),
            **target,
        )
        return StepReport(
            position=position,
            kind=EXPECT,
            detail=f"{model}.{body['field']}",
            ok=answer["ok"],
            actual=answer["actual"],
            expected=answer["expected"],
        )

    async def count(self, position: int, body: dict) -> StepReport:
        answer = await self.bridge.call(
            "expect_count",
            model=body["model"],
            domain=body.get("domain") or [],
            equals=body.get("equals"),
            at_least=body.get("at_least"),
            at_most=body.get("at_most"),
        )
        return StepReport(
            position=position,
            kind=EXPECT_COUNT,
            detail=f"how many {body['model']}",
            ok=answer["ok"],
            actual=answer["actual"],
            expected=answer["expected"],
        )

    def target(self, model: str, body: dict) -> dict:
        """Which record a step is about: one an earlier step made, or one already there."""
        if "of" in body or "on" in body:
            alias = body.get("of") or body.get("on")
            known = self.aliases.get(alias)
            if known is None:
                raise ScriptStepError(0, f"the script never made anything called {alias}")
            return {"record_id": known["id"]}
        if "key" in body:
            return {"key": body["key"]}
        raise ScriptStepError(0, f"a step about {model} has to say which record, by name or by alias")

    def remember(self, alias: str, model: str, record_id: int) -> None:
        if alias:
            self.aliases[alias] = {"model": model, "id": record_id}

    def resolved(self, values: dict) -> dict:
        """`ref` points at something an earlier step made; `lookup` at something already
        there, and that one the bridge resolves by natural key on its own."""
        prepared = {}
        for field, value in values.items():
            if isinstance(value, dict) and "ref" in value:
                known = self.aliases.get(value["ref"])
                if known is None:
                    raise ScriptStepError(0, f"the script never made anything called {value['ref']}")
                prepared[field] = known["id"]
            elif isinstance(value, list):
                prepared[field] = [self.resolved(item) if isinstance(item, dict) else item for item in value]
            else:
                prepared[field] = value
        return prepared

    @staticmethod
    def describe(body: dict) -> str:
        return body.get("model", "")
