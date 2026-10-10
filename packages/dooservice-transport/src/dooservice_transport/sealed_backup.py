"""A backup sealed before it leaves the server, so a bucket holds nothing readable.

A leaked bucket key, a provider's employee, a bucket left public by mistake: each of
those reads every customer's database if the dumps are stored as they are. Sealed, they
read noise. The key is one per organization, derived from a master key the
orchestrator holds; it is handed to the agent with the upload, never stored with it.

The file is sealed part by part, the same parts it is uploaded in, so nothing is held
in memory or written twice. Each part carries its position in the nonce, so parts
cannot be reordered, and a flag saying whether it is the last, so a file cut short is
refused rather than restored as if it were whole.

    header  = MAGIC · part size (4 bytes) · nonce prefix (16 bytes)
    part i  = SecretBox(flag · plaintext, nonce = prefix · i (8 bytes))
"""

from __future__ import annotations

import nacl.encoding
import nacl.hash
import nacl.secret

MAGIC = b"DSBK1"
PREFIX_BYTES = 16
HEADER_BYTES = len(MAGIC) + 4 + PREFIX_BYTES
OVERHEAD_BYTES = nacl.secret.SecretBox.MACBYTES + 1
MORE = b"\x00"
LAST = b"\x01"


class BackupSeal:
    def __init__(self, key: bytes) -> None:
        self.box = nacl.secret.SecretBox(key)

    @staticmethod
    def key_for(master: bytes, org_id: str) -> bytes:
        """One key per organization, so one leaked key opens one customer's backups."""
        return nacl.hash.blake2b(
            org_id.encode(), key=master, person=b"dooservice-bkp", digest_size=32, encoder=nacl.encoding.RawEncoder
        )

    @staticmethod
    def header(part_size: int, prefix: bytes) -> bytes:
        return MAGIC + part_size.to_bytes(4, "big") + prefix

    @staticmethod
    def sealed_size(file_size: int, part_size: int) -> int:
        parts = max(1, -(-file_size // part_size))
        return HEADER_BYTES + file_size + parts * OVERHEAD_BYTES

    def seal(self, prefix: bytes, index: int, chunk: bytes, last: bool) -> bytes:
        return self.box.encrypt((LAST if last else MORE) + chunk, self.nonce(prefix, index)).ciphertext

    def open(self, prefix: bytes, index: int, sealed: bytes) -> tuple[bytes, bool]:
        opened = self.box.decrypt(sealed, self.nonce(prefix, index))
        return opened[1:], opened[:1] == LAST

    @staticmethod
    def nonce(prefix: bytes, index: int) -> bytes:
        return prefix + index.to_bytes(8, "big")


class BackupOpener:
    """Opens a sealed backup as its bytes arrive. `feed` what came, `finish` at the end."""

    def __init__(self, key: bytes) -> None:
        self.seal = BackupSeal(key)
        self.buffer = bytearray()
        self.prefix = b""
        self.part_bytes = 0
        self.index = 0

    def feed(self, data: bytes) -> bytes:
        self.buffer += data
        if not self.prefix:
            if len(self.buffer) < HEADER_BYTES:
                return b""
            if not self.buffer.startswith(MAGIC):
                raise ValueError("this is not a sealed backup")
            self.part_bytes = int.from_bytes(self.buffer[len(MAGIC) : len(MAGIC) + 4], "big") + OVERHEAD_BYTES
            self.prefix = bytes(self.buffer[len(MAGIC) + 4 : HEADER_BYTES])
            del self.buffer[:HEADER_BYTES]
        opened = bytearray()
        while len(self.buffer) > self.part_bytes:
            opened += self.take(self.part_bytes, expect_last=False)
        return bytes(opened)

    def finish(self) -> bytes:
        if not self.prefix or not self.buffer:
            raise ValueError("the sealed backup ends before its last part")
        return self.take(len(self.buffer), expect_last=True)

    def take(self, size: int, expect_last: bool) -> bytes:
        chunk = bytes(self.buffer[:size])
        del self.buffer[:size]
        plain, last = self.seal.open(self.prefix, self.index, chunk)
        if last != expect_last:
            raise ValueError("the sealed backup was cut or reordered")
        self.index += 1
        return plain
