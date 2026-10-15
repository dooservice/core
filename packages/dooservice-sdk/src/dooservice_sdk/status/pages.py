"""Started with the agent: the page's container and the proxy's file, then the cards for
as long as the agent runs.

The agent does not bootstrap the shared containers when it starts, and a server that had
no status page gets one here. Its proxy reads the new command only once the platform
replaces it, in the server's window; until then nothing changes for it.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

from .board import StatusBoard
from .round import StatusRound
from .routing import StatusRouting

if TYPE_CHECKING:
    from ..bootstrap import Bootstrap

log = logging.getLogger(__name__)


class StatusPages:
    def __init__(self, bootstrap: Bootstrap, board: StatusBoard, certificates_dir: Path) -> None:
        self.bootstrap = bootstrap
        self.board = board
        self.certificates_dir = certificates_dir

    async def prepare(self) -> None:
        try:
            await self.bootstrap.status_page.ensure_running()
            StatusRouting(self.bootstrap.proxy_config).write(self.certificates_dir)
        except Exception:
            log.warning("the status page could not be started; the proxy shows its own errors", exc_info=True)

    async def run(self) -> None:
        await self.prepare()
        await StatusRound(self.bootstrap.docker, self.board).forever()
