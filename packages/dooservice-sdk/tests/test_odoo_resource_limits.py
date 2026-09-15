"""What an Odoo container is allowed, which the orchestrator reserves to the megabyte."""

from __future__ import annotations

from dooservice_sdk.environments.odoo import OdooResourceLimits


def test_memory_is_exact_megabytes_not_whole_gigabytes() -> None:
    assert OdooResourceLimits.memory(0) == "1280m"
    assert OdooResourceLimits.memory(1) == "1920m"
    assert OdooResourceLimits.memory(4) == "3840m"
    assert OdooResourceLimits.memswap(1) == OdooResourceLimits.memory(1)


def test_a_development_environment_still_weighs_one_worker_of_cpu() -> None:
    assert OdooResourceLimits.cpu_shares(0) == OdooResourceLimits.cpu_shares(1)
    assert OdooResourceLimits.cpu_shares(4) == 4 * OdooResourceLimits.cpu_shares(1)
