"""What the agent and the orchestrator say to each other about where a backup goes."""

from __future__ import annotations

from enum import StrEnum

import msgspec


class VaultCopy(StrEnum):
    """How an upload stands with the vault, which only ever takes a whole Odoo zip.

    `WITH` is what every agent asked before backups were split: the vault joins the
    destinations when its week wants one. `APART` leaves it out and says whether it
    wants one; `ONLY` is the zip made for it, and goes nowhere else.
    """

    WITH = ""
    APART = "apart"
    ONLY = "only"


class BackupExportArgs(msgspec.Struct):
    """Turn a backup made of a dump and a file list into the zip Odoo restores."""

    environment_id: str
    backup_id: str
