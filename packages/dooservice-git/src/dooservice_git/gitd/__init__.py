"""The agent's side of gitd, the service that keeps this server's git copies.

The contract is `gitd/v1/gitd.proto` in the gitd repository; what is here mirrors it.
"""

from __future__ import annotations

from .client import GitdClient

__all__ = ["GitdClient"]
