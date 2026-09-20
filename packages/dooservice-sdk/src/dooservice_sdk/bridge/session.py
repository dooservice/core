"""A bridge: one container with Odoo's ORM inside it, kept alive for the length of a job.

Starting Odoo's registry costs seconds, so it is paid once here rather than on every
question: the container lives while a case turn, a rehearsal or an application lasts, and
each call is a line in and a line out. It is built from the environment's own image, with
that environment's configuration and addons mounted read only, and it is removed when the
job ends — or by itself, when the container's own lifetime runs out and nobody came back.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
import json
from pathlib import Path
import uuid

import msgspec

from dooservice_docker import DockerClient
from dooservice_models import (
    BRIDGE_BOOT_TIMEOUT_SECONDS,
    BRIDGE_CALL_TIMEOUT_SECONDS,
    BRIDGE_CALLABLE_METHODS,
    BRIDGE_CONTAINER_PREFIX,
    BRIDGE_DIR,
    BRIDGE_ENVIRONMENT,
    BRIDGE_FRAME_HEADER_BYTES,
    BRIDGE_LABEL_SESSION,
    BRIDGE_MAX_GROUPS,
    BRIDGE_MAX_ROWS,
    BRIDGE_MEMORY_LIMIT,
    BRIDGE_NANO_CPUS,
    BRIDGE_PAYLOAD,
    BRIDGE_PIDS_LIMIT,
    BRIDGE_READ_CHUNK_BYTES,
    BRIDGE_SECRET_FIELD_HINTS,
    BRIDGE_SESSION_MAX_SECONDS,
    BRIDGE_STATEMENT_TIMEOUT,
    BRIDGE_TMPFS,
    BRIDGE_WITHHELD_FIELDS,
    BRIDGE_WITHHELD_MODELS,
    DOOSERVICE_NETWORK_NAME,
    LABEL_MANAGED,
    ODOO_ADDONS_DIR,
    ODOO_EXTRA_ADDONS_DIR,
)

from ..errors import (
    BridgeClosedError,
    BridgeStartFailedError,
    BridgeTimeoutError,
    BridgeVerbFailedError,
    BridgeVerbNotAvailableError,
)
from .protocol import BridgeCodec, BridgeFailure, BridgeMode, BridgeRequest, BridgeResponse

STDERR_FRAME = 2


class BridgeSpec(msgspec.Struct):
    """Everything about the environment a bridge is opened against.

    `config_dir` is the directory holding that environment's `odoo.conf`, which is where
    the database credentials already live: a bridge is handed the same file Odoo reads,
    so there is no second copy of a password anywhere.
    """

    image: str
    database: str
    config_dir: str
    config_file: str
    mode: BridgeMode = BridgeMode.READ
    addons_dir: str = ""
    extra_addons_dir: str = ""
    #: Where the payload and its verbs live on this host, ready to be mounted. Left empty
    #: they are read from the source tree, which only exists when running from a checkout.
    runtime_dir: str = ""
    network: str = DOOSERVICE_NETWORK_NAME
    user: str = ""
    owner: str = ""


class FrameReader:
    """Docker's own framing, undone.

    A process opened without a terminal has its output wrapped: eight bytes saying which
    stream and how much, then that much data. Keeping the two apart is the point — a
    traceback on stderr must never land in the middle of a line of JSON.
    """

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
                raise EOFError(self.log())
            self.raw.extend(data)
            self.unframe()

    def log(self) -> str:
        return self.diagnostics.decode("utf-8", errors="replace").strip()


class BridgeSession:
    """The agent's end of a bridge: start it, ask it things, close it.

    One call at a time, in order. The lock is not about speed — a bridge is one process
    with one cursor — but about the stream staying in step, so an answer can be checked
    against the request it belongs to instead of being assumed.
    """

    def __init__(self, docker: DockerClient, spec: BridgeSpec, container_id: str, stream, reader: FrameReader) -> None:
        self.docker = docker
        self.spec = spec
        self.container_id = container_id
        self.stream = stream
        self.reader = reader
        self.lock = asyncio.Lock()
        self.counter = 0
        self.odoo_version = ""
        self.verbs: tuple[str, ...] = ()
        self.closed = False

    @classmethod
    def limits(cls) -> dict:
        return {
            "max_rows": BRIDGE_MAX_ROWS,
            "max_groups": BRIDGE_MAX_GROUPS,
            "secret_hints": list(BRIDGE_SECRET_FIELD_HINTS),
            "withheld_models": list(BRIDGE_WITHHELD_MODELS),
            "withheld_fields": {model: list(names) for model, names in BRIDGE_WITHHELD_FIELDS.items()},
            "callable_methods": list(BRIDGE_CALLABLE_METHODS),
        }

    @staticmethod
    def source_runtime_dir() -> str:
        """The runtime as it sits in the source tree. Only exists when running from a checkout."""
        return str(Path(__file__).parent / "runtime")

    @classmethod
    def command(cls, spec: BridgeSpec) -> list[str]:
        return [
            "python3",
            BRIDGE_PAYLOAD,
            "--database",
            spec.database,
            "--mode",
            str(spec.mode),
            "--config",
            spec.config_file,
            "--limits",
            json.dumps(cls.limits()),
            "--statement-timeout",
            BRIDGE_STATEMENT_TIMEOUT,
        ]

    @classmethod
    def mounts(cls, spec: BridgeSpec) -> dict[str, dict[str, str]]:
        volumes = {
            (spec.runtime_dir or cls.source_runtime_dir()): {"bind": BRIDGE_DIR, "mode": "ro"},
            spec.config_dir: {"bind": str(Path(spec.config_file).parent), "mode": "ro"},
        }
        if spec.addons_dir:
            volumes[spec.addons_dir] = {"bind": ODOO_ADDONS_DIR, "mode": "ro"}
        if spec.extra_addons_dir:
            volumes[spec.extra_addons_dir] = {"bind": ODOO_EXTRA_ADDONS_DIR, "mode": "ro"}
        return volumes

    @classmethod
    async def start(cls, docker: DockerClient, spec: BridgeSpec) -> BridgeSession:
        name = f"{BRIDGE_CONTAINER_PREFIX}{uuid.uuid4().hex[:12]}"
        container_id = await docker.run_hardened(
            image=spec.image,
            name=name,
            command=["sleep", str(BRIDGE_SESSION_MAX_SECONDS)],
            user=spec.user,
            environment=dict(BRIDGE_ENVIRONMENT),
            volumes=cls.mounts(spec),
            network=spec.network,
            labels={LABEL_MANAGED: "true", BRIDGE_LABEL_SESSION: spec.owner or name},
            tmpfs=dict(BRIDGE_TMPFS),
            mem_limit=BRIDGE_MEMORY_LIMIT,
            nano_cpus=BRIDGE_NANO_CPUS,
            pids_limit=BRIDGE_PIDS_LIMIT,
            working_dir=BRIDGE_DIR,
        )
        try:
            exec_id = await docker.create_exec(container_id, cls.command(spec), dict(BRIDGE_ENVIRONMENT), tty=False)
            stream = await docker.open_exec_stream(exec_id, tty=False)
            session = cls(docker, spec, container_id, stream, FrameReader(stream))
            await session.await_ready()
            return session
        except Exception as error:
            await docker.remove_container(container_id, force=True)
            if isinstance(error, BridgeStartFailedError):
                raise
            raise BridgeStartFailedError(spec.database, str(error)) from error

    async def await_ready(self) -> None:
        try:
            line = await asyncio.wait_for(self.reader.line(), BRIDGE_BOOT_TIMEOUT_SECONDS)
        except TimeoutError as error:
            raise BridgeStartFailedError(self.spec.database, f"no answer in {BRIDGE_BOOT_TIMEOUT_SECONDS}s") from error
        except EOFError as error:
            raise BridgeStartFailedError(self.spec.database, str(error) or "the process ended while booting") from error
        greeting = BridgeCodec.response(line)
        if not greeting.ready:
            raise BridgeStartFailedError(self.spec.database, "the first line was not a greeting")
        self.odoo_version = greeting.odoo_version
        self.verbs = tuple(greeting.verbs)

    async def call(self, verb: str, **args):
        if self.closed:
            raise BridgeClosedError(self.spec.database)
        if self.verbs and verb not in self.verbs:
            raise BridgeVerbNotAvailableError(verb, str(self.spec.mode))
        async with self.lock:
            self.counter += 1
            await self.stream.write(BridgeCodec.request(BridgeRequest(id=self.counter, verb=verb, args=args)))
            answer = await self.answer(verb)
        if not answer.ok:
            failure = answer.error or BridgeFailure(kind="unknown", message="")
            raise BridgeVerbFailedError(verb, failure.kind, failure.message)
        return answer.result

    async def answer(self, verb: str) -> BridgeResponse:
        try:
            line = await asyncio.wait_for(self.reader.line(), BRIDGE_CALL_TIMEOUT_SECONDS)
        except TimeoutError as error:
            self.closed = True
            raise BridgeTimeoutError(verb, BRIDGE_CALL_TIMEOUT_SECONDS) from error
        except EOFError as error:
            self.closed = True
            raise BridgeClosedError(self.spec.database, str(error)) from error
        answer = BridgeCodec.response(line)
        if answer.id != self.counter:
            self.closed = True
            raise BridgeClosedError(self.spec.database, f"expected answer {self.counter}, got {answer.id}")
        return answer

    @asynccontextmanager
    async def script(self):
        """One test script, in a transaction that is rolled back however it ends."""
        await self.call("test_begin")
        try:
            yield self
        finally:
            if not self.closed:
                await self.call("test_end")

    async def close(self) -> None:
        if self.closed:
            await self.docker.remove_container(self.container_id, force=True)
            return
        self.closed = True
        with suppress(Exception):
            async with self.lock:
                self.counter += 1
                await self.stream.write(BridgeCodec.request(BridgeRequest(id=self.counter, verb="shutdown")))
        with suppress(Exception):
            await self.stream.close()
        await self.docker.remove_container(self.container_id, force=True)
