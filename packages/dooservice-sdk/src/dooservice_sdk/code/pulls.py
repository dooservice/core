"""Opening pull requests on GitHub, with the token of the account that connected the project.

The agent opens them itself, right after pushing: the console and the panel publish the
same way, and the token is already here, opened for this one job, when it is needed.
"""

from __future__ import annotations

import httpx

from ..errors import PublishFailedError


class GitHubPulls:
    api = "https://api.github.com"

    def __init__(self, token: str) -> None:
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    async def default_branch(self, repository: str) -> str:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(f"{self.api}/repos/{repository}", headers=self.headers)
        if response.status_code != httpx.codes.OK:
            raise PublishFailedError(f"GitHub did not say what {repository}'s main branch is: {response.text}")
        return str(response.json().get("default_branch", ""))

    async def open(self, repository: str, head: str, base: str, title: str, body: str) -> str:
        """A pull request from head into base, and its address."""
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{self.api}/repos/{repository}/pulls",
                headers=self.headers,
                json={"head": head, "base": base, "title": title, "body": body},
            )
        if response.status_code != httpx.codes.CREATED:
            raise PublishFailedError(f"GitHub did not open the pull request in {repository}: {response.text}")
        return str(response.json()["html_url"])
