"""What the AI proposes to improve, kept beside the rest of the brain, each one decided once.

A proposal is never made twice: one with the same kind and title, open, taken or
dismissed, stops a new one. A consultant takes it into a request or dismisses it.
"""

from __future__ import annotations

from datetime import UTC, datetime
import secrets

from dooservice_protocol import ProposalState

from .constants import PROPOSAL_ID_BYTES
from .errors import UnknownProposalError
from .store import BrainStore


class BrainProposals:
    def __init__(self, store: BrainStore) -> None:
        self.store = store
        self.document = store.read(store.proposals, {"proposals": []})

    @property
    def all(self) -> list[dict]:
        return self.document.setdefault("proposals", [])

    @staticmethod
    def seen(proposal: dict) -> tuple[str, str]:
        return str(proposal.get("kind")), " ".join(str(proposal.get("title", "")).lower().split())

    def add(self, drafted: list[dict]) -> int:
        known = {self.seen(proposal) for proposal in self.all}
        now = datetime.now(UTC).isoformat(timespec="seconds")
        added = 0
        for proposal in drafted:
            if self.seen(proposal) in known:
                continue
            known.add(self.seen(proposal))
            self.all.append(
                {**proposal, "id": secrets.token_hex(PROPOSAL_ID_BYTES), "state": ProposalState.OPEN, "created_at": now}
            )
            added += 1
        return added

    def decide(self, proposal_id: str, state: str, author: str) -> dict:
        for proposal in self.all:
            if proposal.get("id") == proposal_id:
                proposal.update(
                    state=ProposalState(state),
                    decided_by=author,
                    decided_at=datetime.now(UTC).isoformat(timespec="seconds"),
                )
                return proposal
        raise UnknownProposalError(proposal_id)

    def save(self) -> None:
        self.store.write(self.store.proposals, self.document)
