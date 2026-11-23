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
#: What a container runs without when it needs nothing of root: its process cannot take
#: privileges back through a setuid program either.
CONFINED_OPTIONS = {"cap_drop": ["ALL"], "security_opt": ["no-new-privileges"]}
#: A one-shot container running what somebody else wrote: no network, none of root's powers
#: but dropping to another user and reading its input, and a ceiling on what it can take.
SEALED_OPTIONS = {
    "network_mode": "none",
    "cap_drop": ["ALL"],
    "cap_add": ["SETUID", "SETGID", "DAC_READ_SEARCH"],
    "security_opt": ["no-new-privileges"],
    "pids_limit": 256,
    "mem_limit": "2g",
}
