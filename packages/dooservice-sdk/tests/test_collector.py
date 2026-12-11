"""The collector takes away only what nobody owns, old enough, and leaves everything else."""

from __future__ import annotations

import os
from pathlib import Path
import time

from dooservice_protocol import LeftoverKind
from dooservice_sdk.collector.certificates import CertificateLeftovers
from dooservice_sdk.collector.databases import DatabaseLeftovers
from dooservice_sdk.collector.folders import FolderLeftovers
from dooservice_sdk.collector.owners import Owners
from dooservice_sdk.collector.round import Collector

LIVE = "1c687c00239a4cecae08e9bef16cfdbd"
GONE = "2ee880c0dd0b4c3a9a1b2c3d4e5f6a7b"
HELD = "4cc0cc4f8f244399901c0234adf3e09c"
OLD = time.time() - 2 * 60 * 60


def owners() -> Owners:
    return Owners(
        environment_ids={LIVE, HELD},
        project_names={"contoso"},
        folders={("contoso", "contoso-development-1c68")},
        hostnames={"contoso.dooservice.sh", "*.northwind.dooservice.sh"},
        held_ids={HELD},
    )


def aged(path: Path) -> Path:
    path.mkdir(parents=True)
    (path / "file").write_text("x" * 10)
    os.utime(path, (OLD, OLD))
    return path


class TestCertificates:
    def test_only_names_nobody_has_go(self) -> None:
        store = {
            "letsencrypt": {
                "Certificates": [
                    {"domain": {"main": "contoso.dooservice.sh"}},
                    {"domain": {"main": "polleria-buen-sabor.dooservice.sh"}},
                    {"domain": {"main": "*.northwind.dooservice.sh"}},
                ]
            }
        }
        gone = CertificateLeftovers.prune(store, owners())
        assert gone == ["polleria-buen-sabor.dooservice.sh"]
        assert len(store["letsencrypt"]["Certificates"]) == 2


def environment(path: Path) -> Path:
    aged(path)
    (path / "config").mkdir()
    (path / "config" / "odoo.conf").write_text("[options]")
    os.utime(path, (OLD, OLD))
    return path


class TestFolders:
    async def test_only_an_environment_of_nobody_goes(self, tmp_path: Path) -> None:
        projects, history = tmp_path / "projects", tmp_path / "console-history"
        environment(projects / "contoso" / "contoso")
        environment(projects / "contoso" / "contoso-development-1c68")
        environment(projects / "contoso" / "contoso-development-4cc0")
        environment(projects / "contoso" / "contoso-development-2ee8")
        environment(projects / "polleria" / "polleria-development-2ee8")
        aged(history / "2ee880c0-dd0b-4c3a-9a1b-2c3d4e5f6a7b")
        (projects / "contoso" / "contoso-development-9999" / "config").mkdir(parents=True)
        (projects / "contoso" / "contoso-development-9999" / "config" / "odoo.conf").write_text("")

        removed = await FolderLeftovers(projects, history).collect(owners())

        assert sorted(item.name for item in removed) == [
            "console-history/2ee880c0-dd0b-4c3a-9a1b-2c3d4e5f6a7b",
            "projects/contoso/contoso-development-2ee8",
            "projects/polleria/polleria-development-2ee8",
        ]
        assert (projects / "contoso" / "contoso-development-9999").exists()
        assert (projects / "polleria").exists()

    async def test_keys_and_whatever_somebody_keeps_in_a_project_stay(self, tmp_path: Path) -> None:
        projects, history = tmp_path / "projects", tmp_path / "console-history"
        kept = [
            projects / "contoso" / "deploy_key",
            projects / "contoso" / "submodule_keys",
            projects / "contoso" / "docs",
            projects / "contoso" / "odoo-base",
            projects / "contoso" / ".claude",
            projects / "odoo-zkteco" / "manuales",
            history / "notas",
        ]
        for folder in kept:
            aged(folder)

        removed = await FolderLeftovers(projects, history).collect(owners())

        assert removed == []
        assert all(folder.exists() for folder in kept)


class FakePostgres:
    def __init__(self) -> None:
        self.dropped: list[str] = []

    async def rows(self, query: str) -> list[list[str]]:
        if "pg_database_size" in query:
            return [
                [f"db_{LIVE[:8]}", str(int(OLD)), "100"],
                [f"db_{GONE[:8]}", str(int(OLD)), "200"],
                [f"db_{GONE[:7]}9", str(int(time.time())), "300"],
                ["verify_abc", str(int(OLD)), "5"],
                ["db_clientes", str(int(OLD)), "7"],
            ]
        if "pg_roles" in query and "datdba" not in query:
            return [[f"usr_{LIVE[:8]}"], [f"usr_{GONE[:7]}a"], ["usr_contable"]]
        return []

    async def deprovision_environment(self, database: str, role: str) -> None:
        self.dropped += [database, role]

    async def drop_database(self, database: str) -> None:
        self.dropped.append(database)

    async def drop_role(self, role: str) -> None:
        self.dropped.append(role)


class FakePooler:
    def __init__(self) -> None:
        self.removed: list[str] = []

    def database_names(self) -> list[str]:
        return ["postgres", f"db_{LIVE[:8]}", f"db_{GONE[:8]}"]

    async def remove_database(self, database: str, user: str) -> None:
        self.removed.append(database)


class TestDatabases:
    async def test_an_old_database_of_nobody_goes_a_new_one_waits(self) -> None:
        pg, pooler = FakePostgres(), FakePooler()

        removed = await DatabaseLeftovers(pg, pooler).collect(owners())

        assert pg.dropped == [f"db_{GONE[:8]}", f"usr_{GONE[:8]}", "verify_abc", f"usr_{GONE[:7]}a"]
        assert pooler.removed == [f"db_{GONE[:8]}"]
        assert {item.kind for item in removed} == {LeftoverKind.DATABASE, LeftoverKind.POOLER, LeftoverKind.ROLE}


class TestHalt:
    def test_most_of_a_server_at_once_is_a_mistake_one_of_two_is_not(self) -> None:
        assert Collector.too_many({"a", "b", "c", "d"}, {"a"})
        assert not Collector.too_many({"a", "b", "c", "d", "e", "f", "g"}, {"a", "b", "c", "d"})
        assert not Collector.too_many({"a", "b"}, set())
