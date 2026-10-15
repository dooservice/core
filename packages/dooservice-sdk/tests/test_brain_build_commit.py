"""A built module is committed as Dooservice, unless the AI's key ended up in what was written."""

from __future__ import annotations

from pathlib import Path
import subprocess

from dooservice_sdk.brain.building.commit import BuildCommit
from dooservice_sdk.brain.building.leak import KeyLeak

KEY = "sk-ant-build-key-only-in-the-process"


def repository(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "README.md").write_text("acme\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"], check=True
    )
    module = tmp_path / "dooservice_request_12"
    module.mkdir()
    (module / "__manifest__.py").write_text("{'name': 'Orders by channel'}")
    return module


async def test_the_module_is_committed_by_dooservice(tmp_path: Path) -> None:
    module = repository(tmp_path)
    committing = BuildCommit(tmp_path)

    leaked = await committing.leaks(KeyLeak(KEY), module)
    sha = await committing.make(module, "[ADD] dooservice_request_12: Orders by channel")

    author = subprocess.run(
        ["git", "-C", str(tmp_path), "log", "-1", "--format=%an"], capture_output=True, text=True
    ).stdout
    assert leaked is False
    assert len(sha) == 40
    assert author.strip() == "Dooservice"


async def test_the_key_in_a_new_file_is_found(tmp_path: Path) -> None:
    module = repository(tmp_path)
    (module / "data.xml").write_text(f"<odoo><!-- {KEY} --></odoo>")

    assert await BuildCommit(tmp_path).leaks(KeyLeak(KEY), module) is True


async def test_the_key_in_a_changed_file_outside_the_module_is_found(tmp_path: Path) -> None:
    module = repository(tmp_path)
    (tmp_path / "README.md").write_text(f"acme\n{KEY}\n")

    assert await BuildCommit(tmp_path).leaks(KeyLeak(KEY), module) is True
