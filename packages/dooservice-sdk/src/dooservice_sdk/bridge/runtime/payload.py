# pyright: reportMissingImports=false
"""The program a bridge runs inside the environment's own container.

It boots Odoo the way `odoo shell` boots it — read the environment's configuration, open
the registry of one database — and then answers one JSON object per line on its standard
input, writing one per line back. Anything that is not an answer, a traceback included,
goes to standard error and stays in the agent's log.

Where a name is imported from is not a detail here. Since 19 the `odoo` package is a
namespace, and the names it used to carry — the superuser, the registry — only appear once
the submodule that defines them has been imported, so each one is taken from the module
that owns it and the superuser is tried in both places for the versions before that.

The guarantee is the transaction, not the table of verbs. A read session opens a cursor
for each call and declares it read only before anything else happens in it, so Postgres
refuses a write whatever asked for it. A test session keeps one cursor for the whole
script and rolls it back at the end, pass or fail, so a test leaves no record behind — the
same script can then be run against production after a pass is applied. An apply session
commits one operation at a time, so a failure halfway leaves what already worked and says
where it stopped.
"""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from typing import Any

from odoo.api import Environment
from odoo.modules.registry import Registry
import odoo.release
from odoo.tools import config as odoo_config

try:
    from odoo.api import SUPERUSER_ID
except ImportError:
    from odoo import SUPERUSER_ID

from verbs import Limits, VerbError, VerbTable


class Payload:
    def __init__(self, database: str, mode: str, config: str, limits: Limits, statement_timeout: str) -> None:
        self.database = database
        self.mode = mode
        self.config = config
        self.limits = limits
        self.statement_timeout = statement_timeout
        self.registry: Any = None
        self.verbs: Any = None
        self.table: dict = {}
        self.script_cursor: Any = None
        self.running = True

    @property
    def internal(self) -> dict:
        return {
            "test_begin": self.test_begin,
            "test_end": self.test_end,
            "shutdown": self.shutdown,
            "probe_write": self.probe_write,
        }

    def boot(self) -> None:
        """Start Odoo the way `odoo shell` starts it, and no further.

        Reaching the registry through `odoo.modules.registry` rather than the shortcut on
        the package is what makes this work on 16 as well as on 19: the shortcut was taken
        off the package along the way, the module was not.
        """
        odoo_config.parse_config(["-c", self.config])
        self.registry = Registry(self.database)
        self.verbs, self.table = VerbTable.build(self.mode, self.limits)

    def announce(self) -> None:
        self.say(
            {
                "ready": True,
                "odoo_version": odoo.release.version,
                "database": self.database,
                "mode": self.mode,
                "verbs": sorted(list(self.table) + list(self.internal)),
            }
        )

    def say(self, message: dict) -> None:
        sys.stdout.write(json.dumps(message, default=str) + "\n")
        sys.stdout.flush()

    def cursor(self):
        cursor = self.registry.cursor()
        if self.mode == "read":
            cursor.execute("SET TRANSACTION READ ONLY")
        cursor.execute(f"SET LOCAL statement_timeout = '{self.statement_timeout}'")
        return cursor

    def bind(self, cursor) -> None:
        self.verbs.bind(Environment(cursor, SUPERUSER_ID, {}))

    def test_begin(self) -> dict:
        if self.mode != "test":
            raise VerbError("wrong_mode", "only a test bridge opens a script transaction")
        if self.script_cursor is not None:
            raise VerbError("already_open", "this bridge is already inside a script")
        self.script_cursor = self.cursor()
        return {"open": True}

    def test_end(self) -> dict:
        if self.script_cursor is None:
            return {"open": False}
        self.script_cursor.rollback()
        self.script_cursor.close()
        self.script_cursor = None
        return {"open": False, "rolled_back": True}

    def shutdown(self) -> dict:
        self.test_end()
        self.running = False
        return {"closing": True}

    def probe_write(self) -> dict:
        """Ask the database to accept a write, and report that it would not.

        A guarantee nobody can see is a guarantee nobody believes. This opens a cursor the
        way this mode opens every cursor, tries the most harmless write there is and rolls
        back whatever happened, so a read bridge can prove on demand that Postgres — and
        not the good manners of the caller — is what stops it.
        """
        cursor = self.cursor()
        try:
            cursor.execute("CREATE TEMP TABLE dooservice_bridge_probe (checked integer)")
        except Exception as error:
            cursor.rollback()
            return {"refused": True, "detail": str(error).strip().splitlines()[0]}
        finally:
            cursor.rollback()
            cursor.close()
        return {"refused": False, "detail": ""}

    def reload(self) -> None:
        self.registry = Registry(self.database)

    def run(self, verb: str, args: dict):
        if verb in self.internal:
            return self.internal[verb](**args)
        if verb not in self.table:
            raise VerbError("unknown_verb", f"{verb} is not a verb of a bridge in {self.mode} mode")
        if self.script_cursor is not None:
            self.bind(self.script_cursor)
            return self.table[verb](**args)
        cursor = self.cursor()
        try:
            self.bind(cursor)
            result = self.table[verb](**args)
            if self.mode == "apply":
                cursor.commit()
            else:
                cursor.rollback()
        except Exception:
            cursor.rollback()
            raise
        finally:
            cursor.close()
        if isinstance(result, dict) and result.get("registry_reloaded"):
            self.reload()
        return result

    def answer(self, request: dict) -> dict:
        request_id = request.get("id", 0)
        verb = request.get("verb", "")
        try:
            return {"id": request_id, "ok": True, "result": self.run(verb, request.get("args") or {})}
        except VerbError as error:
            return {"id": request_id, "ok": False, "error": {"kind": error.kind, "message": error.message}}
        except TypeError as error:
            return {"id": request_id, "ok": False, "error": {"kind": "bad_arguments", "message": str(error)}}
        except Exception as error:
            traceback.print_exc(file=sys.stderr)
            return {"id": request_id, "ok": False, "error": {"kind": "odoo_error", "message": str(error)}}

    def serve(self) -> None:
        self.boot()
        self.announce()
        for line in sys.stdin:
            if not line.strip():
                continue
            self.say(self.answer(json.loads(line)))
            if not self.running:
                break
        self.test_end()


class Command:
    @staticmethod
    def parse() -> Payload:
        parser = argparse.ArgumentParser(description="dooservice bridge")
        parser.add_argument("--database", required=True)
        parser.add_argument("--mode", required=True, choices=["read", "test", "apply"])
        parser.add_argument("--config", required=True)
        parser.add_argument("--limits", default="{}")
        parser.add_argument("--statement-timeout", default="30s")
        parsed = parser.parse_args()
        return Payload(
            database=parsed.database,
            mode=parsed.mode,
            config=parsed.config,
            limits=Limits.from_dict(json.loads(parsed.limits)),
            statement_timeout=parsed.statement_timeout,
        )


if __name__ == "__main__":
    Command.parse().serve()
