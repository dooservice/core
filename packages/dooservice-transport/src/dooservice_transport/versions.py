"""Release numbers compared as numbers."""

from __future__ import annotations


class AgentVersion:
    """Release numbers compared as numbers, so 1.100.0 comes after 1.99.0.

    Platforms are numbered the same way, `2026.10.09.1430`, and compare with it too.
    """

    @staticmethod
    def key(version: str) -> tuple[int, ...]:
        """The comparable form of a version; anything unreadable sorts first."""
        try:
            return tuple(int(part) for part in version.strip().removeprefix("v").split("."))
        except ValueError:
            return (0,)

    @classmethod
    def older(cls, version: str, than: str) -> bool:
        """Whether `version` comes before `than`. Nothing is older than an empty `than`."""
        return bool(than) and cls.key(version) < cls.key(than)
