"""What runs on its own is told what it may do, never sends mail, and is stopped in the preview.

An automation may add scheduled tasks and notices, a view may not; the environment must
send no mail; and what the module brings that runs by itself is stopped on the
environment's database before it restarts, found by the module's own XML ids.
"""

from __future__ import annotations

from typing import Any

from dooservice_protocol import BrainRequestKind
from dooservice_sdk.brain.building.finish import BuildFinish
from dooservice_sdk.brain.building.instructions import BuildInstructions
from dooservice_sdk.brain.building.quiet import ModuleQuiet

from .brain_reading import ScriptedReading


class Docker:
    def __init__(self) -> None:
        self.ran: list[list[str]] = []

    async def run_command(self, container: str, command: list[str]) -> Any:
        self.ran.append(command)
        return type("Result", (), {"exit_code": 0, "output": ""})()


def test_each_kind_is_told_what_it_may_add() -> None:
    view = BuildInstructions(BrainRequestKind.VIEW).text({})
    automation = BuildInstructions(BrainRequestKind.AUTOMATE).text({})
    adoption = BuildInstructions(BrainRequestKind.ADOPT).text({})

    assert "adds no automation" in view
    assert "scheduled tasks" in automation
    assert "x_ included" in adoption


async def test_an_environment_that_would_send_mail_stops_the_build() -> None:
    assert not (await BuildFinish.no_mail(ScriptedReading.of({"ir_mail_server": ["1"]}))).passed
    assert (await BuildFinish.no_mail(ScriptedReading.of({"ir_mail_server": ["0"]}))).passed


async def test_only_the_modules_own_tasks_and_automations_are_stopped() -> None:
    docker: Any = Docker()
    reading: Any = ScriptedReading.of({"relname = 'ir_cron'": ["1"], "relname = 'base_automation'": ["1"]})
    quiet = ModuleQuiet(docker, "acme_dev", reading)

    stopped = await quiet.stop("dooservice_request_12")

    assert stopped.passed
    sql = [command[-1] for command in docker.ran]
    assert sql == [
        "UPDATE ir_cron SET active = false WHERE id IN (SELECT res_id FROM ir_model_data "
        "WHERE module = 'dooservice_request_12' AND model = 'ir.cron')",
        "UPDATE base_automation SET active = false WHERE id IN (SELECT res_id FROM ir_model_data "
        "WHERE module = 'dooservice_request_12' AND model = 'base.automation')",
    ]
    assert not (await quiet.stop("x'; drop table ir_cron; --")).passed
