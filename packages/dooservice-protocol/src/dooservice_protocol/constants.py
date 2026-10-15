"""Limits the agent and the orchestrator have to agree on, defined once for both."""

from __future__ import annotations

#: The longest note or step text of the brain: a paragraph, never a document.
NOTE_MAX_CHARACTERS = 2000
#: The longest question or request a customer sends: what one person types in one go.
QUESTION_MAX_CHARACTERS = 2000
#: How many earlier turns travel with a question: enough to follow on, not a whole chat.
HISTORY_TURNS_MAX = 6

#: A backup under this share of the one before it, of the same kind, is suspicious.
SUSPICIOUS_RATIO = 0.10
#: A backup before it smaller than this is no measure: a new database is tiny.
JUDGED_FROM_BYTES = 1024 * 1024
#: What a job reads when the agent stopped in the middle of it; both sides show the same words.
AGENT_RESTARTED = "The agent restarted while this job was running"
