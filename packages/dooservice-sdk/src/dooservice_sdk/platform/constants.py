"""The platform's files on the server, and how a container's health is read."""

from __future__ import annotations

from dooservice_models import POSTGRES_IMAGE
from dooservice_models.constants import ODOO_IMAGE, OPERATOR_IMAGE

BYTES_PER_GB = 1024**3

EARLY_FILE = "update/early"

SECONDS_PER_DAY = 24 * 60 * 60

HEALTHY = "healthy"
UNHEALTHY = "unhealthy"
RUNNING = "running"
EXITED_STATES = ("exited", "dead")

OUR_REPOSITORIES = (ODOO_IMAGE, OPERATOR_IMAGE, POSTGRES_IMAGE.rpartition(":")[0])

PINS_FILE = "images.json"

REQUESTED_FILE = "update/requested-platform"
REQUESTED_MAX_BYTES = 64

SCHEDULE_FILE = "update/schedule.json"
SCHEDULE_MAX_BYTES = 4096

#: What the retired business layer left in an environment, cleared as it takes a new image:
#: the Odoo module it installed, the role it read production with, the suffix of its test
#: copies and the folders it kept beside each project.
RETIRED_MODULE = "dooservice_brain"
RETIRED_READER_ROLE = "dooservice_brain_reader"
RETIRED_TEST_COPY_SUFFIX = "_test"
RETIRED_FOLDERS = ("business", "brain")
#: Fed to `odoo shell`: the retired module uninstalled the way Odoo's own button does it.
RETIRED_UNINSTALL = (
    "env['ir.module.module'].search([('name', '=', 'dooservice_brain'), ('state', '=', 'installed')])"
    ".button_immediate_uninstall(); env.cr.commit()"
)
