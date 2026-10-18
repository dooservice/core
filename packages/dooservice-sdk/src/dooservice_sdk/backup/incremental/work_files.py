"""The files a backup works with in its folder, all named after it.

One place for every name, so the dump, the file lists and the zip of a backup can
never be confused with another backup's, and nothing else has to build a name.
"""

from __future__ import annotations

from pathlib import Path

from dooservice_protocol import ARCHIVE_SUFFIX, EXPORT_SUFFIX, ODOO_ZIP_SUFFIX


class WorkFiles:
    def __init__(self, folder: Path, stem: str) -> None:
        self.folder = folder
        self.stem = stem

    @classmethod
    def of(cls, folder: Path, filename: str) -> WorkFiles:
        """The work files of the backup whose file or key ends in `filename`."""
        return cls(folder, Path(filename.rsplit("/", 1)[-1]).stem)

    def named(self, ending: str) -> Path:
        return self.folder / f"{self.stem}{ending}"

    @property
    def archive(self) -> Path:
        return self.named(ARCHIVE_SUFFIX)

    @property
    def odoo_zip(self) -> Path:
        return self.named(ODOO_ZIP_SUFFIX)

    @property
    def export(self) -> Path:
        return self.named(EXPORT_SUFFIX)

    @property
    def dump(self) -> Path:
        return self.named(".dump")

    @property
    def sql(self) -> Path:
        return self.named(".sql")

    @property
    def listing(self) -> Path:
        return self.named(".files")

    @property
    def wanted(self) -> Path:
        return self.named(".wanted")

    @property
    def missing(self) -> Path:
        return self.named(".missing")

    @property
    def signed(self) -> Path:
        return self.named(".signed")

    @property
    def failed(self) -> Path:
        return self.named(".failed")

    @property
    def spare(self) -> Path:
        return self.named("-spare")

    @staticmethod
    def write(path: Path, lines: list[str]) -> None:
        path.write_text("".join(f"{line}\n" for line in lines))
