"""Domain errors raised by the core service layer."""

from __future__ import annotations

from dooservice_protocol import FailureCode, ReportedError


class CoreError(ReportedError):
    """Base class for all errors surfaced by the core layer.

    The ones a person may read set a `FailureCode`, and pass in `params` what its sentence
    needs; the message itself stays English, for logs.
    """


class NotEnoughDiskError(CoreError):
    code = FailureCode.NOT_ENOUGH_DISK

    def __init__(self, free_gb: float, needed_gb: int) -> None:
        self.free_gb = free_gb
        self.needed_gb = needed_gb
        super().__init__(
            f"the server has {free_gb:.1f} GB of disk free and an Odoo image it does not have yet needs "
            f"{needed_gb} GB: free some disk or enlarge it first",
            {"free_gb": f"{free_gb:.1f}", "needed_gb": needed_gb},
        )


class DatabaseInitializationFailedError(CoreError):
    code = FailureCode.DATABASE_INIT_FAILED

    def __init__(self, exit_code: int, output: str) -> None:
        self.exit_code = exit_code
        self.output = output
        super().__init__(f"db init failed (exit {exit_code}): {output}")


class BackupFailedError(CoreError):
    code = FailureCode.BACKUP_FAILED

    def __init__(self, output: str) -> None:
        super().__init__(f"Backup failed: {output}")


class RestoreFailedError(CoreError):
    code = FailureCode.RESTORE_FAILED

    def __init__(self, output: str) -> None:
        super().__init__(f"Restore failed: {output}")


class RollbackRefusedError(CoreError):
    code = FailureCode.ROLLBACK_REFUSED

    def __init__(self, why: str) -> None:
        super().__init__(f"Rollback refused: {why}")


class BackupNotFoundError(CoreError):
    code = FailureCode.BACKUP_NOT_FOUND

    def __init__(self, backup_id) -> None:
        super().__init__(f"Backup {backup_id} not found")


class CloneFailedError(CoreError):
    code = FailureCode.CLONE_FAILED

    def __init__(self, step: str, output: str) -> None:
        super().__init__(f"Clone failed at {step}: {output}")


class NeutralizeFailedError(CoreError):
    code = FailureCode.NEUTRALIZE_FAILED

    def __init__(self, step: str, output: str) -> None:
        super().__init__(f"Neutralize failed at {step}: {output}")


class ConsoleError(CoreError):
    """Base class for failures to open or run a terminal session."""


class ConsolesUnavailableError(ConsoleError):
    code = FailureCode.CONSOLES_UNAVAILABLE

    def __init__(self) -> None:
        super().__init__("this agent is not serving consoles")


class ConsoleLimitReachedError(ConsoleError):
    code = FailureCode.CONSOLE_LIMIT_REACHED

    def __init__(self, limit: int) -> None:
        super().__init__(f"this server already has {limit} consoles open", {"limit": limit})


class EnvironmentNotRunningError(ConsoleError):
    code = FailureCode.ENVIRONMENT_NOT_RUNNING

    def __init__(self, environment_id: str) -> None:
        super().__init__(f"environment {environment_id} is not running")


class ConsoleNotAllowedError(ConsoleError):
    code = FailureCode.CONSOLE_NOT_ALLOWED

    def __init__(self, reason: str) -> None:
        super().__init__(f"a console cannot be opened here: {reason}")


class EnvironmentHeldError(ConsoleError):
    """A console is working on this environment's code, and deploys wait until it ends."""

    code = FailureCode.ENVIRONMENT_HELD

    def __init__(self, environment_id: str) -> None:
        super().__init__(
            f"a console is open on the code of environment {environment_id}; deploys are held until it closes"
        )


class EnvironmentBusyError(ConsoleError):
    code = FailureCode.ENVIRONMENT_BUSY

    def __init__(self, environment_id: str) -> None:
        super().__init__(f"environment {environment_id} is being deployed; open the console when it finishes")


class AiSessionBusyError(ConsoleError):
    code = FailureCode.AI_SESSION_BUSY

    def __init__(self) -> None:
        super().__init__("another AI session is already working on this environment")


class OperatorImageMissingError(ConsoleError):
    code = FailureCode.CONSOLE_IMAGE_MISSING

    def __init__(self, odoo_version: str) -> None:
        super().__init__(
            f"the console image for Odoo {odoo_version} is not on this server yet; try again shortly",
            {"odoo_version": odoo_version},
        )


class SdkNotOpenError(CoreError):
    def __init__(self) -> None:
        super().__init__(
            "the SDK is used outside `async with DooServiceSDK(...)`, where Docker and the database are not open"
        )


class RepositoryNotLinkedError(CoreError):
    code = FailureCode.REPOSITORY_NOT_LINKED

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


class PublishIncompleteError(CoreError):
    """The branch went out but some pull requests did not: publishing again retries them."""

    def __init__(self, failed: int) -> None:
        super().__init__(f"{failed} pull request(s) could not be opened; run `dooservice publish` again to retry")


class PullRulesError(CoreError):
    """A pull request written in a console that breaks the rules; the message says what to fix."""


class PlatformError(CoreError):
    """A step on the way to the published platform, which was put back."""


class PlatformStepFailedError(PlatformError):
    code = FailureCode.PLATFORM_STEP_FAILED

    def __init__(self, step: str, detail: str) -> None:
        self.step = step
        super().__init__(f"{step} did not come up on its new image and was put back: {detail}", {"step": step})


class PostgresMajorChangeError(PlatformError):
    code = FailureCode.POSTGRES_MAJOR_CHANGE

    def __init__(self, running: str, pinned: str) -> None:
        self.step = "postgres"
        super().__init__(
            f"the platform pins PostgreSQL {pinned} over data of {running}; that needs a guided migration",
            {"running": running, "pinned": pinned},
        )


class UnknownTimezoneError(CoreError):
    """The update hours named a time zone this server's system does not know."""

    code = FailureCode.UNKNOWN_TIMEZONE

    def __init__(self, timezone: str) -> None:
        super().__init__(f"unknown time zone {timezone!r}", {"timezone": timezone})


class RemovalIncompleteError(CoreError):
    """Something was removed only in part: every step ran, and these are the ones that failed."""

    code = FailureCode.REMOVAL_INCOMPLETE

    def __init__(self, subject: str, failures: list[str]) -> None:
        self.failures = failures
        super().__init__(f"{subject} was removed only in part; these steps failed: {'; '.join(failures)}")


class CredentialsNotForThisKeyError(CoreError):
    """A JWT for a key this agent does not hold: written, it would lock the agent out of NATS."""

    def __init__(self) -> None:
        super().__init__("the NATS credentials sent are not for this agent's own key; kept the current ones")


class NoCredentialsSentError(CoreError):
    def __init__(self) -> None:
        super().__init__("no NATS credentials in the request: neither a JWT nor a credentials document")


class OdooQueryFailedError(CoreError):
    code = FailureCode.ODOO_QUERY_FAILED

    def __init__(self, reason: str) -> None:
        super().__init__(f"Odoo refused the operation: {reason}", {"reason": reason})


class OdooAnswerTooLargeError(CoreError):
    code = FailureCode.ODOO_ANSWER_TOO_LARGE

    def __init__(self, size: int) -> None:
        super().__init__(f"Odoo answered {size} bytes; ask for fewer records or fields")


class OdooModuleMissingError(CoreError):
    code = FailureCode.ODOO_MODULE_MISSING

    def __init__(self) -> None:
        super().__init__("this environment's image has no dooservice_connect that answers queries; renew its image")


class WorkspaceNotFoundError(CoreError):
    code = FailureCode.WORKSPACE_NOT_FOUND

    def __init__(self, workspace_id: str) -> None:
        super().__init__(f"workspace {workspace_id} is not on this server; open it again")


class WorkspacePathRefusedError(CoreError):
    code = FailureCode.WORKSPACE_PATH_REFUSED

    def __init__(self, path: str, reason: str) -> None:
        super().__init__(f"{path!r} refused: {reason}", {"path": path, "reason": reason})


class WorkspaceFileTooLargeError(CoreError):
    code = FailureCode.WORKSPACE_FILE_TOO_LARGE

    def __init__(self, path: str, limit: int) -> None:
        super().__init__(f"{path!r} is larger than {limit} bytes", {"path": path, "limit": limit})


class WorkspaceNothingToPublishError(CoreError):
    code = FailureCode.WORKSPACE_NOTHING_TO_PUBLISH

    def __init__(self) -> None:
        super().__init__("nothing in the workspace changed since it was opened")


class WorkspaceGitFailedError(CoreError):
    code = FailureCode.GIT_FAILED

    def __init__(self, said: str) -> None:
        super().__init__(f"git in the workspace failed: {said}")


class DeployRolledBackError(CoreError):
    code = FailureCode.DEPLOY_ROLLED_BACK

    def __init__(self, commit: str, previous: str) -> None:
        self.commit = commit
        super().__init__(
            f"production did not answer on commit {commit[:12]}; it is back on {previous[:12]}",
            {"commit": commit[:7], "previous": previous[:7]},
        )
