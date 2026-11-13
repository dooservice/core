"""PostgreSQL's memory, sized from the server it runs on.

Written by hand, it came from three places that did not agree: the code, the agent's
template and the installer. A server of 62 GB could run with 128 MB of shared buffers and
one of 4 GB with a quarter of what it has. Here it is worked out from the machine every
time the container is made, and nothing else sets it.
"""

from __future__ import annotations

import os

from .constants import (
    CACHE_SHARE,
    MAINTENANCE_SHARE,
    MAX_MAINTENANCE_MB,
    MAX_SHARED_BUFFERS_MB,
    MAX_WORK_MEM_MB,
    MEGABYTE,
    MIN_MAINTENANCE_MB,
    MIN_SHARED_BUFFERS_MB,
    MIN_WORK_MEM_MB,
    SHARED_BUFFERS_SHARE,
    WORK_MEM_SHARE,
)


class PostgresSizing:
    def __init__(self, max_connections: int, memory_mb: int | None = None) -> None:
        self.max_connections = max(1, max_connections)
        self.memory_mb = memory_mb if memory_mb is not None else self.machine_mb()

    @staticmethod
    def machine_mb() -> int:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // MEGABYTE

    def settings(self) -> dict[str, str]:
        memory = self.memory_mb
        shared = self.clamp(memory * SHARED_BUFFERS_SHARE, MIN_SHARED_BUFFERS_MB, MAX_SHARED_BUFFERS_MB)
        maintenance = self.clamp(memory * MAINTENANCE_SHARE, MIN_MAINTENANCE_MB, MAX_MAINTENANCE_MB)
        sorts = self.clamp(memory * WORK_MEM_SHARE / self.max_connections, MIN_WORK_MEM_MB, MAX_WORK_MEM_MB)
        return {
            "shared_buffers": f"{shared}MB",
            "effective_cache_size": f"{int(memory * CACHE_SHARE)}MB",
            "maintenance_work_mem": f"{maintenance}MB",
            "work_mem": f"{sorts}MB",
        }

    @staticmethod
    def clamp(value: float, low: int, high: int) -> int:
        return int(min(max(value, low), high))
