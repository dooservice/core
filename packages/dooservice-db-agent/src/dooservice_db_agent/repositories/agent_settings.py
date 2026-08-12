"""What the dashboard may change about this agent, and where it is kept."""

from __future__ import annotations

from typing import Any

from ..models import AgentSettingsModel


class AgentSettingsRepository:
    """The settings this agent runs on.

    A single row, replaced whole. Merging partial updates would mean two writers with
    different ideas of what is set, and a screen that shows one and stores the other.
    """

    @staticmethod
    async def get() -> dict[str, Any]:
        model = await AgentSettingsModel.get_or_none(id=1)
        return model.payload if model else {}

    @staticmethod
    async def save(payload: dict[str, Any]) -> None:
        model = await AgentSettingsModel.get_or_none(id=1)
        if model is None:
            await AgentSettingsModel(id=1, payload=payload).save()
            return
        model.payload = payload
        await model.save()

    @staticmethod
    async def seed(payload: dict[str, Any]) -> None:
        """Writes the file's values only if nothing was ever stored.

        Seeding on every boot would undo whatever the dashboard set the moment the
        daemon restarted.
        """
        if await AgentSettingsModel.exists(id=1):
            return
        await AgentSettingsModel(id=1, payload=payload).save()
