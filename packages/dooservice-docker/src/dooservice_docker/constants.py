"""Fixed values of talking to the Docker engine: its socket scheme, its time unit, its stream framing."""

from __future__ import annotations

UNIX_SCHEME = "http+unix://"

NANOSECONDS_PER_SECOND = 1_000_000_000
READ_ONLY = ":ro"

HEADER_END = b"\r\n\r\n"

#: Docker counts a CPU ceiling in billionths of a core.
NANO_CPUS_PER_CORE = 1_000_000_000
#: The CPU weight of a one-shot container, against the 1024 Docker gives by default.
EPHEMERAL_CPU_SHARES = 256
