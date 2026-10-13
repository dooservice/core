"""A project is made for one Odoo version, and none is assumed when it is missing."""

from __future__ import annotations

from pathlib import Path

import pytest

from dooservice_models import OdooVersionMissingError
from dooservice_sdk.projects.service import ProjectService


def test_a_project_without_a_version_is_refused(tmp_path: Path) -> None:
    with pytest.raises(OdooVersionMissingError):
        ProjectService(tmp_path).build_project("shop", odoo_version="")


def test_a_project_keeps_the_version_it_was_given(tmp_path: Path) -> None:
    assert ProjectService(tmp_path).build_project("shop", odoo_version="20.0").odoo_version == "20.0"
