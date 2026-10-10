from tortoise import fields, migrations
from tortoise.migrations import operations as ops


class AddFieldIfMissing(ops.AddField):
    """A database from before migrations gets its missing tables from the models as they
    are now, so a `backups` table made that way already has the column. Adding it again
    would stop that server from starting."""

    async def database_forward(self, app_label, old_state, new_state, state_editor=None) -> None:
        if state_editor is not None:
            columns = await state_editor.client.execute_query_dict('PRAGMA table_info("backups")')
            if any(column["name"] == self.name for column in columns):
                return
        await super().database_forward(app_label, old_state, new_state, state_editor)


class Migration(migrations.Migration):
    dependencies = [("models", "0001_initial")]

    initial = False

    operations = [
        AddFieldIfMissing(
            model_name="BackupModel",
            name="sha256",
            field=fields.CharField(default="", db_default="", max_length=64),
        ),
    ]
