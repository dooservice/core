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
