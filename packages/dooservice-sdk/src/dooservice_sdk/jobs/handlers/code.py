"""Publishing a development environment's commits, asked from the panel.

The console asks the same thing of its session's control socket; both go through
`CodePublisher`. It does not wait for a console to close — reading the copy is all it does.
"""

from __future__ import annotations

from uuid import UUID

import msgspec

from dooservice_db_agent import EnvironmentRepository, ProjectRepository
from dooservice_protocol import CodePublishArgs

from ...code import CodePublisher
from ...sealing import Sealing
from ..context import JobContext


class CodePublish:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, CodePublishArgs)
        environment = await EnvironmentRepository.get(UUID(args.environment_id))
        project = await ProjectRepository.get_by_id(environment.project_id)
        token = Sealing(ctx.sdk.config.data_dir).open(args.sealed_token)
        publisher = CodePublisher(ctx.sdk.git)
        return await publisher.publish(project, environment, token, args.title, args.body, args.language)
