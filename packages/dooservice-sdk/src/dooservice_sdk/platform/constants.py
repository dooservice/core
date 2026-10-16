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

#: The platform's own modules in every Odoo image: a new image may bring a new version of
#: one, and its database is updated to it as the environment takes the image.
PLATFORM_MODULES = ("dooservice_brain",)
