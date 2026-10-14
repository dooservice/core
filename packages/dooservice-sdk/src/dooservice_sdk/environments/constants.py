"""Where Odoo keeps its configuration and modules, and how its database connections are shared."""

from __future__ import annotations

MANIFESTS = ("__manifest__.py", "__openerp__.py")

ODOO_CONFIG_DIR = "/etc/odoo"
ODOO_CONFIG_FILE = f"{ODOO_CONFIG_DIR}/odoo.conf"

ODOO_BUILTIN_ADDONS = "/usr/lib/python3/dist-packages/odoo/addons"
#: What is left to the pooler for what is not this Odoo: dumping the database, restoring
#: it, creating it. Short tasks, but if none fits they do not happen at all.
RESERVED_FOR_MAINTENANCE = 2
#: Connections of the process that serves the websockets, the one on the gevent port.
GEVENT_CONNECTIONS = 6
#: The pool ceiling of each Odoo process, which is not a reservation: a worker serves one
#: request at a time and uses one or two connections. It multiplies by however many
#: processes there are — the workers, the cron and the master — so setting it above what
#: the pooler gives achieves nothing and hides the sizing.
CONNECTIONS_PER_PROCESS = 8
