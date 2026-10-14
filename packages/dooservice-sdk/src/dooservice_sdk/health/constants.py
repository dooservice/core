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
