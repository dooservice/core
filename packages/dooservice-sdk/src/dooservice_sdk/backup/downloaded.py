from __future__ import annotations

import msgspec


class Downloaded(msgspec.Struct):
    """The copy a download brought: its key says its kind, and its own fingerprint.
    Both empty from an orchestrator older than backups kept as a dump and a file list."""

    object_key: str = ""
    sha256: str = ""
