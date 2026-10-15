"""One request built as a module in a development environment, never on real data.

The working copy goes back to the commit the environment runs. On a scratch database
with the project's modules and no records, the AI writes the module and its tests; the
platform checks it, installs it on the environment's database for the preview, counts
what its screens show, and commits it for `code.publish`. Views, automations and the
adoption of what was made by hand are built here; anything further stays in a console.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID

from dooservice_db_agent import EnvironmentRepository, ProjectRepository
from dooservice_models import Environment, EnvironmentMode, Project
from dooservice_protocol import BrainBuildArgs, BrainRequestKind

from ...bootstrap.postgres import PostgresProvisioning
from ..store import BrainStore
from .adopted import AdoptedFacts, Adoption
from .constants import BUILT_KINDS
from .finish import BuildFinish
from .names import BuildNames
from .outcome import BuildOutcome
from .placement import ModulePlacement
from .reading import EnvironmentReading
from .scratch import ScratchDatabase
from .steps import BuildSteps
from .workshop import BuildWorkshop
from .workspace import BuildWorkspace

if TYPE_CHECKING:
    from dooservice_git.checkout import Reading

    from ...console import ConsoleManager
    from ...sdk import DooServiceSDK
    from ...sealing import Sealing


class BrainBuilder:
    def __init__(self, sdk: DooServiceSDK, consoles: ConsoleManager, sealing: Sealing, reading: Reading) -> None:
        self.sdk = sdk
        self.consoles = consoles
        self.sealing = sealing
        self.reading = reading

    async def run(self, args: BrainBuildArgs) -> dict:
        environment = await EnvironmentRepository.get(UUID(args.environment_id))
        names = BuildNames(environment, args.number)
        outcome = BuildOutcome(args.branch, names.module)
        if args.kind not in BUILT_KINDS:
            return outcome.fail("this kind of request is built in a console, not from the assistant")
        project = await ProjectRepository.get_by_id(environment.project_id)
        if environment.mode != EnvironmentMode.DEVELOPMENT or not environment.has_repository or not environment.commit:
            return outcome.fail("requests are built in a development environment with a repository")
        async with self.consoles.holds.deploying(str(environment.id)):
            backend = await self.sdk.git.backend()
            await backend.fetch.checkout(project.name, environment.name, environment.commit, self.reading)
        reading = EnvironmentReading(self.sdk.docker, environment.config.pg_db_name)
        adoption = await AdoptedFacts.of_build(args, BrainStore(self.sdk.config.projects_dir, project.name), reading)
        if args.kind == BrainRequestKind.ADOPT and not adoption.facts:
            return outcome.fail("nothing made by hand was found to adopt")
        modules = await reading.installed_modules()
        placement = ModulePlacement(self.env_root(project, environment), names.module)
        key = self.sealing.open(args.account.sealed_key)
        if not await self.build(args, project, environment, names, outcome, modules, placement, key, adoption):
            return outcome.answer()
        root = self.env_root(project, environment)
        addons_dir = self.sdk.git.where.addons_dir(project.name, environment.name)
        finish = BuildFinish(self.sdk, root, addons_dir, placement, key)
        return await finish.run(args, environment, names, outcome, reading, adoption.facts)

    async def build(
        self,
        args: BrainBuildArgs,
        project: Project,
        environment: Environment,
        names: BuildNames,
        outcome: BuildOutcome,
        modules: list[str],
        placement: ModulePlacement,
        key: str,
        adoption: Adoption,
    ) -> bool:
        addons_dir = self.sdk.git.where.addons_dir(project.name, environment.name)
        scratch = ScratchDatabase(PostgresProvisioning(self.sdk.docker), self.sdk.environments.pgdog, names)
        remote = f"git@github.com:{project.repo_full_name}.git" if project.repo_full_name else None
        workshop = BuildWorkshop(self.sdk.docker, self.consoles.holds, scratch, addons_dir, remote)
        workspace = BuildWorkspace(self.sdk, project, environment, names).of(scratch, str(addons_dir))
        async with workshop.open(workspace, self.consoles.sessions_dir() / names.session) as session:
            steps = BuildSteps(session, key, placement, names, outcome, adoption)
            return await steps.run(args, modules)

    def env_root(self, project: Project, environment: Environment) -> Path:
        return self.sdk.config.projects_dir / project.name / environment.name
