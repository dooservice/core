"""How backups are kept, uploaded, cloned and tested: how many, for how long, and with what room."""

from __future__ import annotations

from datetime import timedelta

READ_BYTES = 8 * 1024 * 1024

STEP = "backup"

FREE_FRACTION_TO_KEEP = 1 / 3

PLAN_TIMEOUT_SECONDS = 60
PART_TIMEOUT_SECONDS = 900
DOWNLOAD_TIMEOUT_SECONDS = 3600
PART_ATTEMPTS = 4

REUSED_WITHIN = timedelta(minutes=15)

DEVELOPMENT_MANUAL_BACKUPS_KEPT = 2
PRE_DEPLOY_KEPT = timedelta(hours=24)
DEVELOPMENT_PRE_DEPLOY_KEPT = timedelta(hours=6)
FAILED_DEPLOY_BACKUP_KEPT = timedelta(hours=72)
SUSPICIOUS_KEPT = timedelta(days=7)
GOOD_BACKUPS_FLOOR = 2

ACCEPTED_AFTER = 3

UPLOAD_RETRY_WINDOW = timedelta(hours=24)

ROOM_NEEDED = 3
#: A custom-format dump is compressed to about a quarter of the SQL it holds, so the room
#: a test needs is counted from it four times over.
DUMP_ROOM_NEEDED = ROOM_NEEDED * 4
WORK_DIR = "/work"
#: The one error every dump made by the pg_dump of the Odoo images (18) gives on the
#: platform's PostgreSQL (16): a `SET` of a setting 16 does not have. Odoo's own restore
#: goes past it, as `psql` does without ON_ERROR_STOP, so it says nothing about the backup.
HARMLESS = 'unrecognized configuration parameter "transaction_timeout"'
SHOWN_ERRORS = 3
SCRIPT = (
    "dropdb --if-exists {name} && createdb {name} && "
    "psql -q -d {name} -f /work/dump.sql 2> /work/errors.txt > /dev/null; "
    "grep -F 'ERROR:' /work/errors.txt | grep -vF '{harmless}' > /work/failed.txt; "
    "echo errors=$(wc -l < /work/failed.txt); "
    "head -n {shown} /work/failed.txt | sed 's/^/error: /'; "
    "psql -tA -d {name} -c \"select 'tables=' || count(*) from information_schema.tables "
    "where table_schema = 'public'\"; "
    "psql -tA -d {name} -c \"select 'users=' || count(*) from res_users\"; "
    "dropdb --if-exists {name}"
)

#: Parts of one upload in flight at once: each is read into memory, fifty megabytes apiece.
PARTS_IN_FLIGHT = 4
#: The same check for a backup made of a dump and a file list: `pg_restore` instead of
#: `psql`, and its errors counted the same way.
DUMP_SCRIPT = (
    "dropdb --if-exists {name} && createdb {name} && "
    "pg_restore --no-owner -d {name} /work/base.dump 2> /work/errors.txt; "
    "grep -F 'error:' /work/errors.txt | grep -vF 'errors ignored on restore' > /work/failed.txt; "
    "echo errors=$(wc -l < /work/failed.txt); "
    "head -n {shown} /work/failed.txt | sed 's/^/error: /'; "
    "psql -tA -d {name} -c \"select 'tables=' || count(*) from information_schema.tables "
    "where table_schema = 'public'\"; "
    "psql -tA -d {name} -c \"select 'users=' || count(*) from res_users\"; "
    "dropdb --if-exists {name}"
)

#: The backups of an environment that was deleted are kept this long after its last one,
#: in case it was deleted by mistake; then they and its filestore files leave storage.
LEFTOVERS_KEPT = timedelta(days=30)
