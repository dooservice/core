"""What a container consumes right now, read from the kernel's own counters.

`docker stats` waits for two samples of its own on every call, a second or two per
container; the counters it reads are files, and reading them costs nothing. CPU is
a running total, so a figure needs two readings: the first reading of a container
gives no CPU figure, every later one gives the share since the reading before.
Memory leaves out the file cache the kernel can drop at will, as `docker stats` does.
"""

from __future__ import annotations

from pathlib import Path
import time

import msgspec

from .constants import CGROUP_PLACES, CGROUP_ROOT, CORE_MICROSECONDS


class ContainerLoad(msgspec.Struct, frozen=True):
    memory_bytes: int = 0
    #: Of one core: 100 is one core busy all the time.
    cpu_percent: float = 0.0


class LoadMeter:
    def __init__(self, root: str = CGROUP_ROOT) -> None:
        self.root = Path(root)
        self.last: dict[str, tuple[int, float]] = {}
        self.seen: set[str] = set()

    def read(self, container_id: str) -> ContainerLoad:
        group = self.group_of(container_id)
        if group is None:
            return ContainerLoad()
        memory = max(0, self.number(group / "memory.current") - self.stat(group / "memory.stat", "inactive_file"))
        used = self.stat(group / "cpu.stat", "usage_usec")
        now = time.monotonic()
        self.seen.add(container_id)
        before = self.last.get(container_id)
        self.last[container_id] = (used, now)
        if before is None or now <= before[1] or used < before[0]:
            return ContainerLoad(memory_bytes=memory)
        share = (used - before[0]) / ((now - before[1]) * CORE_MICROSECONDS) * 100
        return ContainerLoad(memory_bytes=memory, cpu_percent=round(share, 1))

    def end_round(self) -> None:
        """Drops the containers not read this round, so one that is gone leaves nothing behind."""
        for container_id in set(self.last) - self.seen:
            del self.last[container_id]
        self.seen = set()

    def group_of(self, container_id: str) -> Path | None:
        for place in CGROUP_PLACES:
            group = self.root / place.format(id=container_id)
            if group.is_dir():
                return group
        return None

    @staticmethod
    def number(path: Path) -> int:
        try:
            text = path.read_text().strip()
        except OSError:
            return 0
        return int(text) if text.isdigit() else 0

    @staticmethod
    def stat(path: Path, wanted: str) -> int:
        """One counter of a `name value` file such as `cpu.stat` or `memory.stat`."""
        try:
            lines = path.read_text().splitlines()
        except OSError:
            return 0
        for line in lines:
            name, _, value = line.partition(" ")
            if name == wanted and value.strip().isdigit():
                return int(value.strip())
        return 0
