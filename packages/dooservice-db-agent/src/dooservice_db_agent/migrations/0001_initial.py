from tortoise import migrations
from tortoise.migrations import operations as ops
import functools
from dooservice_models.environment import EnvironmentMode, LifecycleState, EnvironmentState
from json import dumps, loads
from tortoise.fields.base import OnDelete
from uuid import uuid4
from tortoise import fields

class Migration(migrations.Migration):
    initial = True

    operations = [
        ops.CreateModel(
            name='BackupModel',
            fields=[
                ('id', fields.UUIDField(primary_key=True, default=uuid4, unique=True, db_index=True)),
                ('environment_id', fields.UUIDField()),
                ('environment_name', fields.CharField(max_length=255)),
                ('project_name', fields.CharField(max_length=255)),
                ('backup_type', fields.CharField(max_length=20)),
                ('storage_type', fields.CharField(max_length=20)),
                ('filename', fields.TextField(unique=False)),
                ('size_bytes', fields.BigIntField(default=0)),
                ('description', fields.TextField(default='', unique=False)),
                ('status', fields.CharField(default='completed', max_length=20)),
                ('source', fields.CharField(default='manual', max_length=20)),
                ('created_at', fields.DatetimeField(auto_now=False, auto_now_add=True)),
            ],
            options={'table': 'backups', 'app': 'models', 'pk_attr': 'id'},
            bases=['Model'],
        ),
        ops.CreateModel(
            name='EnvironmentDeploymentModel',
            fields=[
                ('id', fields.UUIDField(primary_key=True, default=uuid4, unique=True, db_index=True)),
                ('environment_id', fields.UUIDField()),
                ('revision', fields.IntField()),
                ('triggered_by', fields.CharField(max_length=64)),
                ('commit_before', fields.CharField(null=True, max_length=64)),
                ('commit_after', fields.CharField(null=True, max_length=64)),
                ('branch', fields.CharField(null=True, max_length=255)),
                ('config_snapshot', fields.JSONField(encoder=functools.partial(dumps, separators=(',', ':')), decoder=loads)),
                ('backup_id', fields.UUIDField(null=True)),
                ('status', fields.CharField(max_length=32)),
                ('created_at', fields.DatetimeField(auto_now=False, auto_now_add=True)),
            ],
            options={'table': 'environment_deployments', 'app': 'models', 'pk_attr': 'id'},
            bases=['Model'],
        ),
        ops.CreateModel(
            name='ProjectModel',
            fields=[
                ('id', fields.UUIDField(primary_key=True, default=uuid4, unique=True, db_index=True)),
                ('name', fields.CharField(unique=True, max_length=255)),
                ('has_repository', fields.BooleanField(default=False)),
                ('repo_full_name', fields.CharField(null=True, max_length=512)),
                ('odoo_version', fields.CharField(default='19.0', max_length=32)),
                ('timezone', fields.CharField(default='UTC', max_length=64)),
                ('language', fields.CharField(default='en_US', max_length=16)),
                ('created_at', fields.DatetimeField(auto_now=False, auto_now_add=False)),
                ('updated_at', fields.DatetimeField(auto_now=False, auto_now_add=False)),
            ],
            options={'table': 'projects', 'app': 'models', 'pk_attr': 'id'},
            bases=['Model'],
        ),
        ops.CreateModel(
            name='EnvironmentModel',
            fields=[
                ('id', fields.UUIDField(primary_key=True, default=uuid4, unique=True, db_index=True)),
                ('project', fields.ForeignKeyField('models.ProjectModel', source_field='project_id', db_constraint=True, to_field='id', related_name='environments', on_delete=OnDelete.CASCADE)),
                ('name', fields.CharField(max_length=255)),
                ('mode', fields.CharEnumField(description='PRODUCTION: production\nDEVELOPMENT: development', enum_type=EnvironmentMode, max_length=32)),
                ('odoo_version', fields.CharField(max_length=32)),
                ('has_repository', fields.BooleanField(default=False)),
                ('branch', fields.CharField(null=True, max_length=255)),
                ('commit', fields.CharField(null=True, max_length=64)),
                ('runtime_state', fields.CharEnumField(default=EnvironmentState.PROVISIONING, description='PROVISIONING: provisioning\nRUNNING: running\nSTOPPED: stopped\nFAILED: failed', enum_type=EnvironmentState, max_length=32)),
                ('lifecycle_state', fields.CharEnumField(default=LifecycleState.ACTIVE, description='ACTIVE: active\nARCHIVED: archived\nDELETED: deleted', enum_type=LifecycleState, max_length=32)),
                ('container_id', fields.CharField(null=True, max_length=128)),
                ('config', fields.JSONField(default=dict, encoder=functools.partial(dumps, separators=(',', ':')), decoder=loads)),
                ('created_at', fields.DatetimeField(auto_now=False, auto_now_add=False)),
                ('updated_at', fields.DatetimeField(auto_now=False, auto_now_add=False)),
            ],
            options={'table': 'environments', 'app': 'models', 'unique_together': (('project', 'name'),), 'pk_attr': 'id'},
            bases=['Model'],
        ),
        ops.CreateModel(
            name='ProxyConfigModel',
            fields=[
                ('id', fields.IntField(generated=True, primary_key=True, unique=True, db_index=True)),
                ('payload', fields.JSONField(default=dict, encoder=functools.partial(dumps, separators=(',', ':')), decoder=loads)),
                ('updated_at', fields.DatetimeField(auto_now=True, auto_now_add=False)),
            ],
            options={'table': 'proxy_config', 'app': 'models', 'pk_attr': 'id', 'table_description': 'Singleton (id=1) holding the global Traefik proxy config.'},
            bases=['Model'],
        ),
    ]
