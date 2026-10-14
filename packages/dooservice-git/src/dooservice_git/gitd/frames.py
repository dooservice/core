"""How a Connect stream is cut into messages.

Each message is one byte of flags, four of length, big-endian, and the message. The last
one carries the `0x02` flag and is not a message of the stream but its end: an error, if
there was one, and the metadata that came with it.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from .constants import END_OF_STREAM


class Frames:
    """Length-prefixed frames on gitd's socket."""

    @staticmethod
    def framed(message: bytes) -> bytes:
        return bytes([0]) + len(message).to_bytes(4, "big") + message

    @staticmethod
    async def frames(chunks: AsyncIterator[bytes]) -> AsyncIterator[tuple[bool, bytes]]:
        """Each message of the stream, and whether it is the one that ends it."""
        buffer = b""
        async for chunk in chunks:
            buffer += chunk
            while len(buffer) >= 5:
                size = int.from_bytes(buffer[1:5], "big")
                if len(buffer) < 5 + size:
                    break
                flags, message, buffer = buffer[0], buffer[5 : 5 + size], buffer[5 + size :]
                yield bool(flags & END_OF_STREAM), message
