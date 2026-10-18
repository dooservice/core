"""Limits the agent and the orchestrator have to agree on, defined once for both."""

from __future__ import annotations

#: A backup under this share of the one before it, of the same kind, is suspicious.
SUSPICIOUS_RATIO = 0.10
#: A backup before it smaller than this is no measure: a new database is tiny.
JUDGED_FROM_BYTES = 1024 * 1024
#: What a job reads when the agent stopped in the middle of it; both sides show the same words.
AGENT_RESTARTED = "The agent restarted while this job was running"
#: The file of a backup made of a database dump and the list of filestore files it uses.
ARCHIVE_SUFFIX = ".tar"
#: The file of a backup Odoo itself restores: its dump and its whole filestore, zipped.
ODOO_ZIP_SUFFIX = ".zip"
#: The folder of an environment's prefix where each filestore file is kept once, by name.
FILESTORE_FOLDER = "filestore"
#: What a backup made of a dump and a file list becomes when somebody downloads it.
EXPORT_SUFFIX = ".odoo.zip"
#: Filestore files one request may sign or delete; the agent asks in batches this size.
FILES_PER_REQUEST = 1000
