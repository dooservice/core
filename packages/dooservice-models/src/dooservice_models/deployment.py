"""Deployment history — snapshot of environment state captured before each git.pull."""

from __future__ import annotations

import uuid

import msgspec

from dooservice_protocol.vocabulary import DeploymentState


class EnvironmentDeployment(msgspec.Struct):
    id: uuid.UUID
    environment_id: uuid.UUID
    revision: int
    triggered_by: str
    commit_before: str | None
    commit_after: str | None
    branch: str | None
    config_snapshot: dict
    backup_id: uuid.UUID | None
    status: DeploymentState
    created_at: str = ""
