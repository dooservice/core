"""The database health report's query and how psql separates its columns."""

from __future__ import annotations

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

#: What `psql` puts between columns in unaligned mode. Not passed with `-F`: it is
#: already the default, and one flag fewer is one fewer thing to be wrong about on a
#: server nobody can log into to check.
SEPARATOR = "|"

#: The statements of one database that took the most time since PostgreSQL started or its
#: statistics were reset, asked of the cluster's `pg_stat_statements`. The query text
#: comes last and on one line, and only its start: it is a hint, not a transcript.
SLOW_STATEMENTS_SQL = """
SELECT round(s.total_exec_time), s.calls, round(s.mean_exec_time::numeric, 1), s.rows,
       left(translate(s.query, E'\\n\\r\\t', '   '), 300)
  FROM pg_stat_statements s
  JOIN pg_database d ON d.oid = s.dbid
 WHERE d.datname = '{database}'
 ORDER BY s.total_exec_time DESC
 LIMIT 20
"""

#: Large tables read whole more often than through an index: where an index is missing.
SCANNED_TABLES_SQL = """
SELECT s.relname, s.seq_scan, COALESCE(s.idx_scan, 0), s.n_live_tup, s.seq_tup_read
  FROM pg_stat_user_tables s
 WHERE s.n_live_tup >= 10000 AND s.seq_scan > COALESCE(s.idx_scan, 0)
 ORDER BY s.seq_tup_read DESC
 LIMIT 10
"""

#: Splits columns where a statement's text may hold the usual `|`: the unit separator.
STATEMENT_SEPARATOR = "\x1f"
