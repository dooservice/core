"""What a case runner is told about the environment it reads.

Less than an operator is told, on purpose: no addons, no filestore, no container to
restart, and a database user that can only read. The environment's own credentials are
here only so the agent can derive the reader from them; they are never passed on.
"""

from __future__ import annotations

import msgspec

from .readonly import ReaderCredentials


class CaseWorkspace(msgspec.Struct):
    environment_id:   str
    environment_name: str
    project_name:     str
    stage:            str
    odoo_version:     str
    database:         str
    owner:            str
    owner_password:   str
    database_host:    str
    database_port:    int
    language:         str = ""

    def environment(self, reader: ReaderCredentials) -> dict[str, str]:
        return {
            "DOOSERVICE_STAGE": self.stage,
            "DOOSERVICE_PROJECT": self.project_name,
            "DOOSERVICE_ENVIRONMENT": self.environment_name,
            "ODOO_VERSION": self.odoo_version,
            "DOOSERVICE_LANGUAGE": self.language,
            "PGHOST": self.database_host,
            "PGPORT": str(self.database_port),
            "PGDATABASE": self.database,
            "PGUSER": reader.user,
            "PGPASSWORD": reader.password,
            "PGAPPNAME": "dooservice-case",
        }
