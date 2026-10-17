"""The agent's own database, in memory and migrated, for the tests that read and write backups."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest_asyncio

from dooservice_db_agent.db import AgentDatabase


@pytest_asyncio.fixture
async def db() -> AsyncIterator[None]:
    await AgentDatabase.init_db("sqlite://:memory:")
    yield
    await AgentDatabase.close_db()
