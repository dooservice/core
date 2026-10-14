"""What a console session id may hold."""

from __future__ import annotations

from string import ascii_letters, ascii_lowercase, digits

SESSION_ID_CHARACTERS = frozenset(ascii_letters + digits + "-")
SESSION_ID_MAX_LENGTH = 64
LOWERCASE = frozenset(ascii_lowercase)
LETTERS = frozenset(ascii_letters)
