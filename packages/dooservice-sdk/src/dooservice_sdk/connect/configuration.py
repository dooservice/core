"""The platform's public key for Connect, written into every environment's odoo.conf.

With it `dooservice_connect`, a server-wide module, takes a link the panel signed for one
person and one minute. Nothing reaches a database: a backup taken elsewhere carries none
of it. Odoo reads the file when it starts, so nothing is restarted for it here.
"""

from __future__ import annotations

import configparser
from io import StringIO
from pathlib import Path

from dooservice_db_agent import EnvironmentRepository, ProjectRepository

from ..environments.constants import CONNECT_KEY_FILE, CONNECT_KEY_OPTION, CONNECT_SERVER_WIDE, SERVER_WIDE_OPTION


class ConnectConfiguration:
    def __init__(self, projects_dir: Path) -> None:
        self.projects_dir = projects_dir

    @staticmethod
    def rewritten(text: str, key: str) -> str:
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read_string(text)
        if not cfg.has_section("options"):
            cfg.add_section("options")
        cfg.set("options", CONNECT_KEY_OPTION, key)
        cfg.set("options", SERVER_WIDE_OPTION, CONNECT_SERVER_WIDE)
        out = StringIO()
        cfg.write(out)
        return out.getvalue()

    @staticmethod
    def has(text: str, key: str) -> bool:
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read_string(text)
        return (
            cfg.get("options", CONNECT_KEY_OPTION, fallback="") == key
            and cfg.get("options", SERVER_WIDE_OPTION, fallback="") == CONNECT_SERVER_WIDE
        )

    def remember(self, key: str) -> None:
        """For the odoo.conf of an environment made before the next round: see `OdooConf.remembered`."""
        stored = self.projects_dir.parent / CONNECT_KEY_FILE
        if stored.is_file() and stored.read_text().strip() == key:
            return
        stored.parent.mkdir(parents=True, exist_ok=True)
        stored.write_text(key + "\n")

    async def write_all(self, key: str) -> int:
        """How many environments' odoo.conf took the key; those that had it already are left alone."""
        self.remember(key)
        written = 0
        for environment in await EnvironmentRepository.list_all():
            project = await ProjectRepository.get_by_id(environment.project_id)
            path = self.projects_dir / project.name / environment.name / "config" / "odoo.conf"
            if not path.exists() or self.has(path.read_text(), key):
                continue
            staged = path.with_suffix(path.suffix + ".tmp")
            staged.write_text(self.rewritten(path.read_text(), key))
            staged.chmod(path.stat().st_mode)
            staged.replace(path)
            written += 1
        return written
