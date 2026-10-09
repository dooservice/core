"""What a round of convergence tells the platform, on every heartbeat until the next."""

from __future__ import annotations

from dooservice_transport.protocol.server_state import ConvergenceState, PlatformState
from dooservice_transport.releases import ReleaseManifest
import msgspec

from ..sdk import DooServiceSDK
from .environments import EnvironmentImages
from .infrastructure import InfrastructureUpdate


class ConvergenceRequest(msgspec.Struct, frozen=True):
    """`reached` whether the rollout got to this server, `agent_ready` whether the agent
    runs the release the images came with, `in_window` whether it may cut anything off."""

    release: ReleaseManifest
    reached: bool
    agent_ready: bool
    in_window: bool


class PlatformReport:
    def __init__(self, sdk: DooServiceSDK, images: EnvironmentImages) -> None:
        self.sdk = sdk
        self.images = images

    async def complete(self, report: PlatformState, state: ConvergenceState) -> PlatformState:
        """A step put back stays reported for as long as this platform is the one
        pinned: the rollout's brake has to see it, not only the hour it happened."""
        report.components = await InfrastructureUpdate(self.sdk.docker, self.sdk.bootstrap).states()
        pending = await self.images.pending()
        rejecting = [environment for environment in pending if self.images.rejecting(environment)]
        report.environments_pending_image = [str(environment.id) for environment in pending]
        report.environments_rejecting_image = [str(environment.id) for environment in rejecting]
        put_back = [component for component in report.components if self.sdk.pins.failed(component)]
        if not report.failed_step and (put_back or rejecting):
            report.failed_step = put_back[0] if put_back else f"environment {rejecting[0].name}"
        if report.failed_step:
            state = ConvergenceState.FAILED
        if state == ConvergenceState.UP_TO_DATE and report.target:
            report.applied = self.sdk.pins.platform
        report.state = state
        return report
