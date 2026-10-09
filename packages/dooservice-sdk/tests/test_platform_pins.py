"""What a server takes from a platform, and what it lets go of."""

from __future__ import annotations

from pathlib import Path

from dooservice_transport.releases import PinnedImage, PlatformImages

from dooservice_sdk.platform.pins import ImagePins

ODOO = "ghcr.io/dooservice/dooservice-odoo"


def odoo(digit: str) -> PlatformImages:
    return PlatformImages(odoo={"18.0": PinnedImage(repository=ODOO, tag="18.0", digest="sha256:" + digit * 64)})


def test_without_a_platform_the_tag_is_used(tmp_path: Path) -> None:
    assert ImagePins(tmp_path).odoo("18.0") == f"{ODOO}:18.0"
    assert ImagePins().infrastructure("traefik", "traefik:v3.7.14") == "traefik:v3.7.14"


def test_a_platform_pins_by_digest_and_survives_a_restart(tmp_path: Path) -> None:
    ImagePins(tmp_path).adopt("2026.10.09.1200", odoo("a"))
    reopened = ImagePins(tmp_path)
    assert reopened.platform == "2026.10.09.1200"
    assert reopened.odoo("18.0") == f"{ODOO}@sha256:" + "a" * 64


def test_what_the_last_platform_replaced_goes_only_one_platform_later(tmp_path: Path) -> None:
    pins = ImagePins(tmp_path)
    assert pins.adopt("1", odoo("a")) == []
    assert pins.adopt("2", odoo("b")) == []
    assert pins.adopt("3", odoo("c")) == [f"{ODOO}@sha256:" + "a" * 64]


def test_the_same_digest_keeps_the_day_it_arrived(tmp_path: Path) -> None:
    pins = ImagePins(tmp_path)
    pins.adopt("1", odoo("a"))
    since = pins.odoo_since("18.0")
    pins.adopt("2", odoo("a"))
    assert pins.odoo_since("18.0") == since


def test_a_rejected_image_is_tried_again_once_another_is_pinned(tmp_path: Path) -> None:
    pins = ImagePins(tmp_path)
    pins.adopt("1", odoo("a"))
    pins.reject("environment", "sha256:" + "a" * 64)
    assert pins.rejected("environment", "18.0")
    pins.adopt("2", odoo("b"))
    assert not pins.rejected("environment", "18.0")


def test_a_component_put_back_is_not_retried_on_the_same_platform(tmp_path: Path) -> None:
    pins = ImagePins(tmp_path)
    pins.adopt("1", odoo("a"))
    pins.fail("traefik")
    assert pins.failed("traefik")
    pins.adopt("2", odoo("b"))
    assert not pins.failed("traefik")
