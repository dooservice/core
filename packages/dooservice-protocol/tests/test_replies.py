from __future__ import annotations

import msgspec

from dooservice_protocol import (
    BackupsReply,
    BackupState,
    DeploymentsReply,
    EnvironmentMode,
    EnvironmentsReply,
    EnvironmentState,
    JobResult,
    JobState,
)

ENVIRONMENT_ID = "6f1c1d1e-1111-4111-8111-111111111111"


class TestRepliesOfOlderAgents:
    def test_an_environment_listing_keeps_its_states_and_drops_its_secrets(self) -> None:
        sent = {
            "environments": [
                {
                    "id": ENVIRONMENT_ID,
                    "name": "production",
                    "mode": "production",
                    "runtime_state": "running",
                    "container_id": "abc",
                    "config": {"pg_db_password": "secret", "admin_password": "secret", "primary_domain": "a.b"},
                }
            ]
        }
        reply = msgspec.convert(sent, EnvironmentsReply)
        listed = reply.find(ENVIRONMENT_ID)
        assert listed is not None
        assert listed.mode is EnvironmentMode.PRODUCTION
        assert listed.runtime_state is EnvironmentState.RUNNING
        assert reply.production() is listed
        assert "secret" not in msgspec.json.encode(reply).decode()

    def test_a_backup_without_the_newer_fields_still_decodes(self) -> None:
        sent = {"backups": [{"id": ENVIRONMENT_ID, "status": "completed", "steps": {"dump": 1.0}}]}
        backup = msgspec.convert(sent, BackupsReply).backups[0]
        assert backup.status is BackupState.COMPLETED
        assert backup.kept_as == []
        assert backup.on_server is None

    def test_a_deployment_leaves_its_configuration_behind(self) -> None:
        sent = {"deployments": [{"id": ENVIRONMENT_ID, "commit_before": "a1", "config_snapshot": {"x": "secret"}}]}
        deployment = msgspec.convert(sent, DeploymentsReply).deployments[0]
        assert deployment.commit_sha == "a1"
        assert "secret" not in msgspec.json.encode(deployment).decode()


class TestJobResult:
    def test_each_result_names_the_state_it_moves_a_job_to(self) -> None:
        assert [JobResult(token).state for token in ("progress", "completed", "failed")] == [
            JobState.RUNNING,
            JobState.COMPLETED,
            JobState.FAILED,
        ]
