"""What an agent announces on its heartbeat about backups, so the orchestrator only
sends what this agent understands.

`HISTORY_CAPABILITY` keeps the string it was born with: agents already in the field
announce it, and the orchestrator reads it to know a retention job may also forget the
records of backups that have no file left.
"""

from __future__ import annotations

HISTORY_CAPABILITY = "retention/purge"
VERIFY_CAPABILITY = "backup/verify"
