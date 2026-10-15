"""Lines of adopted code that may hold a secret, found by reading them; never their value.

A word such as password or token, an address with a user and a password in it, or a long
string mixing kinds of characters the way a key does. Each one is a hint for the
consultant who reviews the module; it does not stop the build.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from dooservice_protocol import BrainSecretHint, SecretSign

from .constants import RANDOM_MIN_CLASSES, RANDOM_MIN_LENGTH, SECRET_KEYWORDS, TOKEN_CHARACTERS, WORD_SEPARATORS
from .details import AdoptedCode


class SecretHints:
    @staticmethod
    def tokens(line: str) -> list[str]:
        found, current = [], []
        for character in line + " ":
            if character in TOKEN_CHARACTERS:
                current.append(character)
            elif current:
                found.append("".join(current))
                current = []
        return found

    @staticmethod
    def looks_random(token: str) -> bool:
        classes = [
            any(c.islower() for c in token),
            any(c.isupper() for c in token),
            any(c.isdigit() for c in token),
            any(not c.isalnum() for c in token),
        ]
        return len(token) >= RANDOM_MIN_LENGTH and sum(classes) >= RANDOM_MIN_CLASSES

    @staticmethod
    def words(line: str) -> list[str]:
        """The line cut at spaces, quotes and brackets, so an address inside a call stands alone."""
        found, current = [], []
        for character in line + " ":
            if character.isspace() or character in WORD_SEPARATORS:
                if current:
                    found.append("".join(current))
                current = []
            else:
                current.append(character)
        return found

    @staticmethod
    def has_credentials(word: str) -> bool:
        if "://" not in word:
            return False
        try:
            address = urlsplit(word)
        except ValueError:
            return False
        return bool(address.username and address.password)

    def signs(self, line: str) -> list[SecretSign]:
        signs = []
        if any(keyword in line.lower() for keyword in SECRET_KEYWORDS):
            signs.append(SecretSign.KEYWORD)
        if any(self.has_credentials(word) for word in self.words(line)):
            signs.append(SecretSign.URL_CREDENTIALS)
        if any(self.looks_random(token) for token in self.tokens(line)):
            signs.append(SecretSign.RANDOM_STRING)
        return signs

    def find(self, originals: dict[str, AdoptedCode]) -> list[BrainSecretHint]:
        hints = []
        for code in originals.values():
            for number, line in enumerate(code.value.splitlines(), start=1):
                hints += [BrainSecretHint(code.fact_id, number, str(sign)) for sign in self.signs(line)]
        return hints
