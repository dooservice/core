from tortoise import fields, migrations
from tortoise.migrations import operations as ops


class CreateModelIfMissing(ops.CreateModel):
    """A database from before migrations gets its missing tables from the models as they
    are now, this one included. Creating it again would stop that server from starting."""

    async def database_forward(self, app_label, old_state, new_state, state_editor=None) -> None:
        if state_editor is not None:
            rows = await state_editor.client.execute_query_dict(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='filestore_blobs'"
            )
            if rows:
                return
        await super().database_forward(app_label, old_state, new_state, state_editor)


class Migration(migrations.Migration):
    dependencies = [("models", "0002_backups_keep_their_checksum")]

    initial = False

    operations = [
        CreateModelIfMissing(
            name="FilestoreBlobModel",
            fields=[
                ("id", fields.IntField(primary_key=True, unique=True, db_index=True)),
                ("environment_id", fields.UUIDField(db_index=True)),
                ("destination", fields.CharField(max_length=64)),
                ("digest", fields.CharField(max_length=40)),
                ("size_bytes", fields.BigIntField(default=0)),
                ("seen_at", fields.DatetimeField(auto_now=False, auto_now_add=False)),
            ],
            options={
                "table": "filestore_blobs",
                "app": "models",
                "unique_together": (("environment_id", "destination", "digest"),),
                "pk_attr": "id",
            },
            bases=["Model"],
        ),
    ]
