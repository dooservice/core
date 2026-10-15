"""The steps a build runs in its container, each one a check, stopping at the first that fails."""

from __future__ import annotations

from dooservice_protocol import AiProvider, BrainBuildArgs

from .adopted import AdoptedModels, Adoption
from .constants import (
    CHECK_CODE_RESTORED,
    CHECK_INSTALLS,
    CHECK_NO_HAND_FIELDS,
    CHECK_TESTS,
    CHECK_WRITTEN,
    KEY_VARIABLES,
)
from .module_checks import ModuleChecks
from .names import BuildNames
from .odoo_steps import OdooSteps
from .outcome import BuildOutcome
from .placement import ModulePlacement
from .prompt import BuildPrompt
from .restore import AdoptedCodeRestore
from .secret_hints import SecretHints
from .session import BuildSession, StepResult


class BuildSteps:
    def __init__(
        self,
        session: BuildSession,
        key: str,
        placement: ModulePlacement,
        names: BuildNames,
        outcome: BuildOutcome,
        adoption: Adoption | None = None,
    ) -> None:
        self.odoo = OdooSteps(session)
        self.adoption = adoption or Adoption()
        self.adopted = self.adoption.facts
        self.key = key
        self.placement = placement
        self.names = names
        self.outcome = outcome
        self.version = session.workspace.odoo_version

    def environment(self, args: BrainBuildArgs) -> dict[str, str]:
        """What the AI's process gets, its key among it: in its environment and nowhere else."""
        account = args.account
        prompt = BuildPrompt(args, self.names.module, self.placement.container_dir, self.version, self.adopted)
        return {
            "DOOSERVICE_BUILD_PROVIDER": account.provider,
            "DOOSERVICE_BUILD_MODEL": account.model,
            "DOOSERVICE_BUILD_BASE_URL": account.base_url,
            "DOOSERVICE_BUILD_KEY": self.key,
            KEY_VARIABLES[AiProvider(account.provider)]: self.key,
            "DOOSERVICE_BUILD_MAX_OUTPUT_TOKENS": str(account.max_output_tokens),
            "DOOSERVICE_BUILD_MODULE": self.names.module,
            "DOOSERVICE_BUILD_DIR": self.placement.container_dir,
            "DOOSERVICE_BUILD_PROMPT": prompt.text(),
        }

    async def run(self, args: BrainBuildArgs, modules: list[str]) -> bool:
        prepared = await self.odoo.prepare(modules)
        if not prepared.passed:
            self.outcome.fail(f"the scratch database could not be prepared: {prepared.tail}")
            return False
        written, report = await self.odoo.write(self.environment(args))
        self.outcome.written_by(report)
        checks = ModuleChecks(self.placement.host_dir)
        if not self.outcome.check(CHECK_WRITTEN, StepResult(written.passed and checks.written(), written.output)):
            self.outcome.fail(str(report.get("changes") or "the AI did not write the module"))
            return False
        hand_made = sorted(set(checks.hand_made_fields()) - AdoptedModels.field_names(self.adopted))
        if not self.outcome.check(CHECK_NO_HAND_FIELDS, StepResult(not hand_made, ", ".join(hand_made))):
            self.outcome.fail("the module defines fields named like hand-made ones")
            return False
        if not self.outcome.check(
            CHECK_CODE_RESTORED, AdoptedCodeRestore(self.placement.host_dir, self.adoption.originals).run()
        ):
            self.outcome.fail("the adopted code could not be put back where the AI left its markers")
            return False
        self.outcome.result.secret_hints = SecretHints().find(self.adoption.originals)
        if not self.outcome.check(CHECK_INSTALLS, await self.odoo.install(self.names.module)):
            self.outcome.fail("the module does not install")
            return False
        if not self.outcome.check(CHECK_TESTS, await self.odoo.test(self.names.module)):
            self.outcome.fail("the module's tests do not pass")
            return False
        return True
