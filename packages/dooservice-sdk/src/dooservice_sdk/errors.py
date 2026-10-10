"""Domain errors raised by the core service layer."""

from __future__ import annotations


class CoreError(Exception):
    """Base class for all errors surfaced by the core layer."""




class NotEnoughDiskError(CoreError):
    def __init__(self, free_gb: float, needed_gb: int) -> None:
        self.free_gb = free_gb
        self.needed_gb = needed_gb
        super().__init__(
            f"the server has {free_gb:.1f} GB of disk free and an Odoo image it does not have yet needs "
            f"{needed_gb} GB: free some disk or enlarge it first"
        )


class DatabaseInitializationFailedError(CoreError):
    def __init__(self, exit_code: int, output: str) -> None:
        self.exit_code = exit_code
        self.output = output
        super().__init__(f"db init failed (exit {exit_code}): {output}")


class BackupFailedError(CoreError):
    def __init__(self, output: str) -> None:
        super().__init__(f"Backup failed: {output}")


class RestoreFailedError(CoreError):
    def __init__(self, output: str) -> None:
        super().__init__(f"Restore failed: {output}")


class RollbackRefusedError(CoreError):
    def __init__(self, why: str) -> None:
        super().__init__(f"Rollback refused: {why}")


class BackupNotFoundError(CoreError):
    def __init__(self, backup_id) -> None:
        super().__init__(f"Backup {backup_id} not found")




class CloneFailedError(CoreError):
    def __init__(self, step: str, output: str) -> None:
        super().__init__(f"Clone failed at {step}: {output}")


class NeutralizeFailedError(CoreError):
    def __init__(self, step: str, output: str) -> None:
        super().__init__(f"Neutralize failed at {step}: {output}")


class ConsoleError(CoreError):
    """Base class for failures to open or run a terminal session."""


class ConsolesUnavailableError(ConsoleError):
    def __init__(self) -> None:
        super().__init__("this agent is not serving consoles")


class ConsoleLimitReachedError(ConsoleError):
    def __init__(self, limit: int) -> None:
        super().__init__(f"this server already has {limit} consoles open")


class EnvironmentNotRunningError(ConsoleError):
    def __init__(self, environment_id: str) -> None:
        super().__init__(f"environment {environment_id} is not running")


class ConsoleNotAllowedError(ConsoleError):
    def __init__(self, reason: str) -> None:
        super().__init__(f"a console cannot be opened here: {reason}")


class EnvironmentHeldError(ConsoleError):
    """A console is working on this environment's code, and deploys wait until it ends."""

    def __init__(self, environment_id: str) -> None:
        super().__init__(
            f"a console is open on the code of environment {environment_id}; deploys are held until it closes"
        )


class EnvironmentBusyError(ConsoleError):
    def __init__(self, environment_id: str) -> None:
        super().__init__(f"environment {environment_id} is being deployed; open the console when it finishes")


class AiSessionBusyError(ConsoleError):
    def __init__(self) -> None:
        super().__init__("another AI session is already working on this environment")


class OperatorImageMissingError(ConsoleError):
    def __init__(self, odoo_version: str) -> None:
        super().__init__(f"the console image for Odoo {odoo_version} is not on this server yet; try again shortly")


class BridgeError(CoreError):
    """Base for everything that can go wrong with a bridge to an Odoo environment."""


class BridgeStartFailedError(BridgeError):
    def __init__(self, database: str, detail: str) -> None:
        self.database = database
        self.detail = detail
        super().__init__(f"the bridge to {database} did not start: {detail}")


class BridgeClosedError(BridgeError):
    def __init__(self, database: str, detail: str = "") -> None:
        closed = f"the bridge to {database} is closed"
        super().__init__(f"{closed}: {detail}" if detail else closed)


class BridgeTimeoutError(BridgeError):
    def __init__(self, verb: str, seconds: int) -> None:
        self.verb = verb
        super().__init__(f"{verb} did not answer within {seconds}s")


class BridgeVerbFailedError(BridgeError):
    def __init__(self, verb: str, kind: str, message: str) -> None:
        self.verb = verb
        self.kind = kind
        super().__init__(f"{verb} failed ({kind}): {message}")


class BridgeVerbNotAvailableError(BridgeError):
    def __init__(self, verb: str, mode: str) -> None:
        self.verb = verb
        self.mode = mode
        super().__init__(f"{verb} is not a verb of a bridge opened in {mode} mode")






class SdkNotOpenError(CoreError):
    def __init__(self) -> None:
        super().__init__(
            "the SDK is used outside `async with DooServiceSDK(...)`, where Docker and the database are not open"
        )


class RepositoryNotLinkedError(CoreError):
    def __init__(self, project_name: str) -> None:
        super().__init__(f"project '{project_name}' has no repository linked, so there is nothing to clone")


class PublishNotAllowedError(CoreError):
    """Only a development environment publishes: production and staging take code from a
    merged pull request, never from a console."""

    def __init__(self, environment: str) -> None:
        super().__init__(f"{environment!r} is not a development environment, and only those publish")


class PublishNeedsTokenError(CoreError):
    """Publishing pushes with the account that connected the project, and none came along."""

    def __init__(self) -> None:
        super().__init__("publishing needs the GitHub account connected to the project, or permission to publish")


class PublishFailedError(CoreError):
    def __init__(self, said: str) -> None:
        super().__init__(f"not published: {said}")


class PullRulesError(CoreError):
    """A pull request written in a console that breaks the rules; the message says what to fix."""


class PlatformError(CoreError):
    """A step on the way to the published platform, which was put back."""


class PlatformStepFailedError(PlatformError):
    def __init__(self, step: str, detail: str) -> None:
        self.step = step
        super().__init__(f"{step} did not come up on its new image and was put back: {detail}")


class PostgresMajorChangeError(PlatformError):
    def __init__(self, running: str, pinned: str) -> None:
        self.step = "postgres"
        super().__init__(
            f"the platform pins PostgreSQL {pinned} over data of {running}; that needs a guided migration"
        )


class UnknownTimezoneError(CoreError):
    """The update hours named a time zone this server's system does not know."""

    def __init__(self, timezone: str) -> None:
        super().__init__(f"unknown time zone {timezone!r}")
