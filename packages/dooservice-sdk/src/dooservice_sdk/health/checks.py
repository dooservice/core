"""What to ask an Odoo database about itself.

Every query here is read-only and answers a question somebody would act on. That is
the bar: a report full of numbers nobody can do anything about is a report nobody
opens twice.

The named checks are the places Odoo grows without anyone deciding to. They are worth
calling out by name rather than leaving in a list of big tables, because each has a
different answer — one is a setting, one is a cron, one is a data problem.
"""

from __future__ import annotations

import msgspec

#: Every check is guarded by `to_regclass`, which returns null for a table that does
#: not exist. Odoo installs differ by version and by which modules are on, and a
#: report that errors because a table is missing is a report that only works on the
#: databases that did not need it.
#: Every column is qualified by its table. `pg_class` and `pg_stat_user_tables` both
#: have a `relname`, so an unqualified one is not a style question — Postgres refuses
#: the whole query as ambiguous, and the report comes back empty.
TOP_TABLES_SQL = """
SELECT c.relname, pg_total_relation_size(c.oid), COALESCE(s.n_live_tup, 0)
  FROM pg_class c
  JOIN pg_namespace n ON n.oid = c.relnamespace
  LEFT JOIN pg_stat_user_tables s ON s.relid = c.oid
 WHERE n.nspname = 'public' AND c.relkind = 'r'
 ORDER BY pg_total_relation_size(c.oid) DESC
 LIMIT 12
"""


class Check(msgspec.Struct):
    """One thing that goes wrong in Odoo databases, and what to do about it."""

    code: str
    table: str
    #: Counted rather than measured: the size is already in the table list, and what
    #: makes these actionable is how many there are.
    sql: str
    #: Below this it is normal and saying so would be noise.
    threshold: int


CHECKS = (
    Check(
        code="mail_message",
        table="mail_message",
        sql="SELECT count(*) FROM mail_message",
        threshold=500_000,
    ),
    Check(
        code="mail_tracking",
        table="mail_tracking_value",
        sql="SELECT count(*) FROM mail_tracking_value",
        threshold=500_000,
    ),
    Check(
        code="orphan_attachments",
        table="ir_attachment",
        sql="SELECT count(*) FROM ir_attachment WHERE res_model IS NULL OR res_id = 0",
        threshold=10_000,
    ),
    Check(
        code="logging",
        table="ir_logging",
        sql="SELECT count(*) FROM ir_logging",
        threshold=100_000,
    ),
    Check(
        code="stuck_jobs",
        table="queue_job",
        sql="SELECT count(*) FROM queue_job WHERE state IN ('failed', 'started')",
        threshold=100,
    ),
)
