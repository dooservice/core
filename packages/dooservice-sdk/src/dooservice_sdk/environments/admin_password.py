"""The password of Odoo's administrator in a new database: the one given, or a random one.

Odoo creates its administrator with `admin` when told nothing, the first password every
scanner tries on a public domain. Nobody needs to know the random one: the panel's
Connect signs in as the administrator, and from there the person sets their own.
"""

from __future__ import annotations

import secrets

from .constants import ADMIN_PASSWORD_BYTES


class AdminPassword:
    @staticmethod
    def given_or_random(given: str) -> str:
        return given or secrets.token_urlsafe(ADMIN_PASSWORD_BYTES)
