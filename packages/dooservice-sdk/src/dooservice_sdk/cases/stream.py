"""Reading lines from a runner, undoing Docker's framing on the way.

The same framing the bridge undoes, for the same reason: a process opened without a
terminal has its output wrapped, and a traceback on the error stream must never land in
the middle of a line of JSON.
"""

from __future__ import annotations

from dooservice_models import BRIDGE_FRAME_HEADER_BYTES, BRIDGE_READ_CHUNK_BYTES

STDERR_FRAME = 2


class RunnerReader:
    def __init__(self, stream, chunk: int = BRIDGE_READ_CHUNK_BYTES) -> None:
        self.stream = stream
        self.chunk = chunk
        self.raw = bytearray()
        self.answers = bytearray()
        self.diagnostics = bytearray()

    def unframe(self) -> None:
        while len(self.raw) >= BRIDGE_FRAME_HEADER_BYTES:
            size = int.from_bytes(self.raw[4:BRIDGE_FRAME_HEADER_BYTES], "big")
            if len(self.raw) < BRIDGE_FRAME_HEADER_BYTES + size:
                return
            kind = self.raw[0]
            frame = bytes(self.raw[BRIDGE_FRAME_HEADER_BYTES : BRIDGE_FRAME_HEADER_BYTES + size])
            del self.raw[: BRIDGE_FRAME_HEADER_BYTES + size]
            if kind == STDERR_FRAME:
                self.diagnostics.extend(frame)
            else:
                self.answers.extend(frame)

    async def line(self) -> bytes:
        while True:
            break_at = self.answers.find(b"\n")
            if break_at >= 0:
                line = bytes(self.answers[:break_at])
                del self.answers[: break_at + 1]
                if line.strip():
                    return line
                continue
            data = await self.stream.read(self.chunk)
            if not data:
                raise EOFError(self.diagnostics.decode("utf-8", errors="replace").strip())
            self.raw.extend(data)
            self.unframe()
