"""Domain errors raised by repositories and services."""

from __future__ import annotations


class NotFoundError(Exception):
    pass


class ConflictError(Exception):
    pass


class ProjectNotFoundError(NotFoundError):
    def __init__(self, identifier: str = "") -> None:
        super().__init__(f"project '{identifier}' not found" if identifier else "project not found")


class EnvironmentNotFoundError(NotFoundError):
    def __init__(self, identifier: str = "") -> None:
        super().__init__(f"environment '{identifier}' not found" if identifier else "environment not found")


class EnvironmentWithoutContainerError(NotFoundError):
    """Asked to act on a container an environment does not have yet, or no longer has."""

    def __init__(self, environment_name: str) -> None:
        super().__init__(f"environment '{environment_name}' has no container: provision or rebuild it first")


class ProjectNameAlreadyExistsError(ConflictError):
    def __init__(self, name: str = "") -> None:
        super().__init__(f"project '{name}' already exists" if name else "project already exists")


class OdooVersionMissingError(ValueError):
    """A project is always made for one Odoo version: there is no version to assume."""

    def __init__(self, project: str) -> None:
        super().__init__(f"project {project} was asked for without an Odoo version")


class InvalidNameError(ValueError):
    """A project or environment name that would not be one folder under its parent."""

    def __init__(self, name: str) -> None:
        super().__init__(f"'{name}' is not a valid name: lower-case letters, digits and single hyphens")


class ProjectHasEnvironmentsError(ConflictError):
    def __init__(self, name: str = "") -> None:
        msg = (
            f"project '{name}' still has environments; delete them first" if name else "project still has environments"
        )
        super().__init__(msg)


class EnvironmentAlreadyExistsError(ConflictError):
    def __init__(self, identifier: str = "") -> None:
        super().__init__(f"environment '{identifier}' already exists" if identifier else "environment already exists")


class CustomDomainAlreadyExistsError(ConflictError):
    def __init__(self, domain: str = "") -> None:
        super().__init__(f"custom domain '{domain}' already attached" if domain else "custom domain already attached")


class CustomDomainNotFoundError(NotFoundError):
    def __init__(self, domain: str = "") -> None:
        super().__init__(f"custom domain '{domain}' not found" if domain else "custom domain not found")


class ProxyConfigNotFoundError(NotFoundError):
    def __init__(self) -> None:
        super().__init__("proxy config not initialised — run `doos proxy configure` first")


class DeploymentNotFoundError(NotFoundError):
    def __init__(self, environment_id: object, revision: int) -> None:
        super().__init__(f"deployment revision {revision} not found for environment {environment_id}")
