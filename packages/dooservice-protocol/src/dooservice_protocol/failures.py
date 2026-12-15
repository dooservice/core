"""What went wrong on a server, in a form the panel words in its reader's language.

A server never writes a sentence a person reads. It names the failure with a
`FailureCode`, fills `params` with what the sentence needs, and keeps its own English
`detail` for logs and for whoever reads them. An agent older than the catalog sends only
the detail, and a failure without a code reads as a generic one with that detail beside it.
"""

from __future__ import annotations

from enum import StrEnum

import msgspec


class FailureCode(StrEnum):
    """Every code a server reports a failed job or query with.

    Each is a key of the panel's `errors` texts in dooservice/locales; a test keeps the two
    together. A code with the same meaning as one the orchestrator answers with shares its
    key, so a person reads the same sentence whichever side refused.
    """

    AGENT_RESTARTED = "agent_restarted"
    UNKNOWN_JOB_KIND = "unknown_job_kind"
    NOT_ENOUGH_DISK = "not_enough_disk"
    DATABASE_INIT_FAILED = "database_init_failed"
    BACKUP_FAILED = "backup_failed"
    BACKUP_NOT_FOUND = "backup_not_found"
    RESTORE_FAILED = "restore_failed"
    ROLLBACK_REFUSED = "rollback_refused"
    CLONE_FAILED = "clone_failed"
    NEUTRALIZE_FAILED = "neutralize_failed"
    REPOSITORY_NOT_LINKED = "repository_not_linked"
    CONSOLES_UNAVAILABLE = "consoles_unavailable"
    CONSOLE_LIMIT_REACHED = "console_limit_reached"
    ENVIRONMENT_NOT_RUNNING = "environment_not_running"
    ODOO_QUERY_FAILED = "odoo_query_failed"
    ODOO_ANSWER_TOO_LARGE = "odoo_answer_too_large"
    PRODUCTION_READ_ONLY = "production_read_only"
    WORKSPACE_NOT_FOUND = "workspace_not_found"
    DEPLOY_ROLLED_BACK = "deploy_rolled_back"
    WORKSPACE_PATH_REFUSED = "workspace_path_refused"
    WORKSPACE_FILE_TOO_LARGE = "workspace_file_too_large"
    WORKSPACE_NOTHING_TO_PUBLISH = "workspace_nothing_to_publish"
    CONSOLE_NOT_ALLOWED = "console_not_allowed"
    ENVIRONMENT_HELD = "environment_held"
    ENVIRONMENT_BUSY = "environment_busy"
    AI_SESSION_BUSY = "ai_session_busy"
    CONSOLE_IMAGE_MISSING = "console_image_missing"
    PLATFORM_STEP_FAILED = "platform_step_failed"
    POSTGRES_MAJOR_CHANGE = "postgres_major_change"
    UNKNOWN_TIMEZONE = "unknown_timezone"
    REMOVAL_INCOMPLETE = "removal_incomplete"
    PROJECT_NOT_FOUND = "project_not_found"
    ENVIRONMENT_NOT_FOUND = "environment_not_found"
    ENVIRONMENT_WITHOUT_CONTAINER = "environment_without_container"
    PROJECT_KEY_MISSING = "project_key_missing"
    REPOSITORY_NOT_READ = "repository_not_read"
    REPOSITORY_NEEDS_ACCESS = "repository_needs_access"
    REPOSITORY_ACCESS_REFUSED = "repository_access_refused"
    REPOSITORY_NOT_FOUND = "repository_not_found"
    UNREADABLE_ADDRESS = "unreadable_address"
    GIT_FAILED = "git_failed"
    GIT_CONFIG_REFUSED = "git_config_refused"
    GITD_UNAVAILABLE = "gitd_unavailable"
    IMAGE_PULL_FAILED = "image_pull_failed"


class ReportedError(Exception):
    """An error a person may end up reading: `code` names its sentence and `params` fill it.

    The message stays English, for logs. An error that sets no code reads as a generic
    failure with that message beside it.
    """

    code: FailureCode | None = None

    def __init__(self, detail: str, params: dict[str, str | int] | None = None) -> None:
        super().__init__(detail)
        self.params: dict[str, str | int] = params or {}


class Failure(msgspec.Struct, frozen=True, kw_only=True):
    """A failed job or query as it travels: `code` empty when the failure has none."""

    detail: str
    code: str = ""
    params: dict[str, str | int] = msgspec.field(default_factory=dict)

    @classmethod
    def of(cls, error: BaseException) -> Failure:
        """Its code when it is a `ReportedError` that has one; otherwise only its message."""
        if isinstance(error, ReportedError) and error.code is not None:
            return cls(detail=str(error), code=error.code, params=error.params)
        return cls(detail=str(error))
