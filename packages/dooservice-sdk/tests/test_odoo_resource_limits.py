"""What an Odoo container is allowed, which the orchestrator reserves to the megabyte."""

from __future__ import annotations

from dooservice_sdk.environments.odoo import OdooResourceLimits


def test_memory_holds_every_process_at_the_size_odoo_recycles_it_at() -> None:
    """Each worker and the cron at 640 MB, one of them up to 1280 MB, and 512 MB for the
    master and the websocket process: Odoo's own limits act before the container's."""
    assert OdooResourceLimits.memory(0) == "1280m"
    assert OdooResourceLimits.memory(1) == "2432m"
    assert OdooResourceLimits.memory(2) == "3072m"
    assert OdooResourceLimits.memory(4) == "4352m"
    assert OdooResourceLimits.memswap(1) == OdooResourceLimits.memory(1)


def test_a_development_environment_still_weighs_one_worker_of_cpu() -> None:
    assert OdooResourceLimits.cpu_shares(0) == OdooResourceLimits.cpu_shares(1)
    assert OdooResourceLimits.cpu_shares(4) == 4 * OdooResourceLimits.cpu_shares(1)
