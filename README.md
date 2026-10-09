# dooservice core

Shared packages used by the dooservice agent, orchestrator and relay. All packages live in a single uv workspace and are consumed by the other repos via git tag.

| Repo | Description |
|---|---|
| [`dooservice/core`](https://github.com/dooservice/core) | **This repo** — shared packages |
| [`dooservice/orchestrator`](https://github.com/dooservice/orchestrator) | Central API server |
| [`dooservice/agent`](https://github.com/dooservice/agent) | Agent daemon — runs on each server |
| [`dooservice/relay`](https://github.com/dooservice/relay) | Tunnel endpoint that gives a private server a public address |

---

## Table of contents

- [Packages](#packages)
  - [dooservice-sdk](#dooservice-sdk)
  - [dooservice-models](#dooservice-models)
  - [dooservice-db-agent](#dooservice-db-agent)
  - [dooservice-docker](#dooservice-docker)
  - [dooservice-git](#dooservice-git)
  - [dooservice-dns](#dooservice-dns)
  - [dooservice-s3](#dooservice-s3)
  - [dooservice-transport](#dooservice-transport)
  - [dooservice-protocol](#dooservice-protocol)
- [Who uses what](#who-uses-what)
- [Consuming this repo](#consuming-this-repo)
- [Checks](#checks)
- [Versioning](#versioning)

---

## Packages

### `dooservice-sdk`

Unified entry point (`DooServiceSDK`) for everything the agent does on a server.

```python
async with DooServiceSDK(config) as sdk:
    sdk.bootstrap     # Postgres, PgDog, Traefik lifecycle
    sdk.environments  # Odoo container provisioning and lifecycle
    sdk.backups       # Backup creation and restore; uploads through URLs the orchestrator signs
    sdk.projects      # Project folders
    sdk.domains       # Custom domains, verified by their CNAME
    sdk.git           # Clones, pulls, submodules and extra addons
    sdk.proxy         # Traefik configuration
    sdk.tunnel        # The WireGuard way out to a relay, for a private server
    sdk.health        # Read-only inspection of an environment's database
    sdk.usage         # Disk and database sizes for the heartbeat
    sdk.docker        # Raw Docker client access
```

On `__aenter__` the SDK opens the agent's SQLite database, connects to Docker, and builds PgDog, Postgres provisioning and Bootstrap from the stored proxy config. Using a service that needs them outside the `async with` raises `SdkNotOpenError`.

Job handlers (`dooservice_sdk.jobs`), operator consoles (`dooservice_sdk.console`) and the bridge into an environment's Odoo (`dooservice_sdk.bridge`) live here too.

---

### `dooservice-models`

msgspec `Struct` domain models and `StrEnum` enumerations shared by all packages, plus the domain errors raised on them. No business logic.

**Key constants** (`dooservice_models.constants`):

| Constant | Value |
|---|---|
| `DEFAULT_DATA_DIR` | `/var/lib/dooservice` |
| `DOOSERVICE_NETWORK_NAME` | `dooservice-shared-network` |
| `ODOO_IMAGE` | `ghcr.io/dooservice/dooservice-odoo` |
| `POSTGRES_IMAGE` | `ghcr.io/dooservice/dooservice-postgres:16` |
| `PGDOG_IMAGE` | `ghcr.io/pgdogdev/pgdog:v0.1.34` |
| `ODOO_GEVENT_PORT` | `8072` |
| `PGDOG_PORT` | `6432` |
| `POSTGRES_PORT` | `5432` |

**Odoo memory limit**, rounded up to the next GB:

```python
limit_gb = ceil((ODOO_WORKER_BASE_MB + workers * ODOO_WORKER_SIZE_MB) * ODOO_MEMORY_SAFETY / 1024)
# 1024 MB base, 512 MB per worker, 25% headroom
# workers=1 → 2 GB, workers=2 → 3 GB, workers=4 → 4 GB, workers=8 → 7 GB
```

---

### `dooservice-db-agent`

Tortoise ORM models and repository classes for the agent's local SQLite database (`/var/lib/dooservice/agent.db`).

Stores: projects, environments, backups, deployments, proxy config, agent settings.

Repository pattern — `@staticmethod` async methods that raise typed domain errors instead of returning `None`.

The schema goes through migrations in `dooservice_db_agent/migrations/`, applied when the agent starts; a change to a model needs one: `make agent-migration NAME=what_changed`. How servers take new releases: [dooservice-agent/docs/actualizaciones.md](https://github.com/dooservice/agent/blob/main/docs/actualizaciones.md).

---

### `dooservice-docker`

Thin async wrapper around the Python Docker SDK. `DockerClient` provides:

- Container and volume lifecycle (create, start, stop, remove)
- Ephemeral container execution — used for Odoo database dump and restore
- Exec and log streams for consoles
- Network management (`dooservice-shared-network`)

---

### `dooservice-git`

What an address names and how a repository is fetched.

- `Repo` — one identity for a repository however its address is written (`git@host:owner/repo`, `https://host/owner/repo`)
- `GitModules` — reads `.gitmodules`
- `dooservice_git.checkout.Git` (extra `checkout`, needs pygit2) — clones and pulls, submodules, extra addons, deploy keys, and probing what a repository takes to be read. Only addresses that name a repository are fetched: `ext::` and `file://` are refused.

---

### `dooservice-dns`

- `verify_cname_record` — checks that a custom domain points where it should; needs no credentials
- `DnsManager` protocol, built by `create_dns_manager(provider)`: `CloudflareDnsManager`, or `NoopDnsManager` for HTTP-01 TLS or manual DNS

---

### `dooservice-s3`

Async S3 client wrapping `boto3`, used by the orchestrator for backup storage: uploads, downloads, deletes, presigned URLs and multipart uploads. Servers never hold storage credentials — they upload through URLs the orchestrator signs, so the agent does not install this package.

---

### `dooservice-transport`

NATS JetStream transport shared by the agent, the orchestrator and the relay.

- `AgentTransport` — consumes the agent's job inbox and query inbox, reports `JobProgress`, `JobCompleted` and `JobFailed`, and publishes `AgentHeartbeat`
- `OrchestratorTransport` — dispatches `JobSubmit` to an agent through JetStream, sends request-reply `QueryRequest`, and creates the `JOBS` and `RESULTS` streams with their limits
- `subjects` — every subject name, in one place
- `credentials` — NATS credentials files; a connection proves possession of the seed
- `releases` — the signed release manifest the agent updates itself from

---

### `dooservice-protocol`

The arguments of every job (`JobKind`, `*Args` structs) and the console control and event messages exchanged between the orchestrator and the agent.

---

## Who uses what

Direct imports; the agent also gets `dooservice-dns` through the SDK.

| Package | Orchestrator | Agent | Relay |
|---|:-:|:-:|:-:|
| `dooservice-sdk` | | ✓ | |
| `dooservice-models` | ✓ | ✓ | ✓ |
| `dooservice-db-agent` | | ✓ | |
| `dooservice-docker` | | ✓ | |
| `dooservice-git` | ✓ | ✓ | |
| `dooservice-dns` | ✓ | ✓ | |
| `dooservice-s3` | ✓ | | |
| `dooservice-transport` | ✓ | ✓ | ✓ |
| `dooservice-protocol` | ✓ | ✓ | |

---

## Consuming this repo

Packages are referenced via git tag in `pyproject.toml`:

```toml
[tool.uv.sources]
dooservice-sdk = { git = "https://github.com/dooservice/core", subdirectory = "packages/dooservice-sdk", tag = "2.9.0" }
```

Every package shares the same tag. When updating, change the tag in all `[tool.uv.sources]` entries and run `uv lock`.

For local development, replace the git reference with a path:

```toml
dooservice-sdk = { path = "../dooservice-core/packages/dooservice-sdk", editable = true }
```

---

## Checks

```bash
make check                 # ruff check, basedpyright and pytest — what a release runs
uv run pytest -m docker    # the tests that start real containers
```

Formatting is not enforced: the code aligns assignments and fields by hand, which `ruff format` would undo.

---

## Versioning

All packages are versioned together under a single `X.Y.Z` tag (`make bump-patch`, `make bump-minor`, `make bump-major`). A tag on this repo is the version the agent, the orchestrator and the relay pin.

---

## License

Copyright (C) 2024-2026 Dooservice.

Licensed under the [GNU Affero General Public License v3.0 or later](LICENSE)
(`AGPL-3.0-or-later`). You may use, study, change and share it. If you run a changed
version as a service that others reach over a network, you must offer them its source
under the same license.
