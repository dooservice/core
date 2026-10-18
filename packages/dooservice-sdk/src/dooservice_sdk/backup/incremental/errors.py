from __future__ import annotations


class IncrementalUnavailableError(Exception):
    """This backup cannot be made as a dump and a file list; it is made as a zip instead."""
