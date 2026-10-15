"""After the checks pass: the module on the environment's database, its counts, and its commit."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from dooservice_models import Environment
from dooservice_protocol import BrainBuildArgs

from .adopted import AdoptedModels
from .commit import BuildCommit
from .constants import ACTING_KINDS, CHECK_ADOPTED, CHECK_ENVIRONMENT, CHECK_NO_MAIL, CHECK_QUIET
from .environment_install import EnvironmentInstall
from .fingerprint import AdoptedFingerprint
from .leak import KeyLeak
from .module_checks import ModuleChecks
from .names import BuildNames
from .outcome import BuildOutcome
from .placement import ModulePlacement
from .quiet import ModuleQuiet
from .reading import EnvironmentReading
from .session import StepResult

if TYPE_CHECKING:
    from ...sdk import DooServiceSDK


class BuildFinish:
    def __init__(
        self, sdk: DooServiceSDK, env_root: Path, addons_dir: Path, placement: ModulePlacement, key: str
    ) -> None:
        self.key = key
        self.sdk = sdk
        self.env_root = env_root
        self.addons_dir = addons_dir
        self.placement = placement

    async def run(
        self,
        args: BrainBuildArgs,
        environment: Environment,
        names: BuildNames,
        outcome: BuildOutcome,
        reading: EnvironmentReading,
        adopted: dict[str, dict],
    ) -> dict:
        acting = args.kind in ACTING_KINDS
        if acting and not outcome.check(CHECK_NO_MAIL, await self.no_mail(reading)):
            return outcome.fail("the environment would send mail; it has to be neutralized first")
        fingerprint = AdoptedFingerprint(reading, adopted)
        before = await fingerprint.take()
        quiet = ModuleQuiet(self.sdk.docker, environment.config.pg_db_name, reading)
        pool = self.sdk.config.pgdog.default_pool_size
        install = EnvironmentInstall(self.sdk.environments, self.env_root, pool, quiet)
        if not outcome.check(CHECK_ENVIRONMENT, await install.run(environment, names.module)):
            return outcome.fail("the module did not install on the environment's database")
        if acting and not outcome.check(CHECK_QUIET, install.quieted):
            return outcome.fail("what the module runs on its own could not be stopped in the preview")
        if adopted and not outcome.check(CHECK_ADOPTED, AdoptedFingerprint.compare(before, await fingerprint.take())):
            return outcome.fail("adopting changed data that was there before")
        module_dir = self.placement.host_dir
        models = ModuleChecks(module_dir).view_models() + AdoptedModels.of(adopted)
        counts = await reading.counts(sorted(set(models)))
        committing = BuildCommit(self.addons_dir)
        if await committing.leaks(KeyLeak(self.key), module_dir):
            return outcome.fail("the AI's key was found in what it wrote; nothing was committed")
        commit = await committing.make(module_dir, f"[ADD] {names.module}: {args.title}")
        if not commit:
            return outcome.fail("the module could not be committed")
        return outcome.ready(commit, counts)

    @staticmethod
    async def no_mail(reading: EnvironmentReading) -> StepResult:
        active = await reading.active_mail_servers()
        return StepResult(active == 0, f"{active} outgoing mail servers are active")
