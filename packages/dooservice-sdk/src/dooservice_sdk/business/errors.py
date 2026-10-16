from __future__ import annotations


class BusinessError(Exception):
    """Something the business layer of a project could not do."""


class ReadOnlyQueryError(BusinessError):
    def __init__(self, detail: str) -> None:
        super().__init__(f"production could not be read: {detail}")


class NoProductionError(BusinessError):
    def __init__(self, project_name: str) -> None:
        super().__init__(f"{project_name} has no production environment to read")


class AiReplyError(BusinessError):
    def __init__(self, detail: str) -> None:
        super().__init__(f"the model's answer could not be used: {detail}")


class CopyNotMadeError(BusinessError):
    def __init__(self, database: str, detail: str) -> None:
        super().__init__(f"the test copy {database} could not be made: {detail}")


class UnknownKindError(BusinessError):
    def __init__(self, kind: str) -> None:
        super().__init__(f"{kind} is neither a configuration kind nor a document kind")


class StepBlockedError(BusinessError):
    def __init__(self, order: int, reason: str) -> None:
        self.order = order
        super().__init__(f"step {order} cannot be applied: {reason}")
