"""Where an agent keeps its backups, and who decides it.

The file seeds this once; after that it lives in the agent's own database, so the
dashboard's answer survives a restart. Only backups: everything else about a server
is load-bearing before a screen can reach it.
"""

from __future__ import annotations

from dooservice_protocol import AgentSettingsSetArgs
from dooservice_sdk.config import Config


def test_only_backups_can_be_set_from_away() -> None:
    """A server's domain, proxy and DNS account are already holding the machine up by
    the time anyone opens a dashboard. Offering them there invites changing what
    cannot be changed safely — so the message has nowhere to put them."""
    assert set(AgentSettingsSetArgs.__struct_fields__) == {"s3"}


def test_the_file_seeds_backups_and_nothing_else() -> None:
    stored = Config().stored_settings()

    assert set(stored) == {"s3"}


def test_applying_replaces_the_section_whole() -> None:
    """Merging key by key means a value cleared in the dashboard quietly keeps
    whatever the file happened to have."""
    config = Config()
    config.apply({"s3": {"endpoint": "https://s3", "bucket": "nightly"}})

    assert config.s3.endpoint == "https://s3"
    assert config.s3.bucket == "nightly"
    assert config.s3.access_key == ""


def test_nothing_stored_leaves_the_file_alone() -> None:
    """A server that has never been configured from the dashboard runs on its file,
    not on an empty section overwriting it."""
    config = Config()
    config.s3.bucket = "from-the-file"
    config.apply({})

    assert config.s3.bucket == "from-the-file"
