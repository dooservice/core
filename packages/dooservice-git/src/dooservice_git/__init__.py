"""What git means to this platform, without doing any of it.

Two questions live here and nothing else: which repository an address names, and what a
`.gitmodules` file says. Both the orchestrator and the agent need the answers and neither
owns them — the orchestrator writes `.gitmodules` through GitHub's API while the agent
reads it off a disk, and they were answering the same questions apart, differently.

Nothing in here touches a network, a disk or a git binary, so it costs the orchestrator
nothing to depend on it. Doing git — cloning, keys, working copies — needs libgit2 and a
filesystem, and stays with the agent.
"""

from .errors import GitError
from .gitmodules import GitModules, Submodule
from .repo import Repo

__all__ = ["GitError", "GitModules", "Repo", "Submodule"]
