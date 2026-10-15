"""What one build calls its module, its scratch database and its role, all from the request's number."""

from __future__ import annotations

from dooservice_models import Environment

from .constants import MODULE_PREFIX, NAME_MAX_LENGTH, SCRATCH_SUFFIX, SQL_NAME_CHARACTERS


class BuildNames:
    def __init__(self, environment: Environment, number: int) -> None:
        self.environment = environment
        self.number = number

    @staticmethod
    def clean(name: str) -> str:
        return "".join(c for c in name.lower() if c in SQL_NAME_CHARACTERS)

    @property
    def module(self) -> str:
        return f"{MODULE_PREFIX}{self.number}"

    def scratch(self, base: str) -> str:
        suffix = f"{SCRATCH_SUFFIX}{self.number}"
        return self.clean(base)[: NAME_MAX_LENGTH - len(suffix)] + suffix

    @property
    def database(self) -> str:
        return self.scratch(self.environment.config.pg_db_name)

    @property
    def role(self) -> str:
        return self.scratch(self.environment.config.pg_db_user)

    @property
    def session(self) -> str:
        return f"build-{self.environment.id.hex[:8]}-{self.number}"

    @property
    def volume(self) -> str:
        return f"brain_build_{self.environment.id.hex[:8]}_{self.number}"
