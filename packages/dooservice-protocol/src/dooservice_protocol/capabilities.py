"""What an agent announces on its heartbeat, so the orchestrator only sends what it understands.

One list for both sides: the agent announces these, the orchestrator asks for them by
the same name. Every value keeps the string it was born with, because agents already in
the field announce it and an orchestrator reading a new spelling would see none of them.
"""

from __future__ import annotations

from enum import StrEnum


class AgentCapability(StrEnum):
    #: The results of its jobs go to a stream of their own, which its credential may use.
    RESULTS = "results/agent"
    #: The platform jobs: its owner's update settings, and an environment taking its new image.
    PLATFORM = "platform/1"
    #: The update hours set from the panel: it keeps them and updates by them.
    SCHEDULE = "schedule/1"
    #: «Update now» takes the published platform too, not only the agent.
    TAKE_NOW = "platform-now/1"
    #: Consoles in an operator container beside the environment.
    CONSOLE = "console/1"
    #: A console on production: read only as a role of its own, changes only while allowed.
    PRODUCTION_CONSOLE = "console/production/1"
    #: A retention job may also forget the records of backups that have no file left.
    BACKUP_HISTORY = "retention/purge"
    #: A backup can be restored into a scratch database to prove it opens.
    BACKUP_VERIFY = "backup/verify"
    #: A restore can be told where to take its file from, and the list says where each one is.
    BACKUP_ORIGIN = "backup/origin"
    #: Backups are a dump and a list of filestore files, and a download is put together on request.
    BACKUP_EXPORT = "backup/export"
    #: A clone can be made from a full backup of the source instead of the source as it is.
    CLONE_FROM_BACKUP = "clone/from-backup"
    #: Its environments take a link signed by the platform from «Connect» in the panel.
    CONNECT = "connect/1"
    #: A page for every address its Odoo cannot answer, and a temporary copy that expired
    #: says so for a while: its address is worth keeping in the zone until then.
    STATUS_PAGES = "status_pages/1"
    #: Its shared containers can be replaced when asked, without waiting for the window.
    APPLY_SHARED = "platform/apply-shared"
    #: It takes away what no environment owns any more when the orchestrator asks it to.
    COLLECTOR = "collector/1"
    #: An environment's Odoo answers ORM operations asked through `query.odoo`.
    ODOO_QUERY = "odoo/query"
    #: AI agents work on a project's code in a workspace of their own, through `workspace.*`.
    WORKSPACES = "workspaces/1"
    #: Its connection to NATS is encrypted: it reached the bus over TLS, through the proxy.
    NATS_TLS = "nats/tls"
    #: What a relay calls itself on every heartbeat, the one thing that tells it apart from a
    #: server; said by the machine, so one reinstalled as something else stops claiming it.
    RELAY = "relay"


#: Before an Odoo version, `operator/19.0`: its operator image is on the server.
OPERATOR_CAPABILITY_PREFIX = "operator/"
