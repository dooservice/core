"""Fixed values of talking to the Docker engine: its socket scheme, its time unit, its stream framing."""

from __future__ import annotations

UNIX_SCHEME = "http+unix://"

NANOSECONDS_PER_SECOND = 1_000_000_000
READ_ONLY = ":ro"

HEADER_END = b"\r\n\r\n"
