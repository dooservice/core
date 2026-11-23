"""How the shared PostgreSQL is sized and watched."""

from __future__ import annotations

MEGABYTE = 1024 * 1024

#: A quarter of the machine for PostgreSQL's own cache, PostgreSQL's usual advice, up to
#: 16 GB: past that the kernel's cache does the same work better.
SHARED_BUFFERS_SHARE = 0.25
MIN_SHARED_BUFFERS_MB = 128
MAX_SHARED_BUFFERS_MB = 16384
#: What the planner may count on finding cached, PostgreSQL's and the kernel's together.
CACHE_SHARE = 0.7
#: Index builds, restores and vacuums: a sixteenth of the machine, up to 2 GB.
MAINTENANCE_SHARE = 1 / 16
MIN_MAINTENANCE_MB = 64
MAX_MAINTENANCE_MB = 2048
#: A quarter of the machine shared by every connection's sorts.
WORK_MEM_SHARE = 0.25
MIN_WORK_MEM_MB = 4
MAX_WORK_MEM_MB = 64

#: What lets the slow queries be seen: statistics of every statement, and the log of those
#: slower than a second, of waits on locks and of long vacuums.
OBSERVABILITY = {
    "shared_preload_libraries": "pg_stat_statements",
    "pg_stat_statements.track": "top",
    "pg_stat_statements.max": "5000",
    "track_io_timing": "on",
    "log_min_duration_statement": "1000",
    "log_lock_waits": "on",
    "log_autovacuum_min_duration": "10s",
}
#: Parallel queries share memory through /dev/shm; Docker's own 64 MB fails them.
POSTGRES_SHM_SIZE = "1g"
#: The kernel kills an Odoo before PostgreSQL, which every Odoo on the server depends on.
POSTGRES_OOM_SCORE_ADJ = -900
#: Extensions every new database starts with: `template1` is what `createdb` copies.
#: What the proxy may ask Docker: reading containers and networks and following events. Every
#: other section is closed by the image's own defaults, and `POST` closes all writing.
DOCKER_API_ALLOWED = {"CONTAINERS": "1", "NETWORKS": "1", "EVENTS": "1", "VERSION": "1", "PING": "1", "POST": "0"}
#: Temporary files one session of an environment may hold: a runaway query fails by itself
#: instead of filling the disk under every instance. Set per role, so nothing restarts.
ROLE_TEMP_FILE_LIMIT = "16GB"
TEMPLATE_EXTENSIONS = ("unaccent", "pg_trgm")
#: Characters of a settings fingerprint kept on the container.
FINGERPRINT_LENGTH = 16
#: Twenty-three environments of two workers ask for 529 connections between their pools and their bus.
MIN_MAX_CONNECTIONS = 600
