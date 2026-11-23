"""List, put back and pack an Odoo filestore, run inside the environment's container.

`list DIR OUT` writes `digest<TAB>size` for every file Odoo named after its content.
`fill DIR WANTED MISSING [SOURCE]` adds the digests in WANTED to DIR: what is there stays,
what SOURCE has is copied and what nobody has goes to MISSING. Nothing is removed, so a
restore that fails halfway has lost nothing. `prune DIR WANTED` then removes what WANTED
does not name. `pack ZIP DUMP WANTED DIR SPARE` writes the zip
Odoo restores from a plain dump and those files, taken from DIR or else from SPARE.
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import string
import sys
import zipfile

#: Odoo's own folder of files marked for its garbage collector, not attachments.
CHECKLIST = "checklist"
DIGEST_LENGTH = 40
HEX = set(string.hexdigits.lower())


class Filestore:
    def __init__(self, root: str) -> None:
        self.root = Path(root)

    def path(self, digest: str) -> Path:
        return self.root / digest[:2] / digest

    def digests(self) -> dict[str, int]:
        found: dict[str, int] = {}
        skipped = 0
        for folder, _, names in os.walk(self.root):
            relative = Path(folder).relative_to(self.root).parts
            if relative[:1] == (CHECKLIST,):
                continue
            for name in names:
                if len(relative) == 1 and self.named_by_content(relative[0], name):
                    found[name] = (Path(folder) / name).stat().st_size
                else:
                    skipped += 1
        print(f"skipped={skipped}")
        return found

    @staticmethod
    def named_by_content(folder: str, name: str) -> bool:
        return len(name) == DIGEST_LENGTH and name.startswith(folder) and set(name) <= HEX

    def fill(self, wanted: set[str], source: Filestore | None) -> list[str]:
        missing: list[str] = []
        copied = 0
        for digest in sorted(wanted):
            target = self.path(digest)
            if target.is_file():
                continue
            if source is not None and source.path(digest).is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source.path(digest), f"{target}.part")
                os.replace(f"{target}.part", target)
                copied += 1
            else:
                missing.append(digest)
        print(f"copied={copied} missing={len(missing)}")
        return missing

    def prune(self, wanted: set[str]) -> None:
        extra = [digest for digest in self.digests() if digest not in wanted]
        for digest in extra:
            self.path(digest).unlink()
        print(f"removed={len(extra)}")

    def pack(self, archive: str, dump: str, wanted: list[str], spare: Filestore) -> None:
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as packed:
            packed.write(dump, "dump.sql")
            for digest in wanted:
                found = self.path(digest) if self.path(digest).is_file() else spare.path(digest)
                packed.write(found, f"filestore/{digest[:2]}/{digest}", zipfile.ZIP_STORED)


class Command:
    @staticmethod
    def lines(path: str) -> list[str]:
        return [line.split("\t")[0] for line in Path(path).read_text().splitlines() if line]

    @classmethod
    def main(cls, args: list[str]) -> None:
        action, root = args[0], Filestore(args[1])
        if action == "list":
            Path(args[2]).write_text("".join(f"{d}\t{size}\n" for d, size in root.digests().items()))
        elif action == "fill":
            source = Filestore(args[4]) if len(args) > 4 else None
            missing = root.fill(set(cls.lines(args[2])), source)
            Path(args[3]).write_text("".join(f"{digest}\n" for digest in missing))
        elif action == "prune":
            root.prune(set(cls.lines(args[2])))
        elif action == "pack":
            Filestore(args[4]).pack(args[1], args[2], cls.lines(args[3]), Filestore(args[5]))


if __name__ == "__main__":
    Command.main(sys.argv[1:])
