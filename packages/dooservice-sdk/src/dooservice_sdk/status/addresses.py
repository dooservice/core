"""The addresses an environment answers on, and what its page says while it does not."""

from __future__ import annotations

from dooservice_models import DomainState, Environment, EnvironmentState, LifecycleState

from .constants import StatusCase


class EnvironmentAddresses:
    @staticmethod
    def of(environment: Environment) -> list[str]:
        config = environment.config
        addresses = [config.primary_domain] if config.primary_domain else []
        if config.custom_domain is not None and config.custom_domain.domain:
            addresses.append(config.custom_domain.domain)
        return [address.lower() for address in addresses]

    @staticmethod
    def verifying(environment: Environment) -> str:
        """The custom domain not routed yet: its certificate waits for it to be verified."""
        custom = environment.config.custom_domain
        if custom is None or custom.status == DomainState.VERIFIED:
            return ""
        return custom.domain.lower()


class EnvironmentCase:
    """What a live environment's page says when the proxy cannot reach its Odoo. One
    that runs and still does not answer is starting while its healthcheck says so, and
    not responding after."""

    @staticmethod
    def of(environment: Environment, health: str) -> StatusCase | None:
        if environment.lifecycle_state != LifecycleState.ACTIVE:
            return None
        match environment.runtime_state:
            case EnvironmentState.STOPPED:
                return StatusCase.STOPPED
            case EnvironmentState.PROVISIONING:
                return StatusCase.CREATING
            case EnvironmentState.RUNNING if health == "starting":
                return StatusCase.STARTING
            case _:
                return StatusCase.NOT_RESPONDING
