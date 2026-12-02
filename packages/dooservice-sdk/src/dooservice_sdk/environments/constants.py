"""Where Odoo keeps its configuration and modules, and how its database connections are shared."""

from __future__ import annotations

MANIFESTS = ("__manifest__.py", "__openerp__.py")

ODOO_CONFIG_DIR = "/etc/odoo"
ODOO_CONFIG_FILE = f"{ODOO_CONFIG_DIR}/odoo.conf"
#: How the folder is mounted in a container: Odoo reads it, only the agent writes it.
ODOO_CONFIG_MOUNT = f"{ODOO_CONFIG_DIR}:ro"
#: A new `odoo.conf`, which holds the database password: its owner and group only.
ODOO_CONF_MODE = 0o640

ODOO_BUILTIN_ADDONS = "/usr/lib/python3/dist-packages/odoo/addons"
#: The platform's own modules inside the image, last so a customer's module of the same
#: name wins. Odoo skips a directory that is not there, so an older image is unaffected.
PLATFORM_ADDONS = "/opt/dooservice/addons"
#: The platform's public key that Connect checks a link from the panel with, and the
#: server-wide module that serves it: loaded from odoo.conf, never installed in a database.
CONNECT_KEY_OPTION = "dooservice_connect_key"
SERVER_WIDE_OPTION = "server_wide_modules"
#: Which environment this Odoo is: Connect opens only a link signed for it.
ENVIRONMENT_OPTION = "dooservice_environment_id"
CONNECT_SERVER_WIDE = "base,web,dooservice_connect"
#: Beside the projects directory: the last key the platform gave, for an odoo.conf written
#: before the next round reaches it, so a new environment takes Connect from its first start.
CONNECT_KEY_FILE = "connect.key"
#: Random bytes behind the administrator's password of a database nobody gave one for.
ADMIN_PASSWORD_BYTES = 18
#: Odoo's master password; once written, every rewrite keeps the one this environment has.
MASTER_OPTION = "admin_passwd"
#: Options the platform writes into odoo.conf on its own and every rewrite keeps.
KEPT_OPTIONS = (CONNECT_KEY_OPTION, SERVER_WIDE_OPTION, MASTER_OPTION)
#: What is left to the pooler for what is not this Odoo: dumping the database, restoring
#: it, creating it. Short tasks, but if none fits they do not happen at all.
RESERVED_FOR_MAINTENANCE = 2
#: Connections of the process that serves the websockets, the one on the gevent port.
GEVENT_CONNECTIONS = 6
#: The pool ceiling of a threaded Odoo, a development environment: one process serves every
#: request, so it needs more than one worker does.
CONNECTIONS_PER_PROCESS = 8
#: The pool ceiling of each process of an Odoo with workers, the cron included: one serves
#: one request at a time and uses one or two connections. The pooler's pool is made of the
#: same count, so the processes of one Odoo can never take more than it gives.
CONNECTIONS_PER_WORKER = 4
#: Odoo recycles a worker after this many requests, so a slow leak never grows unbounded.
LIMIT_REQUEST = 8192
#: Bytes in a megabyte, as odoo.conf counts memory.
MEGABYTE = 1024 * 1024
#: The hash Odoo's passlib context verifies the master password with.
MASTER_HASH_SCHEME = "pbkdf2-sha512"
#: passlib's own default: the secret is random and thrown away, so the rounds guard nothing.
MASTER_HASH_ROUNDS = 25000
MASTER_SALT_BYTES = 16
