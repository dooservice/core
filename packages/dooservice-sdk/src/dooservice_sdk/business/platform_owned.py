"""What the platform decides in a process form, taken out of a model's answer before it is read.

The model is told to leave these keys alone; when it writes them anyway, a version as "1.0"
or a state of its own, the answer is still good and only that part is ignored.
"""

from __future__ import annotations

from .constants import PLATFORM_OWNED_KEYS


class PlatformOwned:
    @classmethod
    def dropped(cls, value: object) -> object:
        if isinstance(value, list):
            return [cls.dropped(item) for item in value]
        if not isinstance(value, dict):
            return value
        return {key: cls.within(key, item) for key, item in value.items()}

    @classmethod
    def within(cls, key: str, value: object) -> object:
        owned = PLATFORM_OWNED_KEYS.get(key)
        if owned is None:
            return cls.dropped(value)
        if isinstance(value, dict):
            return {name: cls.dropped(item) for name, item in value.items() if name not in owned}
        if isinstance(value, list):
            return [cls.within(key, item) for item in value]
        return value
