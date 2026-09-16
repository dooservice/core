"""Domain errors raised by the core service layer."""

from __future__ import annotations


class CoreError(Exception):
    """Base class for all errors surfaced by the core layer."""


class DuplicateProductionEnvironmentError(CoreError):
    def __init__(self) -> None:
        super().__init__("project already has a production environment")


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


class BackupNotFoundError(CoreError):
    def __init__(self, backup_id) -> None:
        super().__init__(f"Backup {backup_id} not found")


class BackupNotDownloadableError(CoreError):
    def __init__(self, resource_id) -> None:
        super().__init__(f"Backup {resource_id} is not stored in S3 and cannot be downloaded")


class CloneFailedError(CoreError):
    def __init__(self, step: str, output: str) -> None:
        super().__init__(f"Clone failed at {step}: {output}")


class NeutralizeFailedError(CoreError):
    def __init__(self, step: str, output: str) -> None:
        super().__init__(f"Neutralize failed at {step}: {output}")


class CommitNotFoundError(CoreError):
    def __init__(self, commit_sha: str) -> None:
        super().__init__(f"commit {commit_sha!r} not found in local repository")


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


class TamperedWorkingCopyError(CoreError):
    """The repository came back from a console in a shape git never leaves it in."""

    def __init__(self, path: str, reason: str) -> None:
        super().__init__(f"the working copy at {path} cannot be trusted: {reason}")


class OperatorImageMissingError(ConsoleError):
    def __init__(self, odoo_version: str) -> None:
        super().__init__(f"the console image for Odoo {odoo_version} is not on this server yet; try again shortly")


class CaseError(CoreError):
    """Base class for failures to run an AI case."""


class CasesUnavailableError(CaseError):
    def __init__(self) -> None:
        super().__init__("this agent is not serving AI cases")


class CaseLimitReachedError(CaseError):
    def __init__(self, limit: int) -> None:
        super().__init__(f"this server is already answering {limit} AI cases; try again shortly")


class CaseBusyError(CaseError):
    def __init__(self, case_id: str) -> None:
        super().__init__(f"case {case_id} is still answering the previous question")


class CaseNotAllowedError(CaseError):
    def __init__(self, reason: str) -> None:
        super().__init__(f"this case cannot run here: {reason}")


class CaseDatabaseError(CaseError):
    def __init__(self, detail: str) -> None:
        super().__init__(f"could not prepare read-only access to the database: {detail}")


class ProfileNotReadError(CaseError):
    def __init__(self, detail: str) -> None:
        super().__init__(f"the company profile could not be read: {detail}")


class ChangeSetError(CoreError):
    """Base for everything that stops a change set from being carried out."""


class ChangeSetOnProductionError(ChangeSetError):
    """A rehearsal is the place where being wrong costs nothing, which production is not."""

    def __init__(self) -> None:
        super().__init__("a change set is never rehearsed on production: pick a development environment")


class ChangeSetNotRunError(ChangeSetError):
    """Odoo did not get as far as saying what happened to any step."""

    def __init__(self, exit_code: int, output: str) -> None:
        self.exit_code = exit_code
        self.output = output
        super().__init__(f"the steps could not be run in Odoo (exit {exit_code}): {output[-500:]}")
