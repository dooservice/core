"""How long a usage measurement stays good."""

from __future__ import annotations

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
