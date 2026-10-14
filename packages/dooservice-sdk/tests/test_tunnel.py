"""The customer's side of the tunnel.

`wg` and `ip` are not run here: what matters is not that the kernel accepts the
commands — it will — but which commands are chosen, because two of those
choices are the security of the whole arrangement. The peering must accept
traffic only from the relay, and the keepalive must be there or the tunnel dies
behind the customer's NAT a minute after it is built.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from dooservice_sdk.tunnel.service import TunnelService


class Recorder(TunnelService):
    """Records what would have been run, and answers as the tools would."""

    def __init__(self, data_dir: Path, exists: bool = False, dump: str = "") -> None:
        super().__init__(data_dir)
        self.commands: list[tuple[str, ...]] = []
        self.interface_exists = exists
        self.dump = dump

    async def attempt(self, *command: str, stdin: str = "") -> tuple[int, str, str]:
        self.commands.append(command)
        match command[:2]:
            case ("wg", "genkey"):
                return 0, "aPrivateKey=\n", ""
            case ("wg", "pubkey"):
                return 0, "aPublicKey=\n", ""
            case ("ip", "link") if command[2] == "show":
                return (0, "", "") if self.interface_exists else (1, "", "does not exist")
            case ("wg", "show"):
                return 0, self.dump, ""
            case _:
                return 0, "", ""

    def ran(self, *fragment: str) -> bool:
        return any(fragment == command[: len(fragment)] for command in self.commands)

    def arguments_of(self, *fragment: str) -> tuple[str, ...]:
        for command in self.commands:
            if fragment == command[: len(fragment)]:
                return command
        return ()


class TestItsOwnKey:
    async def test_it_is_made_once_and_kept(self, tmp_path: Path) -> None:
        """The relay is told this key. A server that made a new one every time
        would leave the relay trusting a key nobody holds."""
        service = Recorder(tmp_path)

        first = await service.public_key()
        service.commands.clear()
        second = await service.public_key()

        assert first == second == "aPublicKey="
        assert not service.ran("wg", "genkey")

    async def test_the_private_half_is_readable_only_by_root(self, tmp_path: Path) -> None:
        service = Recorder(tmp_path)

        await service.public_key()

        assert service.private_key_path.stat().st_mode & 0o777 == 0o600

    async def test_the_private_half_is_never_passed_on_a_command_line(self, tmp_path: Path) -> None:
        """Arguments are visible to every process on the machine."""
        service = Recorder(tmp_path)

        await service.public_key()
        await service.connect("relayKey=", "203.0.113.9:51820", "10.80.0.7")

        key = service.private_key_path.read_text().strip()
        assert not any(key in argument for command in service.commands for argument in command)


class TestDialling:
    async def test_it_accepts_traffic_only_from_the_relay(self, tmp_path: Path) -> None:
        """`allowed-ips` is both what goes in and what is accepted out. Anything
        wider would let a compromised relay reach the customer's network."""
        service = Recorder(tmp_path)

        await service.connect("relayKey=", "203.0.113.9:51820", "10.80.0.7")

        peer = service.arguments_of("wg", "set", service.interface, "peer")
        assert "allowed-ips" in peer
        assert peer[peer.index("allowed-ips") + 1] == "10.80.0.1/32"

    async def test_it_keeps_the_hole_in_the_nat_open(self, tmp_path: Path) -> None:
        """Without this the router closes the way back in about a minute, and
        the exposed project stops answering with nothing in any log."""
        service = Recorder(tmp_path)

        await service.connect("relayKey=", "203.0.113.9:51820", "10.80.0.7")

        peer = service.arguments_of("wg", "set", service.interface, "peer")
        assert "persistent-keepalive" in peer

    async def test_dialling_again_moves_the_peering(self, tmp_path: Path) -> None:
        """A server moved to another relay must stop answering the old one."""
        service = Recorder(
            tmp_path,
            exists=True,
            dump="iface\nolderKey=\t\t198.51.100.4:51820\t10.80.0.1/32\t0\t0\t0\t25\n",
        )

        await service.connect("newRelayKey=", "203.0.113.9:51820", "10.80.0.7")

        assert service.ran("wg", "set", service.interface, "peer", "olderKey=", "remove")
        assert service.ran("wg", "set", service.interface, "peer", "newRelayKey=")

    async def test_replies_go_back_through_the_tunnel(self, tmp_path: Path) -> None:
        """`wg set` adds no routes and a /32 address creates none, so without an
        explicit route the server answers the relay through its default gateway:
        the handshake works, the tunnel looks up, and every connection through it
        times out somewhere inside the customer's network."""
        service = Recorder(tmp_path)

        await service.connect("relayKey=", "203.0.113.9:51820", "10.80.0.7")

        assert service.ran("ip", "route", "replace", "10.80.0.1/32", "dev", service.interface)

    async def test_the_interface_is_made_when_it_is_not_there(self, tmp_path: Path) -> None:
        service = Recorder(tmp_path, exists=False)

        await service.connect("relayKey=", "203.0.113.9:51820", "10.80.0.7")

        assert service.ran("ip", "link", "add", "dev", service.interface)

    async def test_an_interface_that_is_already_there_is_reused(self, tmp_path: Path) -> None:
        service = Recorder(tmp_path, exists=True)

        await service.connect("relayKey=", "203.0.113.9:51820", "10.80.0.7")

        assert not service.ran("ip", "link", "add", "dev", service.interface)


class TestHangingUp:
    async def test_the_interface_goes_and_the_key_stays(self, tmp_path: Path) -> None:
        """Exposed again next week, the relay should still know this server."""
        service = Recorder(tmp_path, exists=True)
        await service.public_key()

        await service.disconnect()

        assert service.ran("ip", "link", "delete", "dev", service.interface)
        assert service.private_key_path.exists()

    async def test_hanging_up_twice_is_not_an_error(self, tmp_path: Path) -> None:
        service = Recorder(tmp_path, exists=False)

        assert (await service.disconnect())["connected"] is False


class TestWhatItReports:
    async def test_a_tunnel_that_has_shaken_hands_is_connected(self, tmp_path: Path) -> None:
        service = Recorder(
            tmp_path,
            exists=True,
            dump="iface\nrelayKey=\t\t203.0.113.9:51820\t10.80.0.1/32\t1758100000\t1024\t2048\t25\n",
        )

        status = await service.status()

        assert status["connected"] is True
        assert status["endpoint"] == "203.0.113.9:51820"

    async def test_one_that_never_has_is_not(self, tmp_path: Path) -> None:
        """This is what an exposed project that answers nowhere looks like."""
        service = Recorder(
            tmp_path,
            exists=True,
            dump="iface\nrelayKey=\t\t203.0.113.9:51820\t10.80.0.1/32\t0\t0\t0\t25\n",
        )

        assert (await service.status())["connected"] is False

    async def test_no_interface_at_all(self, tmp_path: Path) -> None:
        assert (await Recorder(tmp_path, exists=False).status())["connected"] is False


@pytest.mark.parametrize(
    ("tunnel_ip", "expected"),
    [("10.80.0.7", "10.80.0.1"), ("10.80.12.34", "10.80.0.1"), ("nonsense", "nonsense")],
)
def test_the_relays_address_is_derived_not_sent(tunnel_ip: str, expected: str) -> None:
    """One fewer field that can disagree with the relay's own configuration."""
    assert TunnelService.relay_address(tunnel_ip) == expected
