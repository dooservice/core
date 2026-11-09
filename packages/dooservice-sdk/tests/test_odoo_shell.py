"""An agent of AI reaches an environment's Odoo through one fixed program per operation:
the answer comes back from the marked line, Odoo's refusal becomes a coded failure, and a
call that would change production never starts a shell."""

from __future__ import annotations

import json
import uuid

import pytest

from dooservice_models import Environment
from dooservice_models.container import ExecResult
from dooservice_protocol import EnvironmentMode, OdooOperation, OdooQueryArgs
from dooservice_sdk.errors import OdooQueryFailedError, ProductionReadOnlyError
from dooservice_sdk.odoo.constants import MARK, MAX_ROWS
from dooservice_sdk.odoo.shell import OdooShell


class Docker:
    def __init__(self, output: str) -> None:
        self.output = output
        self.ran: list[dict[str, str]] = []

    async def run_command(
        self, container_id: str, command: list[str], environment: dict[str, str] | None = None
    ) -> ExecResult:
        self.ran.append(environment or {})
        return ExecResult(exit_code=0, output=self.output)


def environment(mode: EnvironmentMode) -> Environment:
    return Environment(id=uuid.uuid4(), name="shop", project_id=uuid.uuid4(), mode=mode, container_id="odoo-shop")


async def test_the_answer_is_read_from_the_marked_line_and_the_request_never_becomes_code() -> None:
    docker = Docker(f"odoo warming up\n{MARK}{json.dumps({'ok': True, 'answer': {'count': 3}})}\n")
    query = OdooQueryArgs(environment_id="e", operation=OdooOperation.SEARCH_READ, model="res.partner", limit=10_000)
    assert await OdooShell(docker).run(environment(EnvironmentMode.DEVELOPMENT), query) == {"count": 3}
    request = json.loads(docker.ran[0]["DOOSERVICE_REQUEST"])
    assert request["limit"] == MAX_ROWS
    assert request["commit"] is False
    assert "res.partner" not in docker.ran[0]["DOOSERVICE_PROGRAM"]


async def test_odoo_refusing_is_a_coded_failure_and_production_is_never_changed() -> None:
    refused = Docker(f"{MARK}{json.dumps({'ok': False, 'error': 'KeyError: no.model'})}")
    query = OdooQueryArgs(environment_id="e", operation=OdooOperation.FIELDS, model="no.model")
    with pytest.raises(OdooQueryFailedError, match=r"no\.model"):
        await OdooShell(refused).run(environment(EnvironmentMode.DEVELOPMENT), query)

    untouched = Docker("")
    call = OdooQueryArgs(environment_id="e", operation=OdooOperation.CALL, model="res.partner", method="write")
    with pytest.raises(ProductionReadOnlyError):
        await OdooShell(untouched).run(environment(EnvironmentMode.PRODUCTION), call)
    assert untouched.ran == []
