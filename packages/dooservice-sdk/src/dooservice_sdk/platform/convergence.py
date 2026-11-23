"""Taking this server to its platform: download everything, take the pins once the agent
runs their release, then the shared containers one by one, then the environments due. A step
that fails is put back, remembered so it is not tried every hour, and stops the rest."""

from __future__ import annotations

import contextlib
import logging

from dooservice_transport.protocol.server_state import ConvergenceState, PlatformState

from ..console import ConsoleManager
from ..errors import EnvironmentHeldError, PlatformError
from ..sdk import DooServiceSDK
from ..status import EnvironmentAddresses, StatusCard, StatusCase, StatusRound
from .downloads import PlatformDownloads
from .environments import EnvironmentImages
from .infrastructure import InfrastructureUpdate
from .report import ConvergenceRequest, PlatformReport

log = logging.getLogger(__name__)


class PlatformConvergence:
    def __init__(self, sdk: DooServiceSDK, consoles: ConsoleManager | None = None) -> None:
        self.sdk = sdk
        self.consoles = consoles
        self.state = PlatformState(applied=sdk.pins.platform)

    async def converge(self, request: ConvergenceRequest) -> PlatformState:
        release = request.release
        self.state = PlatformState(
            applied=self.sdk.pins.platform, target=release.platform, state=ConvergenceState.DOWNLOADING
        )
        if not release.platform or release.images.empty:
            return await self.finish(ConvergenceState.UP_TO_DATE)
        if not request.reached and self.sdk.pins.platform != release.platform:
            return await self.finish(ConvergenceState.NOT_REACHED)
        downloads = PlatformDownloads(self.sdk.docker, self.sdk.config.data_dir)
        blocked = downloads.room_left() or await downloads.fetch(release.images)
        if blocked:
            self.state.blocked_by = blocked
            return await self.finish(ConvergenceState.BLOCKED)
        if not request.agent_ready:
            return await self.finish(ConvergenceState.WAITING_AGENT)
        for name in self.sdk.pins.adopt(release.platform, release.images):
            await self.sdk.docker.remove_unused(name)
        may_cut = request.in_window or release.urgent
        waiting = await self.infrastructure(may_cut)
        if not waiting and not self.state.failed_step:
            waiting = await self.environments(request.in_window, release.urgent)
        return await self.finish(ConvergenceState.WAITING_WINDOW if waiting else ConvergenceState.UP_TO_DATE)

    async def infrastructure(self, may_cut: bool) -> bool:
        update = InfrastructureUpdate(self.sdk.docker, self.sdk.bootstrap)
        for component in await update.outdated():
            if self.sdk.pins.failed(component):
                self.state.failed_step = component
                continue
            if not may_cut:
                return True
            try:
                await self.in_maintenance(update, component)
            except PlatformError as failure:
                log.error("%s", failure)
                self.sdk.pins.fail(component)
                self.state.failed_step = component
                return False
        return False

    async def in_maintenance(self, update: InfrastructureUpdate, component: str) -> None:
        """Every address says the server is in maintenance while a shared container is replaced."""
        board = self.sdk.status
        board.maintenance = True
        try:
            await StatusRound(self.sdk.docker, board).run()
            await update.apply(component)
        finally:
            board.maintenance = False
            board.nudge()

    async def shared_now(self) -> None:
        """The shared containers onto their pins now, when somebody asked: the environments
        keep waiting for a deploy or the window, as each one would."""
        await self.infrastructure(may_cut=True)

    async def environments(self, may_cut: bool, urgent: bool) -> bool:
        """Whether an environment still waits for the window: urgent or not, it is never cut outside it."""
        images = self.images()
        due = [environment for environment in await images.pending() if images.due(environment, urgent)]
        if due and not may_cut:
            return True
        for environment in due:
            try:
                async with self.holding(str(environment.id)):
                    addresses = EnvironmentAddresses.of(environment)
                    self.sdk.status.hold(addresses, StatusCard(StatusCase.UPDATING))
                    try:
                        if not await images.renew(environment):
                            self.state.failed_step = f"environment {environment.name}"
                            log.warning("%s did not come up; the others wait for the next round", environment.name)
                            return False
                    finally:
                        self.sdk.status.release(addresses)
            except EnvironmentHeldError:
                log.info("%s has a console open; its new image waits for the next round", environment.name)
        return False

    def images(self) -> EnvironmentImages:
        return EnvironmentImages(self.sdk.docker, self.sdk.environments, self.sdk.backups, self.sdk.pins)

    def holding(self, environment_id: str):
        return self.consoles.holds.deploying(environment_id) if self.consoles else contextlib.nullcontext()

    async def live(self) -> PlatformState:
        """The last round's report, with what each environment runs measured again now."""
        self.state = await PlatformReport(self.sdk, self.images()).live(self.state)
        return self.state

    async def finish(self, state: ConvergenceState) -> PlatformState:
        """Each round, pinned images get their names back and consoles the images they need."""
        for name, reference in self.sdk.pins.document.aliases().items():
            if await self.sdk.docker.image_id(name) or await self.sdk.docker.image_id(reference):
                await self.sdk.docker.ensure_image(name)
        if self.consoles is not None and self.consoles.images is not None:
            await self.consoles.images.refresh()
        report = PlatformReport(self.sdk, self.images())
        self.state = await report.complete(self.state, state)
        return self.state
