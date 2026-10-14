"""The images this server has taken from the platform, and since when. Everything that
creates a container asks here for its image: before any platform, the tag as always; after,
the name the platform gives the digest it signed."""

from __future__ import annotations

from pathlib import Path
import time

from dooservice_transport.releases import PinnedImage, PlatformImages

from dooservice_models.constants import ODOO_IMAGE, OPERATOR_IMAGE, PGDOG_IMAGE, POSTGRES_IMAGE, TRAEFIK_UNPINNED

from .constants import PINS_FILE
from .documents import PinRecord, PinsDocument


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
        return self.named(self.document.odoo.get(version), f"{ODOO_IMAGE}:{version}")

    def operator(self, version: str) -> str:
        return self.named(self.document.operator.get(version), f"{OPERATOR_IMAGE}:{version}")

    def infrastructure(self, component: str, fallback: str) -> str:
        return self.named(self.document.infrastructure.get(component), fallback)

    @staticmethod
    def named(record: PinRecord | None, fallback: str) -> str:
        return record.image.label if record else fallback

    def pinned_infrastructure(self, component: str) -> PinnedImage | None:
        record = self.document.infrastructure.get(component)
        return record.image if record else None

    def odoo_digest(self, version: str) -> str:
        record = self.document.odoo.get(version)
        return record.image.digest if record else ""

    def odoo_since(self, version: str) -> float:
        record = self.document.odoo.get(version)
        return record.since if record else time.time()

    def adopt(self, platform: str, images: PlatformImages) -> list[str]:
        """Take a platform's images, and say which names can go. Odoo's and Postgres's last
        images stay one platform more, to go back to; anything else replaced goes at once."""
        document = self.document
        retiring, replaced, dropped = list(document.retired), [], []
        for held, given in (
            (document.infrastructure, images.infrastructure),
            (document.odoo, images.odoo),
            (document.operator, images.operator),
        ):
            for key, image in given.items():
                record = held.get(key)
                kept = record is not None and record.image.digest == image.digest
                if record is not None and not kept:
                    (replaced if held is document.odoo or key == "postgres" else dropped).append(record.image.label)
                held[key] = PinRecord(image=image, since=record.since if record and kept else time.time())
        document.platform = platform
        document.retired = replaced or document.retired
        self.save()
        unpinned = [
            *(f"{ODOO_IMAGE}:{version}" for version in document.odoo),
            *(f"{OPERATOR_IMAGE}:{version}" for version in document.operator),
            POSTGRES_IMAGE,
            PGDOG_IMAGE,
            TRAEFIK_UNPINNED,
        ]
        going = [*(retiring if replaced else []), *dropped, *unpinned]
        return [name for name in going if name not in document.aliases()]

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
