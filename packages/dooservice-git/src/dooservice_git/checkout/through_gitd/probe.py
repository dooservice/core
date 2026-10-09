"""Whether a repository can be read from this server, asked through gitd.

Only for somebody standing on the server who wants to know: the platform decides how each
repository is read from what GitHub says about it, and never asks first.
"""

from __future__ import annotations

from ...gitd import GitdClient
from ...gitd.answers import ProbeResponse
from ...gitd.requests import Credential, ProbeRequest


class GitdProbe:
    def __init__(self, client: GitdClient) -> None:
        self.client = client

    async def __call__(self, url: str, credentials: list[Credential]) -> ProbeResponse:
        return await self.client.call(
            "RepositoryService/Probe", ProbeRequest(url=url, credentials=credentials), ProbeResponse
        )
