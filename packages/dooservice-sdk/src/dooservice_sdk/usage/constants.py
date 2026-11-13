"""How long a usage measurement stays good."""

from __future__ import annotations

from dooservice_models.constants import PGDOG_CONTAINER_NAME, POSTGRES_CONTAINER_NAME, TRAEFIK_CONTAINER_NAME

MEASUREMENT_TTL_SECONDS = 3600

#: What is asked of a production Odoo: a page that needs its database and its modules
#: loaded, unlike `/web/health`, which answers while the database is unreachable.
PROBE_COMMAND = [
    "sh",
    "-c",
    'curl -s -o /dev/null -w "%{http_code}" --max-time 10 "http://$(hostname):8069/web/login"',
]
#: At or above it, Odoo answered but failed; no code at all (`000`) is no answer.
FAILED_FROM_STATUS = 500
#: One probe per heartbeat, every thirty seconds: three minutes of failures before it
#: counts, so a restart or a deployment never does.
FAILING_AFTER_PROBES = 6
#: And three minutes of good answers before one that failed counts as well again: a restart
#: neither clears it nor, while Odoo starts, fails it.
RECOVERED_AFTER_PROBES = 6

#: The containers every environment on a server leans on, by the name they are reported under.
SHARED_CONTAINERS = {
    "postgres": POSTGRES_CONTAINER_NAME,
    "pgdog": PGDOG_CONTAINER_NAME,
    "traefik": TRAEFIK_CONTAINER_NAME,
}

#: Where the kernel keeps each container's counters (cgroup v2).
CGROUP_ROOT = "/sys/fs/cgroup"
#: A container's group under the systemd driver, then under the cgroupfs driver.
CGROUP_PLACES = ("system.slice/docker-{id}.scope", "docker/{id}")
#: Microseconds of CPU in a second of one core: a container using two cores reads 200.
CORE_MICROSECONDS = 1_000_000
#: How often an Odoo that was just restarted is asked whether it answers.
ANSWER_POLL_SECONDS = 5
#: How long a production deployment waits for Odoo to answer before going back.
DEPLOY_ANSWER_SECONDS = 300
#: How long the proxy's requests are counted over.
REQUESTS_WINDOW_SECONDS = 3600
#: The upper ends, in milliseconds, of the buckets response times are counted in.
LATENCY_BOUNDS_MS = (25, 50, 100, 200, 300, 500, 750, 1000, 2000, 3000, 5000, 10000, 30000, 60000)
#: The share of requests the reported response time covers.
LATENCY_PERCENTILE = 0.95
#: A status at or above it is the server's failure, not the visitor's.
SERVER_ERROR_FROM = 500
#: Routers that hold a websocket or a long poll open: their duration is not a response time.
LONG_LIVED_SUFFIXES = ("-lp",)
#: Traefik counts a request's duration in nanoseconds.
NANOSECONDS_PER_MS = 1_000_000
#: Restarts the agent may give one instance that stopped answering, per hour: past them it
#: is left as it is, and alerted, since restarting it again would hide what is wrong.
REVIVALS_PER_HOUR = 3
#: The wait before the first restart of an instance that stopped answering, doubled after each.
REVIVAL_BACKOFF_SECONDS = 300
HOUR_SECONDS = 3600
#: A container Docker has not running, which an environment that should run cannot be.
STOPPED_STATUSES = frozenset({"exited", "dead", "created"})
#: What a shared container reports when it is up.
INFRASTRUCTURE_UP = frozenset({"healthy", "running"})
#: pgdog up by its own check while a query through it does not reach PostgreSQL.
POOLER_UNREACHABLE = "unreachable"
#: How long a query through the pooler may take to connect.
POOLER_TIMEOUT_SECONDS = 5
