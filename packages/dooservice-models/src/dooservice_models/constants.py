"""Centralized constants — names, ports, paths, timeouts shared across packages."""

from __future__ import annotations

from pathlib import Path

# ── Default data dirs ────────────────────────────────────────────────────────
DEFAULT_DATA_DIR = Path("/var/lib/dooservice")
DEFAULT_PG_SUPERUSER_PASSWORD = "dooservice_super_change_me"  # noqa: S105

# ── DB ───────────────────────────────────────────────────────────────────────
MODELS_MODULE = "dooservice_db_agent.models"

# ── External APIs ────────────────────────────────────────────────────────────
CLOUDFLARE_API     = "https://api.cloudflare.com/client/v4"
HTTP_TIMEOUT_SECS  = 30

# ── Docker network ───────────────────────────────────────────────────────────
DOOSERVICE_NETWORK_NAME = "dooservice-shared-network"

# ── Postgres backend ─────────────────────────────────────────────────────────
POSTGRES_IMAGE = "ghcr.io/dooservice/dooservice-postgres:16"
POSTGRES_CONTAINER_NAME = "dooservice-postgres-backend"
POSTGRES_VOLUME_NAME = "dooservice-postgres-backend-data"
POSTGRES_DATA_DIR = "/var/lib/postgresql/data"
POSTGRES_PORT = 5432
POSTGRES_SUPERUSER = "dooservice_admin"

# ── PgDog pooler ─────────────────────────────────────────────────────────────
PGDOG_IMAGE = "ghcr.io/pgdogdev/pgdog:v0.1.34"
PGDOG_CONTAINER_NAME = "dooservice-pgdog"
PGDOG_CONFIG_DIR = "/etc/pgdog"
PGDOG_PORT = 6432
PGDOG_DEFAULT_POOL_SIZE     = 10  # per (user, tenant_db): up to 10 workers per Odoo instance
PGDOG_MAINTENANCE_POOL_SIZE = 3   # per (user, postgres): only used during db init/clone

# ── Traefik proxy ────────────────────────────────────────────────────────────
TRAEFIK_IMAGE = "traefik:latest"
TRAEFIK_CONTAINER_NAME = "dooservice-traefik"
TRAEFIK_HTTP_PORT = 80
TRAEFIK_HTTPS_PORT = 443

# ── Capture service ──────────────────────────────────────────────────────────
CAPTURE_IMAGE = "ghcr.io/bluewave-labs/capture:latest"
CAPTURE_CONTAINER_NAME = "dooservice-capture"
CAPTURE_PORT = 59232

# ── Odoo container ───────────────────────────────────────────────────────────
ODOO_IMAGE = "ghcr.io/dooservice/dooservice-odoo"
ODOO_DATA_DIR = "/var/lib/odoo"
ODOO_BACKUPS_DIR = "/mnt/backups"
ODOO_ADDONS_DIR = "/mnt/extra-addons"
# How the addons are mounted wherever the environment's own code runs: read only. The
# agent runs git on that tree, and a `.git/config` written from inside a container
# would have git run whatever it names on the host.
ODOO_ADDONS_MOUNT = f"{ODOO_ADDONS_DIR}:ro"
ODOO_HTTP_PORT = 8069
ODOO_GEVENT_PORT = 8072

# Resource limits per Odoo container.
#
# Memory — ceil to nearest GB: ceil((BASE + workers × PER_WORKER) × SAFETY / 1024)
#   workers=1 → 2 GB, workers=2 → 3 GB, workers=4 → 4 GB, workers=8 → 7 GB
ODOO_WORKER_BASE_MB      = 1024   # master process + gevent + OS overhead
ODOO_WORKER_SIZE_MB      = 512    # memory per HTTP worker process
ODOO_MEMORY_SAFETY       = 1.25   # 25% headroom for memory spikes
#
# CPU shares — relative weight, not a hard cap (workers × SHARES_PER_WORKER).
# Default Docker value = 1024. Higher = more priority under contention.
#   workers=1 → 512, workers=2 → 1024, workers=4 → 2048, workers=8 → 4096
ODOO_CPU_SHARES_PER_WORKER = 512

# ── Docker container labels ──────────────────────────────────────────────────
LABEL_MANAGED = "dooservice.managed"
LABEL_PROJECT_ID = "dooservice.project_id"
LABEL_ENVIRONMENT_ID = "dooservice.environment_id"
LABEL_TYPE = "dooservice.type"

# ── Timeouts (seconds) ───────────────────────────────────────────────────────
ODOO_HEALTH_TIMEOUT_SECONDS = 180
CONTAINER_STOP_TIMEOUT_SECONDS = 10
SSL_READINESS_TIMEOUT_SECONDS = 120
SSL_READINESS_POLL_INTERVAL_SECONDS = 5

# ── Backup storage ───────────────────────────────────────────────────────────
MULTIPART_PART_SIZE  = 50 * 1024 * 1024  # 50 MB per upload part
DOWNLOAD_CHUNK_SIZE  = 50 * 1024 * 1024  # 50 MB per download chunk

# ── How many backups an environment keeps ────────────────────────────────────
# Fixed, not configurable. What a customer asks for when something broke is "before
# the weekend" or "before the month closed", and these three windows answer that
# without anybody choosing numbers they have no way to judge.
DAILY_BACKUPS_KEPT   = 7
WEEKLY_BACKUPS_KEPT  = 4
MONTHLY_BACKUPS_KEPT = 3
# The safety net under a deploy, and nothing older: reverting to a commit from two
# months ago is not a rollback, it is a restore, and that is what the dailies are for.
PRE_DEPLOY_BACKUPS_KEPT = 3
# Somebody took these by hand for a reason, and the reason expires.
MANUAL_BACKUPS_KEPT = 5

CONSOLE_READ_CHUNK_BYTES = 32 * 1024
CONSOLE_UNACKED_WINDOW_BYTES = 256 * 1024
CONSOLE_REPLAY_BYTES = 256 * 1024
CONSOLE_OFFSET_HEADER_BYTES = 8
CONSOLE_PING_TIMEOUT_SECONDS = 60
CONSOLE_IDLE_TIMEOUT_SECONDS = 30 * 60
CONSOLE_MAX_SECONDS = 4 * 60 * 60
CONSOLE_WATCHDOG_INTERVAL_SECONDS = 5
CONSOLE_MAX_SESSIONS = 8
CONSOLE_TERMINAL_ENVIRONMENT = {"TERM": "xterm-256color", "COLORTERM": "truecolor", "LANG": "C.UTF-8"}

OPERATOR_IMAGE = "ghcr.io/dooservice/dooservice-operator"
OPERATOR_UID = 1500
OPERATOR_GID = 1500
OPERATOR_USER = f"{OPERATOR_UID}:{OPERATOR_GID}"
OPERATOR_HOME = "/home/dooservice"
OPERATOR_CONTROL_DIR = "/run/dooservice"
OPERATOR_CONTROL_SOCKET = "control.sock"
OPERATOR_MEMORY_LIMIT = "1536m"
OPERATOR_NANO_CPUS = 1_000_000_000
OPERATOR_PIDS_LIMIT = 256
OPERATOR_TMPFS = {
    # `exec`, where Docker would mount it `noexec`: opencode unpacks a native library here
    # and loads it. Nothing gains privileges by it — no setuid, no capabilities.
    "/tmp": "size=256m,exec,nosuid,nodev,mode=1777",
    "/home/dooservice": "size=512m,nosuid,nodev,uid=1500,gid=1500,mode=0700",
}
# Where the environment has no repository. The Odoo image declares the addons directory a
# volume, which Docker would otherwise hand the operator writable — and Odoo loads modules
# from it. Empty and read only, nothing can be put there to install.
OPERATOR_NO_ADDONS_TMPFS = "ro,size=1m,mode=0555"
OPERATOR_IMAGE_REFRESH_SECONDS = 6 * 60 * 60
OPERATOR_LOGS_DEFAULT_LINES = 200

CASE_RUNNER_IMAGE = "ghcr.io/dooservice/dooservice-case-runner:1"
CASE_DIR = "/case"
CASE_TURN_FILE = "turn.json"
CASE_MASK_FILE = "mask.json"
CASE_STATE_FILE = "state.json"
CASE_MEMORY_LIMIT = "512m"
CASE_NANO_CPUS = 1_000_000_000
CASE_PIDS_LIMIT = 64
CASE_TMPFS = {"/tmp": "size=64m,nosuid,nodev,noexec,mode=1777"}
CASE_MAX_TURNS = 4
CASE_TURN_MAX_SECONDS = 30 * 60
CASE_PROFILE_MAX_SECONDS = 150
CASE_READ_ONLY_ROLE_PREFIX = "ro_"
CASE_READ_ONLY_POOL_SIZE = 3
# The read-only role reads every table except these: secrets, password hashes, API keys
# and tokens. Of `res_users` it gets back only the columns that say who someone is.
CASE_WITHHELD_TABLES = (
    "ir_config_parameter",
    "res_users_apikeys",
    "auth_totp_device",
    "ir_mail_server",
    "fetchmail_server",
    "payment_provider",
    "payment_token",
    "auth_oauth_provider",
    "res_users",
)
CASE_VISIBLE_USER_COLUMNS = (
    "id", "login", "partner_id", "company_id", "active", "share", "create_date", "write_date",
)
