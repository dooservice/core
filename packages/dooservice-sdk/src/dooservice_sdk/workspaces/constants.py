"""An AI agent's workspace of a project's code: its branch, what it may read and write, and
who its commits say made them."""

from __future__ import annotations

#: The branch a workspace starts on and publishes, under gitd's `dooservice/` prefix.
BRANCH = "dooservice/agent-{workspace}"
#: The characters of the workspace's id a branch carries.
BRANCH_ID_LENGTH = 8
#: The largest file read or written at once.
MAX_FILE_BYTES = 262_144
#: The most paths one listing answers with.
MAX_LISTED = 2_000
#: The most bytes of diff one call answers with.
MAX_DIFF_BYTES = 262_144
#: How much of a file is looked at to tell text from binary.
SNIFF_BYTES = 8_000
#: What git does in a workspace may take this long.
GIT_TIMEOUT_SECONDS = 120
#: Who commits an agent's work; the person it works for is its author.
COMMITTER_NAME = "Dooservice"
COMMITTER_EMAIL = "agents@dooservice.sh"
#: git's own directory, never read or written through a workspace.
GIT_DIR = ".git"
