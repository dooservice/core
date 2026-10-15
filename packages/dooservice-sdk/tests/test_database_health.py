"""Reading an Odoo database's own account of what is making it big.

The fragile parts are not the SQL — they are what surrounds it: parsing `psql`, and
the fact that no two Odoo databases have the same tables. A report that errors because
a module is not installed is a report that only works where it was not needed.
"""

from __future__ import annotations

from dooservice_models import ExecResult
from dooservice_sdk.health.constants import TOP_TABLES_SQL
from dooservice_sdk.health.inspector import DatabaseHealth

from .offline_docker import OfflineDocker

SHARED_COLUMNS = frozenset({"relname", "oid", "n_live_tup", "relkind", "nspname"})


class FakePostgres(OfflineDocker):
    """Answers whatever the test scripted for the SQL it is given.

    Matched on a fragment rather than the whole statement, so a test says which
    question it is answering without repeating the query.
    """

    def __init__(self, answers: dict[str, str], fails: set[str] | None = None) -> None:
        super().__init__()
        self.answers = answers
        self.fails = fails or set()
        self.asked: list[str] = []

    async def run_command(
        self, container_id: str, command: list[str], environment: dict[str, str] | None = None
    ) -> ExecResult:
        sql = command[-1]
        self.asked.append(sql)
        for fragment in self.fails:
            if fragment in sql:
                return ExecResult(exit_code=1, output="FATAL: database does not exist")
        for fragment, output in self.answers.items():
            if fragment in sql:
                return ExecResult(exit_code=0, output=output)
        return ExecResult(exit_code=0, output="")


def inspector(answers: dict[str, str], fails: set[str] | None = None) -> tuple[DatabaseHealth, FakePostgres]:
    postgres = FakePostgres(answers, fails)
    return DatabaseHealth(postgres), postgres


async def test_the_heaviest_tables_come_back_measured_and_counted() -> None:
    """Size on disk rather than row count: a table with three columns and eight
    indexes is not small, and it is the disk that fills."""
    health, _ = inspector({"pg_total_relation_size": "mail_message|2372000000|3700000\nres_partner|41000000|9000\n"})

    tables = await health.top_tables("contoso")

    assert tables[0] == {"name": "mail_message", "bytes": 2_372_000_000, "rows": 3_700_000}
    assert tables[1]["name"] == "res_partner"


async def test_a_table_this_database_does_not_have_is_not_a_finding() -> None:
    """Odoo installs differ by version and by which modules are on. Asking about
    `queue_job` where the module is not installed is a question that does not apply,
    not an error."""
    health, postgres = inspector({"to_regclass": "f"})

    assert await health.findings("contoso") == []
    assert not any("count(*)" in sql for sql in postgres.asked), "no point counting rows in a table that is absent"


async def test_a_count_below_the_threshold_is_normal_and_says_nothing() -> None:
    """Every Odoo has a `mail_message` table. Reporting it at fifty rows would make
    the report noise, and noise is what stops it being read.

    Each check carries its own threshold: a hundred stuck jobs is a problem where a
    hundred messages is a quiet week.
    """
    health, _ = inspector({"to_regclass": "t", "count(*)": "50"})

    assert await health.findings("contoso") == []


async def test_a_count_above_the_threshold_is_reported_with_the_number() -> None:
    """The number is the point: "mail_message is large" is an opinion, "3.7 million
    rows for 962 invoices" is a conversation."""
    health, _ = inspector({"to_regclass": "t", "count(*) FROM mail_message": "3700000", "count(*)": "0"})

    findings = await health.findings("contoso")

    assert {"code": "mail_message", "table": "mail_message", "count": 3_700_000} in findings


async def test_the_size_survives_a_database_that_will_not_be_looked_inside() -> None:
    """The two halves fail apart. `pg_database_size` runs from any database in the
    cluster, so it answers even when the tenant database refuses a connection — and
    "2.6 GB, and here is why I could not look inside" beats saying nothing."""
    health, _ = inspector({"pg_database_size": "2660000000"}, fails={"pg_total_relation_size"})

    report = await health.of("contoso")

    assert report["total_bytes"] == 2_660_000_000
    assert report["reachable"] is False
    assert report["tables"] == []


async def test_the_report_carries_what_postgres_said() -> None:
    """This runs on a machine nobody will log into to read a log. "Could not read the
    database" is not something anybody can act on; "FATAL: role does not exist" is."""
    health, _ = inspector({"pg_database_size": "1"}, fails={"pg_total_relation_size"})

    report = await health.of("contoso")

    assert "FATAL" in report["error"]


async def test_a_cluster_that_will_not_answer_at_all_says_so() -> None:
    health, _ = inspector({}, fails={"pg_database_size"})

    report = await health.of("contoso")

    assert report["reachable"] is False
    assert report["total_bytes"] == 0
    assert "FATAL" in report["error"]


async def test_an_environment_with_no_database_is_not_asked_about() -> None:
    health, postgres = inspector({})

    report = await health.of("")

    assert report["reachable"] is False
    assert report["error"]
    assert postgres.asked == []


def test_every_column_in_the_join_names_its_table() -> None:
    """`pg_class` and `pg_stat_user_tables` both have `relname`.

    Unqualified, Postgres refuses the whole query as ambiguous and the report comes
    back with nothing in it. This cannot be caught by a fake — the fake answers
    whatever it is asked — so what is pinned is the property that made it wrong:
    every column in a join between two catalogues that share names carries its table.
    """
    selected = TOP_TABLES_SQL.split("FROM")[0]
    words = "".join(c if c.isalnum() or c in "_." else " " for c in selected).split()
    bare = [word for word in words if word in SHARED_COLUMNS]

    assert bare == [], f"unqualified in a two-catalogue join: {bare}"
