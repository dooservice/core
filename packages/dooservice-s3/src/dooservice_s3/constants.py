"""What requests to a bucket take and answer."""

from __future__ import annotations

#: The most keys `DeleteObjects` takes in one call, on S3 and every compatible provider.
DELETE_BATCH = 1000
#: The error a bucket answers when it has no lifecycle rules at all.
NO_LIFECYCLE = "NoSuchLifecycleConfiguration"
#: The status of a lifecycle rule the bucket applies.
ENABLED = "Enabled"
