from __future__ import annotations


class AgentError(Exception):
    pass


class MissingCredentialsError(RuntimeError):
    """No credentials file to connect with.

    An agent is issued one when it enrols and handed a fresh one every week; the
    orchestrator's is minted with the trust chain. Reaching here means neither
    happened, and there is no password left to fall back on.
    """

    def __init__(self) -> None:
        super().__init__(
            "no NATS credentials: an agent receives them at enrollment, the "
            "orchestrator is given them with the trust chain"
        )
