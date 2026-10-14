"""What is asked of production to know how it is set up, and nothing about its records.

Each section names its columns one by one: a whole row is never taken, so a column that
holds a domain, a password or an address never leaves the database. Where Odoo versions
disagree on where something lives, a section has more than one way to ask.
"""

from __future__ import annotations

MODULES = (
    "SELECT name, latest_version AS version, application, to_jsonb(shortdesc) AS title "
    "FROM ir_module_module WHERE state = 'installed'",
)
MODELS = (
    "SELECT m.model, to_jsonb(m.name) AS name, m.state, GREATEST(coalesce(c.reltuples, 0), 0)::bigint AS rows "
    "FROM ir_model m LEFT JOIN pg_class c ON c.relname = replace(m.model, '.', '_') AND c.relkind = 'r' "
    "WHERE m.transient IS NOT TRUE",
)
AUTOMATIONS = (
    "SELECT b.id, to_jsonb(b.name) AS name, m.model, b.trigger, b.active "
    "FROM base_automation b JOIN ir_model m ON m.id = b.model_id",
    "SELECT b.id, to_jsonb(s.name) AS name, m.model, b.trigger, b.active "
    "FROM base_automation b JOIN ir_act_server s ON s.id = b.action_server_id JOIN ir_model m ON m.id = s.model_id",
)
CRONS = (
    "SELECT c.id, to_jsonb(c.cron_name) AS name, m.model, c.interval_number, c.interval_type, c.active "
    "FROM ir_cron c JOIN ir_act_server s ON s.id = c.ir_actions_server_id JOIN ir_model m ON m.id = s.model_id",
    "SELECT c.id, to_jsonb(s.name) AS name, m.model, c.interval_number, c.interval_type, c.active "
    "FROM ir_cron c JOIN ir_act_server s ON s.id = c.ir_actions_server_id JOIN ir_model m ON m.id = s.model_id",
)
COMPANIES = (
    "SELECT rc.id, rc.name, cur.name AS currency, co.code AS country "
    "FROM res_company rc LEFT JOIN res_currency cur ON cur.id = rc.currency_id "
    "LEFT JOIN res_partner p ON p.id = rc.partner_id LEFT JOIN res_country co ON co.id = p.country_id",
)
USERS = (
    "SELECT count(*) FILTER (WHERE share IS NOT TRUE) AS internal, count(*) FILTER (WHERE share) AS portal "
    "FROM res_users WHERE active",
)
PAYMENTS = (
    "SELECT code, state FROM payment_provider WHERE state <> 'disabled'",
    "SELECT provider AS code, state FROM payment_acquirer WHERE state <> 'disabled'",
)
MAIL_SERVERS = ("SELECT id, name, smtp_host AS host FROM ir_mail_server WHERE active",)
INCOMING_MAIL = ("SELECT id, name, server_type AS type FROM fetchmail_server WHERE active",)
