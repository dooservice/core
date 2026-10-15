from __future__ import annotations


class BrainError(Exception):
    """Something the brain of a project could not do."""


class ReadOnlyQueryError(BrainError):
    def __init__(self, detail: str) -> None:
        super().__init__(f"production could not be read: {detail}")


class NoProductionError(BrainError):
    def __init__(self, project_name: str) -> None:
        super().__init__(f"{project_name} has no production environment to read")


class UnknownProcessError(BrainError):
    def __init__(self, key: str) -> None:
        super().__init__(f"there is no process {key}")


class AiReplyError(BrainError):
    def __init__(self, detail: str) -> None:
        super().__init__(f"the model's answer could not be used: {detail}")


class UnknownProposalError(BrainError):
    def __init__(self, proposal_id: str) -> None:
        super().__init__(f"there is no proposal {proposal_id}")
