"""The images this server has taken from the platform, and since when.

Everything that creates a container asks here for its image. Before a server has taken
any platform there are no pins and the answer is the tag, as it always was; after, it is
the digest the platform signed, so a tag moved in the registry changes nothing here.
"""

from __future__ import annotations

from pathlib import Path
import time

from dooservice_transport.releases import PinnedImage, PlatformImages

from dooservice_models.constants import ODOO_IMAGE, OPERATOR_IMAGE

from .documents import PinRecord, PinsDocument

PINS_FILE = "images.json"


class ImagePins:
    def __init__(self, directory: Path | None = None) -> None:
        self.path = directory / PINS_FILE if directory is not None else None
        self.document = self.load()

    def load(self) -> PinsDocument:
        return PinsDocument.read(self.path) if self.path is not None else PinsDocument()

    def save(self) -> None:
        if self.path is not None:
            self.document.write(self.path)

    @property
    def platform(self) -> str:
        return self.document.platform

    def odoo(self, version: str) -> str:
        record = self.document.odoo.get(version)
        return record.image.reference if record else f"{ODOO_IMAGE}:{version}"

    def operator(self, version: str) -> str:
        record = self.document.operator.get(version)
        return record.image.reference if record else f"{OPERATOR_IMAGE}:{version}"

    def infrastructure(self, component: str, fallback: str) -> str:
        record = self.document.infrastructure.get(component)
        return record.image.reference if record else fallback

    def pinned_infrastructure(self, component: str) -> PinnedImage | None:
        record = self.document.infrastructure.get(component)
        return record.image if record else None

    def odoo_since(self, version: str) -> float:
        record = self.document.odoo.get(version)
        return record.since if record else time.time()

    def adopt(self, platform: str, images: PlatformImages) -> list[str]:
        """Take a platform's images, and say which images can go: what the platform
        before the last one replaced, now two behind."""
        document = self.document
        retiring = list(document.retired)
        replaced: list[str] = []
        for held, given in (
            (document.infrastructure, images.infrastructure),
            (document.odoo, images.odoo),
            (document.operator, images.operator),
        ):
            for key, image in given.items():
                record = held.get(key)
                if record is not None and record.image.digest == image.digest:
                    continue
                if record is not None:
                    replaced.append(record.image.reference)
                held[key] = PinRecord(image=image, since=time.time())
        document.platform = platform
        if replaced:
            document.retired = replaced
        self.save()
        return retiring if replaced else []

    def reject(self, environment_id: str, digest: str) -> None:
        self.document.rejected[environment_id] = digest
        self.save()

    def forgive(self, environment_id: str) -> None:
        if self.document.rejected.pop(environment_id, None) is not None:
            self.save()

    def rejected(self, environment_id: str, version: str) -> bool:
        record = self.document.odoo.get(version)
        return record is not None and self.document.rejected.get(environment_id) == record.image.digest

    def fail(self, component: str) -> None:
        self.document.failed[component] = self.document.platform
        self.save()

    def failed(self, component: str) -> bool:
        return self.document.failed.get(component) == self.document.platform
