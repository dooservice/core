"""The PostgreSQL superuser's password is never one every server shares."""

from __future__ import annotations

from pathlib import Path

from dooservice_sdk.config import Config, PostgresSettings
from dooservice_sdk.superuser_password import SuperuserPassword


def test_a_configured_password_is_the_one_used(tmp_path: Path) -> None:
    config = Config(data_dir=tmp_path, postgres=PostgresSettings(superuser_password="from-the-config"))
    assert config.superuser_password() == "from-the-config"
    assert not SuperuserPassword(tmp_path).path.exists()


def test_without_one_the_server_makes_its_own_and_keeps_it(tmp_path: Path) -> None:
    made = Config(data_dir=tmp_path).superuser_password()

    assert len(made) == 64
    assert Config(data_dir=tmp_path).superuser_password() == made
    assert oct(SuperuserPassword(tmp_path).path.stat().st_mode)[-3:] == "600"


def test_two_servers_never_get_the_same_one(tmp_path: Path) -> None:
    one = Config(data_dir=tmp_path / "one").superuser_password()
    other = Config(data_dir=tmp_path / "other").superuser_password()
    assert one != other
