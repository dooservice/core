"""What the pins file holds."""

from __future__ import annotations

from pathlib import Path

from dooservice_transport.releases import PinnedImage
import msgspec


class PinRecord(msgspec.Struct):
    image: PinnedImage
    since: float


class PinsDocument(msgspec.Struct):
    """`retired` holds what the last platform replaced, kept for one more so that going
    back finds it on disk; `rejected` the Odoo digest each environment did not come up
    on, so it is not tried again until the platform pins another; `failed` the platform each
    shared component was put back from, for the same reason."""

    platform: str = ""
    infrastructure: dict[str, PinRecord] = msgspec.field(default_factory=dict)
    odoo: dict[str, PinRecord] = msgspec.field(default_factory=dict)
    operator: dict[str, PinRecord] = msgspec.field(default_factory=dict)
    retired: list[str] = msgspec.field(default_factory=list)
    rejected: dict[str, str] = msgspec.field(default_factory=dict)
    failed: dict[str, str] = msgspec.field(default_factory=dict)

    def aliases(self) -> dict[str, str]:
        """Each pinned image by the name servers know it by, and the digest it stands for."""
        held = (*self.infrastructure.values(), *self.odoo.values(), *self.operator.values())
        return {record.image.label: record.image.reference for record in held}

    @staticmethod
    def read(path: Path) -> PinsDocument:
        try:
            return msgspec.json.decode(path.read_bytes(), type=PinsDocument)
        except (msgspec.DecodeError, OSError):
            return PinsDocument()

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        staged = path.with_suffix(".tmp")
        staged.write_bytes(msgspec.json.encode(self))
        staged.replace(path)
