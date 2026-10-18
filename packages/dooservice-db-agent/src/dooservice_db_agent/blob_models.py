"""The filestore files this server has already sent to each destination.

A file of Odoo's filestore is named after its content and never changes, so once it is
in a bucket it never has to be sent again. This is how the agent knows which ones are
there without asking the bucket. `seen_at` is when a backup last used the file: a file
no kept backup is that recent for is one nobody needs any more.
"""

from __future__ import annotations

from typing import ClassVar

from tortoise import fields
from tortoise.models import Model


class FilestoreBlobModel(Model):
    id = fields.IntField(primary_key=True)
    environment_id = fields.UUIDField(db_index=True)
    destination = fields.CharField(max_length=64)
    digest = fields.CharField(max_length=40)
    size_bytes = fields.BigIntField(default=0)
    seen_at = fields.DatetimeField()

    class Meta(Model.Meta):
        table = "filestore_blobs"
        unique_together: ClassVar = (("environment_id", "destination", "digest"),)
