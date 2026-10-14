from __future__ import annotations

from dooservice_docker.payload import ContainerPayload
from dooservice_models import ODOO_ADDONS_MOUNT


def test_volumes_are_read_write_unless_marked_read_only() -> None:
    payload = ContainerPayload.volumes_to_payload({"odoo_data_1": "/var/lib/odoo", "/srv/addons": ODOO_ADDONS_MOUNT})

    assert payload["odoo_data_1"] == {"bind": "/var/lib/odoo", "mode": "rw"}
    assert payload["/srv/addons"] == {"bind": "/mnt/addons", "mode": "ro"}
