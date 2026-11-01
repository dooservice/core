"""The one vocabulary of states the agent, the orchestrator and the panel share.

Each value is the string that already travels on the wire, so an agent built before
these enums and one built after them say the same thing.
"""

from __future__ import annotations

from enum import StrEnum


class EnvironmentMode(StrEnum):
    PRODUCTION = "production"
    DEVELOPMENT = "development"


class EnvironmentState(StrEnum):
    """Whether an environment's container is serving: its runtime, not its lifecycle."""

    PROVISIONING = "provisioning"
    RUNNING = "running"
    STOPPED = "stopped"
    FAILED = "failed"


class LifecycleState(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"
    DELETED = "deleted"


class BackupState(StrEnum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    DROPPED = "dropped"


class BackupType(StrEnum):
    """`full` is the database and its filestore, `database` the database alone."""

    FULL = "full"
    DATABASE = "database"


class BackupSource(StrEnum):
    MANUAL = "manual"
    SCHEDULED = "scheduled"
    PRE_DEPLOY = "pre_deploy"


class StorageType(StrEnum):
    LOCAL = "local"
    S3 = "s3"


class DeploymentState(StrEnum):
    SUCCESS = "success"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"
    DROPPED = "dropped"


class DomainState(StrEnum):
    """Where a custom domain is in proving it points at its environment."""

    PENDING = "pending"
    VERIFIED = "verified"
    FAILED = "failed"


class JobState(StrEnum):
    """A job as the orchestrator records it and every client shows it.

    A finished job is `completed`, over REST and over NATS alike: the last token of a
    result's subject is a `JobResult`, and `JobResult.state` is the state it moves to.
    """

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"

    @property
    def finished(self) -> bool:
        return self in (JobState.COMPLETED, JobState.FAILED)


class JobResult(StrEnum):
    """The last token of `results.<job>.<agent>.<result>`: what an agent says of a job."""

    PROGRESS = "progress"
    COMPLETED = "completed"
    FAILED = "failed"

    @property
    def state(self) -> JobState:
        match self:
            case JobResult.PROGRESS:
                return JobState.RUNNING
            case JobResult.COMPLETED:
                return JobState.COMPLETED
            case JobResult.FAILED:
                return JobState.FAILED
