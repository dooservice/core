"""Send filestore files to signed URLs, or bring them back, many at a time.

`put LIST DIR FAILED` and `get LIST DIR FAILED`: LIST has `digest<TAB>url` lines, DIR
is the filestore, and FAILED gets the digests that did not make it after every attempt.
A file brought back is written beside its place and renamed into it, so a broken
transfer never leaves half a file under a name Odoo trusts.

A link signed with the file's SHA-1 gets it as a header, and the bucket refuses content
that does not match the name.
"""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

WORKERS = 16
ATTEMPTS = 4
TIMEOUT_SECONDS = 300
FAILURES = (urllib.error.URLError, OSError)
SCHEMES = ("https://",)
SIGNED_HEADERS = "X-Amz-SignedHeaders"
CHECKSUM_HEADER = "x-amz-checksum-sha1"


class Transfer:
    def __init__(self, action: str, root: str) -> None:
        self.action = action
        self.root = Path(root)

    def path(self, digest: str) -> Path:
        return self.root / digest[:2] / digest

    def put(self, digest: str, url: str) -> None:
        path = self.path(digest)
        with path.open("rb") as handle:
            request = urllib.request.Request(url, data=handle, method="PUT")  # noqa: S310
            request.add_header("Content-Length", str(path.stat().st_size))
            if self.checked(url):
                request.add_header(CHECKSUM_HEADER, base64.b64encode(bytes.fromhex(digest)).decode())
            urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS).close()  # noqa: S310

    @staticmethod
    def checked(url: str) -> bool:
        signed = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get(SIGNED_HEADERS, [""])[0]
        return CHECKSUM_HEADER in signed.split(";")

    def get(self, digest: str, url: str) -> None:
        path = self.path(digest)
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(f"{digest}.part")
        with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response, partial.open("wb") as handle:  # noqa: S310
            shutil.copyfileobj(response, handle)
        os.replace(partial, path)

    def one(self, line: str) -> str:
        """The digest when it failed every attempt, empty when it went through."""
        digest, url = line.split("\t", 1)
        if not url.startswith(SCHEMES):
            print(f"refused {digest}: not an https address", file=sys.stderr)
            return digest
        move = self.put if self.action == "put" else self.get
        for attempt in range(1, ATTEMPTS + 1):
            try:
                move(digest, url)
                return ""
            except FAILURES as error:
                if attempt == ATTEMPTS:
                    print(f"failed {digest}: {error}", file=sys.stderr)
                    return digest
                time.sleep(2**attempt)
        return digest

    def run(self, lines: list[str]) -> list[str]:
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            return [digest for digest in pool.map(self.one, lines) if digest]


class Command:
    @staticmethod
    def main(args: list[str]) -> None:
        action, listing, root, failed_path = args
        lines = [line for line in Path(listing).read_text().splitlines() if line]
        failed = Transfer(action, root).run(lines)
        Path(failed_path).write_text("".join(f"{digest}\n" for digest in failed))
        print(f"moved={len(lines) - len(failed)} failed={len(failed)}")


if __name__ == "__main__":
    Command.main(sys.argv[1:])
