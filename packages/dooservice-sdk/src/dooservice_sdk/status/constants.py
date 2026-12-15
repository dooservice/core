"""What each address's card says, and how the proxy reaches the page that shows it."""

from __future__ import annotations

from enum import StrEnum

from dooservice_protocol.jobs import JobKind


class StatusCase(StrEnum):
    """The same names the status image reads; an address with no card has no Odoo."""

    CREATING = "creating"
    UPDATING = "updating"
    RESTORING = "restoring"
    STARTING = "starting"
    MAINTENANCE = "maintenance"
    NOT_RESPONDING = "not_responding"
    VERIFYING_DOMAIN = "verifying_domain"
    STOPPED = "stopped"
    EXPIRED = "expired"


CARD_SUFFIX = ".json"
CARD_MODE = 0o644
DIRECTORY_MODE = 0o755
STATUS_MOUNT = "/status:ro"
STATUS_MEMORY = "64m"

ROUTING_FILE = "status.yml"
MIDDLEWARE = "dooservice-status"
ERROR_STATUSES = "502-504"
ERROR_QUERY = "/_dooservice/status/{status}"
#: Only a production router takes it: Odoo's own error page is what somebody debugging a
#: development copy wants to see.
FAILURE_MIDDLEWARE = "dooservice-status-failed"
FAILURE_STATUSES = "500"

#: Another value replaces the proxy on every server in its next window: its command
#: changed, and Traefik only reads its command when it is created.
TRAEFIK_SPEC = "status-pages"
#: The proxy's settings when the routing file could not be written: no middleware on the
#: entrypoint, since one that does not exist turns every router of it off.
TRAEFIK_SPEC_PLAIN = "no-status-pages"

#: How often every card is looked at again; a job that ends asks for it sooner.
SYNC_SECONDS = 15

#: How long a temporary copy's address says it expired before it is forgotten.
EXPIRED_KEPT_SECONDS = 7 * 24 * 60 * 60

#: The jobs during which an environment may not answer, and what its page says meanwhile.
JOB_CASES: dict[str, StatusCase] = {
    JobKind.ENV_PROVISION: StatusCase.CREATING,
    JobKind.ENV_CLONE: StatusCase.CREATING,
    JobKind.ENV_REBUILD: StatusCase.UPDATING,
    JobKind.ENV_RENEW_IMAGE: StatusCase.UPDATING,
    JobKind.GIT_PULL: StatusCase.UPDATING,
    JobKind.SUBMODULE_SYNC: StatusCase.UPDATING,
    JobKind.ENV_UPDATE_WORKERS: StatusCase.UPDATING,
    JobKind.BACKUP_RESTORE: StatusCase.RESTORING,
    JobKind.ENV_ROLLBACK: StatusCase.RESTORING,
    JobKind.ENV_START: StatusCase.STARTING,
    JobKind.ENV_RESTART: StatusCase.STARTING,
}
