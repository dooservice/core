"""Where an environment's network gets its addresses."""

from __future__ import annotations

import ipaddress

from dooservice_sdk.environments.tenant_network import SubnetPlan


def test_many_environments_share_one_range() -> None:
    """Each network is a route of the machine too: counting those as foreign burnt a range each."""
    held: list[str] = []
    for _ in range(200):
        routes = [ipaddress.IPv4Network(text) for text in held]
        held.append(SubnetPlan.free(held, routes))

    assert len(set(held)) == 200
    assert all(text.startswith("10.213.") for text in held)


def test_a_range_the_office_uses_is_left_alone() -> None:
    office = ipaddress.IPv4Network("10.213.5.0/24")

    assert SubnetPlan.free([], [office]).startswith("10.214.")
