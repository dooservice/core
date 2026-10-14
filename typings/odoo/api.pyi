from typing import Any

from .sql_db import Cursor

SUPERUSER_ID: int

class Environment:
    cr: Cursor
    uid: int
    context: dict[str, Any]
    def __init__(self, cr: Cursor, uid: int, context: dict[str, Any]) -> None: ...
    def __getitem__(self, model: str) -> Any: ...
