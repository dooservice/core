"""The customer's side of the tunnel: dialling out to a relay.

A server on a private network has no address anybody outside can reach, so
publishing one of its projects means opening a way in — and the only way in
that asks nothing of the customer's router is one the server itself opens.

This is the whole of that: a WireGuard interface with exactly one peer, the
relay. What goes out is a public key; what comes back is the relay's own and
where to find it. The private key is made here and never leaves, which is why
this can be set up by a message on a bus without anything secret travelling.

Traefik is not touched. The connection arrives on a different interface and is
the same TLS conversation it would have been on the local network, so the proxy
serves it with the certificate it already has.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from ..errors import CoreError

log = logging.getLogger(__name__)

INTERFACE = "dstunnel0"
KEY_FILE_MODE = 0o600
HANDSHAKE_EVERY_SECONDS = 25


class TunnelError(CoreError):
    """A command that manages the tunnel failed, with what it said."""

    def __init__(self, command: str, reason: str) -> None:
        super().__init__(f"{command}: {reason}")


class TunnelService:
    def __init__(self, data_dir: Path, interface: str = INTERFACE) -> None:
        self.data_dir = data_dir
        self.interface = interface

    @property
    def private_key_path(self) -> Path:
        return self.data_dir / "tunnel.key"

    async def public_key(self) -> str:
        """This server's half of the peering, made once and kept.

        The orchestrator asks for this before it has anywhere to put it: the key
        has to exist before a relay can be told to expect this server, and the
        same key has to come back every time or the relay would be left trusting
        one this machine no longer has.
        """
        private_key = await self.ensure_private_key()
        return (await self.run("wg", "pubkey", stdin=f"{private_key}\n")).strip()

    async def ensure_private_key(self) -> str:
        if self.private_key_path.exists():
            return self.private_key_path.read_text().strip()
        key = (await self.run("wg", "genkey")).strip()
        self.private_key_path.parent.mkdir(parents=True, exist_ok=True)
        self.private_key_path.write_text(f"{key}\n")
        self.private_key_path.chmod(KEY_FILE_MODE)
        log.info("Generated this server's tunnel key")
        return key

    async def connect(self, relay_public_key: str, endpoint: str, tunnel_ip: str) -> dict:
        """Dial the relay and stay dialled.

        `persistent-keepalive` is what makes this work from behind a NAT: the
        router only forwards packets back through a hole the inside opened, and
        a hole with no traffic closes in a minute or two. A handshake every 25
        seconds keeps it open, which is why nothing has to be opened on the
        customer's router.

        `allowed-ips` is the relay's own address and nothing else: it is both
        what this server will route into the tunnel and what it will accept out
        of it, so a compromised relay cannot use the tunnel to reach anything
        else on the customer's network.

        Idempotent: run again with different values and the peering moves.
        """
        await self.ensure_private_key()
        if not await self.exists():
            await self.run("ip", "link", "add", "dev", self.interface, "type", "wireguard")
        await self.run("ip", "address", "flush", "dev", self.interface)
        await self.run("ip", "address", "add", f"{tunnel_ip}/32", "dev", self.interface)
        await self.run("wg", "set", self.interface, "private-key", str(self.private_key_path))
        await self.clear_peers()
        await self.run(
            "wg",
            "set",
            self.interface,
            "peer",
            relay_public_key,
            "endpoint",
            endpoint,
            "allowed-ips",
            f"{self.relay_address(tunnel_ip)}/32",
            "persistent-keepalive",
            str(HANDSHAKE_EVERY_SECONDS),
        )
        await self.run("ip", "link", "set", "up", "dev", self.interface)
        await self.route_to_relay(tunnel_ip)
        log.info("Tunnel up: %s answers at %s through %s", tunnel_ip, endpoint, self.interface)
        return {"tunnel_ip": tunnel_ip, "endpoint": endpoint, "interface": self.interface}

    async def route_to_relay(self, tunnel_ip: str) -> None:
        """Send replies to the relay back through the tunnel.

        `wg set` configures a peer and nothing else — unlike `wg-quick`, it adds
        no routes — and the address on this interface is a `/32`, so it creates
        none either. Without this the server answers the relay through its
        default gateway, which on somebody's office network means the reply
        walks into their router and is never seen again: the handshake works,
        the tunnel looks up, and every connection through it times out.
        """
        await self.run(
            "ip",
            "route",
            "replace",
            f"{self.relay_address(tunnel_ip)}/32",
            "dev",
            self.interface,
        )

    async def disconnect(self) -> dict:
        """Take the interface down and keep the key.

        Keeping it matters: a project exposed again next week should reuse the
        peering the relay already knows about rather than force a new one.
        """
        if await self.exists():
            await self.run("ip", "link", "delete", "dev", self.interface)
            log.info("Tunnel %s taken down", self.interface)
        return {"interface": self.interface, "connected": False}

    async def status(self) -> dict:
        if not await self.exists():
            return {"connected": False, "interface": self.interface}
        dump = await self.run("wg", "show", self.interface, "dump")
        lines = dump.splitlines()
        if len(lines) < 2:
            return {"connected": False, "interface": self.interface}
        fields = lines[1].split("\t")
        return {
            "connected": len(fields) > 4 and fields[4] != "0",
            "interface": self.interface,
            "endpoint": fields[2] if len(fields) > 2 else "",
            "last_handshake": fields[4] if len(fields) > 4 else "0",
        }

    @staticmethod
    def relay_address(tunnel_ip: str) -> str:
        """The relay's own address inside the tunnel network.

        Derived rather than sent: every relay holds `.0.1` of its range, and a
        second field that has to agree with the relay's configuration is a
        second thing that can disagree with it.
        """
        parts = tunnel_ip.split(".")
        return ".".join([*parts[:2], "0", "1"]) if len(parts) == 4 else tunnel_ip

    async def exists(self) -> bool:
        code, _, _ = await self.attempt("ip", "link", "show", "dev", self.interface)
        return code == 0

    async def clear_peers(self) -> None:
        """One relay at a time. A server that moved to another must not keep
        answering the old one, which would leave a name resolving somewhere
        nobody is watching."""
        code, dump, _ = await self.attempt("wg", "show", self.interface, "dump")
        if code != 0:
            return
        for line in dump.splitlines()[1:]:
            key = line.split("\t")[0]
            if key:
                await self.attempt("wg", "set", self.interface, "peer", key, "remove")

    async def run(self, *command: str, stdin: str = "") -> str:
        code, out, err = await self.attempt(*command, stdin=stdin)
        if code != 0:
            raise TunnelError(" ".join(command), err.strip() or f"exit {code}")
        return out

    async def attempt(self, *command: str, stdin: str = "") -> tuple[int, str, str]:
        process = await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.PIPE if stdin else None,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out, err = await process.communicate(stdin.encode() if stdin else None)
        return process.returncode or 0, out.decode(), err.decode()
