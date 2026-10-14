"""A customer's `.gitmodules`: what it says, and what is written into it without touching the rest.

It lives in the customer's repository, so every writing test also checks what did NOT
change: its comments, its order and its options. A commit that reformats somebody else's
file is a commit nobody asked for.
"""

from __future__ import annotations

from dooservice_git import GitModules, Repo, Submodule

DECLARED = """# nuestros addons
[submodule "web"]
\tpath = addons/web
\turl = https://github.com/OCA/web
\tbranch = 17.0
[submodule "queue"]
\tpath = addons/queue
\turl = git@github.com:OCA/queue.git
"""


def named(url: str) -> Repo:
    """The repository an address names, for a test that wrote one that names one."""
    repo = Repo.of(url)
    assert repo is not None, url
    return repo


def test_it_reads_every_entry_in_the_order_the_file_declares_them() -> None:
    entries = GitModules.read(DECLARED)

    assert [one.path for one in entries] == ["addons/web", "addons/queue"]
    assert entries[0].branch == "17.0"
    assert entries[1].branch == "", "un submodulo sin rama queda clavado a su commit"


def test_a_section_without_a_path_or_a_url_is_not_a_submodule() -> None:
    """Git no puede traer eso, asi que la plataforma tampoco lo cuenta."""
    assert GitModules.read('[submodule "roto"]\n\turl = https://github.com/OCA/web\n') == []
    assert GitModules.read('[submodule "roto"]\n\tpath = addons/roto\n') == []
    assert GitModules.read("") == []


def test_a_submodule_is_found_by_which_repository_it_is() -> None:
    """Como lo escribio el cliente es cosa suya, y no algo contra lo que comparar texto."""
    found = GitModules.find(DECLARED, named("git@github.com:OCA/web.git"))

    assert found is not None
    assert found.path == "addons/web"
    queue = GitModules.find(DECLARED, named("https://github.com/oca/queue"))
    assert queue is not None
    assert queue.path == "addons/queue"
    assert GitModules.find(DECLARED, named("https://github.com/acme/otro")) is None


def test_declaring_one_leaves_everything_else_exactly_as_estaba() -> None:
    written = GitModules.declaring(
        DECLARED, Submodule(path="addons/mine", url="git@github.com:acme/mine.git", branch="17.0")
    )

    assert written.startswith(DECLARED), "lo que habia se queda, letra por letra"
    assert '[submodule "addons/mine"]' in written
    assert "\turl = git@github.com:acme/mine.git\n" in written
    assert "\tbranch = 17.0\n" in written
    assert [one.path for one in GitModules.read(written)][-1] == "addons/mine"


def test_declaring_a_path_that_is_already_there_changes_nothing() -> None:
    """Declared twice it is a file git does not read, and the one already there wins."""
    again = GitModules.declaring(DECLARED, Submodule(path="addons/web", url="https://github.com/OCA/web"))

    assert again == DECLARED


def test_a_file_with_no_final_newline_does_not_glue_the_new_entry_to_the_last_line() -> None:
    written = GitModules.declaring(
        '[submodule "web"]\n\tpath = addons/web\n\turl = https://github.com/OCA/web',
        Submodule(path="addons/mine", url="git@github.com:acme/mine.git"),
    )

    assert len(GitModules.read(written)) == 2


def test_removing_one_takes_its_whole_section_and_leaves_the_others() -> None:
    """Leaving the header without its lines is a submodule with no url, worse than none."""
    left = GitModules.without(DECLARED, "addons/web")

    assert [one.path for one in GitModules.read(left)] == ["addons/queue"]
    assert "OCA/web" not in left
    assert "# nuestros addons" in left, "lo que no era suyo sigue ahi"


def test_removing_the_only_one_leaves_an_empty_file_and_not_a_broken_one() -> None:
    only = '[submodule "web"]\n\tpath = addons/web\n\turl = https://github.com/OCA/web\n'

    assert GitModules.without(only, "addons/web") == ""


def test_removing_a_path_that_is_not_there_changes_nothing() -> None:
    assert GitModules.without(DECLARED, "addons/nope").strip() == DECLARED.strip()
