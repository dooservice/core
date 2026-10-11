"""What an agent announces on its heartbeat about backups, so the orchestrator only
sends what this agent understands.

`HISTORY_CAPABILITY` keeps the string it was born with: agents already in the field
announce it, and the orchestrator reads it to know a retention job may also forget the
records of backups that have no file left. `ORIGIN_CAPABILITY` says a restore can be
told where to take its file from, and the backup list says why each one is kept and
whether its file is on this server. `CLONE_CAPABILITY` says a clone can be made from a
full backup of the source instead of the source as it is.
"""

from __future__ import annotations

HISTORY_CAPABILITY = "retention/purge"
VERIFY_CAPABILITY = "backup/verify"
ORIGIN_CAPABILITY = "backup/origin"
CLONE_CAPABILITY = "clone/from-backup"
