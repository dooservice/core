"""The agent carries the signed operation as it is and brings Odoo's answer back, refusals included."""

from __future__ import annotations

import json
import uuid

import pytest

from dooservice_models import Environment
from dooservice_models.container import ExecResult
from dooservice_protocol import EnvironmentMode
from dooservice_sdk.errors import OdooModuleMissingError
from dooservice_sdk.odoo.endpoint import OdooEndpoint


class Docker:
    def __init__(self, output: str) -> None:
        self.output = output
        self.sent: dict[str, str] = {}

    async def run_command(
        self, container_id: str, command: list[str], environment: dict[str, str] | None = None
    ) -> ExecResult:
        self.sent = environment or {}
        return ExecResult(exit_code=0, output=self.output)


ENVIRONMENT = Environment(
    id=uuid.uuid4(), name="shop", project_id=uuid.uuid4(), mode=EnvironmentMode.PRODUCTION, container_id="odoo-shop"
)


async def test_the_token_goes_as_it_is_and_a_refusal_comes_back_coded() -> None:
    docker = Docker(json.dumps({"ok": False, "code": "blocked", "error": "ir.config_parameter"}) + "\n200")

    reply = await OdooEndpoint(docker).ask(ENVIRONMENT, "claims.signature")

    assert docker.sent == {"DOOSERVICE_TOKEN": "claims.signature"}
    assert (reply.ok, reply.code) == (False, "blocked")


async def test_an_image_without_the_query_route_asks_for_a_renewal() -> None:
    with pytest.raises(OdooModuleMissingError):
        await OdooEndpoint(Docker("<html>Not Found</html>\n404")).ask(ENVIRONMENT, "t")
