"""The parts of a build that decide what is allowed: names, `x_` fields, view models, the AI's environment."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
import uuid

from dooservice_models.environment import Environment, EnvironmentConfig, EnvironmentMode
from dooservice_protocol import BrainBuildArgs, SealedAiAccount
from dooservice_sdk.brain.building.module_checks import ModuleChecks
from dooservice_sdk.brain.building.names import BuildNames
from dooservice_sdk.brain.building.odoo_steps import OdooSteps
from dooservice_sdk.brain.building.outcome import BuildOutcome
from dooservice_sdk.brain.building.placement import ModulePlacement
from dooservice_sdk.brain.building.session import StepResult
from dooservice_sdk.brain.building.steps import BuildSteps

KEY = "sk-ant-build-key-only-in-the-process"
VIEW = """<odoo><record id="v" model="ir.ui.view"><field name="name">x</field>
<field name="model">sale.order</field><field name="arch" type="xml"><list/></field></record></odoo>"""


def environment() -> Environment:
    config = EnvironmentConfig(pg_db_name="acme-dev", pg_db_user="acme_dev", pg_db_password="secret")
    return Environment(
        id=uuid.uuid4(),
        name="requests",
        project_id=uuid.uuid4(),
        mode=EnvironmentMode.DEVELOPMENT,
        odoo_version="19.0",
        config=config,
    )


def arguments(review: str = "") -> BrainBuildArgs:
    account = SealedAiAccount("anthropic", "claude-opus-5-5", "sealed", max_output_tokens=32000)
    return BrainBuildArgs(
        "acme",
        str(uuid.uuid4()),
        "r1",
        12,
        "Orders by channel",
        "A board",
        "I want a board",
        "view",
        "sale.order",
        account,
        "dooservice/request-12",
        "es",
        review,
    )


def test_the_scratch_database_and_role_are_their_own() -> None:
    names = BuildNames(environment(), 12)

    assert (names.module, names.database, names.role) == ("dooservice_request_12", "acmedev_req12", "acme_dev_req12")


def test_a_field_named_like_a_hand_made_one_is_found(tmp_path: Path) -> None:
    (tmp_path / "__manifest__.py").write_text("{}")
    (tmp_path / "models.py").write_text("from odoo import fields\nx_channel = fields.Char()\nchannel = fields.Char()\n")

    assert ModuleChecks(tmp_path).hand_made_fields() == ["x_channel"]


def test_the_models_of_the_new_views_are_read_from_their_xml(tmp_path: Path) -> None:
    (tmp_path / "views.xml").write_text(VIEW)

    assert ModuleChecks(tmp_path).view_models() == ["sale.order"]


def test_a_module_goes_where_the_project_keeps_its_own(tmp_path: Path) -> None:
    (tmp_path / "addons" / "custom" / "acme_sale").mkdir(parents=True)
    (tmp_path / "addons" / "custom" / "acme_sale" / "__manifest__.py").write_text("{}")

    placement = ModulePlacement(tmp_path, "dooservice_request_12")

    assert placement.container_dir == "/mnt/addons/custom"
    assert placement.host_dir == tmp_path / "addons" / "custom" / "dooservice_request_12"


def test_the_key_is_in_the_ais_environment_and_not_in_its_instructions(tmp_path: Path) -> None:
    session: Any = SimpleNamespace(workspace=SimpleNamespace(odoo_version="19.0"))
    steps = BuildSteps(
        session,
        KEY,
        ModulePlacement(tmp_path, "dooservice_request_12"),
        BuildNames(environment(), 12),
        BuildOutcome("b", "m"),
    )

    variables = steps.environment(arguments(review="Group by month too"))

    assert variables["ANTHROPIC_API_KEY"] == KEY
    assert KEY not in variables["DOOSERVICE_BUILD_PROMPT"]
    assert "Group by month too" in variables["DOOSERVICE_BUILD_PROMPT"]


async def test_tests_that_fail_fail_the_step_even_when_odoo_exits_0() -> None:
    class Session:
        async def run(self, command: list[str], timeout: int, environment: dict | None = None) -> StepResult:
            return StepResult(True, "INFO db odoo.tests.result: 1 failed, 0 error(s) of 4 tests")

    session: Any = Session()

    assert (await OdooSteps(session).test("dooservice_request_12")).passed is False


def test_a_failed_check_keeps_why() -> None:
    outcome = BuildOutcome("b", "dooservice_request_12")

    outcome.check("installs_on_scratch", StepResult(False, "ParseError in views.xml"))
    answer = outcome.fail("the module does not install")

    assert answer["state"] == "failed"
    assert answer["checks"][0] == {"name": "installs_on_scratch", "passed": False, "detail": "ParseError in views.xml"}
