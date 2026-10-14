"""What a name on the server may hold, and how strong a generated password is."""

from __future__ import annotations

from string import ascii_lowercase, digits

NAME_CHARACTERS = frozenset(ascii_lowercase + digits + "-")
NAME_MAX_LENGTH = 63

PASSWORD_BYTES = 32
