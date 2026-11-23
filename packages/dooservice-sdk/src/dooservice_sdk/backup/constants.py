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

#: Free disk a backup always leaves: PostgreSQL stops every instance on the server when its
#: disk fills, and a backup that fills it would be the cause.
BACKUP_RESERVE_BYTES = 2 * 1024**3
#: What the next backup is expected to take over the size of the last one.
BACKUP_GROWTH = 1.2
ROOM_NEEDED = 3
#: A custom-format dump is compressed to about a quarter of the SQL it holds, so the room
#: a test needs is counted from it four times over.
DUMP_ROOM_NEEDED = ROOM_NEEDED * 4
WORK_DIR = "/work"
#: The one error every dump made by the pg_dump of the Odoo images (18) gives on the
#: platform's PostgreSQL (16): a `SET` of a setting 16 does not have. Odoo's own restore
#: goes past it, as `psql` does without ON_ERROR_STOP, so it says nothing about the backup.
HARMLESS = 'unrecognized configuration parameter "transaction_timeout"'
#: A test's PostgreSQL has none of the server's roles, so a dump's `GRANT` to one of them says
#: nothing about the backup.
ABSENT_ROLE = 'ERROR:  role ".*" does not exist'
SHOWN_ERRORS = 3
#: Where a test's own PostgreSQL listens and who it signs in as: nothing of the server's.
SANDBOX_ENV = {"PGHOST": "/tmp", "PGUSER": "postgres"}
#: A PostgreSQL that lives and dies with the test's container. What a backup holds runs as
#: its superuser, and a backup can be uploaded by anybody who can deploy.
SANDBOX_START = (
    "gosu postgres initdb -A trust -U postgres -E UTF8 --locale=C -D /tmp/pg > /dev/null && "
    "gosu postgres pg_ctl -D /tmp/pg -w -t 120 -l /tmp/pg.log -o "
    "\"-c listen_addresses='' -c unix_socket_directories=/tmp -c fsync=off -c full_page_writes=off\" "
    "start > /dev/null && gosu postgres createdb {name} && "
)
SANDBOX_COUNT = (
    "echo errors=$(wc -l < /tmp/failed.txt); "
    "head -n {shown} /tmp/failed.txt | sed 's/^/error: /'; "
    "gosu postgres psql -tA -d {name} -c \"select 'tables=' || count(*) from information_schema.tables "
    "where table_schema = 'public'\"; "
    "gosu postgres psql -tA -d {name} -c \"select 'users=' || count(*) from res_users\""
)
SCRIPT = (
    SANDBOX_START + "gosu postgres psql -q -d {name} < /work/dump.sql 2> /tmp/errors.txt > /dev/null; "
    "grep -F 'ERROR:' /tmp/errors.txt | grep -vF '{harmless}' | grep -vE '{absent}' > /tmp/failed.txt; " + SANDBOX_COUNT
)

#: Parts of one upload in flight at once: each is read into memory, fifty megabytes apiece.
PARTS_IN_FLIGHT = 4
#: The same check for a backup made of a dump and a file list: `pg_restore` instead of
#: `psql`, and its errors counted the same way.
DUMP_SCRIPT = (
    SANDBOX_START
    + "gosu postgres pg_restore --no-owner --no-privileges -d {name} < /work/base.dump 2> /tmp/errors.txt; "
    "grep -F 'error:' /tmp/errors.txt | grep -vF 'errors ignored on restore' > /tmp/failed.txt; " + SANDBOX_COUNT
)

#: The backups of an environment that was deleted are kept this long after its last one,
#: in case it was deleted by mistake; then they and its filestore files leave storage.
LEFTOVERS_KEPT = timedelta(days=30)
