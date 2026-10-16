"""The cases of a process rehearsed on the test copy, after a plan when one comes. Never AI.

The copy is made or reused, the plan is applied to it and committed, and the cases run in
test mode, each rolled back. A copy a plan was applied to is forgotten afterwards, so the
next rehearsal starts from production again.
"""

from __future__ import annotations

from dooservice_models import Environment
from dooservice_protocol import RunArgs, RunResult

from ..bridge import BridgeMode
from .bridges import BridgeOpener
from .case_runner import CaseRunner
from .config_applier import ConfigApplier
from .errors import CopyNotMadeError, StepBlockedError
from .test_copy import TestCopy


class CaseRehearsal:
    def __init__(self, bridges: BridgeOpener, copy: TestCopy) -> None:
        self.bridges = bridges
        self.copy = copy

    async def run(self, args: RunArgs, environment: Environment, project_name: str) -> RunResult:
        try:
            copy_at = await self.copy.ensure(environment, args.refresh_copy)
        except CopyNotMadeError as error:
            return RunResult(error=str(error))
        database = TestCopy.name(environment)
        result = RunResult(copy_at=copy_at)
        if args.config_plan:
            self.copy.forget()
            async with self.bridges.open(environment, project_name, BridgeMode.APPLY, database) as session:
                try:
                    await ConfigApplier(session).apply(args.config_plan)
                except StepBlockedError as error:
                    result.error = str(error)
                    return result
            result.applied = True
        wanted = set(args.case_keys)
        cases = [case for case in args.form.cases if not wanted or case.key in wanted]
        async with self.bridges.open(environment, project_name, BridgeMode.TEST, database) as session:
            result.cases = await CaseRunner(session).run(cases)
        result.passed = sum(1 for run in result.cases if run.passed)
        result.failed = len(result.cases) - result.passed
        return result
