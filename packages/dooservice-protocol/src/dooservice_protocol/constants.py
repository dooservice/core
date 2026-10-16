"""Limits the agent and the orchestrator have to agree on, defined once for both."""

from __future__ import annotations

from .business import ConfigKind

#: The longest ticket text a customer sends: what one person types in one go.
QUESTION_MAX_CHARACTERS = 2000
#: How many earlier turns of a ticket travel with a message: enough to follow on, not a whole chat.
HISTORY_TURNS_MAX = 6
#: A plan with more steps than this is approved before it is rehearsed; the agent and the orchestrator agree.
PLAN_STEPS_WITHOUT_APPROVAL = 5
#: Configuration kinds that touch money: a plan that changes one is approved before it is rehearsed.
MONEY_KINDS = frozenset({ConfigKind.TAX, ConfigKind.ACCOUNT, ConfigKind.JOURNAL, ConfigKind.FISCAL_POSITION})

#: A backup under this share of the one before it, of the same kind, is suspicious.
SUSPICIOUS_RATIO = 0.10
#: A backup before it smaller than this is no measure: a new database is tiny.
JUDGED_FROM_BYTES = 1024 * 1024
#: What a job reads when the agent stopped in the middle of it; both sides show the same words.
AGENT_RESTARTED = "The agent restarted while this job was running"
