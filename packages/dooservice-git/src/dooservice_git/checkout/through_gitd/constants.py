"""What a development console may publish, whatever its AI was told."""

from __future__ import annotations

#: gitd's own rules: it protects the CI, `CODEOWNERS` and `.gitmodules`, and keeps tests.
PUBLISH_PRESET = "recommended"
#: Every published branch is the platform's, never one a person works on.
PUBLISH_BRANCH_PREFIX = "dooservice/"
#: Nothing under `.github`: workflows, but also the actions and settings they read.
PUBLISH_PROTECTED = [".github/**"]
#: A migration can be fixed, never taken away: databases already ran it.
PUBLISH_KEPT = ["**/migrations/**"]
#: A change no person can review in one sitting is not published.
PUBLISH_MAX_FILES = 50
#: Repositories nobody here maintains: their modules are fixed upstream, not in a console.
VENDORED_PREFIXES = ["https://github.com/OCA/", "https://github.com/odoo/"]
#: Every path, as a pathspec: a vendored repository takes no change at all.
EVERY_PATH = "**"
