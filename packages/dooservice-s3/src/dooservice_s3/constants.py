"""How many objects one request to a bucket may name."""

from __future__ import annotations

#: The most keys `DeleteObjects` takes in one call, on S3 and every compatible provider.
DELETE_BATCH = 1000
