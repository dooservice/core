"""A `tls://` address is encrypted from the first byte, and verified."""

from __future__ import annotations

import ssl

from dooservice_transport.tls import NatsTls


def test_a_tls_address_opens_with_a_verified_handshake() -> None:
    options = NatsTls.connect_options("tls://nats.dooservice.sh:4443")

    assert options["tls_handshake_first"] is True
    assert options["tls"].verify_mode == ssl.CERT_REQUIRED
    assert options["tls"].check_hostname is True


def test_a_plain_address_is_left_as_it_is() -> None:
    assert NatsTls.connect_options("nats://dooservice-nats:4222") == {}
