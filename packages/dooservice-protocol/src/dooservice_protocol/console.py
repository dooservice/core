"""What a browser and an agent say to each other around a terminal's bytes.

Keystrokes and screen output travel raw on their own subjects; these are the messages
about them. The orchestrator reads the events too — it is how a session's audit row
learns that the session ended, and why.
"""

from __future__ import annotations

from enum import StrEnum

import msgspec


class ConsoleControlType(StrEnum):
    RESUME = "resume"
    ACK = "ack"
    RESIZE = "resize"
    PING = "ping"
    CLOSE = "close"


class ConsoleControl(msgspec.Struct, omit_defaults=True):
    """Browser to agent.

    `resume` is the first thing a browser sends on every connection, the first one
    included: it answers with the session's state and replays whatever output the
    browser has not seen, so neither side has to win a race to subscribe first.
    `ack` reports how far the browser has drawn, which is what lets the agent keep
    reading. `offset` counts bytes of output since the session began.
    """

    type: ConsoleControlType
    offset: int = 0
    cols: int = 0
    rows: int = 0


class ConsoleEventType(StrEnum):
    READY = "ready"
    RESET = "reset"
    EXIT = "exit"
    ERROR = "error"
    COMMAND = "command"
    PUBLISHED = "published"


class PublishedPullRequest(msgspec.Struct, omit_defaults=True):
    """A pull request a console opened or updated: `repository` is `owner/name`."""

    repository: str
    url: str
    number: int = 0
    updated: bool = False


class ConsoleEvent(msgspec.Struct, omit_defaults=True):
    """Agent to browser, and to the orchestrator.

    `reset` means the output the browser asked to resume from is no longer kept: it
    should clear the screen and draw what follows from `offset`. `command` is something
    run in a production session, in `message`, for the orchestrator to keep. `published`
    is a publish from the console: its `branch` and the `pull_requests` it opened or
    updated, for the orchestrator to list on the environment.
    """

    type: ConsoleEventType
    cols: int = 0
    rows: int = 0
    offset: int = 0
    reason: str = ""
    exit_code: int | None = None
    message: str = ""
    branch: str = ""
    pull_requests: list[PublishedPullRequest] = msgspec.field(default_factory=list)
