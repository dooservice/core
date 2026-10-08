"""What an environment keeps when the policy runs.

All of it decided from dates, so all of it testable without a database, a clock or
ninety days of real backups. Which is the point of the policy being a pure function:
the interesting cases — a backup that is both the newest of its day and of its month,
a pre-deploy the rollback still needs — are the ones nobody would think to create by
hand in production.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import uuid

from dooservice_models import Backup, BackupSource, BackupStatus, BackupType, StorageType
from dooservice_sdk.backup.retention import retirable, survivors

AHORA = datetime(2026, 8, 26, 3, 0, tzinfo=UTC)


def un_backup(
    when: datetime,
    source: BackupSource = BackupSource.SCHEDULED,
    status: BackupStatus = BackupStatus.COMPLETED,
) -> Backup:
    return Backup(
        id=uuid.uuid4(),
        environment_id=uuid.uuid4(),
        environment_name="ventas",
        project_name="ventas",
        backup_type=BackupType.FULL,
        storage_type=StorageType.S3,
        filename=f"ventas/{when:%Y%m%d}.zip",
        status=status,
        source=source,
        created_at=when.isoformat(),
    )


def diarios(days: int, hasta: datetime = AHORA) -> list[Backup]:
    """Un backup programado cada día, el más reciente el primero."""
    return [un_backup(hasta - timedelta(days=offset)) for offset in range(days)]


# ── Las tres ventanas ─────────────────────────────────────────────────────────


def test_ninety_days_leave_the_three_windows() -> None:
    """7 + 4 + 3 es el techo, no la suma: los que caen en lunes y en día 1 cuentan a la
    vez como diario, semanal y mensual, y se conservan una sola vez."""
    backups = diarios(90)

    kept = survivors(backups, protected=set())

    assert 7 <= len(kept) <= 14
    conservados = sorted((b for b in backups if b.id in kept), key=lambda b: b.created_at, reverse=True)
    ultimos_siete = {b.id for b in backups[:7]}
    assert ultimos_siete <= kept
    assert conservados[-1].created_at < backups[30].created_at


def test_two_backups_the_same_day_count_as_one_day() -> None:
    """El más reciente es el que alguien restauraría; el otro es el mismo día."""
    manana = un_backup(AHORA.replace(hour=3))
    tarde = un_backup(AHORA.replace(hour=15))

    kept = survivors([manana, tarde, *diarios(6, AHORA - timedelta(days=1))], protected=set())

    assert tarde.id in kept
    assert manana.id not in kept


def test_a_month_of_dailies_keeps_something_from_each_week() -> None:
    backups = diarios(30)

    kept = survivors(backups, protected=set())
    semanas = {datetime.fromisoformat(b.created_at).isocalendar()[:2] for b in backups if b.id in kept}

    assert len(semanas) >= 4


def test_an_environment_with_three_backups_loses_none() -> None:
    backups = diarios(3)

    assert retirable(backups, protected=set()) == []


# ── What is not decided here ─────────────────────────────────────────────────


def test_backups_already_retired_are_left_alone() -> None:
    """Un dropped no tiene fichero que borrar: su fila es historial."""
    retirado = un_backup(AHORA - timedelta(days=40), status=BackupStatus.DROPPED)

    kept = survivors([*diarios(3), retirado], protected=set())
    going = retirable([*diarios(3), retirado], protected=set())

    assert retirado.id not in kept
    assert retirado.id not in {b.id for b in going}


def test_a_backup_being_written_right_now_is_not_touched() -> None:
    en_curso = un_backup(AHORA, status=BackupStatus.IN_PROGRESS)

    assert en_curso.id not in {b.id for b in retirable([en_curso, *diarios(30)], protected=set())}


# ── Los otros dos orígenes ────────────────────────────────────────────────────


def test_only_the_last_few_pre_deploys_survive() -> None:
    """Cada despliegue crea uno, y en un entorno con CI activo son el mayor consumidor.
    Revertir a un commit de hace dos meses no es un rollback."""
    despliegues = [un_backup(AHORA - timedelta(days=n), source=BackupSource.PRE_DEPLOY) for n in range(10)]

    kept = survivors(despliegues, protected=set())

    assert len(kept) == 3
    assert {b.id for b in despliegues[:3]} == kept


def test_a_pre_deploy_the_rollback_still_needs_survives() -> None:
    """Aunque sea el séptimo. Retirarlo deja una revisión que dice ser reversible y no
    lo es."""
    despliegues = [un_backup(AHORA - timedelta(days=n), source=BackupSource.PRE_DEPLOY) for n in range(10)]
    viejo = despliegues[7]

    kept = survivors(despliegues, protected={viejo.id})

    assert viejo.id in kept


def test_manual_backups_are_capped_too() -> None:
    manuales = [un_backup(AHORA - timedelta(days=n), source=BackupSource.MANUAL) for n in range(9)]

    kept = survivors(manuales, protected=set())

    assert kept == {b.id for b in manuales[:5]}


def test_each_source_is_counted_on_its_own() -> None:
    """Un entorno con despliegues frecuentes no pierde sus diarios por ello."""
    mezcla = [
        *diarios(10),
        *[un_backup(AHORA - timedelta(days=n), source=BackupSource.PRE_DEPLOY) for n in range(10)],
        *[un_backup(AHORA - timedelta(days=n), source=BackupSource.MANUAL) for n in range(10)],
    ]

    kept = survivors(mezcla, protected=set())
    por_origen = {
        source: len([b for b in mezcla if b.source == source and b.id in kept])
        for source in (BackupSource.SCHEDULED, BackupSource.PRE_DEPLOY, BackupSource.MANUAL)
    }

    assert por_origen[BackupSource.PRE_DEPLOY] == 3
    assert por_origen[BackupSource.MANUAL] == 5
    assert por_origen[BackupSource.SCHEDULED] >= 7


def test_the_purge_keeps_only_the_newest_backup() -> None:
    """A one-off purge, not a policy: the windows fill back up from the next night on.
    Ninety days of acme were sixty-two gigabytes; this leaves the one from today."""
    backups = diarios(90)

    going = retirable(backups, protected=set(), latest_only=True)

    assert len(going) == 89
    assert backups[0] not in going, "the newest is the one that stays"


def test_the_purge_keeps_the_newest_backup_and_the_newest_pre_deploy() -> None:
    """Two at most: the last copy, and the last one taken before a deploy. Older pre-deploys
    go even though a deployment points at them — that is what the purge is for."""
    backups = diarios(30)
    old_rollback = un_backup(AHORA - timedelta(days=20), source=BackupSource.PRE_DEPLOY)
    last_rollback = un_backup(AHORA - timedelta(days=10), source=BackupSource.PRE_DEPLOY)

    kept = survivors([*backups, old_rollback, last_rollback], protected={old_rollback.id}, latest_only=True)

    assert kept == {backups[0].id, last_rollback.id}


def test_with_no_pre_deploy_the_purge_keeps_one() -> None:
    backups = diarios(10)

    assert survivors(backups, protected=set(), latest_only=True) == {backups[0].id}


def test_the_purge_keeps_the_newest_whatever_its_source() -> None:
    """The newest copy is the newest copy, scheduled or taken by hand; only a pre-deploy
    is counted apart."""
    manual = un_backup(AHORA + timedelta(hours=2), source=BackupSource.MANUAL)
    backups = [manual, *diarios(10)]

    kept = survivors(backups, protected=set(), latest_only=True)

    assert kept == {manual.id}


def test_the_purge_ignores_what_never_completed() -> None:
    """A failed backup has no file and is not "the newest" of anything."""
    failed = un_backup(AHORA + timedelta(hours=1), status=BackupStatus.FAILED)
    backups = [failed, *diarios(5)]

    kept = survivors(backups, protected=set(), latest_only=True)

    assert kept == {backups[1].id}
