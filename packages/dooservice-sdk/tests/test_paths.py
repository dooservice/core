from pathlib import Path

import pytest

from dooservice_models import InvalidNameError
from dooservice_sdk.paths import SafePaths


@pytest.mark.parametrize("name", ["acme", "acme-erp", "a1"])
def test_valid_names_pass(name: str) -> None:
    assert SafePaths.ensure_valid_name(name) == name


@pytest.mark.parametrize("name", ["", "..", "Acme", "a_b", "a/b", "-a", "a-", "a--b", "a" * 64])
def test_invalid_names_are_refused(name: str) -> None:
    with pytest.raises(InvalidNameError):
        SafePaths.ensure_valid_name(name)


def test_folder_within_stays_under_root(tmp_path: Path) -> None:
    expected = tmp_path.resolve() / "acme" / "acme-development-1a2b"
    assert SafePaths.folder_within(tmp_path, "acme", "acme-development-1a2b") == expected


@pytest.mark.parametrize("names", [("..",), ("a/../..",), ("",), (".",), ("acme", ".."), ("/etc",)])
def test_folder_within_refuses_climbing_out(tmp_path: Path, names: tuple[str, ...]) -> None:
    with pytest.raises(InvalidNameError):
        SafePaths.folder_within(tmp_path, *names)


def test_folder_within_refuses_a_symlink_out(tmp_path: Path) -> None:
    (tmp_path / "root").mkdir()
    (tmp_path / "root" / "evil").symlink_to(tmp_path)
    with pytest.raises(InvalidNameError):
        SafePaths.folder_within(tmp_path / "root", "evil")
