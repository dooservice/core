"""How a backup made of a dump and a list of filestore files is made, kept and put back."""

from __future__ import annotations

from datetime import timedelta

from dooservice_models import ODOO_BACKUPS_DIR, ODOO_DATA_DIR

ARCHIVE_MANIFEST = "manifest.json"
ARCHIVE_DUMP = "base.dump"
#: Bumped when the manifest changes shape, so a restore knows what it reads.
MANIFEST_FORMAT = 1

SCRIPTS_PACKAGE = "dooservice_sdk.backup.incremental.scripts"
FILESTORE_SCRIPT = "filestore.py"
TRANSFER_SCRIPT = "transfer.py"
TOOLS_MOUNT = f"{ODOO_BACKUPS_DIR}/.tools"
FILESTORE_ROOT = f"{ODOO_DATA_DIR}/filestore"
#: Where a clone mounts the data volume of the environment it copies.
SOURCE_DATA_DIR = "/mnt/source"

#: zstd at level 3 packs a database as tightly as gzip does, several times faster.
DUMP_COMPRESSION = "zstd:3"
#: `pg_restore` connections at most, and never more than half the server's CPUs. A restore
#: talks to PostgreSQL directly, so the pooler's limit for the environment does not apply.
RESTORE_JOBS = 4
#: An empty database as Odoo creates one.
PLAIN_DATABASE = "--template=template0 --encoding=UTF8 --lc-collate=C"
#: A restore loads into a database of this name and takes the real one's place only when
#: it is whole; the one it replaced goes by the second name until it is dropped.
RESTORING_PREFIX = "restoring_"
REPLACED_PREFIX = "replaced_"
#: Extensions a backup may hold that only a superuser can create. Only these are created for
#: it: the name comes from a file somebody may have uploaded.
PRIVILEGED_EXTENSIONS = ("vector",)
#: What a copy of a database changes so Odoo does not take it for the one it came from.
NEW_IDENTITY = (
    "UPDATE ir_config_parameter SET value = gen_random_uuid()::text WHERE key = 'database.uuid'; "
    "UPDATE ir_config_parameter SET value = to_char(now(), 'YYYY-MM-DD HH24:MI:SS') "
    "WHERE key = 'database.create_date'"
)

#: Files sent per container run: a first backup of a large filestore goes in rounds, so
#: the links signed for it never pile up in memory.
SHIP_ROUND = 20000
#: A file no kept backup uses stays this long in the bucket before it is deleted.
UNUSED_KEPT = timedelta(hours=48)
#: How much of a failed container's output an error message carries.
SHOWN_OUTPUT = 300
