"""Views, automations and adoptions are built from a request; a development fails before any model is asked."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
import uuid

import pytest

from dooservice_models.environment import Environment, EnvironmentConfig, EnvironmentMode
from dooservice_protocol import BrainBuildArgs, SealedAiAccount
from dooservice_sdk.brain.building import BrainBuilder, builder as builder_module


async def test_a_development_is_not_built(monkeypatch: pytest.MonkeyPatch) -> None:
    environment = Environment(
        id=uuid.uuid4(),
        name="requests",
        project_id=uuid.uuid4(),
        mode=EnvironmentMode.DEVELOPMENT,
        odoo_version="19.0",
        config=EnvironmentConfig(pg_db_name="acme_dev"),
    )

    async def get(environment_id: uuid.UUID) -> Environment:
        return environment

    monkeypatch.setattr(builder_module.EnvironmentRepository, "get", staticmethod(get))
    account = SealedAiAccount("anthropic", "claude-opus-5-5", "sealed")
    args = BrainBuildArgs(
        "acme", str(environment.id), "r1", 3, "Integrate", "", "Connect the bank", "build", "", account, "b"
    )
    nothing: Any = SimpleNamespace()

    answer = await BrainBuilder(nothing, nothing, nothing, nothing).run(args)

    assert (answer["state"], answer["error"]) == (
        "failed",
        "this kind of request is built in a console, not from the assistant",
    )
