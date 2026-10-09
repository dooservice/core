"""The platform somebody asked this server to take now, ahead of its ring.

«Update now» installs the agent at once, and the platform it travels with should not be
left waiting for the rollout to reach the server: whoever pressed it expects the whole
release. The agent writes down which platform was published when it was asked, and its
platform round takes that one as reached. Only that one: the next platform goes through
the rings like any other.

Taking it early never cuts service early. The images are downloaded and adopted at once;
the shared containers still change in the maintenance window, and the environments at
their next deploy.
"""

from __future__ import annotations

from pathlib import Path

REQUESTED_FILE = "update/requested-platform"
REQUESTED_MAX_BYTES = 64


class RequestedPlatform:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / REQUESTED_FILE

    def get(self) -> str:
        if not self.path.is_file() or self.path.is_symlink():
            return ""
        try:
            with self.path.open("rb") as stored:
                return stored.read(REQUESTED_MAX_BYTES).decode().strip()
        except (OSError, UnicodeDecodeError):
            return ""

    def set(self, platform: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(f"{platform}\n")

    def covers(self, platform: str) -> bool:
        return bool(platform) and self.get() == platform
