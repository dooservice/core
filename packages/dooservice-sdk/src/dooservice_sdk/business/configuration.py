"""The assistant's key and the platform's address, written into a production's odoo.conf.

The `dooservice_brain` module reads them from there, never from the database, so a copy of the
database carries neither. Every rewrite of odoo.conf keeps them. Odoo reads the file when
it starts: production is restarted for it only when somebody asked for that now.
"""

from __future__ import annotations

import configparser
from io import StringIO
from pathlib import Path

from dooservice_models import Environment

from ..environments.constants import ASSISTANT_KEY_OPTION, ASSISTANT_URL_OPTION
from ..environments.service import EnvironmentService


class BusinessConfiguration:
    def __init__(self, environments: EnvironmentService, projects_dir: Path) -> None:
        self.environments = environments
        self.projects_dir = projects_dir

    def conf_of(self, project_name: str, environment: Environment) -> Path:
        return self.projects_dir / project_name / environment.name / "config" / "odoo.conf"

    @staticmethod
    def rewritten(text: str, key: str, url: str) -> str:
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read_string(text)
        if not cfg.has_section("options"):
            cfg.add_section("options")
        for name, value in ((ASSISTANT_KEY_OPTION, key), (ASSISTANT_URL_OPTION, url if key else "")):
            if value:
                cfg.set("options", name, value)
            else:
                cfg.remove_option("options", name)
        out = StringIO()
        cfg.write(out)
        return out.getvalue()

    async def write(self, project_name: str, environment: Environment, key: str, url: str, restart: bool) -> dict:
        path = self.conf_of(project_name, environment)
        if not path.exists():
            return {"written": False, "restarted": False}
        staged = path.with_suffix(path.suffix + ".tmp")
        staged.write_text(self.rewritten(path.read_text(), key, url))
        staged.chmod(path.stat().st_mode)
        staged.replace(path)
        container = await self.environments.live_container(environment) if restart else ""
        if container:
            await self.environments.docker.restart_container(container)
        return {"written": True, "restarted": bool(container)}
