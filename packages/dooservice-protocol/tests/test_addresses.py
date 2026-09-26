"""What can be read off a repository address, and what is refused instead of repaired.

These used to live twice, like the code did: half in the orchestrator's tests and half
implied by the agent's. They belong next to the rule they protect, because both sides of
the platform now read an address the same way and a change here reaches both at once.
"""

from __future__ import annotations

from dooservice_protocol import Address


def test_a_repository_is_named_the_same_however_it_is_written() -> None:
    assert Address.name("git@github.com:odoo/enterprise.git") == "odoo/enterprise"
    assert Address.name("https://github.com/odoo/enterprise") == "odoo/enterprise"
    assert Address.name("https://github.com/odoo/enterprise/") == "odoo/enterprise"


def test_the_folder_a_repository_gets_is_its_own_name() -> None:
    """So an environment's addons directory reads like the list of what it loads."""
    assert Address.folder("git@github.com:OCA/web.git") == "web"
    assert Address.folder("https://github.com/OCA/web") == "web"
    assert Address.folder("") == "repo", "nada que leer no deja una carpeta sin nombre"


def test_a_slug_is_readable_where_it_can_be_and_unique_always() -> None:
    first = Address.slug("git@github.com:odoo/enterprise.git")
    second = Address.slug("https://github.com/odoo/enterprise")

    assert first.startswith("odoo-enterprise-")
    assert first != second, "dos formas de escribirlo son dos direcciones distintas en disco"


def test_the_two_ways_of_writing_a_repository_convert_into_each_other() -> None:
    """Which one is used is not a taste: a key speaks SSH, a token speaks HTTPS."""
    assert Address.as_https("git@github.com:OCA/web.git") == "https://github.com/OCA/web"
    assert Address.as_ssh("https://github.com/OCA/web") == "git@github.com:OCA/web.git"
    assert Address.as_https("https://github.com/OCA/web") == "https://github.com/OCA/web"
    assert Address.as_ssh("git@github.com:OCA/web.git") == "git@github.com:OCA/web.git"
    assert Address.both("git@github.com:OCA/web.git") == [
        "https://github.com/OCA/web", "git@github.com:OCA/web.git",
    ]


def test_an_address_of_another_shape_is_left_exactly_as_it_was_written() -> None:
    assert Address.as_https("git@github.com") == ""
    assert Address.as_ssh("https://github.com") == ""


def test_only_the_two_shapes_the_platform_fetches_are_understood() -> None:
    """`file://` and `ext::` reach the server's own disk; a space is a typo, not an address."""
    assert Address.understood("git@github.com:OCA/web.git") is True
    assert Address.understood("https://github.com/OCA/web") is True
    assert Address.understood("file:///srv/otro-cliente") is False
    assert Address.understood("ext::sh -c evil") is False
    assert Address.understood("https://github.com/OCA/ web") is False


def test_which_credential_an_address_can_carry_follows_from_its_shape() -> None:
    """Storing an address the credential cannot use is storing a failure for later."""
    assert Address.takes_a_key("git@github.com:OCA/web.git") is True
    assert Address.takes_a_key("https://github.com/OCA/web") is False
    assert Address.takes_a_token("https://github.com/OCA/web") is True
    assert Address.takes_a_token("git@github.com:OCA/web.git") is False
