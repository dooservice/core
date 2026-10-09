"""An urgent platform spares environments the wait for a deploy, never the window."""

from __future__ import annotations

from types import SimpleNamespace

from dooservice_transport.protocol.server_state import PlatformState

from dooservice_sdk.platform.convergence import PlatformConvergence


class PendingImages:
    def __init__(self) -> None:
        self.renewed: list[str] = []

    async def pending(self) -> list[SimpleNamespace]:
        return [SimpleNamespace(id="e1", name="shop")]

    def due(self, environment: SimpleNamespace, urgent: bool) -> bool:
        return urgent

    async def renew(self, environment: SimpleNamespace) -> bool:
        self.renewed.append(environment.name)
        return True


def convergence(images: PendingImages) -> PlatformConvergence:
    subject = PlatformConvergence.__new__(PlatformConvergence)
    subject.consoles = None
    subject.state = PlatformState()
    subject.images = lambda: images  # type: ignore[method-assign]
    return subject


async def test_an_urgent_platform_waits_for_the_window_to_restart_an_environment() -> None:
    images = PendingImages()
    assert await convergence(images).environments(False, True)
    assert images.renewed == []


async def test_inside_the_window_an_urgent_platform_does_not_wait_two_weeks() -> None:
    images = PendingImages()
    assert not await convergence(images).environments(True, True)
    assert images.renewed == ["shop"]
