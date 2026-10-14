"""What the jobs call has to exist.

A job runs on a customer's server, not here: a call to a method that does not exist is
seen by nobody until somebody presses the button, and then the error is
`'GitService' object has no attribute 'move_out_of_the_root'` in the middle of a sync.
That is what happened: the rewrite of the git service took two methods with it and the
jobs kept calling them.

This does not test what they do; it tests that they are there. The code is read with
`ast`, as Python reads it, so a call is a call and not something that looks like one.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path
from string import ascii_lowercase

from dooservice_git.checkout import Fetched, Git, GitBackend
from dooservice_git.checkout.through_gitd.fetch import GitdFetch
from dooservice_git.checkout.through_gitd.submodules import GitdSubmodules

import dooservice_db_agent

SOURCE = Path(__file__).resolve().parents[1] / "src" / "dooservice_sdk"
HANDLERS = SOURCE / "jobs" / "handlers"
CHAIN_CHARACTERS = frozenset(ascii_lowercase + "_.")
FETCHES = frozenset({("fetch", "clone"), ("fetch", "pull")})


class SourceReading:
    """The calls and attributes the SDK's code names, read from its syntax tree."""

    @staticmethod
    def trees(folder: Path, recursive: bool = False) -> Iterator[ast.Module]:
        for source in folder.rglob("*.py") if recursive else folder.glob("*.py"):
            yield ast.parse(source.read_text())

    @classmethod
    def reached(cls, attribute: str) -> set[str]:
        """Every `ctx.sdk.<attribute>.what.ever` the jobs name, whole."""
        marker = f"sdk.{attribute}."
        found: set[str] = set()
        for tree in cls.trees(HANDLERS):
            for node in ast.walk(tree):
                written = ast.unparse(node) if isinstance(node, ast.Attribute) else ""
                if marker not in written:
                    continue
                chain = "".join(cls.leading_chain(written.split(marker, 1)[1])).strip(".")
                if chain:
                    found.add(chain)
        return found

    @staticmethod
    def leading_chain(text: str) -> Iterator[str]:
        for character in text:
            if character not in CHAIN_CHARACTERS:
                return
            yield character

    @classmethod
    def repository_calls(cls) -> set[tuple[str, str]]:
        """Every `<Something>Repository.method(` anywhere in the SDK."""
        found: set[tuple[str, str]] = set()
        for tree in cls.trees(SOURCE, recursive=True):
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                    continue
                owner = node.func.value
                if isinstance(owner, ast.Name) and owner.id.endswith("Repository") and owner.id[0].isupper():
                    found.add((owner.id, node.func.attr))
        return found

    @staticmethod
    def backend_chain(node: ast.expr) -> tuple[str, str] | None:
        """`backend.<part>.<method>` as its two names, or None when it is anything else."""
        if not isinstance(node, ast.Attribute) or not isinstance(node.value, ast.Attribute):
            return None
        root = node.value.value
        if not isinstance(root, ast.Name) or root.id != "backend":
            return None
        return node.value.attr, node.attr

    @classmethod
    def backend_calls(cls) -> set[str]:
        called: set[str] = set()
        for tree in cls.trees(HANDLERS):
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and (chain := cls.backend_chain(node.func)):
                    called.add(".".join(chain))
        return called

    @classmethod
    def fetched_fields(cls) -> set[str]:
        """The fields read off whatever `await backend.fetch.clone(...)` or `pull` returned."""
        fields: set[str] = set()
        for tree in cls.trees(HANDLERS):
            results = {
                target.id
                for node in ast.walk(tree)
                if isinstance(node, ast.Assign)
                and isinstance(node.value, ast.Await)
                and isinstance(node.value.value, ast.Call)
                and cls.backend_chain(node.value.value.func) in FETCHES
                for target in node.targets
                if isinstance(target, ast.Name)
            }
            fields |= {
                node.attr
                for node in ast.walk(tree)
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in results
            }
        return fields


def leads_somewhere(root: object, chain: str) -> bool:
    held = root
    for step in chain.split("."):
        if not hasattr(held, step):
            return False
        held = getattr(held, step)
    return True


def test_every_git_call_a_job_makes_is_a_thing_that_exists() -> None:
    """The whole chain, not only its first step: `sdk.git.keys.for_project` is three."""
    git = Git(Path("/tmp/dooservice-does-not-matter"), Path("/tmp/gitd.sock"))
    reached = SourceReading.reached("git")
    missing = sorted(chain for chain in reached if not leads_somewhere(git, chain))

    assert reached, "the handlers call git, and this has to see them"
    assert missing == [], f"the jobs call what does not exist: {missing}"


def test_every_repository_method_the_sdk_calls_is_a_method_that_exists() -> None:
    """The same, against the agent's database.

    It happened: the session called `EnvironmentRepository.get_by_id`, which is called
    `get`, and nobody knew until a customer opened a session and the screen stayed saying
    it was looking at the environment.
    """
    missing = sorted(
        f"{name}.{method}"
        for name, method in SourceReading.repository_calls()
        if hasattr(dooservice_db_agent, name) and not hasattr(getattr(dooservice_db_agent, name), method)
    )

    assert missing == [], f"the SDK calls what does not exist: {missing}"


def test_the_repositories_the_sdk_names_are_repositories_the_agent_has() -> None:
    unknown = sorted({name for name, _ in SourceReading.repository_calls() if not hasattr(dooservice_db_agent, name)})

    assert unknown == [], f"repositories dooservice_db_agent does not export: {unknown}"


def backend_of(git: Git) -> GitBackend:
    """What `await sdk.git.backend()` hands a job, without asking gitd whether it answers."""
    return GitBackend(
        fetch=GitdFetch(git.where, git.credentials, git.workspaces),
        submodules=GitdSubmodules(git.where, git.credentials, git.workspaces),
    )


def test_every_backend_call_a_job_makes_is_a_thing_that_exists() -> None:
    backend = backend_of(Git(Path("/tmp/dooservice-does-not-matter"), Path("/tmp/gitd.sock")))
    called = SourceReading.backend_calls()
    missing = sorted(chain for chain in called if not leads_somewhere(backend, chain))

    assert called, "the handlers make backend calls, and this has to see them"
    assert missing == [], f"the jobs call what does not exist: {missing}"


def test_every_field_a_job_reads_off_a_git_result_is_a_field_that_exists() -> None:
    fields = SourceReading.fetched_fields()
    missing = sorted(field for field in fields if not hasattr(Fetched(commit=""), field))

    assert fields, "the handlers read results, and this has to see them"
    assert missing == [], f"the jobs read fields that do not exist: {missing}"
