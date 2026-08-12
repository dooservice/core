"""What the dashboard may change about an agent, and what comes back.

The file seeds these once; after that they live in the agent's own database. Secrets
go out masked, because a screen needs to know whether a key is set — not what it is.
"""

from __future__ import annotations

from dooservice_sdk.jobs.handlers.settings import keeping_secrets, masked


def test_a_secret_is_reported_as_set_without_being_reported() -> None:
    shown = masked({"s3": {"endpoint": "https://s3", "secret_key": "the-real-key"}})

    assert shown["s3"]["endpoint"] == "https://s3"
    assert shown["s3"]["secret_key"] == "••••••••"  # noqa: S105 — a mask, not a password
    assert "the-real-key" not in str(shown)


def test_an_unset_secret_is_not_dressed_up_as_one() -> None:
    """Masking an empty value would show a key where there is none."""
    assert masked({"s3": {"secret_key": ""}})["s3"]["secret_key"] == ""


def test_saving_without_the_secret_keeps_the_stored_one() -> None:
    """The screen never received it, so it cannot send it back to change the bucket
    name — and losing the key on every unrelated edit would be its own outage."""
    merged = keeping_secrets(
        {"bucket": "old", "secret_key": "stored"},
        {"bucket": "new", "secret_key": ""},
    )

    assert merged == {"bucket": "new", "secret_key": "stored"}


def test_a_new_secret_replaces_the_stored_one() -> None:
    merged = keeping_secrets({"secret_key": "stored"}, {"secret_key": "rotated"})  # noqa: S105

    assert merged["secret_key"] == "rotated"
