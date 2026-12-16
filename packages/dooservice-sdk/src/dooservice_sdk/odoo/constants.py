"""How an agent carries a signed operation to an environment's Odoo, and its limits."""

from __future__ import annotations

#: Run inside the Odoo container: posts the signed operation to `dooservice_connect` and
#: prints the answer, then the HTTP status on a line of its own.
QUERY_COMMAND = [
    "sh",
    "-c",
    'curl -s --max-time 180 -w "\n%{http_code}" -H "Content-Type: text/plain" '
    '--data-binary "$DOOSERVICE_TOKEN" "http://$(hostname):8069/_dooservice/query"',
]
#: What Odoo answers when its image has no `dooservice_connect` that takes queries.
MISSING_STATUS = "404"
#: The largest answer sent back over the bus.
MAX_ANSWER_BYTES = 900_000
#: The longest reason a failure carries to the person.
MAX_REASON = 300
