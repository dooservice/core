"""A sealed backup opens back to exactly what was sealed, and to nothing else."""

from __future__ import annotations

import os

from dooservice_transport.sealed_backup import BackupOpener, BackupSeal
from nacl.exceptions import CryptoError
import pytest

KEY = BackupSeal.key_for(b"m" * 32, "org-1")
PART = 1024


def sealed(data: bytes, key: bytes = KEY) -> bytes:
    seal, prefix = BackupSeal(key), os.urandom(16)
    chunks = [data[start : start + PART] for start in range(0, max(len(data), 1), PART)]
    body = b"".join(seal.seal(prefix, index, chunk, index == len(chunks) - 1) for index, chunk in enumerate(chunks))
    return BackupSeal.header(PART, prefix) + body


def opened(blob: bytes, step: int = 333, key: bytes = KEY) -> bytes:
    opener = BackupOpener(key)
    plain = b"".join(opener.feed(blob[start : start + step]) for start in range(0, len(blob), step))
    return plain + opener.finish()


@pytest.mark.parametrize("size", [1, PART - 1, PART, PART + 1, 3 * PART, 5 * PART + 17])
def test_what_is_sealed_opens_back_whole(size: int) -> None:
    data = os.urandom(size)
    blob = sealed(data)

    assert len(blob) == BackupSeal.sealed_size(size, PART)
    assert opened(blob) == data


def test_a_backup_cut_short_is_refused() -> None:
    blob = sealed(os.urandom(3 * PART))

    with pytest.raises(ValueError, match="cut or reordered"):
        opened(blob[: -(PART + 17)])


def test_another_organizations_key_opens_nothing() -> None:
    blob = sealed(os.urandom(PART))

    with pytest.raises(CryptoError):
        opened(blob, key=BackupSeal.key_for(b"m" * 32, "org-2"))


def test_each_organization_gets_its_own_key() -> None:
    assert BackupSeal.key_for(b"m" * 32, "org-1") != BackupSeal.key_for(b"m" * 32, "org-2")
