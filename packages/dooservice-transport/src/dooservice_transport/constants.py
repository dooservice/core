"""The streams, credentials, release manifest and sealed backups both ends of the bus agree on."""

from __future__ import annotations

import nacl.secret

JWT_HEADER = "-----BEGIN NATS USER JWT-----"
JWT_FOOTER = "------END NATS USER JWT------"
SEED_HEADER = "-----BEGIN USER NKEY SEED-----"
SEED_FOOTER = "------END USER NKEY SEED------"
CREDS_MODE = 0o600

MANIFEST_PATH = "agent/manifest.json"
SIGNATURE_PATH = "agent/manifest.json.sig"
PLATFORM = "linux-amd64"
ROLLOUT_BUCKETS = 100
OLD_PLATFORM_NAME = "%Y.%m.%d.%H%M"

JOBS_MAX_AGE_SECONDS = 3 * 24 * 3600
RESULTS_MAX_AGE_SECONDS = 7 * 24 * 3600
RESULTS_MAX_BYTES = 512 * 1024 * 1024
RESULT_MAX_MESSAGE_BYTES = 1024 * 1024
DUPLICATE_WINDOW_SECONDS = 120

MAGIC = b"DSBK1"
PREFIX_BYTES = 16
HEADER_BYTES = len(MAGIC) + 4 + PREFIX_BYTES
OVERHEAD_BYTES = nacl.secret.SecretBox.MACBYTES + 1
MORE = b"\x00"
LAST = b"\x01"

RELEASE_PUBLIC_KEYS = ("xpTjMWnD7WWkNeFds6UNqSKnS7Gvifzzp3/znD/ougg=",)

#: An address dialled TLS-first, through the proxy in front of NATS.
TLS_SCHEME = "tls"

JOBS_STREAM = "JOBS"
RESULTS_STREAM = "RESULTS"
CONSOLE_EVENTS = "console.*.*.evt"

#: A server reinstalled while NATS still holds its old connection finds its job queue bound
#: to it for a few seconds more: it waits that long, asking again, instead of exiting.
QUEUE_BOUND_TEXT = "already bound"
QUEUE_BOUND_RETRY_SECONDS = 5
QUEUE_BOUND_WAIT_SECONDS = 180
