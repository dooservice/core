"""The private server's tunnel: its interface, its key and how often it shakes hands."""

from __future__ import annotations

INTERFACE = "dstunnel0"
KEY_FILE_MODE = 0o600
HANDSHAKE_EVERY_SECONDS = 25
