"""Every business job the protocol names has a handler, and nothing of the brain is registered."""

from __future__ import annotations

from dooservice_protocol import AgentCapability, JobKind
from dooservice_sdk.jobs.registry import JOBS


def test_every_business_job_kind_is_registered() -> None:
    business = {kind for kind in JobKind if kind.startswith("business.")}

    assert business == {kind for kind in JOBS if kind.startswith("business.")}
    assert len(business) == 14


def test_nothing_of_the_brain_or_the_assistant_remains() -> None:
    assert not [kind for kind in JOBS if kind.startswith(("brain.", "assistant."))]
    assert not [kind for kind in JobKind if kind.startswith(("brain.", "assistant."))]
    assert not [capability for capability in AgentCapability if capability.startswith(("brain", "assistant"))]
    assert AgentCapability.BUSINESS == "business/1"
