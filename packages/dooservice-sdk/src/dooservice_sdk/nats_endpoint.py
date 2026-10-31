"""Where this agent reaches NATS, as the orchestrator last said.

The address in `agent.toml` is the one the installer wrote. The platform moves its bus
(from plain text on 4222 to TLS through its proxy) without anybody logging into a server:
it says the new address with the credentials it hands over, and it is kept here. The agent
tries it first, and falls back to the configured one if it cannot connect.
"""

from __future__ import annotations

from pathlib import Path


class NatsEndpoint:
    def __init__(self, path: Path) -> None:
        self.path = path

    def read(self) -> str:
        try:
            return self.path.read_text().strip()
        except OSError:
            return ""

    def remember(self, url: str) -> bool:
        """Keep it; true when it changed."""
        url = url.strip()
        if not url or url == self.read():
            return False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(url + "\n")
        return True
