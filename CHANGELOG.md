# Changelog

All notable changes to the dooservice core packages are documented here.
All packages are versioned together under a single `X.Y.Z` tag.

## [Unreleased]

### Removed

- `LeftoverKind.HOSTNAME`: only the relay's names were ever collected that way.

## [3.61.0] — 2026-12-09

### Removed

- **The tunnel to a relay.** No server ever opened one. Gone from the protocol: the
  `tunnel.*` and `relay.identity` jobs, `TunnelConnectArgs` and the `relay` capability;
  from the SDK: `sdk.tunnel` and the `tunnel.key`, `tunnel.connect`, `tunnel.disconnect`
  and `query.tunnel` handlers.

## [3.60.1] — 2026-12-09

### Fixed
- A server belongs to a manifest's `fleet` by its orchestrator's host, whatever scheme, port or path its address was written with.

## [3.60.0] — 2026-12-09

### Security
- **The first rings of a platform are for Dooservice's own servers.** A release manifest names its `fleet`, the orchestrator its `canary` and `early` rings belong to. A server installed on its own, answering to another orchestrator, is in neither ring whatever its name, and takes a platform only once it reaches everybody. Manifests without `fleet` behave as before.

## [3.59.0] — 2026-12-02

### Security
- **A new database never gets `admin` as its administrator's password.** An environment created without one, through the API, the MCP or a development environment left blank in the panel, had `admin`/`admin` on a public domain. It now gets a random password; the panel's «Conectar» signs in as the administrator, and from there the person sets their own. A database rebuilt from scratch gets one too.

### Changed
- dnspython 2.9.2, which fixes excessive memory and CPU use on crafted answers.

## [3.58.0] — 2026-11-23

### Fixed
- **A backup before an image renewal or a rebuild is no longer a manual one.** They took the three places of the manual backups and pushed out the ones people had made.
- **A role with permissions in another database no longer stops a project's removal.** It left the project deleted on the orchestrator and its environments still on the server. Those permissions are let go first; anything the role owns elsewhere still stops the removal.

## [3.57.0] — 2026-11-23

### Security
- **Each environment on a network of its own.** On the shared network every Odoo could open a connection to every other, past the proxy, and to PostgreSQL itself. An Odoo now shares a network only with the pooler and the proxy. The networks use addresses of their own, from the first range that overlaps nothing on the machine, since Docker's ranges run out at about thirty. Existing containers move in the next maintenance window.

### Changed
- A renewal that does not come up goes back to the image and the network it had, and the rest of the server's environments wait for the next round.

## [3.56.0] — 2026-11-22

### Security
- **Traefik no longer holds Docker's socket.** It faces the internet, so a flaw in it was root on the server. `dooservice-docker-api`, a new shared container on an internal network only Traefik joins, answers the reads routing needs and refuses every write. Traefik moves onto it in the maintenance window; the move checks that Traefik can read Docker through it and puts the previous container back when it cannot.

## [3.55.0] — 2026-11-22

### Security
- **A console sees only the repositories its project can read.** Every console mounted all of gitd's pools, so it could read other projects' private repositories on the same server. It now gets its own repository, those its project holds a key for, and the ones its `.gitmodules` names only when GitHub serves them without credentials.

## [3.54.0] — 2026-11-22

### Added
- `DockerClient.root_dir`: where Docker keeps images and volumes, which may be a disk of its own.

### Fixed
- **A backup or a query cannot fill the disk under every instance.** A backup checks first that it fits, from the size of the last good one plus 2 GB left free, and fails with the reason otherwise. A restore test checks before it unpacks. Each environment's role may hold at most 16 GB of temporary files, set per role so nothing restarts.

## [3.53.0] — 2026-11-22

### Security
- **Odoo runs confined:** no Linux capabilities, no gaining privileges through a setuid program, and a ceiling of 2048 processes. A container made without this is renewed in the next maintenance window, with a backup first when it is production.
- **A database opens only to its own role.** PostgreSQL lets every role connect to every database by default. New and restored databases are closed as they are made; `DatabaseIsolation` closes the existing ones when the agent starts. Roles granted by name, as a console's read role, keep their access.

## [3.52.1] — 2026-11-22

### Fixed
- **A grant to a role that is not there no longer fails a restore or its test.** Dumps carry grants to a retired role. The sealed restore test of 3.52.0 has none of the server's roles and reported good backups as failed, and a real restore could have stopped on them. Restores skip a dump's grants; the restored objects belong to the environment's role.

## [3.52.0] — 2026-11-23

### Security
- **`odoo.conf` cannot be used to reach the host.** The agent no longer follows links when it reads or replaces it, its staged file has an unguessable name, and Odoo mounts the folder read only. A container that can still write there is renewed in the next maintenance window, with a backup first when it is production.
- **A restore test runs in its own PostgreSQL**, in a container with no network and no credentials. It used to load the backup into the server's PostgreSQL as superuser, and a backup can be uploaded.
- **`odoo.conf` says which environment it is**, so Connect opens only a link signed for it.

### Fixed
- **A restore replaces the data only once it is whole.** The dump loads beside the real database and the files beside the real filestore; both take the real names at the end. A restore that fails leaves the environment as it was. Odoo zips no longer go through `odoo db load --force`, which dropped everything first, and their SQL cannot run commands in the container.
- **Backups holding pgvector restore.** The extension is created by the superuser, from a fixed list, before the load.

### Operator notes
- A restore connects directly to PostgreSQL, because the pooler only knows the environment's own database.

## [3.51.2] — 2026-11-18

### Fixed
- **Odoo with workers no longer recycles every worker as it starts.** 3.50.0 wrote `limit_memory_soft` at 640 MB and `limit_memory_hard` at 1.25 GB, but Odoo compares them with a process's virtual memory, far above what it holds: an Odoo of some 250 modules is near 1 GB virtual just started, so its workers left as soon as they were born and it never answered. `odoo.conf` carries Odoo's own defaults again, 2048 MB and 2560 MB; the container's memory is still sized from what each process holds.

## [3.51.1] — 2026-11-13

### Fixed
- **An instance that failed stays failing until it answers well again.** Restarting it, which the agent does when it stops answering, cleared its failures, so for three minutes after each restart it reported as well and its alert closed with a "recovered" mail. Now it is cleared only by three minutes of good answers; while Odoo starts, it stays as it was.

## [3.51.0] — 2026-11-13

### Added
- **The slow statements of a database** (performance plan, phases 1 and 3): `query.db_health` also reports `slow_statements`, the twenty statements of that database that took the most time according to `pg_stat_statements`, with their calls, mean time and rows, and `scanned_tables`, the large tables read whole more often than through an index. Both are empty, with `statements_error`, until PostgreSQL runs with the extension.

## [3.50.1] — 2026-11-13

### Fixed
- `max_connections` is never below 600, whatever a server's own configuration says: servers set up from the agent's old template say 300, and the pools of 3.50.0 add up to more on a full server.

## [3.50.0] — 2026-11-13

### Added
- **Requests per instance** (performance plan, phase 1): Traefik writes its access log as JSON to its own log, and `RequestLog` reads it on every heartbeat. `EnvironmentUsage` gains `requests`, `server_errors` (5xx) and `p95_ms` over the last hour, counted in buckets per instance; websockets and long polls are counted but not timed.
- **An instance that stops answering is restarted** (phase 2): a production Odoo failing for three minutes, or a container Docker left stopped while it should run, is restarted by the agent, waiting 5, 10 and 20 minutes between tries and giving up after three in an hour. `EnvironmentUsage.revived` counts them.
- **pgdog is asked for a query** (phase 3): its own healthcheck only opens its port, so `UsageCollector.infrastructure` reports `unreachable` when a query through it, as an instance's own user, does not reach PostgreSQL.
- **Production deployments go back by themselves** (phase 4): after the restart, production must answer its login page within five minutes; otherwise it returns to the commit it ran and the job fails with `deploy_rolled_back`. Modules are never updated by a deployment. Development is left on the new commit.
- `ContainerSpec.cpus`, `shm_size`, `oom_score_adj`, `log_options` and `udp_ports`; `DockerClient.logs_since`.

### Changed
- **Odoo recycles its own workers before the kernel kills them** (phase 2): `limit_memory_soft` 640 MB and `limit_memory_hard` 1280 MB per process, `limit_request` 8192. The container holds every worker and the cron at the soft size, one at the hard size, and 512 MB for the master and the websocket process: 2432 MB with one worker, 3072 MB with two, 4352 MB with four. A CPU ceiling of two cores a worker, never above the server's. Every container's log rotates at 50 MB, three files.
- **Connections add up** (phase 3): with workers, each Odoo process takes at most 4 connections and its pool is `(workers + 1) × 4 + 6 + 2`, so an instance cannot fill its own pool; `max_connections` defaults to 600. Pools are sized again when the agent starts.
- **PostgreSQL sized from the machine** (phase 3): `PostgresSizing` works out `shared_buffers` (a quarter of the RAM, up to 16 GB), `effective_cache_size`, `maintenance_work_mem` and `work_mem`; `PostgresSettings` no longer has them, so the code, the template and the installer cannot disagree. `pg_stat_statements` is loaded, statements over a second, lock waits and long vacuums are logged, `/dev/shm` is 1 GB and the kernel kills an Odoo before PostgreSQL.
- **Shared containers carry a fingerprint of what they are made with**, so a change of settings replaces PostgreSQL, pgdog or Traefik in the server's maintenance window. pgdog's `[general]` is written every time it starts.
- **The web path** (phases 2 and 5): Traefik waits 660 s for Odoo, above its `limit_time_real`; HTTP/3 on servers with TLS; nothing buffers a response, so reports and exports stream (uploads are bounded by Odoo's own limit); compression offers zstd, brotli and gzip, SVG included; no duplicate `X-Forwarded-Proto`. One-shot containers (dumps, restores) get a quarter of an instance's CPU weight.

## [3.49.0] — 2026-11-13

### Added
- **What each environment's container is doing**, on every heartbeat: `EnvironmentUsage` gains `container_status`, `health`, `restart_count`, `oom_killed`, `memory_bytes`, `memory_limit_bytes` and `cpu_percent`. A crash loop, a kill for memory or a stopped container can now be seen; before, only an Odoo answering errors could.
- `DockerClient.vitals_of` and `ContainerVitals`: a container's state, health, restart count, last OOM kill and memory limit, from one inspect.
- `dooservice_sdk.usage.load.LoadMeter`: memory and CPU of a container read from its cgroup v2 counters, which costs nothing, unlike `docker stats`. Memory leaves out the file cache, as `docker stats` does.
- `AgentHeartbeat.infrastructure` and `UsageCollector.infrastructure`: Postgres, pgdog and Traefik with their health, on every heartbeat.

### Changed
- `OdooAnswers.failing` takes the container's health as read for the usage, instead of asking Docker again.

### Fixed
- The usage of an environment whose database is gone is zero, not an error logged every half minute.

## [3.48.0] — 2026-11-10

### Added
- **AI agents' workspaces** (`workspace.open`, `.files`, `.read`, `.write`, `.diff`, `.publish`, `.remove`, with `WorkspaceArgs` and `WorkspaceReply`; capability `workspaces/1`). gitd makes a workspace of a development environment's repository apart from it, under `projects/<project>/workspaces/<id>`, on a branch of its own `dooservice/agent-<id>` made at the environment's branch (gitd 0.15's `new_branch`).
- `dooservice_sdk.workspaces`: `WorkspaceFiles` reads and writes only inside the workspace, never through `..`, `.git`, a symbolic link or into a submodule, files up to 256 KiB; `WorkspaceCommit` commits everything with git on the host, hooks off and no configuration but the repository's, the person as author and Dooservice as committer; `AgentWorkspaces.publish` checks the pull request's rules, commits, and publishes the branch with a pull request into the environment's branch, as a console's publish does.
- `Git.open_workspace`, `workspace_diff`, `publish_workspace`, `remove_workspace`; `Layout.workspace_dir`; gitd's `DiffRequest`, `DiffResponse` and `PrepareRequest.new_branch`.
- Failure codes `workspace_not_found`, `workspace_path_refused`, `workspace_file_too_large`, `workspace_nothing_to_publish`, with their texts.

## [3.47.0] — 2026-11-09

### Added
- **`query.odoo`**: one ORM operation in a running environment's Odoo, for AI agents reaching Dooservice through MCP. `OdooQueryArgs` names the operation (`OdooOperation`: `models`, `fields`, `search_read`, `call`) and its values; `OdooReply` carries the answer. The agent announces `AgentCapability.ODOO_QUERY` (`odoo/query`).
- `dooservice_sdk.odoo`: `OdooShell` runs `odoo shell` in the environment's own container as the admin user, with one fixed program per operation and the request in an environment variable, so nothing asked becomes Python source. Every operation but a committed `call` is rolled back; a `call` on production is refused before Odoo starts. One shell at a time per environment, cut off after three minutes, at most 500 records and 900 KB per answer.
- Failure codes `odoo_query_failed`, `odoo_answer_too_large` and `production_read_only`, with their texts in dooservice/locales.

## [3.46.0] — 2026-11-01

### Added
- **One vocabulary of states** in `dooservice_protocol.vocabulary`: `EnvironmentMode`, `EnvironmentState`, `LifecycleState`, `BackupState`, `BackupType`, `BackupSource`, `StorageType`, `DeploymentState`, `DomainState`, `JobState` and `JobResult` (the last token of a result's subject, with the `JobState` it moves a job to). Every value is the string already on the wire.
- **Typed replies** in `dooservice_protocol.replies` for what the orchestrator relays: `EnvironmentsReply`, `BackupsReply`, `DeploymentsReply`, `LogsReply`, `DomainSetReply`, `DomainRemoveReply`, `DomainVerifyReply`. They ignore unknown fields and default missing ones, so replies of every agent in the fleet decode into them.

### Changed
- `dooservice_models` takes its enums from the protocol and depends on `dooservice-protocol`; `RuntimeState`, `BackupStatus`, `DeploymentStatus` and `CustomDomainStatus` stay as aliases of `EnvironmentState`, `BackupState`, `DeploymentState` and `DomainState` for code not yet moved.
- The SDK's `query.environments`, `query.backups`, `query.deployments`, `env.logs` and `domain.*` handlers answer with those replies. The fields the orchestrator reads are unchanged; the environment listing no longer carries the database and admin passwords or the container id, and a deployment no longer carries its configuration snapshot. `BackupListing.entries` is now `BackupListing.reply`.
- `Subjects` builds result subjects from `JobResult`.

## [3.45.0] — 2026-11-01

### Added
- **Failures the panel can word**: `dooservice_protocol.FailureCode` is the catalog of what a server reports a failed job or query with, `Failure` carries `code`, `params` and the English `detail`, and `ReportedError` is the base of an error that names its code. Every code has its text in dooservice/locales (`en/panel/errors.json`), and a test keeps it so.
- `JobFailed` and `QueryResponse` carry `code` and `params` beside `error`, and `AgentError` exposes them. Both default to empty, so an orchestrator reading an older agent, and an older orchestrator reading a new one, keep working with `error` alone.
- The SDK's own errors set their code and the values their sentence needs (`not_enough_disk` with `free_gb` and `needed_gb`, `console_limit_reached` with `limit`, …); git, model and Docker errors are named from one table (`jobs/constants.py`); an error nobody named travels with its detail only.
- `repo.branches` answers `failure_code` beside `detail` when the repository cannot be read: `repository_needs_access`, `repository_access_refused`, `repository_not_found` or `git_failed`.

### Changed
- `AgentTransport.report_failed(job_id, failure)` takes a `Failure`, and `start`/`listen` take `describe`, which turns a refused query's error into one (`Failure.of` by default; the agent passes `JobFailures.of`). The dispatcher and the jobs cut off by a restart report a `Failure`; the latter with `agent_restarted`.
- `dooservice-transport` depends on `dooservice-protocol`.
- dooservice/locales with the texts of every failure code.

## [3.44.0] — 2026-10-31

### Security
- **NATS over TLS**: a `tls://` address is dialled TLS-first and its certificate verified against certifi (`NatsTls`); `nats://` keeps working during the move.
- **An agent's own NATS key**: `UserKey` stays on the machine and `UserPublicKey` travels; `NatsCredentialsSetArgs` carries `jwt` and `nats_url` (`creds` optional), and the SDK builds the `.creds` from its own seed, refusing a JWT for another key. `nats.url` and `nats.seed` live in the agent's `Config`.
- **Signed agent requests**: `RequestSignature` signs method, path, timestamp and the body's SHA-256 (`X-Dooservice-Signed-At`, `X-Dooservice-Signature`, ±300 s); the SDK's backup and filestore client signs every request.
- The job queue consumer is created by name, with the filter in the subject, so the server holds an agent to its own jobs.
- `AgentCapability.NATS_TLS` (`nats/tls`).

## [3.43.1] — 2026-10-31

### Changed
- dooservice/locales with every language complete; the deployment heading of a pull request reads as the panel says it in German (`Deployment`) and Portuguese (`Deploy`).

## [3.43.0] — 2026-10-31

### Changed
- **A pull request's words come from [dooservice/locales](https://github.com/dooservice/locales)**, a submodule of `dooservice-sdk` at `dooservice_sdk/locales`: `<code>/pull-request.json` for every language its `languages.json` lists. The TOML files of 3.42.0 are gone; adding a language is done there, not here.
- The wheel carries the locales without their tooling; ruff and basedpyright skip the submodule. CI checks out submodules.

## [3.42.0] — 2026-10-31

### Changed
- **A pull request's description is in the language of whoever publishes it**, from one catalog file per language in `dooservice_sdk/code/locales/` (`en`, `es`, `pt`, `fr`, `it`, `de`). English is the reference and fills any text a language lacks; a new language is a new file. The sections are fixed keys (`summary`, `why`, `changes`, `how_to_test`, `deployment`, `risks`, `references`) that each file names. The title, the code and the commits stay in English. This replaces 3.41.0's English-only descriptions.
- A signature written by hand is refused in any of the catalog's languages.

### Added
- `DOOSERVICE_PULL_TEMPLATE` in the console: the description's headings in the person's language, in order.
- `PullCatalog`. `PullRules(language)`, `PullTexts(language, environment)` and `PublishInput.language` are back.

## [3.41.0] — 2026-10-31

### Changed
- **Pull requests from a console are always in English**, whatever the user's language: the sections are `Summary`, `Why`, `Changes`, `How to test`, `Deployment`, `Risks` and `References`, and the platform's lines (requested by, tests, environment, signature) are in English too. A description headed in another language is refused with the English template. `PullRules()` and `PullTexts(environment)` no longer take a language, and `PublishInput.language` is gone.

## [3.40.0] — 2026-10-31

### Changed
- **gitd opens every pull request of a publication** (requires gitd 0.11.0): the project's, toward the branch the environment follows, and one for each submodule that changed, toward the branch `.gitmodules` names for it (before, always the default branch). They link to each other and say the submodules are merged first, with a merge commit. The custom GitHub client (`code/pulls.py`) is removed.
- **One branch per console session** (`dooservice/<environment>-<session>`): publishing again advances it, without forcing, and updates the same pull requests instead of opening new ones. It is also how a pull request GitHub did not open is retried: the publication says which ones went out and which did not (`PublishResult`, `PublishIncompleteError`).
- **Title and description are required** and always follow the rules: CLN, LINT, REL and MERGE are also accepted; a trailing period in the title and a hand-written signature are refused.
- The description carries "Requested by <person>", the tests run with `dooservice test` in the session, and the option to open as a draft (`draft`).
- The console receives `DOOSERVICE_IDLE_SECONDS` and `DOOSERVICE_MAX_SECONDS` so its welcome states its limits.

### Added
- Console event `published` (`ConsoleEventType.PUBLISHED`, `PublishedPullRequest`): the orchestrator lists the published pull requests on the environment.

### Removed
- The `code.publish` job (`CodePublishArgs`), which nothing sent: publishing happens from the console.

## [3.39.0] — 2026-10-28

### Security
- **The Odoo master password is no longer `admin`.** Without `admin_passwd`, Odoo accepts `admin`, the first thing any scanner tries. Every `odoo.conf` now carries the `pbkdf2-sha512` hash of a random secret that is discarded (`MasterPassword.sealed`): nobody knows it, it is not in plain text, and it is not needed, because the database manager stays off (`list_db = False`). It is kept on every rewrite (`KEPT_OPTIONS`). Development picks it up when the agent starts; production on its next deployment or image renewal.

## [3.38.0] — 2026-10-27

### Fixed
- **Deleting a project or an environment no longer stops halfway.** Before touching the database, Postgres and pgdog are started if they were stopped; the environment is marked as deleted at the start, so no backup picks it up even if something fails; and every step (container, volume, pgdog, database and roles, record, files, project) is attempted even if the previous one failed. If any fails, the job ends in error naming which ones (`RemovalIncompleteError`). Before, an `exec` against a stopped pgdog or Postgres (409) cut the deletion short and the server kept backing up every night a project that no longer existed.
- `PgDogConfig.reload` only signals a running pgdog (`DockerClient.container_running`); a stopped one reads its configuration when it starts.
- The heartbeat reports the last **finished** backup (`BackupRepository.get_latest_finished`, instead of `get_latest`): a backup in progress no longer counts as failed.

### Removed
- The console AI mode (`ConsoleAiMode`, `ConsoleOpenArgs.ai_mode`, `DOOSERVICE_AI_MODE_CHOSEN`): there is a single session, with the repository mounted writable when the project has one. An older orchestrator that still sends `ai_mode` breaks nothing: the field is ignored.

## [3.37.0] — 2026-10-18

### Added
- **Backups as a dump + file list** (`dooservice_sdk.backup.incremental`). A backup that leaves the server is a `.tar` with `base.dump` (`pg_dump -Fc --compress=zstd:3` from the `dooservice-postgres:16` image) and `manifest.json`, the list of filestore files present that night. Each filestore file goes to the bucket only once, at `<org>/<project>/<environment>/filestore/<ab>/<fingerprint>`; each night only the new ones are uploaded. For an 8.2 GB filestore: from 7.4 GB per night to about 100 MB.
- **Restoring leaves the filestore exactly as it was that night**: files the backup names are kept, missing ones are downloaded and later ones are removed. The database is loaded with `pg_restore -j` (up to 4 connections, never more than the environment's workers). Restoring into the same environment no longer changes the database uuid; a clone does get a new one.
- **Cloning without a zip**, from a backup or from the environment as it is: the dump is restored into the new database and the filestore is copied volume to volume. If the direct copy fails, it is retried with the usual zip.
- **"Download" builds the Odoo zip on demand** (job `backup.export`, capability `backup/export`): `dump.sql` and that backup's files, uploaded next to it; the orchestrator deletes it after a day.
- **The vault still receives the full zip** of the week's first nightly backup (`VaultCopy`): it expires by age and cannot share files.
- **Cleanup of unused files**: after retention, files no kept backup uses are deleted from the bucket, with a 48 h margin. An agent that lost its record rebuilds it from the bucket before uploading.
- **Deleted environments**: one month after their last backup, their backups and their `filestore/` folder are deleted (`LeftoverBackups`, in the hourly round).
- Each backup step is timed (`Backup.steps`) and goes in the job result and the log.
- Agent migration `0003_filestore_blobs`: which files each destination of each environment holds.

### Changed
- Upload parts go 4 at a time in parallel; the first one that fails for good cancels the rest.
- The Sunday restore test also reads the new format (`pg_restore` into a separate database).
- The usual zip is still made when the backup does not leave the server, when the destination seals what it receives (`seal_key`), or when something in the new format fails.

## [3.36.1] — 2026-10-18

### Added
- **Rules when publishing from the console** (`PublishingRules`, gitd ≥ 0.8). Before each `Publish`, the agent sets in gitd: gitd's `recommended` preset (protects workflows, `CODEOWNERS` and `.gitmodules`; keeps the tests), plus `.github/**` protected, `**/migrations/**` kept (can be changed, not deleted), at most 50 files and branches starting with `dooservice/`; and for `https://github.com/OCA/` and `https://github.com/odoo/`, no changes at all. gitd checks each commit in its pool and refuses with `POLICY_REFUSED` before pushing anything; the console shows the reason. They are set on every publication, so they ship with the agent.

## [3.36.0] — 2026-10-17

### Added
- **The agent checks that every production Odoo responds.** The container healthcheck requests `/web/health`, which stays green even when Odoo cannot open its database or load its modules. Now, on every heartbeat (every 30 s), the agent requests `/web/login` inside the container of each running production. Six consecutive failures (5xx or no response), or the container marked `unhealthy`, for three minutes, are reported as `failing` in the environment's usage. A restart or a deployment does not count: while the container starts, nothing is asked. A check that cannot run does not count as a failure.
- **Status page for the 500 in production too.** The Traefik file defines a second error middleware, `dooservice-status-failed`, for the 500. Only production routers name it, and only if the file exists, because naming a missing one would turn the router off. Development still shows Odoo's error page with its traceback. It applies when the container is recreated (deployment or new image).

## [3.35.1] — 2026-10-17

### Fixed
- **The collector no longer deletes folders that are not environments.** The 16 Oct round deleted `deploy_key` and `submodule_keys` in every project (every deployment failed with "could not read Username") and folders people kept next to the project. Now it only removes a folder shaped like an environment (with `config/odoo.conf`) that belongs to nobody; never the project folder or anything else inside it. Console history is only deleted if its name is the UUID of an environment that no longer exists.
- **Databases and roles, only with our exact suffix.** `db_`, `usr_`, `ro_` and `verify_` are deleted only if what follows is the 8 hex characters the platform adds; `db_clientes` or `usr_contable` stay.

## [3.35.0] — 2026-10-17

### Removed
- **The business layer leaves the platform.** Removed: `dooservice_sdk.business` and `dooservice_protocol.business`, the fourteen `business.*` jobs with their handlers, the `business/1` capability, the Odoo bridge (`dooservice_sdk.bridge`) that only it used, the read mount in the development console (`/opt/dooservice/business`), the notice to the layer after each deployment, and `PlatformModules`, which kept the `dooservice_brain` module up to date.
- `odoo.conf` no longer keeps `dooservice_assistant_key` and `dooservice_assistant_url`: they disappear on the next rewrite of the file.

### Added
- **`RetiredBusinessLayer`**: when an environment takes a new image, `dooservice_brain` is uninstalled if installed (with `odoo shell` and Odoo's uninstall button) and Odoo is restarted; the `dooservice_brain_reader` role's grants are removed, and the role once none remain; the `<base>_test` test copy and the `business` and `brain` folders next to the project are deleted. Whatever is already gone is skipped, so repeating it changes nothing.

## [3.34.2] — 2026-10-16

### Fixed
- **Model replies are fitted to the requested shape before being read** (`LenientShape`, driven by each struct's definition). A string where a list goes becomes a one-item list, a list where a string goes is joined with commas, a number where a string goes becomes a string, a `null` leaves the default value, and a missing required string is left empty. Before, "Propose processes" failed with `Expected array, got str` in `steps[0].uses_config`. Whatever cannot be fitted still fails with the exact location.

## [3.34.1] — 2026-10-16

### Fixed
- **What the platform decides no longer makes a model reply fail.** If the model writes the version ("1.0"), the state, the code, `is_core`, a case's `last_run` or a rule's `since` into a form, it is dropped before the reply is read (`PlatformOwned`). Before, "Propose processes" failed with `Expected int, got str` in `identity.version`.

## [3.34.0] — 2026-10-16

### Added
- **Business layer** (`dooservice_protocol.business`, `dooservice_sdk.business`, capability
  `business/1`): replaces the brain and the assistant. The protocol fixes the closed sets
  (areas, configuration and document types, ticket and change states, agent roles), the
  11-section process form (`ProcessFormData`), the case and configuration steps
  (`CaseStep`, `ConfigStep` with its inverse), the context of a ticket, and the arguments
  and results of each `business.*` job.
  - `business.read`: reads production without AI and returns it by area: usage as counted
    bullets and configuration with type, name, value, origin (module, Studio or by hand)
    and how many records point to it; separately, what was done outside a module.
  - `business.propose`, `business.cases`: the Cartographer drafts the forms from the read,
    marks as core the ones that add up to 80 % of the activity, drops a form whose
    documents nobody uses, and proposes cases the bridge can rehearse.
  - `business.classify`, `business.understand`, `business.answer`: Reception classifies and
    returns what it understood; Support answers only from the reviewed form, reads the
    record's shape through the bridge in read mode (states, links and flags, never values),
    and does not resolve a query without a step to cite.
  - `business.plan`: the Functional agent writes the steps with their inverse and checks
    every name in production before returning them: an exact match or the step stays
    blocked with its reason.
  - `business.run`: `<db>_test` test copy made inside Postgres and neutralized (no mail, no
    jobs, no payment gateways), reused for up to 6 h; applies the plan on the copy and
    rehearses the cases in test mode, each one undone, with the cause of each failure:
    interpretation, result or error.
  - `business.apply`, `business.undo`: checks that production is still as in the rehearsal,
    makes a backup of the database through the backup service, applies through the bridge
    in apply mode, verifies step by step and rereads production; nothing is applied if
    production changed, if a step is blocked, or without the prior backup. Undo applies
    the inverses.
  - `business.configure`: the assistant key into odoo.conf, with a restart now or marked
    for the window, where the nightly round restarts it before reading.
  - An AI reply that is not the requested JSON is asked for once more and then is a clear
    error.
- `business.interview`, `business.template`, `business.compare`: the guided interview, the
  template with placeholders instead of proper names, and the comparison of a template
  with a new customer's read.

### Changed
- The read role keeps its name `dooservice_brain_reader` and the Odoo module its technical
  name `dooservice_brain`, so they are not created again on every server.
- The development console mounts the project read at `/opt/dooservice/business`
  (`DOOSERVICE_BUSINESS`) instead of `/opt/dooservice/brain`.

### Removed
- `dooservice_sdk.brain`, `dooservice_sdk.assistant`, `dooservice_protocol.brain`, the
  `brain.*` and `assistant.configure` jobs, and the `brain/ask`, `assistant/config`,
  `brain/build` and `brain/automate` capabilities. With them go the processes drafted as
  text, the memory, the proposals, the answer cards and the module builder.

## [3.33.1] — 2026-10-16

### Changed
- The collector runs its pass once a day, inside the server's maintenance window, with
  certificates included. "Clean now" still works at any time, but outside the window it
  does not touch certificates.

## [3.33.0] — 2026-10-16

### Added
- **Collector** (`dooservice_sdk.collector`, job `collector.run`, capability
  `collector/1`): each server removes what no longer belongs to any environment.
  - What it cleans:
    - `odoo_<id>` containers and their volumes;
    - console bridges of closed sessions;
    - `db_` databases, `usr_`/`ro_` roles and their pgdog entries;
    - `verify_` databases left half-done;
    - project and environment folders, and console history;
    - leftover images (the usual inventory);
    - deployment rows of deleted environments;
    - `acme.json` certificates for names without an environment.
  - Both sources decide: what the orchestrator still has (`CollectorWanted`) and what
    `agent.db` keeps. Only what neither knows goes.
  - Safeguards:
    - minimum age of one hour;
    - never with another job running;
    - it stops if it would remove more than half of the server's environments.
  - Pace: full pass every 6 h, or on request. Certificates, once a day in the window:
    Traefik stops for a second, and only if there is something to remove.
  - Replies with `CollectorReport` listing everything removed.
- `PlatformModules`: when an environment takes its new image, `dooservice_brain` (and any
  platform modules to come) is updated if the image brings another version, and Odoo is
  restarted. Before, a module with new fields left the chat blank until it was updated
  by hand.

### Fixed
- Deleting a project also removes the scheduled backups of its environments.

## [3.32.1] — 2026-10-16

### Fixed
- **A whole server answered 404.** When replacing the proxy, Docker created `certs/` as
  root; the agent could not write `status.yml` and Traefik started anyway with the
  `dooservice-status@file` middleware on the entrypoint, which turns off all its routers.
  Now the directory and the file are prepared before replacing the proxy
  (`InfrastructureUpdate.spec_of`), a write failure is logged and not propagated
  (`StatusRouting.write`), and the proxy only carries the middleware when the file exists.
  Its settings label says so (`status-pages` / `no-status-pages`), so a proxy that carries
  it without the file is replaced by one without it in the server's window.

## [3.32.0] — 2026-10-15

### Added
- **Answer cards** (`dooservice_sdk.brain.AnswerCards`): besides the text, the
  assistant can propose options (`choice`, `multi`), a value to ask for (`field`), a
  request draft (`draft`), the diagram of a reviewed process (`flow`), a chart
  (`chart`) and a short table (`table`). Only what is in the catalog is kept, trimmed
  (`CARDS_MAX`, options 2–6, table 8×4); the diagram is rebuilt from the reviewed process,
  not from what the model wrote.
- A chart names only a model the brain knows (`ChartableModels`) and one field to group
  by: the figures are counted by the customer's Odoo with the person's access.
- `AnswerCardKind`, `ChartKind`, `FieldKind` in `dooservice_protocol`; `MemoryKind.FEEDBACK`
  for the 👍/👎 ratings of answers, which go into the project memory.

### Changed
- `AskPrompt` explains the cards contract to the model and `Answering` returns them in
  `cards`; a draft only goes when the answer proposes a request.

## [3.31.1] — 2026-10-15

### Fixed
- Scheduled actions and automations are read with the modules that bring them
  (`CustomQueries.crons`, `CustomQueries.automations`): before, they all looked hand-made
  in Odoo, including Odoo's own and the assistant's.
- "Made in Odoo" is only what no module brought (`FactsDiff.hand_made`): what an Odoo or
  platform module brings is no longer recorded as created by hand.

## [3.31.0] — 2026-10-15

### Added
- `PlatformConvergence.shared_now` and `JobKind.PLATFORM_APPLY_SHARED`: shared containers
  are replaced on request, without waiting for the window; the environments' Odoo images
  still wait. `AgentCapability.APPLY_SHARED` (`platform/apply-shared`).

### Fixed
- `JobQueue`: an agent that starts while NATS still has its queue attached to the previous
  connection waits and asks for it again (every 5 s, up to 3 min) instead of exiting; when
  reinstalling a server it restarted in a loop.
- The Connect key is stored (`connect.key`) and a new environment's `odoo.conf` carries it
  from its first start (`OdooConf.remembered`); before, it waited for the hourly round and
  a restart.

## [3.30.0] — 2026-10-15

### Added
- **Status pages** (`dooservice_sdk.status`): while an Odoo cannot serve, the browser
  sees what is happening instead of Traefik's "Bad Gateway". The agent writes one card per
  address in `<data_dir>/status/<host>.json` (case, step and percentage):
  - `JobStatus`: creating, updating, restoring or starting, with the step and percentage
    of each job while it runs (`JOB_CASES`).
  - `StatusRound`: between jobs, what each environment is —stopped, starting, not
    responding, custom domain being verified—, every 15 s and when each job ends.
  - Maintenance while the platform replaces a shared container, and "updating" while it
    renews an environment's image in the window.
  - `env.delete` with `expired`: the expired temporary copy says so for 7 days.
- `StatusPageService`: the `dooservice-status` container (the platform's `status`
  component), with the cards mounted read-only. `StatusPages` starts it with the agent.
- `StatusRouting`: `status.yml` in the directory Traefik watches, with a catch-all route of
  minimum priority and the 502–504 error middleware on the entrypoint. If the status page
  goes down, Traefik gives its own error again, as before.
- `DockerClient.labels_of`.

### Changed
- Traefik always watches `/certs` (also with ACME) and carries `dooservice.spec`: a shared
  container with another value is replaced in the window as if its image had changed
  (`InfrastructureUpdate.same_settings`).
- `INFRASTRUCTURE_ORDER` starts with `status`.

## [3.29.0] — 2026-10-15

### Added
- **Connect from the panel** (`dooservice_sdk.connect.ConnectConfiguration`): the platform's
  public key (`dooservice_connect_key`) and `server_wide_modules =
  base,web,dooservice_connect` in every environment's `odoo.conf`, kept on every rewrite
  (`KEPT_OPTIONS`). No restart: Odoo reads them when it starts.
- `AgentCapability.CONNECT` (`connect/1`).

## [3.28.1] — 2026-10-15

### Fixed
- The image each environment runs is measured on every heartbeat (`PlatformConvergence.live`,
  `PlatformReport.live`), not only in the platform round: a change through "Apply
  now", a deployment or a rollback shows in the panel on the next heartbeat.
- `env.renew_image` returns `revision`, the image the container ended up with.

## [3.28.0] — 2026-10-15

### Changed
- **Processes describe how the company works, not Odoo.** The AI instructions ask for one
  process per real flow (from sale to collection), with the company's own figures and
  configuration at each step, and never an installed module without use or a step without
  evidence (without delivery orders, statements or assets, they are not mentioned).
- `ProcessEvidence`: a process not backed by any model with records is dropped.
- "Draft again" (`only_changed=False`) describes everything from scratch: drafts that
  no longer come out are removed, and reviewed processes keep their key.

### Added
- **How the Odoo is used, counted** (`UsageQueries`, `UsageFacts`): from business tables
  only `count(*)` grouped by a state, type or configuration-reference column (orders by
  state, plan and team; journal entries by type, journal, document, payment state,
  currency and terms; payments by type, journal and method; purchases, delivery orders,
  tasks, expenses, CRM, POS, manufacturing and helpdesk), in each model's `usage`. Never a
  person, an amount or a date. The exact count corrects the row estimate.
- `FactKind.SETTING`: journals, subscription plans and follow-up levels with their name.
- Tests: `test_brain_counts_only.py` (a business table is only counted) and
  `test_brain_company_processes.py`.

## [3.27.0] — 2026-10-15

### Added
- **The assistant key in odoo.conf** (`assistant.configure`, `AssistantConfiguration`):
  opens the sealed key and writes `dooservice_assistant_key` and `dooservice_assistant_url`
  into production's `odoo.conf`; empty, it removes them. With `apply_now` it restarts
  production; otherwise, the next deployment picks it up. Every odoo.conf rewrite keeps them
  (`OdooConf.kept`), including the refresh at startup.
- **A request built as a module** (`brain.build`, `dooservice_sdk.brain.building`):
  the working copy goes back to the environment's commit; a test database
  with its own role and the environment's modules, without records, is all the AI sees;
  the AI writes `dooservice_request_<n>` with `dooservice-build` in a hardened operator,
  with the key only in the process environment. Checks: module written, no `x_`
  fields, installs and passes its tests in the test database, installs in the environment's
  database (which is restarted for the preview). The records of the new views' models are
  counted and a commit is made as Dooservice, unless the key appears in what was
  written. The test database, its role and its pgdog entry are deleted at the end.
- `/opt/dooservice/addons` goes at the end of every environment's `addons_path`: that is
  where the image brings `dooservice_brain`. Odoo skips the folder if an older image lacks it.
- `DockerClient.run_command` accepts environment variables for that process only.
- **Automate and adopt** in `brain.build`: `view`, `automate` and `adopt` are built;
  `build` fails without calling the model. Each kind carries its instructions
  (`BuildInstructions`). For `automate` and `adopt`, the build fails if the environment
  has outgoing mail enabled, and the scheduled actions and automations the module brings
  are disabled in the environment's database, by their XML ids, before restarting it
  (`ModuleQuiet`).
- **Adopting what was done by hand** (`adopt`, `BrainBuildArgs.facts`): only what the
  last read saw as hand-made counts (`manual` fields, records without a module; automations
  and scheduled actions are checked in the environment's database by their XML ids,
  `__export__` included). The AI receives the full definition of each thing
  (`AdoptedDetails`: the field row with its options, the record row and the action it
  runs), because the session has no brain tools. Adopted fields keep their `x_` name, the
  only allowed case. Before and after installing, the row count and a checksum of each
  adopted value are compared (`AdoptedFingerprint`); if anything changes, there is no
  commit. Only whether they match comes out, never a value.
- **Hand-written code never reaches the AI**: when adopting, the code of hand-made actions
  and automations, domains and computations is replaced by one placeholder per record and
  column (`DOOSERVICE_ADOPTED_CODE_…`). The AI leaves each placeholder in the XML and the
  platform puts the original back in place, escaped with `xml.sax.saxutils`
  (`AdoptedCodeRestore`); if one is missing, ends up outside the XML, or one appears that
  was not given, the build fails without a commit. The copied code is searched for signs of
  secrets (words such as password or token, addresses with user and password, long
  random-looking strings) and they are returned in `BrainBuildResult.secret_hints` by record
  and line, never the value; they do not stop the build.
- **Brain proposals** (`brain.propose`, `brain.proposal`, `BrainProposing`,
  `BrainProposals`): the AI reads the memory (unanswered, requests, hand changes,
  decisions, incidents and notes) and the processes, and proposes reviewing a process,
  building something (`view` or `automate`) or adopting what was done by hand. Each proposal
  cites the memory entries or processes it relies on, or is dropped; one with the same kind
  and title is never repeated. They are stored in `brain/proposals.json`, read with
  `brain.read part=proposals`, and a consultancy takes or dismisses them. With nothing in
  memory, the model is not called.

### Changed
- `OdooConf.read_project_paths`: the project's paths without Odoo's or the platform's,
  to know whether they changed when updating code.

## [3.26.0] — 2026-10-15

### Added
- **The customer asks the brain** (`brain.ask`, `BrainAnswering`): the AI answers only from
  the reviewed processes, without fact ids or records, and cites the steps it relies on;
  a source that does not exist is dropped and an answer without sources does not count as
  found. With nothing reviewed, the model is not called. What it could not answer stays in
  the server memory as `unanswered`, for the consultancy to see.
- **A request is read back before it is sent** (`brain.understand`,
  `RequestUnderstanding`): title, summary, kind (`BrainRequestKind`: `view`, `automate`,
  `build`) and the model it refers to, with how many records it had at the last read.
  A kind that is not one of the three is taken as `build`, and a model this Odoo does not
  have is dropped.
- Protocol: `BrainAskArgs`, `BrainUnderstandArgs`, `BrainTurn`, `BrainTurnRole`,
  `ProcessState`, `MemoryKind.UNANSWERED`, `AgentCapability.BRAIN_ASK` (`brain/ask`),
  `QUESTION_MAX_CHARACTERS` and `HISTORY_TURNS_MAX`.

### Changed
- `ReplyJson` and `OpenedAccount` gather what drafts, questions and requests share:
  extracting the JSON from the reply and opening the sealed account in memory.
- A process's states are `ProcessState` instead of loose strings.

## [3.25.1] — 2026-10-14

### Added
- `SealedAiAccount.max_output_tokens`: the most a reply can write, which the
  orchestrator picks per task so no call runs up the bill. The agent uses it with
  Anthropic and with OpenAI-compatible services; with 0, from an older orchestrator, it
  keeps its own ceiling.

## [3.25.0] — 2026-10-15

### Added
- **The project brain** (`dooservice_sdk.brain`). New jobs `brain.facts`,
  `brain.read`, `brain.draft`, `brain.review` and `brain.note` (`dooservice_protocol.brain`).
  - Facts are read from production in a read-only PostgreSQL session and from the
    deployed code (with `ast` and `defusedxml`): modules and their origin, models with data,
    custom and hand-made fields, automations, scheduled actions, actions,
    groups, rules, integrations and what each custom module defines. Never records,
    personal data or secrets: each column is named one by one.
  - They are stored in `{projects_dir}/{proyecto}/brain/` with 14 previous reads, the
    difference from the last one, the processes and the memory.
  - They are read every night in the maintenance window (`BrainNightly`), after each
    production deployment (`git.pull`, `submodule.sync`) and on request.
  - `brain.draft` drafts the processes with the AI account the job carries, with the
    key sealed for the server and opened only in memory; it returns the tokens used.
  - Development consoles mount the brain read-only at `/opt/dooservice/brain`.
- New SDK dependency: `defusedxml`.
- `AgentCapability` (`dooservice_protocol`): the capabilities the agent announces, a single
  list for the agent and the orchestrator, with the same strings as always;
  `OPERATOR_CAPABILITY_PREFIX` for the per-Odoo-version ones.
- `dooservice_protocol.constants`: what the agent and the orchestrator must measure the same
  way, defined once (`NOTE_MAX_CHARACTERS`, `SUSPICIOUS_RATIO`, `JUDGED_FROM_BYTES`,
  `AGENT_RESTARTED`), and `FactKind` for the brain's fact kinds.

### Changed
- **The brain reads production as `dooservice_brain_reader`**, a role without login
  with read permission only on the columns it queries (`READABLE_COLUMNS`). The
  read-only session takes that role before the first query: any other column, a name,
  an amount or a password, is refused by PostgreSQL itself. The grants are renewed before
  each read.
- A module's origin is Odoo, custom or submodule; a submodule carries its repository.
  The rule that singled out OCA by the manifest author is gone.
- **One `constants.py` per package.** Each package's constants live together in its
  `constants.py` instead of at the top of each file; the ones with the same name and
  different values are renamed (`REMOUNT_COLOURS`, `IMAGE_COLOURS`…).

### Removed
- `dooservice_sdk.backup.capabilities` and `dooservice_sdk.console.CAPABILITY`: their values
  are `AgentCapability`.

## [3.24.1] — 2026-10-14

### Fixed
- **The restore test no longer depends on the superuser password matching the
  configuration.** The `dooservice_admin` role keeps the password its volume was created
  with, and the test —the only network connection that uses it— logged in with the one
  from the configuration: where they did not match, it failed every Sunday. Before logging
  in, the test sets the role's password to the configured one over the container's local
  socket, where none is asked for. It also covers a server whose configuration did not
  name one and now receives its own (3.23.0).

## [3.24.0] — 2026-10-14

### Changed
- **No standalone functions**: what were module functions live in a small class with
  their name: `Subjects`, `CredentialsFile`, `AuthOptions`, `OdooConf`, `OdooContainer`,
  `ModuleScan`, `SafePaths`, `BridgeRuntime`, `NoProgress`, `ContainerPayload`, `Frames`,
  `GitdRefusal`, `PendingSubmodules`, `CnameResolver`, `DnsManagerFactory` and
  `AgentDatabase`. The methods keep their name (`Subjects.query_inbox_agent`,
  `CredentialsFile.read_jwt`…).
- **No regular expressions**: the rules for the `.git` a console returns
  (`GitConfigRules`), an environment's name, the session id and the console language
  use string methods. Checked against the previous regexes in 200,000 cases.
- Tests that read code or screens with regex use `ast` and an escape-sequence reader;
  tests and docstrings in English.

### Fixed
- **`gitd.history` was always lost** when a console returned its working copy: its
  rule (`full` or `tips`) existed, but the list of kept keys did not include it.

## [3.23.0] — 2026-10-14

### Security
- **The PostgreSQL superuser password no longer has a known default.** If the agent's
  configuration does not name one, the server generates a random one
  (`secrets.token_hex(32)`) the first time it needs it, saves it in
  `{data_dir}/secrets/postgres-superuser` (0600) and always uses that one. Nobody has to
  write it and two servers never share it. The one in the configuration still wins.

### Changed
- **The agent listens through small protocols** (`dooservice_transport.inboxes`,
  `dooservice_sdk.console.bus`): what it uses from NATS, nothing more. `AgentTransport.listen()`
  receives the connection and the stream.
- `CutOffJobs` receives the environment's undo instead of the whole SDK; `PostgresMajor` and
  `ReadRefusal` are classes of their own.
- `DockerClient.run_command` says what happened when a command ends without an exit code
  (`CommandGaveNoResultError`) instead of assuming it.
- Own types for `nkeys` and for what the bridge uses from Odoo (`typings/`).
- **Zero lint, type and format warnings**, without a single `noqa`, `type: ignore`,
  `pyright: ignore` or `cast`; the tests use the real classes with only what is needed
  replaced. `make check` runs lint, format, types and tests; the CI on every push and on the
  release runs exactly that.

### Removed
- `DEFAULT_PG_SUPERUSER_PASSWORD`, ruff exceptions copied from another project and the
  section separators.

## [3.22.2] — 2026-10-13

### Fixed
- **The restore test no longer fails on healthy backups.** The `pg_dump` in the Odoo images
  is version 18 and writes `SET transaction_timeout = 0;`, a setting the platform's
  PostgreSQL 16 does not have: that line gives an error and everything else is restored. The
  test counted that error and marked every backup as failed, even though Odoo's real restore
  goes past it (`psql` without `ON_ERROR_STOP`). Now it does not count it, and any other
  error shows up in the test's detail with its text, up to three.

## [3.22.1] — 2026-10-13

### Fixed
- **A failure that is not about access no longer blames the project key.** `GitdFetch` only
  answers "could not read … with the key at …" (`RepositoryNotReadError`) when gitd says
  access failed (`REASON_AUTH_REQUIRED`, `REASON_AUTH_REFUSED`, `REASON_NOT_FOUND`).
  Any other failure arrives as gitd reported it: the repository and what git said. A
  submodule git could not fetch showed up as if the main repository's key did not work.

## [3.22.0] — 2026-10-13

### Removed
- **`ReleaseManifest.internal_servers`**: it only let the panel show each server's stage,
  and that card no longer exists. `canary` stays: it is what tells a named server that the
  platform has reached it.
- **The `internal` ring** (`Ring.INTERNAL`): no platform uses it since the first ring is
  `canary`. A manifest signed with that ring can no longer be read.

## [3.21.0] — 2026-10-13

### Changed
- **Odoo versions come from the platform.** `PlatformImages.odoo_versions` are the keys of
  `odoo`, newest to oldest, and `latest_odoo` is the newest one Odoo has already released;
  `PlatformImages.preview` lists the ones not released yet, built for testing. A version
  exists as soon as it has an image in the manifest: no other place writes it.
- **No Odoo version is assumed.** `ProjectCreateArgs.odoo_version`,
  `Project.odoo_version` and `Environment.odoo_version` go from `"19.0"` to empty, and
  `ProjectService.build_project` / `create` require it: without it they answer
  `OdooVersionMissingError`. The column in the agent's database does not change: the
  version received is always written.

## [3.20.0] — 2026-10-12

### Changed
- **A production console reads with its own database user**
  (`console/read_role.py`, `console/production_access.py`): the agent creates it when the
  session opens, with a new password, `SELECT` on the environment's tables and nothing else,
  registers it in PgDog, and drops it with everything granted when the session closes.
  Without changes allowed the database refuses any write, whatever tool it comes from;
  `PGOPTIONS` was not enough, because Odoo opens its transactions as read-write explicitly.
- **Allowing changes leaves the environment's credentials, not just the time**
  (`write-credentials` in the control directory, which the container can only read), and
  the agent itself removes them when the time is up, even if nobody tells it.
- Odoo 19 deletes the `base.partially_updated_database` row of `ir_config_parameter` at
  startup: the console user can delete that row and no other, through row-level security on
  that table, which never applies to its owner.

### Added
- `PgDogConfig.add_user` / `remove_user`; `PostgresProvisioning.sql(database=…)`.

## [3.19.0] — 2026-10-12

### Added
- **Production consoles, when the orchestrator asks for them** (`ConsoleOpenArgs.production`,
  `production_ai`): the agent opens a production environment only if the request says it is
  one, the AI tools only if the organization allows them, always without the repository or
  publishing, with every database connection read-only (`PGOPTIONS`) and for at most half an
  hour, ten minutes idle.
- **Allowing changes for a while** (`console.allow_changes`, `ConsoleAllowChangesArgs`):
  the agent writes the end time in the session's control directory (`changes-until`), where
  the console's tools read it.
- **What runs in production is recorded** (`ControlAction.RECORD`,
  `ConsoleEventType.COMMAND`): the console sends it through its control channel and the
  agent publishes it as a session event for the orchestrator to store.

## [3.18.0] — 2026-10-11

### Added
- **Cloning from a backup** (`EnvCloneArgs.backup_id`, `origin`; `backup/cloning.py`): the
  clone takes a full backup of the environment instead of exporting it as it is. The backup
  has to belong to the cloned environment, be completed, be full (a database-only one has no
  attachments) and match its fingerprint; otherwise it is refused before anything is
  created. The downloaded file is deleted once loaded. The agent announces it with
  `clone/from-backup` (`CLONE_CAPABILITY`).

## [3.17.0] — 2026-10-11

### Added
- **A platform says when it was made** (`ReleaseManifest.platform_at`, `made_at()`):
  platforms are now named by their month and number (`2026.10.3`), and the name is no longer
  the date. `made_at()` reads it from `platform_at` or, on older ones, from the name.
  Installed agents ignore the field.

### Changed
- Guard test for the agent's migrations: a required column without `db_default` does not
  pass.

## [3.16.1] — 2026-10-11

### Fixed
- **The weekly restore test logs in as the platform superuser** (`dooservice_admin`). It
  logged in as `postgres`, a role no server has, and the first test on every server failed
  without restoring anything.

## [3.16.0] — 2026-10-10

### Added
- **The backup list says why each one is kept** (`backup/keeping.py`): daily, weekly,
  monthly, manual, pre-deploy, under review or safety minimum, with the same policy that
  decides what is deleted. It also says whether the file is still on the server
  (`backup/listing.py`).
- **Restoring from a chosen origin** (`BackupOrigin`: server, primary or immutable). A
  backup requested from another location is downloaded next to the one the server keeps,
  without replacing it. The agent announces it with `backup/origin`.

### Changed
- `Windows.each()` says what each window keeps; `BackupService.policy()` gathers an
  environment's policy for retention and for the list.

## [3.15.1] — 2026-10-10

### Fixed
- **The agent's `0002` migration no longer stops a server with backups from starting.** The
  `sha256` column was added without a database default, and SQLite does not add a
  `NOT NULL` column that way to a table with rows: agent 1.102.0 did not start and the
  update was rolled back. Now it has `db_default=""`, and the migration test starts from a
  table with a saved backup.

## [3.15.0] — 2026-10-10

### Added
- **New retention** (`backup/retention.py`, `windows.py`, `suspicion.py`). Pre-deploy
  backups expire by time: 24 h in production, 6 h in development and 72 h if the deploy
  failed, at most 3 at a time. Manual ones: 3 in production and 2 in development. A backup
  one tenth or less the size of the previous one of the same type does not take a slot and
  is kept for a week; three in a row at the new size are the norm. Production always keeps
  2 good full backups.
- **SHA-256 fingerprint** of each backup when it is created (agent migration `0002`), sent
  to the orchestrator and checked before restoring.
- **`BackupUpkeep`**: resends for 24 h the backups that did not upload, and frees the local
  copies of backups already stored when less than a third of the disk is left.
- **The latest nightly backup also stays on disk** once stored remotely, if the disk allows
  it; restore uses it without downloading.
- **`PreDeployBackup`**: reuses a backup less than 15 minutes old; in development it does
  not leave the server.
- **Test restore** (`backup.verify`, `BackupVerification`): loads `dump.sql` into a separate
  database directly in PostgreSQL, counts tables and users and drops it.
- **Sealed backups** (`dooservice_transport.sealed_backup`): chunked encryption with one key
  per organization, for streaming upload and download.
- `StorageClient.objects()` to list a bucket.

### Changed
- **A backup is only marked retired once its remote copies were deleted**; otherwise the
  next round tries again. Before, it was marked anyway and the object stayed in the bucket
  with no record.
- **The upload log gives the real error** (`Failure`): the failure type and the provider's
  code and message. Before, a dropped connection showed up blank.
- `latest_only` is removed from retention and from the protocol.

## [3.14.2] — 2026-10-10

### Added
- **Rules for pull requests written in the console** (`code/pull_rules.py`): title
  `[TAG] modulo: resumen` (Odoo tags, lowercase modules, 80 characters at most) and a
  description with `Resumen`, `Motivo`, `Cambios`, `Cómo probar`, `Despliegue`,
  `Riesgos` and `Referencias`, in that order and in the publisher's language (English if it
  is not Spanish). They are checked before anything is pushed; if they are not met,
  `PullRulesError` says what fails and includes the template.

### Changed
- **Every pull request ends with "🤖 Generado con Dooservice"** (or "Generated with
  Dooservice"), in the publisher's language, including each submodule's. The text
  generated from the commits no longer says "with dooservice".

## [3.14.1] — 2026-10-10

### Fixed
- **PostgreSQL updates within its major version again.** The check that the pinned image
  does not change major split the tag at the dot, and dated tags (`16-20261009-3`) have
  none: it compared `16` with `16-20261009-3`, took it for another major and refused,
  without touching the container. `InfrastructureUpdate.major_of` reads `16`, `16.4` and
  `16-20261009-3` as 16.

## [3.14.0] — 2026-10-10

### Added
- **`ReleaseManifest.internal_servers`**: every server in the `internal` and `canary` rings,
  whatever ring the platform is in. `canary` only names the ones already reached, and so the
  panel showed a test server as "Early access" while the platform was still in `internal`.
  Earlier agents ignore the field.

## [3.13.0] — 2026-10-09

### Added
- **`platform.requested.RequestedPlatform`**: the platform someone asked for with "Update
  now", noted by the agent in `update/requested-platform`. Its round counts it as reached
  even if the ring has not reached the server, and only that one: the next goes by rings.
  What interrupts service still waits for the maintenance window.

## [3.12.0] — 2026-10-09

Development environments no longer freeze.

### Fixed
- **`odoo.conf` no longer has `dbfilter`.** With `db_name` and a filter together, Odoo lists
  the server's databases (a connection to `postgres`) on every request without a session:
  bots, `/`, static files and the health check. PgDog gives three of those per environment,
  and an Odoo without workers (the development ones) waited for the fourth with all its
  requests behind it, frozen 15 s each time until its pool filled up. With only `db_name`
  Odoo lists nothing and still serves only that database. The filter came in on September
  17, when its name was fixed (`db_filter`), which Odoo ignored.

### Added
- **`environments.conf_refresh.ConfRefresh`**: when the agent starts, the `odoo.conf` of
  each active environment is rewritten if it differs from the one this version writes.
  Development ones restart right away; production ones take the new file on their next
  deploy or image renewal, never by surprise.

## [3.11.0] — 2026-10-09

Each server's update schedule is set from the panel.

### Added
- **`UpdateSchedule` and `UpdateWindow`** (`dooservice_transport.protocol.update_schedule`):
  time zone, automatic updates, maintenance window (the one that interrupts service:
  PostgreSQL, PgDog, Traefik and recreating the environments with their new image) and agent
  window (its restart, which interrupts nothing; without it, any time with no jobs running).
  By default: the system's zone, automatic, maintenance 02:00–05:00 and no agent window.
- **`AgentSettingsArgs.schedule`**: the schedule the orchestrator sends. The agent saves it
  in `data_dir/update/schedule.json` (`dooservice_sdk.platform.schedule.ScheduleFile`),
  which its platform round and the updater read; a zone the system does not know is
  refused.
- **`UpdateClock`**: the time in the schedule's zone, with daylight saving time and windows
  that cross midnight, and the system's zone.
- `PlatformState.schedule` and `PlatformState.system_timezone` in the heartbeat.
- **`ReleaseManifest.notes`** (`ReleaseNote`): the customer-facing release notes for each
  agent version and each image build (`kind`), with the platform they came with and a list
  of lines per language (`es`, `en`). They are signed with the rest, so nobody can slip text
  into the customers' panel; each manifest keeps the earlier ones and adds its own.
- **`Ring.minimum_hours`** and `RING_MINIMUM_HOURS`: the minimum time a platform spends in
  each ring (2, 24 and 48 hours), which only the agent's workflow knew before; with them the
  orchestrator estimates when it reaches each stage.

## [3.10.1] — 2026-10-09

### Fixed
- The tests for the job journal and the rollback pass type checking. They made the 3.10.0
  release fail, which was left without its GitHub page; the code is the same.

## [3.10.0] — 2026-10-09

A job cut off by an agent restart no longer stays "running" forever or leaves anything half
done on the server.

### Added
- **Job journal** (`dooservice_sdk.jobs.journal.JobJournal`): each job leaves an entry in
  `data_dir/jobs/running` when it starts, notes which environment it is creating and which
  temporary files it leaves, and removes the entry when it finishes. A cancelled job keeps
  its entry.
- **`WorkflowDispatcher.settle_cut_off`**: at startup, every job the previous process left
  unfinished is settled once. If it had already saved its environment it is reported as
  completed; if not, what it was creating is undone and it is reported as failed. The entry
  is only deleted once the report goes out, so with the orchestrator down it is settled on
  the next start.
- `WorkflowDispatcher.running` (the jobs in progress) and `on_change`, which notifies when
  it changes.
- **`AgentHeartbeat.running_jobs`**: the ids of the jobs the agent is running. `None` on
  older agents.
- `JobContext.creating(environment)` and `JobContext.leaving(path)`.

### Changed
- **A failed provisioning or clone is undone entirely**
  (`environments.rollback.EnvironmentRollback`): the container, the `odoo_data_…` volume, the
  PgDog entry, the database and its user, the old case role, the environment folder and the
  clone's temporary copy. Before, the volume, the folder and the copy were left behind. Each
  step is tried even if another fails, and the folder is only deleted if no saved
  environment in the project has the same name.

## [3.9.0] — 2026-10-09

The console opens the AI for what was chosen: code or functional.

### Added
- **`ConsoleOpenArgs.ai_mode`** (`ConsoleAiMode.CODE` | `FUNCTIONAL`, `code` by default): the
  console container receives it as `DOOSERVICE_AI_MODE_CHOSEN`.

### Changed
- **In functional mode the repository is mounted read-only**: the AI does not write code
  even if it tries; telling it not to is not enough.
- The console's end-to-end test uses `ODOO_ADDONS_DIR` (`/mnt/addons`), where the
  repository is mounted, and not `/mnt/extra-addons`.

## [3.8.0] — 2026-10-10

Platform images, consistent end to end: each image has a known state on the server, nothing
is deleted while in use and the heartbeat tells the truth about where each server is. Everything
new in the heartbeat is fields with a default value.

### Added
- **The heartbeat says which revision each thing runs:** `adopted` (the platform everything
  new is created with, before `applied` says the rest has reached it), the revision of each
  shared component and the pinned one (`revision`, `pinned`), each environment's
  (`environment_revisions`) and the one pinned for each Odoo version (`odoo_revisions`).
- **Image inventory** (`dooservice_sdk.platform.inventory`): each platform image on the
  server, pinned, previous, in use or leftover, and `clean` to delete only the leftovers. It
  only looks at the platform's repositories and, among third-party ones, what a platform
  pinned: never another Traefik or the orchestrator's images.
- `DockerClient.remove_unused`, `in_use`, `ids_in_use`, `every_image`, `image_name_of`, `tag_of`.

### Changed
- **Only Odoo and Postgres keep their previous image** for rolling back; old consoles,
  Traefik and PgDog are deleted as soon as nothing uses them.
- **A new environment is refused before it fills the disk**: if its Odoo image is not here
  and less than 5 GB is left, it fails with `NotEnoughDiskError` and says so.
- Console images are downloaded when the agent starts and on every platform round, not in a
  separate refresh.

### Fixed
- **An environment that does not start with the new image is no longer retried every
  night.** When it went back to its previous image the refusal was recorded with an empty
  digest, so it never counted.
- **The agent no longer removes the name of an image a container uses.** When adopting a
  platform it removed the old names (`dooservice-postgres:16`, `dooservice-odoo:19.0`…) even
  if a running container used them, and `docker ps` then showed an id.
- **The heartbeat says "downloading" while it downloads**, instead of "up to date" halfway
  through a round.

### Removed
- The console image refresh every 6 hours and `OPERATOR_IMAGE_REFRESH_SECONDS`.

## [3.7.0] — 2026-10-09

Needs gitd 0.4.0 for the commits; with an older one they arrive empty.

### Changed
- `repo.branches` also returns `commits`: the commit each branch points to, read with
  `ls-remote` from the server. It is what the orchestrator puts in a submodule's gitlink
  when the GitHub API does not show the repository.

## [3.6.0] — 2026-10-09

### Added
- `repo.branches` (`RepoBranchesArgs`): a repository's branches read from the server by
  gitd, with the credential a project checkout would use. For the ones the GitHub API does
  not show to the connected account, such as the Odoo Enterprise fork. `Git.branches` asks
  for them with `RepositoryService/Probe`.

## [3.5.0] — 2026-10-09

Needs gitd 0.3.0 for the new job; with an older one, that job fails and everything else
works as before.

### Added
- `gitd.free_space` (`GitdFreeSpaceArgs`): removes right away the repository copies no
  environment uses and that have gone unused for `unused_days`, which gitd otherwise does
  on its own after a month. It returns how many it removed and the bytes freed.
  `Git.free_space` calls `ServerService/Retire`.

## [3.4.0] — 2026-10-09

### Fixed
- **Each image shows up only once in `docker image ls`.** With Docker 29's image store, an
  image pulled by digest keeps `repositorio@sha256:…` as one more name, and that name cannot
  be removed without also removing the readable one. Now a pinned image is pulled by its
  dated name (`dooservice-odoo:18.0-20261009-0718`), which the registry does not move, and
  it is kept only if it is the signed digest; if it is not, or the registry does not have
  that name, it is pulled by digest and given the name. `DockerClient.carries` says whether
  a name is exactly a digest.

### Removed
- **`extra-addons`**: environments no longer create that directory, the Odoo container no
  longer mounts it at `/mnt/extra-addons` and `addons_path` only holds the project
  repository with its submodules. The same goes for one-off operations (neutralizing,
  loading backups) and the console bridge. `scan_both` becomes `scan_environment`; gone are
  `ODOO_EXTRA_ADDONS_DIR`, `ODOO_EXTRA_ADDONS_MOUNT` and `Layout.extra_dir`.
  Whatever was in that directory stays on disk, but Odoo stops loading it as soon as the
  environment's `odoo.conf` is rewritten: declare it as a submodule first.

## [3.3.1] — 2026-10-09

### Changed
- **Images show up under a readable name** on the server: each pinned image is pulled by
  digest and tagged with the name the platform gives it
  (`dooservice-odoo:18.0-20261009-0450`). Containers are created with that name, so
  `docker ps` says which build each environment runs.
- That name always points to the pinned digest: if it is missing or someone changed it, it
  is fixed on the next round, and creating a container pulls it by digest again.

### Fixed
- Images pulled before platforms existed by a moving tag (`dooservice-odoo:18.0`,
  `traefik:latest`…) were never deleted. Now they are deleted when a platform is adopted,
  as soon as no container uses them.

## [3.3.0] — 2026-10-09

A single kind of addon, the submodule, and a single way to do git on the server: gitd.
Needs gitd 0.2.0, which reads each repository with the credential it is sent instead of
trying one after another. Includes the 3.2.1 fix, which was never tagged.

### Changed
- **Credential per repository** (`dooservice_git.checkout.Reading`): each job that fetches
  code receives `sealed_token` and `token_repos`, the private repositories where the
  connected account is only a collaborator. Those are read with the token; the rest, with
  their own key or the project's. The token is no longer offered for all of GitHub.
- **gitd is the only way**: `Git.backend()` fails with `GitdUnavailableError` if gitd does
  not answer, instead of doing the job another way. The `git_backend` setting is gone.
- The report of `submodule.sync`, `git.pull`, `env.provision`, `env.clone` and
  `env.rebuild` lists each submodule with its path, `.gitmodules` branch, commit and whether
  it is on disk.
- `EnvRebuildArgs` and `EnvRollbackArgs` carry `sealed_token` and `token_repos`.

### Removed
- The local git backend (`Fetch`, `Submodules`, `ExtraAddons`, `probe`, `Choice`).
- Repositories added next to the code (`ExtraAddonArgs`, `SubmoduleSyncArgs.extra`).
- `repo.probe` and `RepoProbeArgs`: the platform decides how to read from what GitHub says.

## [3.2.1] — 2026-10-09

### Fixed
- An urgent platform renewed the Odoo environments right away, outside the maintenance
  window, restarting a customer's production at any hour. Urgency only skips their 14-day
  wait; the restart still happens in the window.

## [3.2.0] — 2026-10-09

The whole server now has a version: the signed manifest also pins the images by digest, the
agent converges to it step by step with per-component rollback, and the agent's database has
migrations. Backward compatible: an old agent ignores the new manifest and heartbeat fields.

### Added
- **Platform in the manifest** (`dooservice_transport.releases`): `platform`, images pinned
  by digest (`images.infrastructure`, `images.odoo`, `images.operator`), rings
  `internal → canary → early → all`, `early`, `ring_since` and `halted`.
- **Convergence** (`dooservice_sdk.platform`): downloads everything before touching
  anything (and does not start without 5 GB free), takes the images once the agent already
  runs the version they came with, switches PgDog, Traefik and PostgreSQL one at a time in
  the window with a health check and a fallback to the previous container, and does not
  change PostgreSQL's major version. A component that was rolled back is not retried on the
  same platform.
- **Environments without surprises**: an environment takes the new Odoo image on its next
  deploy, in the window after 14 days (sooner if urgent) or when asked
  (`env.renew_image`); in production with a prior backup, and if it does not start it goes
  back to the image it had and is not tried with that one again.
- `agent.settings`: the "early" ring, chosen by the server's owner.
- The heartbeat carries `platform`: applied and target platform, state, rolled-back step,
  what is blocking, each shared component and the environments with a pending or refused
  image.
- **Agent database migrations** (`dooservice_db_agent/migrations`), like the
  orchestrator's. An older database gets the tables it is missing and is marked with the
  initial migration. `make agent-migration NAME=...` for the next ones.

### Changed
- Every container is created from the image the platform pins; without a platform, from the
  usual tag. Traefik is pinned at `v3.7.14` instead of `latest`.
- Console images are downloaded by digest instead of by tag every 6 hours.

## [3.1.0] — 2026-10-09

Server git moves to gitd, code can be published from the console and the console's AI
conversations survive closing it. Everything is backward compatible: an agent without gitd
keeps doing git as before, and the new fields have default values.

### Added
- **gitd** (`dooservice_git.gitd`): a client for the service over its Unix socket, speaking
  the Connect protocol in JSON with `httpx`, without a gRPC stack. `Git.backend()` picks gitd
  when it answers and the usual path when it does not; `git_backend = auto | gitd | local`
  and `gitd_socket` in the SDK configuration. A clone gitd did not make is adopted the first
  time it is touched.
- Submodules and repositories the connected account can read are read over HTTPS with its
  token, including those declared as `git@`: forks and Enterprise get in without a key.
- **Publishing** (`code.publish` and `dooservice publish` in the console): gitd pushes what
  was committed to a new branch and the agent opens a pull request for each submodule that
  changed and another for the project, with the title the AI gives or one built from the
  commits in the publisher's language. Only in development and only for whoever can
  publish.
- Console commits carry the name and email of whoever opened it.
- Claude Code and opencode conversations are saved per person and environment
  (`console-history`), resumed on open and deleted with the environment or after 30 days
  unused. The login is not saved.
- `sealed_token` in provisioning, clone and `git.pull`, to fetch the submodules no key
  opens when deploying.
- The heartbeat reports gitd's state (`GitdState`) and the signed manifest accepts
  companion binaries (`companions`).

### Changed
- The console mounts gitd's pools read-only, and when recovering the copy it rewrites its
  link to the pool from what the agent knows, not from what the console left.

## [3.0.0] — 2026-10-08

Core cleanup: what nobody uses any more is removed. The orchestrator, the agent and the
relay use none of it (their suites pass against this version), but it is removed public
API, hence the major version.

### Removed
- The WebSocket protocol from before NATS: `dooservice_protocol.messages`,
  `dooservice_protocol.web_messages` and the handshake errors (`dooservice_protocol.errors`).
- Unused job arguments (`BackupDownloadUrlArgs`, `BackupMultipartUrlArgs`,
  `AiAccount`, `TunnelConfigureArgs`, `TunnelForgetArgs`), `TLS_MODES`, `AgentResult`,
  `DnsRecordType`, unused constants in `dooservice_models.constants`, and repository,
  Docker client, S3 and SDK methods that nobody called.
- `__all__` exports that pointed to names that no longer existed.
- **Submodule keys are no longer looked up by the old name** (hash of the address
  with `url.txt`), only by repository (`repo.txt`). A server with keys generated before
  core 2.5.0 has to rename them before it gets this version.

### Changed
- `dooservice-sdk` no longer depends on `dooservice-s3` (boto3); `dooservice-transport` no
  longer depends on `structlog`. `dooservice-s3` declares `dooservice-models`, which it
  already imported.
- `DooServiceSDK` keeps what Docker and the database need in `OpenServices`, and using it
  outside the `async with` raises `SdkNotOpenError`.
- No names with a leading underscore, as the repo guide asks.
- The release runs lint (`ruff check`) and types (`basedpyright`) besides the tests;
  `make check` does the same. `ruff format` is dropped from pre-commit: it undid the
  hand alignment of the code.

### Fixed
- Cloning only accepts addresses that name a repository: `ext::` and `file://` are
  rejected before they reach git (`UnreadableAddressError`).
- Extra addons no longer depend on import order: `checkout.probe` was shadowed by the
  function of the same name.
- Starting, stopping or restoring an environment without a container gives
  `EnvironmentWithoutContainerError` instead of passing `None` to Docker.
- Cloning an environment with a repository but no repository name gives
  `RepositoryNotLinkedError` instead of trying `git@github.com:None.git`.
- 153 type errors and 10 lint errors fixed.

## [2.9.0] — 2026-10-05

### Added
- **Signed release manifest** (`dooservice_transport.releases`): current version,
  minimum version, urgency, rollout percentage and canary servers, signed with
  ed25519. The agent only installs what a trusted key signs, and the orchestrator
  reads the minimum version from it. It accepts several public keys so they can be rotated.
- The heartbeat carries the agent version (`agent_version`) and the last version it
  had to roll back from (`update_failed`).
- `agent.update` job: asks the server's updater to install now.

## [2.8.0] — 2026-10-05

### Security
- **No name can take a deletion outside its folder.** Deleting a project or an environment
  resolves the path and refuses if it does not stay inside the projects folder (`..`,
  slashes, symlinks). New projects only accept names in lowercase, digits and single
  hyphens, in the agent too and not only in the orchestrator.

### Changed
- The core release runs the test suite first.

## [2.7.0] — 2026-10-05

### Fixed
- **Restoring no longer destroys production because of a bad backup.** Before stopping
  anything it checks that the backup is completed, belongs to that project, the file exists
  and is an intact zip with `dump.sql`. Then it takes a full backup of the environment as
  it is; if that backup fails, nothing is restored. A database-only backup keeps the
  filestore: it is moved aside before loading and put back afterwards, whether the load
  succeeds or not.
- **Rollback refuses if the backup for its revision is missing**, instead of silently
  reverting only the code, and it only goes back to revisions that were deployed. The
  restore it does takes its own prior backup, so a rollback can be undone.
- **Rebuilding production takes a full backup first**; if it cannot, it does not rebuild.
- A failed dump no longer leaves a half-written zip on disk.

### Security
- **Results carry the agent id**: `results.<job>.<agent>.<state>`. An agent's
  credentials can be limited to its own results (`agent_results`), and whoever reads them
  can check that that agent ran the job. The browser still listens on `results.<job>.>`.
- **Proof of credential possession**: `prove_possession` signs a timestamp with the seed,
  which never leaves the machine, and `possession_holds` verifies it against the JWT user.

### Changed
- Streams have limits: JOBS expires after 3 days and RESULTS after 7, with 512 MB as the
  maximum; they also apply to streams that already exist. The orchestrator reconnects to
  NATS with no limit on attempts.

## [2.6.1] — 2026-10-04

### Changed
- **Purging keeps two backups per environment: the latest and the latest pre-deploy.**
  It used to also keep every pre-deploy backup that some deployment pointed to, and an
  environment with three recent deployments ended up with four backups after "keep only
  the latest". Deployments older than that latest pre-deploy backup can no longer be
  undone, which is exactly what a purge asks for.

## [2.6.0] — 2026-10-04

### Fixed
- **A large backup is no longer lost because one part fails.** The whole upload was
  thrown away as soon as any of its 50 MB parts failed: a 6 GB backup is one hundred and
  twenty parts, so small ones always uploaded and large ones almost never did, and each
  one that failed stayed on the server's disk as its only copy — ninety gigabytes on a
  single machine. Now each part is retried up to four times with a growing wait.
- **An abandoned upload is aborted.** Its parts already sent stayed in the bucket without
  showing up in any listing — three and a half gigabytes in one — and the orchestrator
  kept waiting for the backup forever. The agent reports it at
  `/agents/backup-storage/uploads/abort`.

### Added
- `BackupRetentionArgs.latest_only`: purges each environment once down to its most
  recent backup, keeping the ones a deployment points to. It is not a policy: the next
  night the windows fill up again.
- `BackupRetentionArgs.forget_history`: after the policy, deletes the records of
  backups that no longer have a file — retired or failed — so what remains describes
  exactly what exists.
- Agents announce `retention/purge` in the heartbeat, so the orchestrator only sends a
  purge to agents that understand it: an old one would ignore the option and apply the
  normal policy.
- `StorageClient.open_multipart_uploads()`, to find uploads nobody finished.

## [2.5.3] — 2026-10-02

### Fixed
- **A repository's key was invisible to the probe again.** The handler built its path
  with the new name — by repository — instead of asking `Keys`, which knows how to read
  both names. So every key issued before the change was left out, and a submodule that
  clones every day answered "waiting for key" with its key authorized on GitHub for
  months. The same in `dooservice-agent repo probe`, which also called a method that no
  longer existed.

### Added
- The test that pins it: a key written under the old name is still offered, and a
  repository without its own key only offers the project's.

## [2.5.2] — 2026-10-02

### Fixed
- **The repository probe blew up on every repository.** `'function' object has no attribute
  'probe'`: when the `repos.py` module was renamed to `probe.py`, the package started
  exporting `probe` as a **function**, and the handler kept calling it as if it were the
  module — `probe.probe(...)`. So every repository of every environment answered with that
  error and the screen left them as "not checked", including the ones already checked.
  Same bug in the command-line `dooservice-agent repo probe`.

### Added
- **The probe job, actually run in a test.** The surrounding tests checked that the
  methods exist and that the probe answers correctly, but nobody ran the whole handler: an
  error that only shows up when the line runs needs a test that runs it. Verified by
  reproducing the `AttributeError` word for word.

## [2.5.1] — 2026-10-02

### Fixed
- **`git.pull` failed before doing anything.** When splitting `GitService` I renamed the
  result field `pending_submodules` to `pending`, and the jobs kept asking for the long
  name: `AttributeError` in the middle of the pull, with the submodule already synced and
  the backup already taken. The rename added nothing — `pending_submodules` is the name
  that travels in the job result, the one the orchestrator reads and a screen shows — so it
  comes back, and `Fetched` is a struct like the rest.

### Added
- The test that would have caught it. `test_handlers_reach_what_exists` looked at the
  git service's **methods** and not at what they **return**: now it reads every
  `x = await ctx.sdk.git.something(...)` in the jobs and checks that every `x.field` they read
  afterwards really exists. Verified by breaking it on purpose.

## [2.5.0] — 2026-09-27

### Added
- **`dooservice-git`: everything the platform knows about git, in one package.** It was
  spread across the protocol, the orchestrator's GitHub module and the agent's SDK, and
  you had to look in three places to understand one. Now the top level is **knowing** —
  which repository an address names, what a `.gitmodules` says — and depends on nothing
  heavy; `checkout/` is **doing** — cloning, keys, submodules, side repos — and comes with
  `dooservice-git[checkout]`, which brings pygit2. The orchestrator imports the first and
  never the second.
- Reads `.gitmodules` with **dulwich**, which implements the real git config format:
  sections with a quoted subsection, unquoted values, `;` comments, continuations and
  case-insensitive names. Writing it is still surgery on the text, because rendering it
  again eats the customer's comments and that file is theirs.

### Fixed
- **Submodules are fetched with git again, not with libgit2.** `--depth 1` on a
  submodule means the commit the superproject pins, and libgit2 reads it as the tip of a
  branch: a pinned commit that is not the tip came back as `object not found`. It had
  been like that since September 20, when everything moved to libgit2 to keep credentials
  off the command line — a good reason for a token that never applied here, because what a
  submodule carries is the **path** to a key, not the key.
- **The deploy key is stored and looked up by repository**, not by the address text. One
  generated for `git@github.com:OCA/web.git` was invisible to a checkout that read
  `https://github.com/OCA/web` in the customer's `.gitmodules`: the submodule showed
  "waiting for key" with the key already added on GitHub. Keys written before are still
  read, so no server has to migrate anything.
- **Removing a submodule whose section name differs from its path did nothing.** Git
  lets one whose `path` is `addons/web` be called `[submodule "web"]`, and the lookup used
  the section name. Now it uses the path inside.
- A `.gitmodules` that cannot be read is no longer mistaken for one that declares nothing.

### Changed
- `addons.py` moves to Odoo as `environments/modules.py`: walking the disk looking for
  `__manifest__.py` is not git.
- The `guard` moves to the console as `console/working_copy.py`: lending a working copy
  and getting it back is the job of whoever lends it. It was 207 lines, the largest file
  in the git package, and had nothing to do with git.
- **A single git config reader** across the platform. `.git/config` was sanitized with
  `pygit2.Config` and `.gitmodules` with dulwich: same format, two implementations.
- `GitService` is gone. It was paths, keys and cloning in one class without a docstring;
  now they are `Layout`, `Keys` and `Fetch`, and `Git` composes them.

## [2.4.0] — 2026-09-26

### Removed
- **Configuration sessions leave the SDK.** The `sessions` package, its job handler and
  the protocol's `session.read`, `session.plan` and `session.propose` types. It was the
  fourth attempt at the same feature and the third to be retired: configuring Odoo from
  inside Odoo is ground Odoo covers with the AI it already ships, and it asked the platform
  for the one thing it must not do, write to a customer's data.
- Leftovers of the AI **cases** from the previous attempt, still alive with nobody using
  them: the `case.*.*.evt` NATS subjects and the runner container limits.
- Three empty SDK directories: `network`, `changesets` and `ai`.

### Changed
- **A single source of truth for repository addresses.** `Address` lives in
  `dooservice-protocol`, which the orchestrator and the agent both already imported. It
  used to be written twice, in repositories versioned separately: a rule fixed on one side
  stayed wrong on the other, and the difference only showed up on a customer's server.
  What the platform stores and what it fetches with have to be the same address, or the
  credential does not fit.
- The protocol package gets its own tests: which addresses are understood, which are
  rejected instead of repaired, and which credential each form accepts.

## [2.3.1] — 2026-09-26

### Fixed
- **A session never got to open the bridge.** The whole path — job arguments, service,
  bridge, runner container — had no test and was broken in two places: it called
  `EnvironmentRepository.get_by_id`, which is named `get` and wants a UUID, and `Turn`
  still received a bare key when whoever built it already passed the whole account. The
  screen showed "type object 'EnvironmentRepository' has no attribute 'get_by_id'", both
  when reading the environment and when preparing the plan.
- A runner that dies mid-conversation returns a result with the reason, instead of
  letting a bare `EOFError` escape.

### Added
- Tests for the session turn with doubles: what reaches the runner, that the
  organization's account is the only thing that travels, and that a silent runner is a
  result and not a hang.
- A test checks that **every** `<Something>Repository.method(` the SDK writes really exists
  in the agent's database. It is the one that would have caught this before deploying it.

## [2.3.0] — 2026-09-26

### Changed
- **The model account no longer belongs to the server and travels with the job.**
  `[sdk.ai]` is gone from `agent.toml`: the provider, key and model arrive in
  `session.plan` and `session.propose` inside `account`, and live for as long as the turn
  inside the container that talks to the provider. The key is set by the organization that
  pays for the tokens, and a copy of it on every machine that runs environments was a copy
  nobody asked for.

## [2.2.0] — 2026-09-26

### Added
- **The agent handles the three jobs of a configuration session.** `session.read`
  opens a bridge to the environment and reports what is there — version, company,
  country, currency, modules and whether the database is brand new; `session.plan`
  proposes the tasks usually needed; `session.propose` turns a request into actions with
  the data that is missing. All three run the model in a container without Docker, without
  a database and without Odoo, and talk to the bridge in read mode: **nothing is written
  in this version**.
- `[sdk.ai]` in the agent configuration: the key and model that server uses to talk to
  the provider. It lives on the server because whoever sets the key pays for it, and
  without it there are no sessions — which is a clear answer, not a session that opens
  and does not think.

## [2.1.0] — 2026-09-26

### Added
- **The three jobs of a configuration session**, which write nothing:
  `session.read` says what is in an environment — version, company, country, currency,
  language, modules and whether the database is brand new —, `session.plan` proposes the
  tasks usually needed, and `session.propose` turns a request into a list of actions with
  the data it is missing. Their arguments are here; the handlers come with the agent.

## [2.0.0] — 2026-09-26

### Removed
- **The AI functional mode leaves the SDK**: `cases` (turns, tools, masking),
  `passes` (rehearsal, drift, apply, revert) and `configuration` (catalog,
  snapshots, comparisons, sweep, test scripts), with their job handlers and their
  tests. With them go the `case.turn`, `script.draft`, `config.snapshot`,
  `config.diff`, `config.sweep`, `pass.rehearse`, `pass.apply` and `tests.run` types, and
  the arguments that came with them in the protocol.
- The SDK no longer exposes `configuration`, and the job dispatcher no longer carries cases.

The safety net for writing to production was built before the feature that needed it,
and in three attempts none of it was ever sold. What was learned is written in the
orchestrator's `docs/ia-lo-aprendido.md`; what comes next — a configuration session on
development environments — is built from scratch and smaller.

**Kept on purpose**: the bridge over `odoo shell` (`sdk/bridge`) and the transport's
case channels: they are the plumbing the new version uses as is.

## [1.62.0] — 2026-09-23

### Fixed
- **The pooler recycled exactly the connections that must never be recycled.** The
  websocket bus listens with `LISTEN imbus` on the `postgres` database, and each cron
  worker with `LISTEN cron_trigger`: these connections sit idle for hours because their
  job is to wait. With `server_lifetime` at one hour, PgDog retired them once an hour and
  websockets stopped delivering notifications until the next retry, with cron dying for
  the same reason. Now they live seven days, and idle ones one day.
- **The pools added up to four times the connections the server has.** Eight per worker
  plus twenty for maintenance per environment asked for 856 against 197 usable: a pool
  that does not fit shares nothing, it only moves the failure to whoever comes next —
  who ended up seeing `FATAL 53300` translated into a network error on their screen. An
  environment's pool is now computed per process (two per worker over a floor of ten) and
  the maintenance one drops from twenty to three, with `max_connections` at 450:
  twenty-three environments fit with room to spare.
- **An environment started with two cron workers without asking for them**, each one
  holding its listener. `max_cron_threads` is written explicitly.
- **The proxy cut websockets after five minutes.** Odoo keeps them for an hour and the
  entrypoint's write timeout was three hundred seconds; now it has no timeout and the idle
  timeout is longer than the application's. The websocket service also flushes what it
  receives right away, instead of holding it until the long-poll expires.

### Added
- `autovacuum_work_mem`, which was missing: without it each worker inherits
  `maintenance_work_mem`, and eight workers with two gigabytes can claim sixteen at once.
- `superuser_reserved_connections`, so you can still get in to look when it is full.
- `ODOO_DB_MAX_IDLE_TIMEOUT` at five minutes in each container: a rarely used environment
  gives back sooner what it is not using.

## [1.61.0] — 2026-09-22

### Fixed
- **The mount check said nothing about what it did.** "Nothing to redo" and "could not
  check" left exactly the same trace — none — so a server with fifteen environments
  without `/mnt/addons` looked like an up-to-date server. Now it answers environment by
  environment: recreated, already mounted, no container or failed, with the count in the
  log.
- **A container recreated from outside left the environment without a container in the
  agent's eyes.** The identifier the row stores changes every time it is recreated, and
  whoever recreated it does not always write it back; the name, on the other hand, never
  changes. It is looked up by identifier and, if that no longer exists, by name, and the
  row is corrected.

## [1.60.0] — 2026-09-22

### Fixed
- **An environment created before the addons split loaded none.** A container keeps the
  mounts it was born with, so environments from before addons lived in two trees —
  `/mnt/addons` for the customer's repository and `/mnt/extra-addons` for what the
  platform adds — saw neither one nor the other, however well the directories were
  written. On startup, the agent rebuilds those containers: it rewrites `odoo.conf`,
  points `addons_path` again at what is on disk and recreates the container with both
  mounts. It deletes no directories, the data volume is named and survives, and a stopped
  environment stays stopped.
- **`odoo.conf` was rewritten by copying the previous `addons_path`**, which is what
  needed fixing: now it is computed by walking the disk, as the sync does.

## [1.59.0] — 2026-09-21

### Fixed
- **A failed clone or fetch says what it tried and against what.** `remote rejected
  authentication: Failed getting response` is what the other end answers, and it mentions
  neither the repository nor the key: finding out meant asking for the same data by hand
  three times. Now the error carries the address and the path of the key it tried.

## [1.58.1] — 2026-09-21

### Fixed
- The import order of a test.

## [1.58.0] — 2026-09-21

### Fixed
- **Cloning or rebuilding an environment without the project key said `remote rejected
  authentication: Failed getting response`**, an SSH message that says nothing about what
  is missing: it is what the other end answers when offered a key that is not on disk.
  Now it is checked before trying — both halves, because libgit2 wants the public key
  next to the private one — and the error says which project lacks it and where it was
  expected.

## [1.57.0] — 2026-09-21

### Fixed
- **One Odoo no longer takes the whole pool.** It asked for eight connections per worker —
  thirty-two with four — against a pooler that in session mode hands out twelve per
  database and does not multiplex: it filled them on its own. The next thing that asked
  for a connection, like the dump of each deployment's prior backup, waited the ten
  seconds of `checkout_timeout` and found the door shut. Now `db_maxconn` fits what the
  pooler can give and leaves two free to dump, restore and create databases.

### Added
- **Fetch a single repository instead of checking the whole environment.** Adding one —
  or pressing the button on its row — fetches that one and nothing else: the others are
  not fetched again and no directory where nothing changed is swept. The full check is
  still what the general button does.
- **`fetch_only`**, to put the project's copy at the tip of its branch without touching
  the submodules: it is what is needed right after declaring one, because until that
  commit is here the `.gitmodules` does not mention it.

## [1.56.0] — 2026-09-21

### Fixed
- **A deployment's prior backup died with "remaining connection slots are reserved
  for roles with the SUPERUSER attribute".** The dump, the restore and the database
  creation went straight to PostgreSQL with its name hard-coded, while the environment
  talks to it through the pooler. On a server whose `max_connections` is low on purpose —
  because the pooler hands them out — that means asking for a raw connection when none are
  left: PostgreSQL keeps the last ones for superusers, and whoever was dumping is not one.
  Now they talk the way the environment talks.

## [1.55.0] — 2026-09-21

### Removed
- **The modules a repository provides are no longer counted.** It was a list only known
  after cloning, which went stale with the next commit and was used to decide nothing.
  What `addons_path` needs is the folder, and that stays the same.

### Changed
- The loose functions in `repos` are grouped where they belong: `Address` for what is
  read from an address — whether it is understood, which folder it gets and which
  credential it can carry — and `Refs` for what is read from what the remote lists. A
  key's name is decided by the service that generates it, not by a function off to the
  side of the file.

## [1.54.0] — 2026-09-20

### Changed
- **Each addons list has one transport and one credential, and only one.** A submodule
  of the customer's repository is read over SSH with its deploy key; a repository the
  platform adds is read over HTTPS, with nothing if it is public and with the project's
  account if not. Mixing them is what needed explaining, and now there is nothing to
  explain: the submodule token, the keys for added repositories and the `key_path` that
  lumped them together are gone.

## [1.53.0] — 2026-09-20

### Fixed
- **A credential that does not match the transport no longer brings down the whole job.**
  Offering libgit2 an SSH key over an HTTPS address raises
  `TypeError: invalid credential type`, which is not a `GitError` and so nobody caught
  it: the probe died on the first address and never reached the `git@…` one that does
  open. From outside it looked like thirteen submodules asking to authorize keys that had
  been in place for months, while they were cloned every day without trouble.
- **A key is only offered over SSH and a token only over HTTPS.** It is not a preference:
  it is the only thing each transport understands.
- Checking a repository and fetching it also catch `TypeError`, so an address's failure
  is answered at that address and does not drag down the rest of the environment.

## [1.52.0] — 2026-09-20

### Added
- **Every question to a repository leaves a line in the agent's log**: which project the
  keys were looked up for, which ones there were and what the server answered. From
  outside, "denied" and "no key found" read the same, and that difference is exactly what
  you need to see when the screen asks to authorize a key that is already in place.

## [1.51.0] — 2026-09-20

### Fixed
- **Checking access tried a single key; cloning tries them all.** A submodule with its own
  key that is authorized on GitHub with the project's key was cloned every day and the
  probe answered "denied": the screen asked to authorize a key already installed. Now the
  probe walks the same ladder as the checkout — nothing, the submodule's key, the
  project's, the account — in the same order.

### Changed
- **A key's comment is `dooservice-<project>-deploy`**, which is the pattern the keys
  already installed on GitHub use.

## [1.50.0] — 2026-09-20

### Changed
- **A submodule's key carries the project name**, like the main repository's:
  `dooservice-<project>`. It is what shows in GitHub's deploy key list, and
  "dooservice-submodule" did not say whose it was or tell one from another.

## [1.49.3] — 2026-09-20

### Fixed
- A test's imports, at the top of the file.

## [1.49.2] — 2026-09-20

### Fixed
- **Syncing an added repository died with `'str' object has no attribute
  'exists'`.** The job describes an addon with `url`, `branch` and `slug`, and the struct
  that received it had a key path in third place: the slug ended up where a file was
  expected.
- **Two repositories with the same name shared a folder.** `OCA/web` and `acme/web` are
  both called `web`, so the second checkout deleted the first. Each one now uses the
  identifier the platform assigns it, which also says whose it is.
- **A reference without a name no longer breaks reading branches**, and git resets use
  pygit2's enum instead of a bare integer.

## [1.49.1] — 2026-09-20

### Fixed
- **Syncing submodules failed with `'GitService' object has no attribute
  'move_out_of_the_root'`.** The rewrite of the git service took two methods with it and
  the jobs kept calling them: syncing blew up at the start, and opening an operator
  console read the project's repository through a path that no longer existed.
- **`may_fetch` said yes to any address.** It compared the boolean `understood` returns
  against `None`, so the whole check did nothing: `ext::sh -c` reaches a shell and
  `file://` another project on the same disk.

### Added
- A test that walks the jobs and requires everything they ask of the git service to
  exist. A job runs on a customer's server, where a call to something missing goes unseen
  until someone presses the button.

## [1.49.0] — 2026-09-20

### Added
- **Branches come with the answer.** Asking a repository whether it can be read already
  opened the connection and asked for its refs, so now it also returns which branches it
  has and which one it calls its own. A branch typed from memory is a checkout that fails
  on the server hours later; picking it from what exists is not.

### Changed
- **`list_heads()` instead of `ls_remotes()`**, which pygit2 deprecates and warned about
  on every probe.

## [1.48.0] — 2026-09-20

### Added
- **An environment's addons, in two separate trees.** `/mnt/addons` is the customer's
  repository, with its submodules inside and laid out as their repository orders them.
  `/mnt/extra-addons` is what the platform adds, one folder per repository. They are kept
  apart on purpose: that way modules can be added without ever writing inside someone
  else's working copy, and its `git status` never sees anything of ours.
- **Asking a repository whether it can be read, and with what.** An `ls-remote` with
  nothing — because a public repository should not cost anyone a key —, then the key, and
  only at the end the account. What comes back is one word, and from it comes what the
  screen asks a person to do.
- **A secret sealed for a single agent.** Each agent publishes the public half of its key
  in its heartbeat; the orchestrator seals what it sends it with that key. NATS is
  encrypted in transit, but in transit is not end to end: this also closes it against the
  broker, a traffic capture and a copy of the orchestrator's database.

### Changed
- **Cloning, fetching and updating go through libgit2** instead of the command line.
  A key is an object and a token is an object; neither is a string in an `argv` that any
  process on the machine can read any more. The shell credential helper, the environment
  variables with secrets and the list of git hardening flags are gone.
- **Addresses are used as written.** `git@host:owner/repo` and
  `https://host/owner/repo` are accepted, and anything else is rejected instead of fixed:
  one is no longer rewritten into the other and nothing is normalized. An address nobody
  typed is an address nobody meant to clone.

## [1.47.0] — 2026-09-20

### Fixed
- **The first real comparison came out full of noise.** The catalog snapshotted the
  parameters that say *which database this is* — its secret, its uuid, when it was
  created, the address it answers on and the mark the neutralizer leaves — so a clone
  compared with the environment it came from differed in five things nobody touched. Two
  of them must also never be repeated in another database: the uuid is the identity Odoo
  uses to talk to its services, and the base url is every link the customer has sent. Now
  they are left out of the snapshot.

## [1.46.0] — 2026-09-20

### Fixed
- **The bridge did not start on a real server.** It mounted its payload from the SDK's
  source tree, which only exists when the agent runs from a checkout; a customer's agent
  is a binary, so Docker created the empty directory without complaint, the container
  started and python died inside saying `payload.py` does not exist. Now the payload is
  written to the agent's own directory the first time it is needed — and rewritten when
  the agent updates — and the bridge mounts that.

### Added
- `BridgeSpec.runtime_dir`, to tell the bridge where to mount its payload from, and
  `materialize()`, which puts it on disk whether it comes from a checkout or a binary.

## [1.45.0] — 2026-09-19

### Added
- **A bridge to the Odoo ORM.** One container per job, built from the environment's own image
  and with its `odoo.conf` mounted read-only, that takes JSON commands on standard input and
  output. What it can do is decided when it opens: in read mode the verbs that write do not
  exist in the process, and every call runs inside a `SET TRANSACTION
  READ ONLY`, so a mistake in the code cannot reach the database either.
- **Configuration snapshots and their diff.** A catalog of 20 models, a snapshot that is
  stored on the customer's server and a comparison computed over two files —no Odoo and no
  network—, so two different environments can be compared with each other. The output is
  operations keyed by natural keys, which is the only thing that travels between
  databases.
- **Rehearsing and applying a pass.** The rehearsal applies the operations on a clone and
  then tests the script inside a transaction that is rolled back. Applying copies the
  database first, reads every record it will touch and stops if anything moved since the
  capture, replays the operations, compares what production did with what the rehearsal
  did and, if anything does not match, undoes step by step in reverse with the values each
  write returned.
- **`peek` and `restore` verbs in the bridge**: read a record without touching it —including
  an archived one— and undo an archive, which is what a rollback needs and nothing else uses.
- **A case turn and a script draft**, served by the case runner: the model talks to the
  agent, the agent to the bridge, and what comes out of there is references to records,
  never their rows.
- **Sweep of what was not captured**: what moved while the session was open in tables the
  catalog does not watch, queried with SQL, because a snapshot cannot report what it never
  looked at.

### Fixed
- **A process without a terminal was opened with one.** `ExecStream` set `Tty: True` on
  start, so Docker's framed output did not arrive whole and whoever opened a
  non-interactive process received nothing. Now `tty` is passed end to end.

## [1.44.0] — 2026-09-18

### Fixed
- **The tunnel came up and nothing went through it.** `wg set` creates no routes —unlike
  `wg-quick`— and the interface address is a `/32`, which creates none either, so the
  server answered the relay through its default gateway: the handshake worked, the tunnel
  looked healthy and every connection through it timed out inside the customer's network.
  Now the route to the relay is added through the tunnel interface.

## [1.43.0] — 2026-09-18

### Added
- **The outbound tunnel of a private server.** `TunnelService` in the SDK brings up a
  WireGuard interface with a single peer —the relay— and keeps it alive with a handshake
  every 25 seconds, which stops the customer's router from closing the return path.
  `allowed-ips` is limited to the relay's address: the server sends nothing else through
  it and accepts nothing coming from anywhere else, so a compromised relay cannot reach
  the rest of the office network. The private key is generated on the server, stored as
  `0600` and never travels or appears on a command line.
- **Seven new jobs in the protocol**: `tunnel.key`, `tunnel.connect`,
  `tunnel.disconnect` and `query.tunnel` are served by the server; `relay.identity`,
  `tunnel.configure`, `tunnel.forget` and `tunnel.status`, by the relay.

## [1.42.0] — 2026-09-18

### Fixed
- **An environment with workers did not respond on a private server.** The container
  labels left `certresolver` out of its routers except the long polling one, which still
  named `letsencrypt` —a resolver that does not exist in private mode, because the
  certificate arrives as a file—. Traefik silently drops a router that names a resolver it
  does not have, so the environment had no route and the HTTPS request died on a timeout.
  The test covering this used an environment without workers, which is exactly the case
  where that router is not generated.

## [1.41.0] — 2026-09-18

### Fixed
- **PgDog always showed as "unhealthy" while healthy.** Its health check used `nc`, which
  its image does not ship, so it failed every two seconds from the first start. Now it
  opens the port with bash, which is there.
- **Postgres killed the pool's connections.** It had `idle_session_timeout` at ten
  minutes, and since everyone comes in through PgDog, what it closed were pooled
  connections doing their job —with the error surfacing in the wrong place: to whoever
  asks next, which is Odoo (`FATAL 57P05 terminating connection due to
  idle-session timeout`)—. It is now disabled; the pooler decides the lifetime of its
  connections. `idle_in_transaction_session_timeout` and `statement_timeout` do not change.

## [1.40.0] — 2026-09-18

### Fixed
- **A failed image pull said "No such image".** The Docker library swallowed the errors
  of the pull stream and then asked for the image: since it had pulled nothing, it
  answered that it does not exist. Whoever was installing a server read that an image is
  missing when it is published, instead of the real reason —a DNS the daemon cannot use,
  a VPN in front, a registry that refuses—. Now that stream is read and the error carries
  the daemon's exact message.

## [1.39.0] — 2026-09-18

### Removed
- **The screenshot service.** It ran on every server, answered on the machine's own
  subdomain and held a certificate for it, and nothing in the platform ever asked it for a
  screenshot: a public name and a third-party container on every customer's machine, for
  nobody. `CaptureService`, its constants and the `capture_api_secret` and
  `capture_hostname` settings are gone; agent startup removes the container from machines
  that still have it, so it cleans itself up on update.
- `Bootstrap.status()` returns three services instead of four.

## [1.38.1] — 2026-09-17

### Fixed
- **Odoo 20 environments answered 502.** Version 20 changed the default of
  `http_interface` from `0.0.0.0` to `127.0.0.1`, so Odoo listened only inside its
  container and Traefik could not reach it, over HTTP or websockets. `odoo.conf` now
  writes it explicitly for every version: on 18 and 19 that is what they already did, and
  it also silences their deprecation warning.
- **The healthcheck asked `localhost`**, inside the container itself, so it reported
  `healthy` even when the environment was unreachable from outside: that is why an
  environment returning 502 looked healthy and monitoring did not catch it. Now it asks
  the container's address, the same one the proxy uses.

## [1.38.0] — 2026-09-17

### Fixed
- **An environment's database filter was never applied.** `odoo.conf` wrote `db_filter`
  and the option is called `dbfilter`: Odoo kept the line, warned once at startup and ran
  with no filter. Each environment served a single database because `db_name` said so, not
  because the filter enforced it. Fixed when the configuration is regenerated, that is,
  when an environment is created, rebuilt or its routing changes.

### Removed
- The NATS subjects for AI cases, which nobody uses since the orchestrator stopped
  granting them.

### Added
- `odoo.conf` tests: the filter's name, that only options Odoo knows are written, and
  that the event port only appears when there are workers.

## [1.37.0] — 2026-09-16

### Removed
- **The AI implementer agent.** Removed from the SDK: cases (`ai/`) and changesets
  (`changesets/`), their jobs `ai.case.turn`, `ai.case.stop`, `ai.profile.discover`,
  `ai.changeset.rehearse` and `ai.changeset.apply`; and from the protocol: their
  arguments, `CaseEvent`, `RevealRequest`, `AiProvider`, `MaskRule` and `ModelPrice`.
- `AgentTransport.can_serve_cases`, `Config.cases_dir` and the case constants.
- The console with Claude Code and opencode does not change.

### Changed
- Deleting an environment still removes the read-only role the cases created, so none is
  left with access to the database.
- The case NATS subjects stay in `dooservice_transport.subjects`: the orchestrator needs
  them for the permissions of agents that have not updated yet.

## [1.36.1] — 2026-09-16

### Fixed
- **An update step with no values fails instead of returning an empty success.** Writing
  nothing in Odoo works, so a plan without a payload was rehearsed as correct without
  changing anything. Creating a record with only its key is still valid.

## [1.36.0] — 2026-09-16

### Added
- **Changesets.** Two new jobs, `ai.changeset.rehearse` and `ai.changeset.apply`, with
  `ChangeStepArgs`: besides what a person reads, each step carries a `payload` that finds
  records by natural keys (code, reference, XML id), never by id, so the rehearsed step is
  the same one that reaches production.
- The agent runs the steps in a single-use Odoo next to the environment, with the Odoo ORM
  and not with SQL: install modules, update the company, change settings, create, update
  and archive records. Each step returns its state before and after, and repeating it
  duplicates nothing.
- **Rehearsing** never runs in production, whoever asks. **Applying** takes a backup,
  checks that production is still as the rehearsal found it —if not, it stops without
  writing—, runs the steps and restores the backup if any fails. An environment that had
  modules installed is restarted so the server loads the new registry.
- `EnvironmentService.odoo_volumes`: what a single-use Odoo needs to act on an
  environment, shared with neutralization.

## [1.35.0] — 2026-09-16

### Added
- **Servers on private networks.** `ProxyConfigureArgs` carries `tls_mode`: a server that
  cannot be reached from the internet answers no challenge, and Traefik serves its
  certificate from a watched directory, with no ACME resolver and no restart on renewal.
  Two new jobs, `proxy.certificate_request` and `proxy.certificate`: the server generates
  its key and returns a CSR, and receives the signed chain. The private key never travels.
- `DnsManager` can add and remove TXT records, which is how a DNS-01 challenge is
  answered; on Cloudflare they are added without overwriting the values already there.

## [1.34.0] — 2026-09-15

### Added
- **The Implementer.** `AiAgent.IMPLEMENTER` (`implementer`) names the case's agent and
  `ai.case.turn` carries it along with the already written company profile. The runner
  audits the configuration area by area, for any country and from Odoo 16 to 19, with
  findings of fixed code and severity, and ends with a `plan` event: steps with area,
  operation, what, value, where, reason and risk, and what to verify afterwards. In this
  phase it applies nothing.
- **Company profile.** New job `ai.profile.discover`: the agent starts the hardened runner
  in profile mode, with the environment's read-only role, and returns the facts of each
  area and the current findings, with no personal data. `ProfileNotReadError` if it could not be read.

## [1.33.0] — 2026-09-15

### Added
- **Read-only AI cases.** Two new jobs, `ai.case.turn` and `ai.case.stop`, and a case's
  events on `ai.{agent}.{case}.evt`. For each question the agent starts a hardened
  `dooservice-case-runner` container, with no addons or filestore, that answers with
  business tools and publishes one event per step. The turn carries the provider
  (Anthropic or OpenAI), the organization's key, the model, its price and the remaining
  budget in micro-USD; it travels by request-reply and never by JetStream.
- **Read-only Postgres role per environment** (`ro_<hex8>`), with its user in pgdog and a
  password derived from the environment's. It cannot write and cannot see passwords, API
  keys, mail servers, payment providers or system parameters; from `res_users` it reads
  only the columns that say who each user is. It is ensured before every turn and deleted
  with the environment.
- **Revealing personal data from the server.** Texts come out masked ("CONTACTO_4"); the
  page asks for the real values on `ai.{agent}.{case}.reveal`, which the agent answers
  with the case's table and which the orchestrator is not granted.
- `AgentTransport.can_serve_cases()` and the `ai-case/1` capability.

### Changed
- `PgDogConfig.remove_database` also removes that database's read users.

## [1.32.0] — 2026-09-15

### Added
- **The console AI answers in the user's language.** `ConsoleOpenArgs.language` (the
  panel's language, such as `es` or `en`) reaches the operator as `DOOSERVICE_LANGUAGE`,
  and the image sets it for Claude Code and opencode for the whole session: before, they
  started in the user's language and switched to English after reading logs and code.
  Only a language code is accepted, because it ends up in the agent's system message.

## [1.31.0] — 2026-09-15

### Changed
- **Claude Code and opencode also open in environments without a repository**, in
  configuration mode: they configure Odoo (parameters, users, companies, standard modules,
  data) but do not create or change modules. The operator image picks the mode depending
  on whether there is a repository. The agent no longer requires one.

### Security
- **Without a repository, the operator's `/mnt/extra-addons` is mounted empty and read-only.**
  The Odoo image declares that directory as a volume, and Docker would provide it
  writable even with a read-only root; Odoo loads modules from there, so code the
  environment's Odoo does not have could be installed and leave it unable to start.

## [1.30.0] — 2026-09-15

### Changed
- **An Odoo's memory limit is in exact megabytes**, not rounded up to whole gigabytes:
  `(1024 + 512 × workers) × 1,25` MB. On a small server that rounding decided whether an
  environment fit or not. It applies to containers created or rebuilt from this version.
- **An environment without workers weighs the same in CPU as one with one worker.** Docker
  reads `cpu_shares=0` as its default value, which is more than a one-worker production
  Odoo gets.

### Fixed
- **Cloning an environment no longer copies the source's workers.** A clone of a
  four-worker production was a development environment the size of production, while the
  orchestrator had checked memory for a development one. `EnvCloneArgs` now carries
  `base_workers`, decided by whoever checked that it fits.

## [1.29.0] — 2026-09-11

### Removed
- **The `odoo` console tool.** It was a shell inside the container serving the
  environment: whatever was launched there counted against the memory of the users' Odoo
  and could see its `odoo.conf`, with the database and admin passwords. Every console now
  runs in its operator (`shell`, `claude` or `opencode`), which has the same and none of
  those risks; `ConsoleOpenArgs.tool` now defaults to `shell`. With it go the target that
  hung up the shell by its pid and `ConsoleTool.needs_operator`.

### Fixed
- **opencode did not start in the console** (`Failed to initialize OpenTUI render
  library … failed to map segment`). It unpacks a native library into `/tmp` and loads
  it, and Docker mounts tmpfs with `noexec` unless `exec` is requested. The operator's
  `/tmp` is now mounted with `exec`; `nosuid`, `no-new-privileges` and no capabilities
  remain, so nothing run from there gains privileges.

## [1.28.0] — 2026-09-11

### Added
- **Operator consoles: terminal, Claude Code and opencode.** Besides the shell inside the
  Odoo container, a session can open `shell`, `claude` or `opencode` in its own operator
  container (`ghcr.io/dooservice/dooservice-operator:{version}`), with the environment's
  code and database and none of its privileges: no capabilities, `no-new-privileges`,
  read-only root, `/tmp` and home in memory, memory, CPU and process limits. It runs on
  its own session network with only pgdog; Postgres with its superuser, the proxy and
  other environments' Odoo stay out. It is deleted with the session, network included.

  The operator has no Docker socket and no git credentials. It asks for what it cannot
  do through a unix socket of the session, mounted read-only: `status`, `restart`,
  `logs` and the AI turn. Which socket it is decides which environment, so there is no
  identifier to forge. There is no push from the console.

  Development only, and one AI session per environment. Images are pulled in the
  background for each Odoo version with development environments, and the heartbeat
  announces `operator/{version}` once they are there.

- **Borrowed and sanitized working copy.** The environment's copy is lent to the first
  console and taken back when the last one closes, never with another one writing. When
  taking it back it is locked to anyone but the agent, every git config is rewritten with
  an allowlist of keys, and hooks, redirections and links that leave the copy are
  removed; if it cannot be sanitized, `.git` is moved aside and the next deploy fails
  instead of running anything. On startup, the agent cleans up the operators left by a
  previous run.

- **Deploys held while a console is open.** `git.pull`, `env.rebuild`,
  `env.rollback`, `submodule.sync`, `backup.restore` and deletions are refused while a
  console holds the environment's code, and a console does not open during a deploy.

- `DockerClient.run_hardened`, `create_network`, `image_present`, `find_containers` and
  `open_log_stream` (`LogStream`), and read-only volumes with the `:ro` suffix.

### Security
- **Addons are mounted read-only** in the environment's Odoo and in the single-use
  containers that run its code (clone, neutralize). The agent runs git on the host over
  that copy, and a `.git/config` written from inside a container would make it run
  whatever it names. Applies to containers created from this version: existing ones get
  it when rebuilt.
- `git submodule update` runs with hooks, fsmonitor and the `file` and `ext` transports
  disabled from the command line, where the repository config cannot change them.

## [1.27.0] — 2026-09-11

### Added
- **Terminal consoles on environments.** The agent opens a shell with a PTY inside an
  environment's Odoo container and bridges it to the browser over Core NATS, on four
  subjects per session: `console.{agent}.{session}.in|ctl|out|evt`. The agent comes first
  so a single permission in its JWT covers all its sessions and none of anyone else's;
  the session comes after so a browser can be given exactly one. Outside production only:
  the handler also refuses it here, because this side is the one that knows what would
  be opened.

  The exec is started against `docker.sock` with the connection upgrade the Docker API
  documents, and not by pulling the socket out of docker-py's HTTP response: that way no
  byte is left in that response's buffer, no session takes a thread from the pool that
  deploys and backups share, and backpressure comes for free.

  Output is numbered by byte and the browser confirms how far it has drawn; with more
  than 256 KB unconfirmed the PTY stops being read. The last 256 KB are kept so a
  reconnection picks up where it left off. Opening is answered before the session is
  ready, and the browser asks for `resume` on connect, so nobody has to win a race to
  subscribe first.

  Closing really hangs up the shell: Docker has no call that ends an exec, and cutting
  the connection does not end it — checked against a real daemon. The process leaves its
  pid on entry and the session sends HUP to its group on exit. Limits: 60 s without a
  ping, 30 min idle, 4 h in total, 8 sessions per server.

- **`capabilities` in the heartbeat.** An agent announces `console/1` only if the JWT it
  connected with allows it the console subjects, not based on the file on disk: the
  client reads it on connect and only then.

- `DockerClient.create_exec`, `open_exec_stream`, `resize_exec` and `inspect_exec`, and
  `credentials.grants()` to read a JWT's permissions.

### Fixed
- **A slow synchronous query silenced the whole server.** The NATS client runs a
  subscription's callbacks one after another, so every query to the agent waited behind
  the slowest one until the orchestrator gave up after 30 seconds. Now each one runs in
  its own task.

### Changed
- Tests against real Docker and NATS are marked `docker` and do not run by default, as
  in the orchestrator: `uv run pytest -m docker`.

## [1.26.2] — 2026-08-26

### Fixed
- **Cloning an environment neutralized before its addons existed.** Completes the fix in
  1.26.1, which on its own did not cover the case that matters most.

  `env.clone` imports the data —and neutralizes— at step 55, and clones the repository at
  88. At the moment of neutralizing, the target's addons directory does not exist yet, so
  mounting it did nothing: the production copy still reached staging with its own modules
  untouched.

  Now it neutralizes twice. The first stays where it was, in the import, and immediately
  disables the crons and mail servers of the base modules: that closes the window in which
  a freshly started clone could send real mail. The second runs after cloning the
  repository, with the modules already on disk, and is the one that applies their
  `neutralize.sql`. Neutralizing is idempotent, so repeating it costs nothing.

  A `provision` does not need the second step: its database starts empty and has no
  custom module installed to neutralize.

## [1.26.1] — 2026-08-26

### Fixed
- **Neutralizing left every non-Odoo module untouched.** An environment cloned from
  production claimed to be neutralized, and its custom and OCA modules still had
  production's credentials, crons and mail servers.

  Odoo applies a module's `neutralize.sql` only if it finds that module on disk, and
  drops with a warning —not an error— any `addons_path` entry that is not a real
  directory. The ephemeral container that neutralizes mounted the `odoo.conf`, which
  named `/mnt/extra-addons`, but did not mount that volume: Odoo read the path, did not
  find it, dropped it and neutralized only the base modules. All without failing at any
  point, which is what made it invisible.

  Now both paths —`neutralize_database` and the clone's `db load --neutralize`— mount the
  addons directory and pass an explicit `--addons-path`. The list comes from
  `addons.scan`, the same function that writes the `odoo.conf`, and not from re-reading
  that file: that way it stays correct in an environment whose conf was not rewritten
  after a sync.

  The option goes **before** the subcommand: `odoo db load` parses its own arguments and
  answers `unrecognized arguments: --addons-path` if it comes after. Tests pin both its
  presence and its position.

## [1.26.0] — 2026-08-26

### Changed
- **The agent no longer proposes where an object goes, it only says what it is
  uploading.** It sends the project and the origin along with the environment and the
  file; the key is built by the orchestrator, which knows which organization this server
  belongs to.

  And when confirming an upload it no longer sends the key: the orchestrator reads it from
  the row it wrote itself when signing. A server could close an upload against a path it
  was never given, which was odd to allow with the answer already on record.

- **The file name says what it is**: `20260826T143000Z-scheduled-full.zip` instead of
  `20260826_143000-full.zip`. Sortable, and with the origin visible without opening it or
  cross-checking the database.

### Removed
- `InvalidBackupObjectKeyError` and the prefix check that used it. They existed so one
  environment could not claim another's object, and that can no longer happen now that
  the orchestrator builds the whole key: one this side could object to never reaches it.

## [1.25.0] — 2026-08-26

### Added
- **A retention policy, fixed and system-wide.** Until now an environment kept **a single
  scheduled backup**: the scheduler removed all earlier ones. Whoever found out on Monday
  that something broke on Friday only had last night's, which already contained the
  problem.

  Now three windows are kept — 7 daily, 4 weekly, 3 monthly — plus the last 3 pre-deploy
  and the last 5 manual ones. Over 90 days of daily backups that leaves 11, not 14:
  Monday's is both the latest of its day and of its week, and is kept **once**. Nothing
  is copied to move up a category.

  The class is derived from `created_at`; there is no new column, which was also required
  — the agent's database is created with `generate_schemas(safe=True)` and has no
  migrations, so a new field would never reach an already installed agent. `retention.py`
  is a pure function: no database, no clock, no network, and so testable with made-up
  dates instead of ninety real days.

- **`backup.retention`**, to run the policy over an environment on demand. With
  `dry_run` by default: it answers what it would remove and how much it would free without
  touching anything, which is what makes it safe to point at a fleet that has been keeping
  everything for months.

### Fixed
- **A rollback left bytes nobody saw again.** `EnvRollback` marked the backups of
  discarded revisions with `mark_dropped` directly, without deleting the file: the bytes
  stayed on disk or in the bucket **and** stopped being counted, because usage only adds
  up what is still `completed`. Now it goes through `BackupService.drop`, which removes
  the file and then marks the row.

## [1.24.2] — 2026-08-26

### Changed
- **`orchestrator_url` is configured in one place.** The SDK's `Config` no longer reads it
  from the `[sdk]` table or the environment; now only the agent fills it, from the
  top-level `orchestrator_url` in its `agent.toml`, which is the same address it enrolls
  with and renews credentials with.

  It lived in two places, and that cost an hour of diagnosis in production: the key
  written a few lines below `[sdk]` was assigned by TOML to that section, the SDK read it
  fine, and the agent overwrote it with the empty top-level value. Nothing failed —
  backups simply stayed on the server, and it was only noticed when trying to download
  one.

## [1.24.1] — 2026-08-26

### Fixed
- **An agent that kept the backup on its disk did not say why.** If it had no
  `orchestrator_url`, or could not find its NATS identity, it returned an empty list of
  destinations without logging anything — and a backup that stays on the server on
  purpose is indistinguishable from one that stayed because of a configuration error.
  The difference only showed up when trying to download it.

  Now it says so in each case: what is missing from the configuration, that the
  orchestrator offered no destinations, or which ones it goes to.

## [1.24.0] — 2026-08-26

### Changed
- **An agent no longer has storage credentials.** `S3Config` and the `[sdk.s3]` section
  are gone, and with them the last key that lived in plain text on hardware a customer
  administers. It is the same move DNS made in 1.23.0.

  With one difference: the backup is generated here and it is gigabytes, so the
  orchestrator cannot upload it itself. What it does is sign. `OrchestratorStorage`
  asks where to put a backup, uploads with the URLs it receives and confirms; the
  `BackupBackend` and its `S3Backend` are no longer needed and go entirely.

  `BackupService.create` decides **after** the dump and not before: until the file
  exists there is nothing to place. It uploads to every destination it is given, and one
  answering is enough to count it as stored — a backup should not be lost because the
  third bucket was down. If none answers, it stays on this disk, which is where all of
  them lived before there was anywhere else.

- **Signing is no longer the agent's job.** `query.backup.download_url` and
  `query.backup.multipart_url` are removed from the job registry: the orchestrator holds
  the credentials and signs directly, without a hop over NATS.
  `backup.multipart.complete` still exists, but now it only writes the row — the
  orchestrator already closed the upload. Its args carry `backup_id` because the
  orchestrator has to record the backup before the agent writes anything.

- **`Config` gains `orchestrator_url`** and `BackupRepository.update_status` accepts
  `storage_type`, which is now known at the end and not at the start.

## [1.23.0] — 2026-08-26

### Changed
- **DNS credentials no longer exist on an agent.** The provider token used to sit in
  three places on every server: `agent.toml`, the `proxy_config` row of the agent's
  own SQLite, and the Traefik container's environment as `CF_DNS_API_TOKEN` — all on
  hardware the customer administers. The orchestrator holds one token now and creates
  every record itself.

  `DnsProviderCredentials` is gone from `dooservice_sdk.config`, along with the
  `[sdk.dns]` table and `dns_provider` from `[sdk.proxy]`. `ProxyService.build_provider`
  and `Bootstrap.build_dns_provider` — the `match` from a kind string to a provider
  struct — moved to the orchestrator with the credentials they read. `sdk.py` no longer
  builds a `DnsManager` at all; `EnvironmentService` and `DomainService` no longer take
  one. The `AnyDnsProvider` structs stay in `dooservice_models`, because the
  orchestrator is what builds them now.

- **Certificates are always HTTP-01, and `use_wildcard` is gone.** It only ever chose
  the challenge type: no `acme.domains.main` or `.sans` was emitted anywhere, so every
  host was already getting its own certificate and the flag never bought the wildcard
  it named. What made HTTP-01 unreliable was the record not existing yet when Traefik
  first asked — the orchestrator creates it before the agent is told the hostname, so
  the first attempt succeeds. `dooservice_sdk.proxy.traefik` (`TraefikDnsProvider`) is
  deleted; `ProxyTlsConfig` loses `dns_provider` and `use_wildcard`.

- **A heartbeat reports `server_ip` instead of `base_domain` and `secondary_domains`.**
  The domain was a claim from a machine somebody else has root on. The IP is the
  opposite: a fact only that machine can see, and worth nothing to claim falsely,
  because the zone it would be written into is one no agent can reach.
  `AgentTransport.__init__` takes `server_ip` in their place.

- **`EnvProvisionArgs` and `EnvCloneArgs` carry `primary_domain`, not `base_domain`.**
  The orchestrator decides the whole hostname and sends it down. Deriving it on both
  sides is how a certificate gets requested for one name while the record exists for
  another — a failure that only shows up at the first HTTPS request.

### Added
- **`proxy.configure`**, with `ProxyConfigureArgs` and an SDK handler. How the
  orchestrator tells a running server which domain it serves, over the bus, the way a
  NATS identity already travels. Every field in it is public by construction.
- **`EnvDelete` reports `released_domains`** — the hostnames the environment was
  serving, so the orchestrator can remove the records afterwards. Nothing else knows
  them once the environment is gone.

## [1.22.2] — 2026-08-21

### Fixed
- **The health report's table query was ambiguous and returned nothing.**
  `ERROR: column reference "relname" is ambiguous` — `pg_class` and
  `pg_stat_user_tables` both have one, and the join selected it unqualified. Every
  column in that query names its table now.

  The failure was visible only because 1.22.1 started carrying Postgres's own words
  back: the panel said the database weighed 749 MB and printed the reason it could not
  look inside, which is the difference between a bug somebody can report and one they
  can only describe.

## [1.22.1] — 2026-08-21

### Fixed
- **The database health report says why it failed, and gives up in pieces.** It came
  back `reachable: false` with nothing else — the same "could not read it" that is
  impossible to act on, on a machine nobody is going to log into to read a log.
  Whatever Postgres said now travels back in `error`.

  The size is asked of the cluster rather than of the database, so it answers even
  when the database itself refuses a connection: a report saying "2.6 GB, and here is
  why I could not look inside" beats one saying nothing. The `-F` flag is gone —
  unaligned output already separates columns with `|`, and one flag fewer is one
  fewer thing to be wrong about remotely.

## [1.22.0] — 2026-08-21

### Added
- **`query.db_health`: what is making an Odoo database big.** The agent asks the
  database itself — the heaviest tables by what they occupy on disk, and the handful
  of places Odoo grows without anyone deciding to: `mail_message`,
  `mail_tracking_value`, attachments with no record behind them, `ir_logging`, stuck
  queue jobs.

  Read-only, and deliberately so. Deleting rows from an Odoo database needs to know
  what the data is for — a message somebody still needs, an attachment a custom module
  points at — so this reports and the person who knows the business decides.

  Every check is guarded by `to_regclass`: Odoo installs differ by version and by
  which modules are on, and a report that errors because a table is absent is one that
  only works where it was not needed. A database that cannot be read comes back as
  `reachable: false` rather than an exception, because this is a screen somebody
  opened out of curiosity and it should leave the rest of the page working.

  Asked through `psql` in the Postgres container, the same route the size measurement
  already takes — no new connection and no credentials to hold.

## [1.21.0] — 2026-08-20

### Removed
- **The region work queue.** An agent no longer subscribes to `jobs.region.{region}` or
  `query.region.{region}`, and the orchestrator transport loses `request(region, …)`
  and `dispatch(region, …)` — every job has been addressed to one agent for a while,
  so nothing was publishing there.

  This is not a cleanup: orchestrator 15.0.0 stopped granting those subjects in the
  credentials it mints, because there is no shared pool any more and a region grant
  lets one customer's server take work addressed to another's. An agent that still
  subscribed would fail on its next restart, once it held the narrower credentials.
- `AgentTransport(dedicated=…)`. It selected between the two behaviours; there is only
  one now, and its default was the wrong one — an `agent.toml` that never mentioned it
  got the shared-queue subscription.

### Changed
- A region is telemetry, not an address: it says where the machine is and nothing
  listens on it.

## [1.20.2] — 2026-08-16

### Fixed
- **A submodule pinned outside the default branch could never be checked out**, failing
  with `object not found - no match for id`. libgit2 fetched it by cloning the
  submodule shallowly, which brings the tip of the default branch — but a submodule is
  pinned to an exact commit, and with `branch = v18.2` that commit is not on the
  default branch at all.

  Submodules are left to `git submodule update --init --depth 1`, which knows that a
  depth applies to the pinned commit and not to some branch. Requires `git` on the
  host, which the installer now ensures.
- **A submodule that cannot be fetched costs only itself**, instead of raising through
  the clone and taking DNS, Postgres, the container and the certificate with it.

### Changed
- Submodule credentials go through `core.sshCommand` per submodule rather than a
  pygit2 callback. `GitService.callbacks` is now only the project's own repository.

## [1.20.1] — 2026-08-16

Superseded by 1.20.2. It dropped the shallow fetch to reach the pinned commit, which
cost the full history of every submodule.

## [1.20.0] — 2026-08-15

### Fixed
- **A submodule that refuses no longer destroys the environment around it.** The clone
  raised at 85% of provisioning and the cleanup took DNS, Postgres, the container and
  the certificate with it — over one repository the customer had not granted access to
  yet. Each submodule is attempted on its own now: the ones that come are checked out,
  the rest come back as a list, and the environment survives.

  Holding a key is not the same as being let in. The platform generates a key for
  every submodule so the customer has something to paste, so a key on disk says
  nothing about whether the remote will accept it — only trying does.

### Added
- `submodule.sync` finishes the submodules a clone had to skip, once their keys exist.
  Nothing else moves: no fetch, no reset, no reprovisioning.
- `clone` and `pull` report what they could not reach as `pending_submodules`, so the
  orchestrator can say which repositories still need a human.

### Removed
- **`SubmoduleMissingKeyError`**: it existed to abort a clone over a missing key, which
  is no longer something worth aborting for.

## [1.19.0] — 2026-08-13

### Added
- **Usage carries the environment's name.** Two development environments on one
  project were indistinguishable in anything that reported usage — the same project
  name, the same mode, twice, and no way to tell which was which.

## [1.18.1] — 2026-08-13

### Fixed
- **Agents could not connect.** 1.18.0 shipped `AgentTransport` reverted to a state
  from before credentials-only authentication: it called `auth_options` with three
  arguments against a function that takes one, and every agent crash-looped on start
  with `auth_options() takes 1 positional argument but 3 were given`.

  Nothing here caught it. No test imports its way into `connect()`, so the wrong call
  site type-checked, linted and released; the only place it was visible was
  `journalctl` on a server. There is now a test that reads both transports and checks
  every `auth_options` call against the signature.

## [1.18.0] — 2026-08-13

### Added
- **Agents report what each environment consumes**, on the heartbeat: workers, the
  Postgres database, the container filestore, and backups by where they are kept.
  This is what billing will read, and it is reported rather than asked for — a server
  that is switched off answers no questions, and its data is still occupying disk.

  Production is the database *plus* the filestore. Counting only Postgres understates
  a live Odoo several times over.

  Sizes are measured on a slow cycle and repeated in between, because `du` walks
  every file in a filestore; each reading carries the moment it was taken. A reading
  that fails keeps its previous value rather than reporting zero.

  `AgentHeartbeat.usage` defaults to empty, so an older agent still beats against a
  newer orchestrator.

## [1.17.0] — 2026-08-12

### Removed
- **The dashboard no longer configures an agent.** `query.agent.settings` and
  `agent.settings.set` are gone, with the `agent_settings` table, its repository, and
  `Config.stored_settings()` / `Config.apply()`.

  Everything a server runs on — its domain, its proxy, the DNS account answering for
  it, where its backups go — is settled when the server is installed, and the machine
  needs all of it standing before a screen can reach it: Traefik asks for
  certificates the moment it starts. A configuration screen was always arriving after
  the thing it configured, and having two places that could answer the same question
  meant a restart could disagree with what someone had just set.

  `agent.toml` is the answer again, and the only one.

## [1.16.0] — 2026-08-12

### Changed
- Saving a server's settings applies them to the running daemon, so the next backup
  uses the bucket that was just saved rather than the one the process started with.

---

## [1.16.0] — 2026-08-12

### Changed
- Saving a server's settings applies them to the running daemon, so the next backup
  uses the bucket that was just saved rather than the one the process started with.

---

## [1.15.0] — 2026-08-12

### `dooservice-db-agent`
- `agent_settings`: a single row holding the proxy, DNS and S3 settings this agent
  runs on. `agent.toml` seeds it the first time and is not read again — re-reading
  the file on every boot would undo whatever the dashboard set.

### `dooservice-sdk`
- `Config.stored_settings()` and `Config.apply()`. Sections are replaced whole rather
  than merged field by field, so a value cleared in the dashboard does not quietly
  keep whatever the file happened to have.

### `dooservice-protocol`
- `query.agent.settings` and `agent.settings.set`, with `AgentSettingsSetArgs`.
  Secrets come back masked: a screen needs to know whether a key is set, not what it
  is, and a secret sent blank keeps the stored one rather than clearing it.

---

## [1.14.0] — 2026-08-12

### `dooservice-transport`
- New `credentials` module: the `.creds` document and the only place that knows its
  shape. `render()` builds one, `read_jwt()` and `expires_at()` read it, `write()`
  stores it privately and atomically.

  The format is an agreement between releases that ship separately — the
  orchestrator builds these, the agent reads them — and it was being kept in three
  places. It had already drifted: two functions called `read_jwt`, one accepting a
  bare JWT and raising on failure, the other refusing it and returning `None`. Two
  write helpers too, one of which did not create the parent directory.

### `dooservice-sdk`
- `NatsCredentialsSet` writes through `dooservice_transport.credentials` instead of
  its own copy
- Depends on `dooservice-transport`. That job exists to receive something pushed
  over the bus, so the package that owns the bus is where its format belongs

---

## [1.13.0] — 2026-08-12

Phase 5 of the migration to NATS operator mode: the shared passwords are gone, so
the code that could still use one goes with them.

### `dooservice-transport` — breaking
- `auth_options()` takes only `creds_path`, and raises `MissingCredentialsError`
  when it is empty. There is nothing to fall back to: the server does not accept a
  password, so connecting without credentials is a configuration error worth saying
  out loud rather than a connection that fails later looking like a network fault
- `AgentTransport` and `OrchestratorTransport` drop their `user` and `password`
  parameters

---

## [1.12.1] — 2026-08-12

### `dooservice-transport`
- Declares `nkeys`. `nats-py` imports it lazily — only when connecting with a
  credentials file — so it ships as an optional extra and nothing pulled it in. This
  package is what makes that path reachable, so it owns the dependency. Without it the
  failure lands at connect time, and in the agent's PyInstaller build it lands as
  `No module named 'nkeys'` on a server with no way to install anything

---

## [1.12.0] — 2026-08-11

Phase 3 of the migration to NATS operator mode: the agent side of receiving an
identity. Still inert — an agent only uses issued credentials once a file exists
at `{data_dir}/nats.creds`, and only the orchestrator puts one there.

### `dooservice-protocol`
- `JobKind.NATS_CREDENTIALS_SET` and `NatsCredentialsSetArgs` — a credentials file
  and its expiry, delivered as request-reply so the orchestrator learns whether the
  agent actually stored it. The cutover depends on knowing every agent holds one
- `JobKind` gains `ENV_LOGS`, `DOMAIN_SET`, `DOMAIN_REMOVE`, `DOMAIN_VERIFY` and
  `GIT_PULL`. Their argument structs were always here, but the kinds were not, so the
  orchestrator dispatched them as bare strings from a local `ExtraJobKind`. One catalog

### `dooservice-transport`
- `subjects.agent_inbox_prefix()` — where an agent receives replies and push-consumer
  deliveries. Both sides derive it here: the agent connects with it, the orchestrator
  writes it into the agent's JWT, and a disagreement is an agent that connects and then
  hangs on its first job

### `dooservice-sdk`
- `Config.nats_creds_path` — `{data_dir}/nats.creds`
- New `NatsCredentialsSet` job handler. Writes the file at `0600`, created private
  rather than chmod'ed after, and swaps it into place atomically: an agent interrupted
  mid-write would otherwise hold half a credentials file, which is an agent that cannot
  reconnect and cannot be reached to be fixed

---

## [1.11.0] — 2026-08-11

Phase 1 of the migration to NATS operator mode. Both transports learn to
authenticate with per-identity credentials without losing the user/password path,
so this release changes no behaviour on its own: the switch happens later, when
the server config and the orchestrator's `nats.mode` flip together.

### `dooservice-transport`
- New `auth.py` with `auth_options()` — picks the authentication kwargs for `nats.connect`. A credentials file always wins over a password, so a half-migrated config fails at connect time instead of silently authenticating as the shared user
- `AgentTransport`: new `creds_path` — connect with a `.creds` file (user JWT + nkey seed) instead of the shared password
- `AgentTransport`: new `inbox_prefix` — gives an agent its own reply-inbox subtree, so its JWT can allow that prefix alone instead of every client's `_INBOX.>`. Unset by default, which keeps the current shared prefix
- `AgentTransport`: new `dedicated` — when set, `start()` skips the region inbox and the region query subject. An agent on a customer's own server must never join `workers-<region>`, the shared durable queue carrying every tenant's jobs in that region. Defaults to `False`, so fleet agents are unaffected
- `OrchestratorTransport`: new `creds_path`, same semantics
- First tests in this repo: 7 covering credential precedence and which inboxes each kind of agent subscribes to

### Repo
- `uv.lock` synced to the workspace version — it still declared `1.8.1`

---

## [1.10.0] — 2026-06-21

### `dooservice-protocol`
- `EnvProvisionArgs`: new field `base_workers: int = 1` — fixes new environments always provisioning with 0 Odoo workers

### `dooservice-sdk`
- `EnvironmentService.build_environment()` / `prepare_environment()`: accept `base_workers`, threaded into the new `Environment.config.base_workers` instead of always defaulting to 0
- `EnvironmentService.prepare_clone()`: cloned environments now inherit `base_workers` from the source environment instead of starting at 0
- `EnvProvision` job handler passes `args.base_workers` through to `prepare_environment`

---

## [1.9.0] — 2026-06-20

### `dooservice-models`
- `EnvironmentConfig`: new field `auto_backup_enabled: bool = True` — lets the orchestrator turn off the daily automatic backup for an environment without removing manual backups

### `dooservice-protocol`
- `EnvProvisionArgs`: new field `auto_backup_enabled: bool = True`
- New `BackupPolicyUpdateArgs` struct and `JobKind.ENV_UPDATE_BACKUP_POLICY = "env.update_backup_policy"`

### `dooservice-sdk`
- `EnvProvision`: copies `args.auto_backup_enabled` into the new environment's config
- New `BackupPolicyUpdate` job handler — updates `EnvironmentConfig.auto_backup_enabled` for an existing environment
- Registered `"env.update_backup_policy"` in the jobs registry

---

## [1.8.1] — 2026-06-01

### `dooservice-sdk`
- `EnvironmentService._health_check_passes()`: replaces the raw TLS handshake with an `httpx` GET to `/web/health` — validates SSL cert, Traefik route, and Odoo readiness in one call; fixes the 404 shown on first load when re-creating an instance whose cert was already cached by Traefik

---

## [1.8.0] — 2026-06-01

### `dooservice-models`
- New constants `SSL_READINESS_TIMEOUT_SECONDS = 120` and `SSL_READINESS_POLL_INTERVAL_SECONDS = 5` — control the SSL certificate polling window after container start

### `dooservice-sdk`
- `EnvironmentService.wait_for_ssl()`: polls the environment's primary domain on port 443 via TLS handshake until the Let's Encrypt certificate is ready (or the timeout is reached), then logs a warning and continues without failing the job
- `EnvProvision` and `EnvClone` job handlers: new `"Waiting for SSL certificate"` progress step (82 %) inserted after container start — the URL is guaranteed to be reachable over HTTPS when the job completes

---

## [1.7.0] — 2026-05-26

### `dooservice-models`
- `ProxyConfig`: new `secondary_domains: list[str]` field — proxy can serve environments under multiple root domains
- `ProxyConfig.primary_domain_for()`: accepts optional `base_domain` parameter to assign an environment under a specific root domain instead of the default
- `ProxyConfig.all_base_domains()`: new helper returning `[base_domain] + secondary_domains`
- `ProxyStatus`: new `secondary_domains: list[str]` field
- `ProxyTlsConfig`, `ProxyConfig`, `ProxyStatus`: all fields now use consistent `msgspec.field()` declarations

### `dooservice-sdk`
- `ProxyDefaults` (`config.py`): `secondary_domains: list[str]` field — reads from TOML or `DOOSERVICE_SECONDARY_DOMAINS` env var (JSON array)
- `Bootstrap.configure()`: accepts `secondary_domains: list[str] | None` and persists it to `ProxyConfig`
- `TraefikProxyService.status()`: includes `secondary_domains` in the returned `ProxyStatus`
- `EnvironmentService.configure_dns()`: optional `base_domain: str` parameter — pass one of the secondary domains to assign the environment under that root
- `EnvProvision` and `EnvClone` job handlers: propagate `base_domain` from job args to `configure_dns()`

### `dooservice-protocol`
- `EnvProvisionArgs`: new `base_domain: str = ""` field — orchestrator sets this when provisioning under a secondary domain
- `EnvCloneArgs`: new `base_domain: str = ""` field

### `dooservice-transport`
- `AgentHeartbeat`: new `secondary_domains: list[str]` field — agent reports its configured secondary domains on every heartbeat
- `AgentTransport`: new `secondary_domains` constructor parameter, included in every heartbeat publish

---

## [1.6.0] — 2026-05-24

### `dooservice-transport`
- `AgentHeartbeat`: new optional fields `mem_used_gb: float | None`, `mem_total_gb: float | None` — agent reports raw memory usage alongside the existing percentage
- `AgentTransport.send_heartbeat()`: accepts `mem_used_gb` and `mem_total_gb` parameters

---

## [1.5.0] — 2026-05-24

### `dooservice-transport`
- `AgentHeartbeat`: new optional fields `cpu_percent: float | None`, `mem_percent: float | None`, `disk_used_gb: float | None`, `disk_total_gb: float | None` — agent reports server resource usage on every heartbeat
- `AgentTransport.send_heartbeat()`: accepts the 4 new resource metric parameters and includes them in the published message

---

## [1.4.0] — 2026-05-23

### `dooservice-transport`
- `AgentHeartbeat`: new `uptime_seconds: int = 0`, `last_backup_at: str | None = None`, `last_backup_ok: bool | None = None` fields — agent reports process uptime and last backup status on every heartbeat
- `AgentTransport.send_heartbeat()`: accepts `uptime_seconds`, `last_backup_at`, `last_backup_ok` parameters and includes them in the published message

### `dooservice-db-agent`
- `BackupRepository.get_latest()`: new method — returns the most recent backup record across all environments regardless of status

---

## [1.3.0] — 2026-05-22

### `dooservice-transport`
- `AgentHeartbeat`: new `base_domain: str = ""` field — orchestrator learns each agent's base domain via heartbeat
- `AgentTransport`: new `base_domain` constructor parameter, included in every heartbeat publish

---

## [1.2.2] — 2026-05-22

### Fixed
- `CaptureService`: added `GIN_MODE=release` env var — container was starting in debug mode

---

## [1.2.1] — 2026-05-22

### Fixed
- `CaptureService`: removed `:ro` suffix from `/etc/os-release` volume path — docker-py requires a plain path in the bind field; the suffix caused container creation to fail silently

---

## [1.2.0] — 2026-05-22

### `dooservice-models`
- Added `CAPTURE_IMAGE`, `CAPTURE_CONTAINER_NAME`, `CAPTURE_PORT` constants for the Bluewave Capture screenshot service

### `dooservice-sdk`
- `Config`: new `capture_api_secret` and `capture_hostname` fields, loaded from `DOOSERVICE_CAPTURE_API_SECRET` and `DOOSERVICE_CAPTURE_HOSTNAME` env vars
- `CaptureService`: new bootstrap service managing the Capture container lifecycle — `ensure_running()`, `stop()`, `destroy()`, `status()`; domain is `{hostname}.{base_domain}` where hostname defaults to `socket.gethostname()`
- `Bootstrap`: receives `DnsManager`; wires in `CaptureService`; `ensure_running()` starts the Capture container and creates its DNS A record in Cloudflare automatically; `status()` now returns a 4-tuple including capture status

---

## [1.1.0] — 2026-05-22

### `dooservice-models`
- Renamed memory constants: `ODOO_MEMORY_BASE_MB` → `ODOO_WORKER_BASE_MB`, `ODOO_MEMORY_PER_WORKER_MB` → `ODOO_WORKER_SIZE_MB`, `ODOO_MEMORY_OVERHEAD_FACTOR` → `ODOO_MEMORY_SAFETY`
- Added `ODOO_CPU_SHARES_PER_WORKER = 512` — relative Docker CPU weight per Odoo worker
- `ContainerSpec`: new fields `memswap_limit` and `cpu_shares`

### `dooservice-docker`
- `container_spec_to_kwargs`: passes `memswap_limit` and `cpu_shares` to Docker SDK when set

### `dooservice-sdk`
- Replaced `memory_limit_for_workers()` with `OdooResourceLimits` class: `memory()`, `memswap()`, `cpu_shares()` static methods
- Memory formula now rounds up to the nearest GB instead of returning raw MB
- Swap disabled by default (`memswap_limit = mem_limit`) to prevent latency spikes
- CPU shares wired into `build_spec()` via `ContainerSpec.cpu_shares`

---

## [1.0.0] — 2026-05-22

### `dooservice-sdk`
- `DooServiceSDK`: unified async context manager initialising Docker, SQLite, PgDog, Postgres, DNS manager, and Bootstrap
- `BackupService.drop()`: deletes physical file (S3 or local) and marks record `DROPPED` — record never deleted
- `Bootstrap.configure()`: owns the full proxy setup use case — resolves defaults, builds DNS provider, persists to DB
- `Bootstrap.build_dns_provider()`: builds `AnyDnsProvider` from kind string + credentials

### `dooservice-models`
- Domain structs (`msgspec.Struct`) and `StrEnum` enums for all domain concepts
- `DEFAULT_DATA_DIR = /var/lib/dooservice`
- Docker image constants using `ghcr.io/dooservice/` registry
- Odoo memory formula constants: base 1536 MB + 512 MB/worker × 1.25 safety factor

### `dooservice-db-agent`
- Tortoise ORM models for agent SQLite: projects, environments, backups, deployments, proxy config
- `BackupRepository.list_completed_scheduled()`: returns all completed scheduled backups for an environment
- `BackupRepository.mark_dropped()`: marks record DROPPED without deleting it

### `dooservice-docker`
- Async Docker SDK wrapper with ephemeral container execution for Odoo dump/restore operations

### `dooservice-dns`
- Multi-provider async DNS manager: Cloudflare (token/global key), Route53, DigitalOcean, Hetzner, Linode, GoDaddy, Namecheap, Gandi, OVH, Noop

### `dooservice-s3`
- Async S3 client: upload, download, delete, presigned URLs, multipart upload

### `dooservice-transport`
- `AgentTransport`: NATS JetStream subscription for job inbox, publishes results and heartbeats
- `OrchestratorTransport`: dispatches jobs by region, streams results

### `dooservice-protocol`
- Wire-format structs: `JobSubmit`, `JobProgress`, `JobCompleted`, `JobFailed`, `AgentHeartbeat`, `QueryRequest`, `QueryResponse`
