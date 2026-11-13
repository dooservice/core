"""The proxy's certificate files and resolvers, and what it never compresses."""

from __future__ import annotations

KEY_FILE = "server.key"
CERTIFICATE_FILE = "server.crt"
DYNAMIC_FILE = "certificates.yml"
MOUNT = "/certs"
KEY_BITS = "2048"
OPENSSL_TIMEOUT_SECONDS = 30

ACME_RESOLVER = "letsencrypt"
ACME_HTTP_RESOLVER = "letsencrypt-http"
COMPRESSION_EXCLUDED_MIME = [
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/gif",
    "image/webp",
    "image/avif",
    "video/mp4",
    "video/mpeg",
    "video/webm",
    "audio/mpeg",
    "audio/ogg",
    "audio/wav",
    "application/zip",
    "application/gzip",
    "application/x-gzip",
    "application/x-rar-compressed",
    "application/x-7z-compressed",
]
#: The codings offered to a browser that asks for them, the best first.
COMPRESSION_ENCODINGS = "zstd,br,gzip"
#: How long the proxy waits for Odoo to start answering: above its `limit_time_real` of 600 s.
PROXY_RESPONSE_TIMEOUT = "660s"
