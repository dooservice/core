"""Which repository an address names, and at which address a repository is reached.

These tests are here and not on each side of the platform because the rule is here: the
orchestrator and the agent read an address the same way, and a change reaches both at once.
"""

from __future__ import annotations

from dooservice_git import Repo


def named(url: str) -> Repo:
    """The repository an address names, for a test that wrote one that names one."""
    repo = Repo.of(url)
    assert repo is not None, url
    return repo


def test_the_same_repository_written_two_ways_is_one_repository() -> None:
    """What was broken: two ways of writing it gave two rows, two keys and two clones."""
    ssh = named("git@github.com:OCA/web.git")
    https = named("https://github.com/OCA/web")

    assert ssh == https
    assert ssh.https == "https://github.com/oca/web", "one identity, one stored value"
    assert hash(ssh) == hash(https), "it works as a dictionary key"


def test_how_it_was_written_does_not_change_what_it_is() -> None:
    written = (
        "https://github.com/OCA/Web/",
        "https://github.com/oca/web",
        "git@github.com:OCA/web.git",
        "git@github.com:oca/web",
    )

    assert len({named(url) for url in written}) == 1


def test_the_transport_is_chosen_when_it_is_fetched_and_not_when_it_is_stored() -> None:
    repo = named("https://github.com/OCA/web")

    assert repo.ssh == "git@github.com:oca/web.git", "what a deploy key understands"
    assert repo.https == "https://github.com/oca/web", "what a token understands, and a browser"
    assert repo.path == "oca/web", "what the GitHub API asks for, which already knows the host"


def test_what_is_stored_reads_back_as_what_it_was() -> None:
    """What is stored is still a URL, so it is read back with what wrote it."""
    repo = named("git@github.com:OCA/web.git")

    assert named(repo.https) == repo


def test_an_address_that_names_no_repository_is_not_one() -> None:
    assert Repo.of("file:///srv/another-customer") is None
    assert Repo.of("https://github.com") is None, "no owner and no name is no repository"
    assert Repo.of("https://github.com/OCA") is None, "the name is missing"
    assert Repo.of("https://github.com/OCA/web/tree/17.0") is None, "that is a page, not a repository"


def test_a_folder_is_its_own_name_and_a_path_is_its_whole_identity() -> None:
    repo = named("git@github.com:OCA/web.git")

    assert repo.folder == "web"
    assert repo.slug == "github-com-oca-web"
    assert repo.slug == named("https://github.com/OCA/web").slug, "one identity, one directory"
    assert repo.slug != named("https://github.com/acme/web").slug, "and two owners, two directories"
    assert named("https://github.com/OCA/web,x").slug.isascii()
    assert "," not in named("https://github.com/OCA/web,x").slug, "addons_path separa por comas"


def test_an_address_that_is_not_a_repository_needs_no_list_of_forbidden_things() -> None:
    """It is missing parts, so it never becomes a repository. There is nothing to forbid."""
    assert Repo.of("file:///srv/another-customer") is None, "the server's own disk: no host"
    assert Repo.of("ext::sh -c evil") is None, "a shell: no host"
    assert Repo.of("https://github.com/OCA/web/tree/17.0") is None, "a page: the name is not one"
    assert Repo.of("https://github.com/OCA") is None, "no name"
    assert Repo.of("  ") is None
