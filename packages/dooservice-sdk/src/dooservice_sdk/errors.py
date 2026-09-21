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


class ProjectKeyMissingError(CoreError):
    """Este servidor no tiene la clave con la que lee el repositorio del proyecto.

    Sin ella no hay forma de clonar ni de traer código, y dejar que lo intente igual da
    un error de SSH que no dice nada: `remote rejected authentication: Failed getting
    response`, que es lo que contesta el otro extremo cuando se le ofrece una clave que
    no existe.
    """

    def __init__(self, project_name: str, key_path: str) -> None:
        super().__init__(
            f"project {project_name!r} has no deploy key on this server ({key_path}): "
            "generate it from the project's screen and authorize it in the repository"
        )


class RepositoryNotReadError(CoreError):
    """No se pudo leer el repositorio del proyecto con lo que este servidor tiene.

    Lo que contesta el otro extremo —`remote rejected authentication`, por ejemplo— no
    dice con qué se intentó ni contra qué, y sin eso no hay nada que mirar. Esto lo dice.
    """

    def __init__(self, repo_url: str, key_path: str, said: str) -> None:
        super().__init__(f"could not read {repo_url} with the key at {key_path}: {said}")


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


class SnapshotNotFoundError(CoreError):
    def __init__(self, environment_id: str, snapshot_id: str) -> None:
        self.environment_id = environment_id
        self.snapshot_id = snapshot_id
        super().__init__(f"environment {environment_id} has no snapshot {snapshot_id}")


class ScriptStepError(CoreError):
    def __init__(self, position: int, detail: str) -> None:
        self.position = position
        super().__init__(f"step {position} of the script is not one this bridge can run: {detail}")
