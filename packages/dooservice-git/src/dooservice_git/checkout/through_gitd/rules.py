"""The rules every publish from a console passes, set on gitd right before it publishes.

Set each time rather than once at install: they travel with the agent, so a new version of
them reaches every server with the agent, and a gitd restored from scratch has them on its
first publish. gitd refuses, before anything is pushed, a commit that breaks one, and
writes the refusal in its audit log.
"""

from __future__ import annotations

from ...gitd import GitdClient
from ...gitd.requests import PublishSettings, SetSettingsRequest
from .constants import (
    EVERY_PATH,
    PUBLISH_BRANCH_PREFIX,
    PUBLISH_KEPT,
    PUBLISH_MAX_FILES,
    PUBLISH_PRESET,
    PUBLISH_PROTECTED,
    VENDORED_PREFIXES,
)


class PublishingRules:
    def __init__(self, client: GitdClient) -> None:
        self.client = client

    async def apply(self) -> None:
        for settings in self.settings():
            await self.client.call("PublishingService/SetSettings", SetSettingsRequest(settings=settings), dict)

    @staticmethod
    def settings() -> list[PublishSettings]:
        every = PublishSettings(
            preset=PUBLISH_PRESET,
            protected_paths=PUBLISH_PROTECTED,
            kept_paths=PUBLISH_KEPT,
            max_changed_files=PUBLISH_MAX_FILES,
            branch_prefix=PUBLISH_BRANCH_PREFIX,
        )
        vendored = [
            PublishSettings(
                url_prefix=prefix,
                preset=PUBLISH_PRESET,
                protected_paths=[EVERY_PATH],
                branch_prefix=PUBLISH_BRANCH_PREFIX,
            )
            for prefix in VENDORED_PREFIXES
        ]
        return [every, *vendored]
