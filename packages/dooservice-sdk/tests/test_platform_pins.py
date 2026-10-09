"""What a server takes from a platform, and what it lets go of."""

from __future__ import annotations

from pathlib import Path

from dooservice_transport.releases import PinnedImage, PlatformImages

from dooservice_sdk.platform.pins import ImagePins

ODOO = "ghcr.io/dooservice/dooservice-odoo"


def odoo(digit: str, tag: str = "") -> PlatformImages:
    image = PinnedImage(repository=ODOO, tag=tag or f"18.0-{digit}", digest="sha256:" + digit * 64)
    return PlatformImages(odoo={"18.0": image})


def test_without_a_platform_the_tag_is_used(tmp_path: Path) -> None:
    assert ImagePins(tmp_path).odoo("18.0") == f"{ODOO}:18.0"
    assert ImagePins().infrastructure("traefik", "traefik:v3.7.14") == "traefik:v3.7.14"


def test_a_pinned_image_goes_by_its_platform_tag_and_survives_a_restart(tmp_path: Path) -> None:
    ImagePins(tmp_path).adopt("2026.10.09.1200", odoo("a", "18.0-20261009-1200"))
    reopened = ImagePins(tmp_path)
    assert reopened.platform == "2026.10.09.1200"
    assert reopened.odoo("18.0") == f"{ODOO}:18.0-20261009-1200"
    assert reopened.document.aliases() == {f"{ODOO}:18.0-20261009-1200": f"{ODOO}@sha256:" + "a" * 64}


def test_the_tags_pulled_before_platforms_can_go_once_pinned(tmp_path: Path) -> None:
    going = ImagePins(tmp_path).adopt("1", odoo("a", "18.0-20261009-1200"))
    assert f"{ODOO}:18.0" in going
    assert "traefik:latest" in going


def test_what_the_last_platform_replaced_goes_only_one_platform_later(tmp_path: Path) -> None:
    pins = ImagePins(tmp_path)
    assert f"{ODOO}:18.0-a" not in pins.adopt("1", odoo("a"))
    assert f"{ODOO}:18.0-a" not in pins.adopt("2", odoo("b"))
    assert f"{ODOO}:18.0-a" in pins.adopt("3", odoo("c"))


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


def test_an_environment_rejects_the_digest_that_is_pinned(tmp_path: Path) -> None:
    pins = ImagePins(tmp_path)
    pins.adopt("1", odoo("a", "18.0-20261009"))
    assert pins.odoo_digest("18.0") == "sha256:" + "a" * 64
    pins.reject("environment", pins.odoo_digest("18.0"))
    assert pins.rejected("environment", "18.0")


def test_only_odoo_and_postgres_keep_their_previous_image(tmp_path: Path) -> None:
    def platform(digit: str) -> PlatformImages:
        def pinned(repository: str, tag: str) -> PinnedImage:
            return PinnedImage(repository=repository, tag=f"{tag}-{digit}", digest="sha256:" + digit * 64)

        return PlatformImages(
            infrastructure={"postgres": pinned("postgres", "16"), "traefik": pinned("traefik", "v3")},
            odoo={"18.0": pinned(ODOO, "18.0")},
            operator={"18.0": pinned("operator", "18.0")},
        )

    pins = ImagePins(tmp_path)
    pins.adopt("1", platform("a"))
    going = pins.adopt("2", platform("b"))
    assert "operator:18.0-a" in going
    assert "traefik:v3-a" in going
    assert f"{ODOO}:18.0-a" not in going
    assert "postgres:16-a" not in going
    assert set(pins.document.retired) == {f"{ODOO}:18.0-a", "postgres:16-a"}
