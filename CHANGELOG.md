# Changelog

All notable changes to the dooservice core packages are documented here.
All packages are versioned together under a single `X.Y.Z` tag.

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
- **gitd abre todas las pull requests de una publicación** (necesita gitd 0.11.0): la del proyecto, hacia la rama que sigue el entorno, y una por cada submódulo que cambió, hacia la rama que `.gitmodules` nombra para él (antes, siempre la rama por defecto). Se enlazan entre sí y dicen que los submódulos se fusionan primero, con merge commit. Se quita el cliente de GitHub propio (`code/pulls.py`).
- **Una rama por sesión de consola** (`dooservice/<entorno>-<sesión>`): publicar otra vez la avanza, sin forzar, y actualiza las mismas pull requests en lugar de abrir otras. Es también como se reintenta una pull request que GitHub no abrió: la publicación dice cuáles salieron y cuáles no (`PublishResult`, `PublishIncompleteError`).
- **Título y descripción obligatorios** y siempre con las reglas: se aceptan también CLN, LINT, REL y MERGE; se rechazan el punto final del título y una firma escrita a mano.
- La descripción lleva «Pedido por <persona>», las pruebas ejecutadas con `dooservice test` en la sesión y la opción de abrirse como borrador (`draft`).
- La consola recibe `DOOSERVICE_IDLE_SECONDS` y `DOOSERVICE_MAX_SECONDS` para que su bienvenida diga sus límites.

### Added
- Evento de consola `published` (`ConsoleEventType.PUBLISHED`, `PublishedPullRequest`): el orquestador lista en el entorno las pull requests publicadas.

### Removed
- El trabajo `code.publish` (`CodePublishArgs`), que nadie mandaba: se publica desde la consola.

## [3.39.0] — 2026-10-28

### Security
- **La contraseña maestra de Odoo ya no es `admin`.** Sin `admin_passwd`, Odoo acepta `admin`, lo primero que prueba cualquier escáner. Cada `odoo.conf` lleva ahora el hash `pbkdf2-sha512` de un secreto aleatorio que se descarta (`MasterPassword.sealed`): nadie la conoce, no está en texto plano y no hace falta, porque el gestor de bases de datos sigue apagado (`list_db = False`). Se conserva en cada reescritura (`KEPT_OPTIONS`). Desarrollo la toma al arrancar el agente; producción en su siguiente despliegue o renovación de imagen.

## [3.38.0] — 2026-10-27

### Fixed
- **Borrar un proyecto o un entorno ya no se queda a medias.** Antes de tocar la base se arrancan Postgres y pgdog si estaban parados; el entorno se marca como borrado al empezar, para que ningún respaldo lo tome aunque algo falle; y cada paso (contenedor, volumen, pgdog, base y roles, registro, archivos, proyecto) se intenta aunque falle el anterior. Si alguno falla, el trabajo termina en error nombrando cuáles (`RemovalIncompleteError`). Antes, un `exec` contra pgdog o Postgres parados (409) cortaba el borrado y el servidor seguía respaldando cada noche un proyecto que ya no existía.
- `PgDogConfig.reload` solo manda la señal a un pgdog en marcha (`DockerClient.container_running`); uno parado lee su configuración al arrancar.
- El latido informa la última copia **terminada** (`BackupRepository.get_latest_finished`, en lugar de `get_latest`): una copia en curso ya no cuenta como fallida.

### Removed
- El modo de la IA de la consola (`ConsoleAiMode`, `ConsoleOpenArgs.ai_mode`, `DOOSERVICE_AI_MODE_CHOSEN`): hay una sola sesión, con el repositorio montado con escritura cuando el proyecto lo tiene. Un orquestador anterior que todavía mande `ai_mode` no rompe nada: el campo se ignora.

## [3.37.0] — 2026-10-18

### Added
- **Respaldos como volcado + lista de archivos** (`dooservice_sdk.backup.incremental`). Un respaldo que sale del servidor es un `.tar` con `base.dump` (`pg_dump -Fc --compress=zstd:3` de la imagen `dooservice-postgres:16`) y `manifest.json`, la lista de los archivos del filestore que había esa noche. Cada archivo del filestore va una sola vez al bucket, en `<org>/<proyecto>/<entorno>/filestore/<ab>/<huella>`; cada noche solo se suben los nuevos. Para un filestore de 8,2 GB: de 7,4 GB por noche a unos 100 MB.
- **Restaurar deja el filestore exactamente como estaba esa noche**: se quedan los archivos que la copia nombra, se bajan los que faltan y se quitan los posteriores. La base se carga con `pg_restore -j` (hasta 4 conexiones, nunca más que los workers del entorno). Restaurar en el mismo entorno ya no cambia el uuid de la base; un clon sí recibe uno nuevo.
- **Clonar sin zip**, desde una copia o desde el entorno tal como está: el volcado se restaura en la base nueva y el filestore se copia de volumen a volumen. Si la copia directa falla, se repite con el zip de siempre.
- **«Descargar» arma el zip de Odoo bajo pedido** (trabajo `backup.export`, capacidad `backup/export`): `dump.sql` y los archivos de esa copia, subido junto a ella; el orquestador lo borra al día.
- **La bóveda sigue recibiendo el zip completo** del primer respaldo nocturno de la semana (`VaultCopy`): caduca por antigüedad y no puede compartir archivos.
- **Limpieza de archivos sin uso**: tras la retención, se borran del bucket los archivos que ninguna copia guardada usa, con 48 h de margen. Un agente que perdió su registro lo reconstruye desde el bucket antes de subir.
- **Entornos eliminados**: un mes después de su último respaldo se borran sus copias y su carpeta `filestore/` (`LeftoverBackups`, en la ronda horaria).
- Cada paso del respaldo se mide (`Backup.steps`) y va en el resultado del trabajo y en el log.
- Migración del agente `0003_filestore_blobs`: qué archivos tiene cada destino de cada entorno.

### Changed
- Las partes de una subida van de 4 en 4 en paralelo; la primera que falla del todo cancela las demás.
- La prueba de restauración de los domingos también lee el formato nuevo (`pg_restore` en una base aparte).
- El zip de siempre se sigue haciendo cuando la copia no sale del servidor, cuando el destino sella lo que recibe (`seal_key`) o cuando algo del formato nuevo falla.

## [3.36.1] — 2026-10-18

### Added
- **Reglas al publicar desde la consola** (`PublishingRules`, gitd ≥ 0.8). Antes de cada `Publish`, el agente fija en gitd: el preset `recommended` de gitd (protege workflows, `CODEOWNERS` y `.gitmodules`; conserva los tests), además `.github/**` protegido, `**/migrations/**` conservado (se puede cambiar, no borrar), 50 archivos como máximo y ramas que empiezan por `dooservice/`; y para `https://github.com/OCA/` y `https://github.com/odoo/`, ningún cambio. gitd revisa cada commit en su pool y rechaza con `POLICY_REFUSED` antes de subir nada; la consola muestra el motivo. Se fijan en cada publicación, así que viajan con el agente.

## [3.36.0] — 2026-10-17

### Added
- **El agente comprueba que cada Odoo de producción responde.** El healthcheck del contenedor pide `/web/health`, que sigue en verde aunque Odoo no pueda abrir su base o cargar sus módulos. Ahora, en cada latido (cada 30 s), el agente pide `/web/login` dentro del contenedor de cada producción en marcha. Seis fallos seguidos (5xx o sin respuesta), o el contenedor marcado `unhealthy`, durante tres minutos, se informan como `failing` en el uso del entorno. Un reinicio o un despliegue no cuentan: mientras el contenedor arranca no se pregunta. Una comprobación que no se puede ejecutar no cuenta como fallo.
- **Página de estado también para el 500 en producción.** El fichero de Traefik define un segundo middleware de errores, `dooservice-status-failed`, para el 500. Solo lo nombran los routers de producción, y solo si el fichero existe, porque nombrar uno inexistente apagaría el router. En desarrollo se sigue viendo la página de error de Odoo con su traceback. Se aplica cuando el contenedor se vuelve a crear (despliegue o imagen nueva).

## [3.35.1] — 2026-10-17

### Fixed
- **El recolector ya no borra carpetas que no son entornos.** La ronda del 16 oct borró en todos los proyectos `deploy_key` y `submodule_keys` (todos los despliegues fallaron con «could not read Username») y carpetas que la gente guardaba junto al proyecto. Ahora solo quita una carpeta con forma de entorno (con `config/odoo.conf`) que no es de nadie; nunca la carpeta del proyecto ni nada más dentro de ella. El historial de la consola solo se borra si su nombre es un UUID de un entorno que ya no existe.
- **Bases y roles, solo con nuestro sufijo exacto.** `db_`, `usr_`, `ro_` y `verify_` se borran solo si lo que sigue son los 8 caracteres hexadecimales que pone la plataforma; `db_clientes` o `usr_contable` se quedan.

## [3.35.0] — 2026-10-17

### Removed
- **La Capa de negocio sale de la plataforma.** Se borran `dooservice_sdk.business` y `dooservice_protocol.business`, los catorce trabajos `business.*` con sus manejadores, la capacidad `business/1`, el puente de Odoo (`dooservice_sdk.bridge`) que solo ella usaba, el montaje de la lectura en la consola de desarrollo (`/opt/dooservice/business`), el aviso a la capa tras cada despliegue y `PlatformModules`, que mantenía al día el módulo `dooservice_brain`.
- `odoo.conf` deja de conservar `dooservice_assistant_key` y `dooservice_assistant_url`: desaparecen en la siguiente reescritura del fichero.

### Added
- **`RetiredBusinessLayer`**: cuando un entorno toma una imagen nueva, se desinstala `dooservice_brain` si está instalado (con `odoo shell` y el botón de desinstalar de Odoo) y se reinicia Odoo; se quitan los permisos del rol `dooservice_brain_reader` y el rol cuando ya no queda ninguno; se borra la copia de prueba `<base>_test` y las carpetas `business` y `brain` junto al proyecto. Lo que ya no está se salta, así que repetirlo no cambia nada.

## [3.34.2] — 2026-10-16

### Fixed
- **Las respuestas del modelo se ajustan a la forma pedida antes de leerlas** (`LenientShape`, guiado por la definición de cada struct). Un texto donde va una lista pasa a lista de uno, una lista donde va un texto se une con comas, un número donde va un texto pasa a texto, un `null` deja el valor por defecto y un texto obligatorio que falta queda vacío. Antes «Proponer procesos» fallaba con `Expected array, got str` en `steps[0].uses_config`. Lo que no se puede ajustar sigue fallando con el sitio exacto.

## [3.34.1] — 2026-10-16

### Fixed
- **Lo que decide la plataforma ya no hace fallar una respuesta del modelo.** Si el modelo escribe en una ficha la versión («1.0»), el estado, el código, `is_core`, el `last_run` de un caso o el `since` de una regla, se descarta antes de leer la respuesta (`PlatformOwned`). Antes, «Proponer procesos» fallaba con `Expected int, got str` en `identity.version`.

## [3.34.0] — 2026-10-16

### Added
- **Capa de negocio** (`dooservice_protocol.business`, `dooservice_sdk.business`, capacidad
  `business/1`): sustituye al cerebro y al asistente. El protocolo fija los conjuntos
  cerrados (áreas, tipos de configuración y de documento, estados de ticket y de cambio,
  roles de los agentes), la ficha de proceso de 11 secciones (`ProcessFormData`), los pasos
  de caso y de configuración (`CaseStep`, `ConfigStep` con su inverso), el contexto de un
  ticket y los argumentos y resultados de cada trabajo `business.*`.
  - `business.read`: lee producción sin IA y la devuelve por área: uso en viñetas contadas y
    configuración con tipo, nombre, valor, origen (módulo, Studio o a mano) y cuántos
    registros apuntan a ella; aparte, lo hecho fuera de un módulo.
  - `business.propose`, `business.cases`: el Cartógrafo redacta las fichas desde la lectura,
    marca como principales las que suman el 80 % de la actividad, descarta una ficha cuyos
    documentos nadie usa, y propone casos que el bridge puede ensayar.
  - `business.classify`, `business.understand`, `business.answer`: Recepción clasifica y
    devuelve lo entendido; Soporte responde solo desde la ficha revisada, lee la forma del
    registro por el bridge en modo lectura (estados, vínculos y banderas, nunca valores) y
    no resuelve una consulta sin un paso que citar.
  - `business.plan`: el Funcional escribe los pasos con su inverso y comprueba cada nombre
    en producción antes de devolverlos: una coincidencia exacta o el paso queda bloqueado
    con su motivo.
  - `business.run`: copia de prueba `<db>_test` hecha dentro de Postgres y neutralizada
    (sin correo, sin tareas, sin pasarelas), reutilizada hasta 6 h; aplica el plan en la
    copia y ensaya los casos en modo test, cada uno deshecho, con la causa de cada fallo:
    interpretación, resultado o error.
  - `business.apply`, `business.undo`: comprueba que producción sigue como en el ensayo,
    hace una copia de la base por el servicio de copias, aplica por el bridge en modo
    apply, verifica paso a paso y relee producción; nada se aplica si producción cambió,
    si un paso está bloqueado o sin la copia previa. Deshacer aplica los inversos.
  - `business.configure`: la clave del asistente a odoo.conf, con reinicio ahora o marcado
    para la ventana, donde la ronda nocturna lo reinicia antes de leer.
  - Una respuesta de la IA que no es el JSON pedido se pide una vez más y después es un
    error claro.
- `business.interview`, `business.template`, `business.compare`: la entrevista guiada, la
  plantilla con marcadores en lugar de nombres propios, y la comparación de una plantilla
  con la lectura de un cliente nuevo.

### Changed
- El rol de lectura conserva su nombre `dooservice_brain_reader` y el módulo de Odoo su
  nombre técnico `dooservice_brain`, para no volver a crearlos en cada servidor.
- La consola de desarrollo monta la lectura del proyecto en `/opt/dooservice/business`
  (`DOOSERVICE_BUSINESS`) en lugar de `/opt/dooservice/brain`.

### Removed
- `dooservice_sdk.brain`, `dooservice_sdk.assistant`, `dooservice_protocol.brain`, los
  trabajos `brain.*` y `assistant.configure`, y las capacidades `brain/ask`,
  `assistant/config`, `brain/build` y `brain/automate`. Con ellos se van los procesos
  redactados en texto, la memoria, las propuestas, las piezas de respuesta y el
  constructor de módulos.

## [3.33.1] — 2026-10-16

### Changed
- El recolector hace su pasada una vez al día, dentro de la ventana de mantenimiento del
  servidor, con los certificados incluidos. «Limpiar ahora» sigue funcionando a cualquier
  hora, pero fuera de la ventana no toca los certificados.

## [3.33.0] — 2026-10-16

### Added
- **Recolector** (`dooservice_sdk.collector`, trabajo `collector.run`, capacidad
  `collector/1`): cada servidor quita lo que ya no es de ningún entorno.
  - Qué limpia:
    - contenedores `odoo_<id>` y sus volúmenes;
    - bridges de consola de sesiones cerradas;
    - bases `db_`, roles `usr_`/`ro_` y sus entradas en pgdog;
    - bases `verify_` cortadas a medias;
    - carpetas de proyectos y entornos, e historial de consola;
    - imágenes sobrantes (el inventario de siempre);
    - filas de despliegues de entornos borrados;
    - certificados de `acme.json` de nombres sin entorno.
  - Las dos fuentes deciden: lo que el orquestador sigue teniendo (`CollectorWanted`) y lo
    que guarda el `agent.db`. Solo se va lo que ninguna conoce.
  - Salvaguardas:
    - edad mínima de una hora;
    - nunca con otro trabajo en marcha;
    - se detiene si fuera a quitar más de la mitad de los entornos del servidor.
  - Ritmo: pasada completa cada 6 h, o al pedirla. Los certificados, una vez al día en la
    ventana: Traefik se para un segundo y solo si hay algo que quitar.
  - Responde `CollectorReport` con todo lo quitado.
- `PlatformModules`: al tomar un entorno su imagen nueva, `dooservice_brain` (y los módulos
  de la plataforma que vengan) se actualiza si la imagen trae otra versión, y el Odoo se
  reinicia. Antes un módulo con campos nuevos dejaba el chat en blanco hasta actualizarlo
  a mano.

### Fixed
- Borrar un proyecto quita también las copias programadas de sus entornos.

## [3.32.1] — 2026-10-16

### Fixed
- **Un servidor entero respondía 404.** Al sustituir el proxy, Docker creaba `certs/` como
  root; el agente no podía escribir `status.yml` y Traefik arrancaba igualmente con el
  middleware `dooservice-status@file` en el entrypoint, lo que apaga todos sus routers.
  Ahora el directorio y el fichero se preparan antes de sustituir el proxy
  (`InfrastructureUpdate.spec_of`), un fallo al escribir se anota y no se propaga
  (`StatusRouting.write`), y el proxy solo lleva el middleware cuando el fichero existe.
  Su etiqueta de settings lo dice (`status-pages` / `no-status-pages`), así que un proxy
  que lo lleva sin fichero se sustituye por uno sin él en la ventana del servidor.

## [3.32.0] — 2026-10-15

### Added
- **Piezas de una respuesta** (`dooservice_sdk.brain.AnswerCards`): además del texto, el
  asistente puede proponer opciones (`choice`, `multi`), un dato que pedir (`field`), un
  borrador de solicitud (`draft`), el diagrama de un proceso revisado (`flow`), un gráfico
  (`chart`) y una tabla corta (`table`). Se guarda solo lo del catálogo, recortado
  (`CARDS_MAX`, opciones 2–6, tabla 8×4); el diagrama se rehace desde el proceso revisado,
  no desde lo que escribió el modelo.
- Un gráfico nombra solo un modelo que el cerebro conoce (`ChartableModels`) y un campo por
  el que agrupar: las cifras las cuenta el Odoo del cliente con el acceso de la persona.
- `AnswerCardKind`, `ChartKind`, `FieldKind` en `dooservice_protocol`; `MemoryKind.FEEDBACK`
  para las valoraciones 👍/👎 de las respuestas, que entran en la memoria del proyecto.

### Changed
- `AskPrompt` explica al modelo el contrato de las piezas y `Answering` las devuelve en
  `cards`; un borrador solo va cuando la respuesta propone una solicitud.

## [3.31.1] — 2026-10-15

### Fixed
- Las tareas programadas y las automatizaciones se leen con los módulos que las traen
  (`CustomQueries.crons`, `CustomQueries.automations`): antes todas parecían hechas a mano
  en Odoo, incluidas las de Odoo y las del asistente.
- «Hecho en Odoo» es solo lo que ningún módulo trajo (`FactsDiff.hand_made`): lo que trae
  un módulo de Odoo o de la plataforma ya no se anota como creado a mano.

## [3.31.0] — 2026-10-15

### Added
- `PlatformConvergence.shared_now` y `JobKind.PLATFORM_APPLY_SHARED`: los contenedores
  compartidos se sustituyen cuando se pide, sin esperar la ventana; las imágenes de Odoo
  de los entornos siguen esperando. `AgentCapability.APPLY_SHARED` (`platform/apply-shared`).

### Fixed
- `JobQueue`: un agente que arranca mientras NATS aún tiene su cola enganchada a la
  conexión anterior espera y vuelve a pedirla (cada 5 s, hasta 3 min) en vez de salir; al
  reinstalar un servidor se reiniciaba en bucle.
- La clave de Conectar se guarda (`connect.key`) y el `odoo.conf` de un entorno nuevo la
  lleva desde su primer arranque (`OdooConf.remembered`); antes esperaba a la ronda
  horaria y a un reinicio.

## [3.30.0] — 2026-10-15

### Added
- **Páginas de estado** (`dooservice_sdk.status`): mientras un Odoo no puede atender, el
  navegador ve qué pasa en lugar del «Bad Gateway» de Traefik. El agente escribe una ficha
  por dirección en `<data_dir>/status/<host>.json` (caso, paso y porcentaje):
  - `JobStatus`: creándose, actualizando, restaurando o arrancando, con el paso y el
    porcentaje de cada trabajo mientras dura (`JOB_CASES`).
  - `StatusRound`: entre trabajos, lo que es cada entorno —detenido, arrancando, sin
    respuesta, dominio propio en verificación—, cada 15 s y al acabar cada trabajo.
  - Mantenimiento mientras la plataforma sustituye un contenedor compartido, y
    «actualizando» mientras renueva la imagen de un entorno en la ventana.
  - `env.delete` con `expired`: la copia temporal caducada lo dice durante 7 días.
- `StatusPageService`: el contenedor `dooservice-status` (componente `status` de la
  plataforma), con las fichas montadas en solo lectura. `StatusPages` lo arranca con el
  agente.
- `StatusRouting`: `status.yml` en el directorio que Traefik vigila, con una ruta comodín
  de prioridad mínima y el middleware de errores 502–504 en el entrypoint. Si la página
  de estado cae, Traefik vuelve a dar su propio error, como antes.
- `DockerClient.labels_of`.

### Changed
- Traefik vigila siempre `/certs` (también con ACME) y lleva `dooservice.spec`: un
  contenedor compartido con otro valor se sustituye en la ventana como si cambiara su
  imagen (`InfrastructureUpdate.same_settings`).
- `INFRASTRUCTURE_ORDER` empieza por `status`.

## [3.29.0] — 2026-10-15

### Added
- **Conectar desde el panel** (`dooservice_sdk.connect.ConnectConfiguration`): la clave
  pública de la plataforma (`dooservice_connect_key`) y `server_wide_modules =
  base,web,dooservice_connect` en el `odoo.conf` de todos los entornos, conservadas en cada
  reescritura (`KEPT_OPTIONS`). Sin reinicio: Odoo las lee al arrancar.
- `AgentCapability.CONNECT` (`connect/1`).

## [3.28.1] — 2026-10-15

### Fixed
- La imagen que corre cada entorno se mide en cada heartbeat (`PlatformConvergence.live`,
  `PlatformReport.live`), no solo en la ronda de la plataforma: un cambio por «Aplicar
  ahora», un despliegue o una vuelta atrás se ve en el panel en el siguiente heartbeat.
- `env.renew_image` devuelve `revision`, la imagen con la que quedó el contenedor.

## [3.28.0] — 2026-10-15

### Changed
- **Los procesos describen cómo trabaja la empresa, no Odoo.** Las instrucciones de la IA
  piden un proceso por flujo real (de la venta al cobro), con las cifras y la configuración
  propias de la empresa en cada paso, y nunca un módulo instalado sin uso ni un paso sin
  evidencia (sin albaranes, sin extractos o sin activos no se mencionan).
- `ProcessEvidence`: un proceso que no se apoya en ningún modelo con registros se descarta.
- «Redactar de nuevo» (`only_changed=False`) describe todo desde cero: los borradores que ya
  no salen se quitan, y los procesos revisados conservan su clave.

### Added
- **Cómo se usa el Odoo, contado** (`UsageQueries`, `UsageFacts`): de las tablas de negocio
  solo `count(*)` agrupado por una columna de estado, tipo o referencia a configuración
  (pedidos por estado, plan y equipo; asientos por tipo, diario, documento, estado de pago,
  moneda y condición; pagos por tipo, diario y método; compras, albaranes, tareas, gastos,
  CRM, TPV, fabricación y soporte), en `usage` de cada modelo. Nunca una persona, un importe
  ni una fecha. El conteo exacto corrige la estimación de filas.
- `FactKind.SETTING`: diarios, planes de suscripción y niveles de seguimiento con su nombre.
- Pruebas: `test_brain_counts_only.py` (de una tabla de negocio solo se cuenta) y
  `test_brain_company_processes.py`.

## [3.27.0] — 2026-10-15

### Added
- **La clave del asistente en odoo.conf** (`assistant.configure`, `AssistantConfiguration`):
  abre la clave del sello y escribe `dooservice_assistant_key` y `dooservice_assistant_url`
  en el `odoo.conf` de producción; vacía, las quita. Con `apply_now` reinicia producción;
  si no, la toma el siguiente despliegue. Toda reescritura de odoo.conf las conserva
  (`OdooConf.kept`), también el refresco al arrancar.
- **Una solicitud construida como módulo** (`brain.build`, `dooservice_sdk.brain.building`):
  la copia de trabajo vuelve al commit del entorno; una base de pruebas
  con su propio rol y los módulos del entorno, sin registros, es lo único que ve la IA;
  la IA escribe `dooservice_request_<n>` con `dooservice-build` en un operador endurecido,
  con la clave solo en el entorno del proceso. Comprobaciones: módulo escrito, sin campos
  `x_`, instala y pasa sus tests en la base de pruebas, instala en la base del entorno
  (que se reinicia para la vista previa). Se cuentan los registros de los modelos de las
  vistas nuevas y se hace commit como Dooservice, salvo que la clave aparezca en lo
  escrito. La base de pruebas, su rol y su entrada de pgdog se borran al terminar.
- `/opt/dooservice/addons` va al final del `addons_path` de todo entorno: ahí trae la
  imagen `dooservice_brain`. Odoo salta la carpeta si una imagen anterior no la tiene.
- `DockerClient.run_command` acepta variables de entorno solo para ese proceso.
- **Automatizar y adoptar** en `brain.build`: se construyen `view`, `automate` y `adopt`;
  `build` falla sin llamar al modelo. Cada tipo lleva sus instrucciones
  (`BuildInstructions`). Para `automate` y `adopt`, la construcción falla si el entorno
  tiene correo saliente activo, y las tareas programadas y automatizaciones que trae el
  módulo se desactivan en la base del entorno, por sus XML ids, antes de reiniciarlo
  (`ModuleQuiet`).
- **Adoptar lo hecho a mano** (`adopt`, `BrainBuildArgs.facts`): solo cuenta lo que la
  última lectura vio hecho a mano (campos `manual`, registros sin módulo; automatizaciones
  y tareas se comprueban en la base del entorno por sus XML ids, `__export__` incluido).
  La IA recibe la definición completa de cada cosa (`AdoptedDetails`: la fila del campo
  con sus opciones, la del registro y la acción que ejecuta), porque la sesión no tiene
  herramientas del cerebro. Los campos adoptados conservan su nombre `x_`, el único caso
  permitido. Antes y después de instalar se comparan el número de filas y una suma de
  comprobación de cada valor adoptado (`AdoptedFingerprint`); si cambia algo, no hay
  commit. Solo sale si coinciden, nunca un valor.
- **El código hecho a mano nunca llega a la IA**: al adoptar, el código de las acciones y
  automatizaciones, los dominios y los cálculos escritos a mano se sustituyen por un
  marcador por registro y columna (`DOOSERVICE_ADOPTED_CODE_…`). La IA deja cada marcador
  en el XML y la plataforma pone el original en su sitio, escapado con `xml.sax.saxutils`
  (`AdoptedCodeRestore`); si falta uno, queda fuera del XML o aparece uno que no se dio, la
  construcción falla sin commit. Sobre lo copiado se buscan señales de secretos (palabras
  como password o token, direcciones con usuario y contraseña, cadenas largas de aspecto
  aleatorio) y se devuelven en `BrainBuildResult.secret_hints` por registro y línea, nunca
  el valor; no detienen la construcción.
- **Propuestas del cerebro** (`brain.propose`, `brain.proposal`, `BrainProposing`,
  `BrainProposals`): la IA lee la memoria (sin respuesta, solicitudes, cambios a mano,
  decisiones, incidentes y notas) y los procesos, y propone revisar un proceso, construir
  algo (`view` o `automate`) o adoptar lo hecho a mano. Cada propuesta cita las entradas
  de memoria o los procesos en que se apoya, o se descarta; nunca se repite una con el
  mismo tipo y título. Se guardan en `brain/proposals.json`, se leen con
  `brain.read part=proposals` y una consultora las toma o las descarta. Sin nada en la
  memoria no se llama al modelo.

### Changed
- `OdooConf.read_project_paths`: las rutas del proyecto sin las de Odoo ni la plataforma,
  para saber si cambiaron al actualizar código.

## [3.26.0] — 2026-10-15

### Added
- **El cliente pregunta al cerebro** (`brain.ask`, `BrainAnswering`): la IA responde solo con
  los procesos revisados, sin ids de hechos ni registros, y cita los pasos en que se apoya;
  una fuente que no existe se descarta y una respuesta sin fuentes no cuenta como
  encontrada. Sin nada revisado no se llama al modelo. Lo que no supo responder queda en la
  memoria del servidor como `unanswered`, para que la consultora lo vea.
- **Una solicitud se lee de vuelta antes de enviarse** (`brain.understand`,
  `RequestUnderstanding`): título, resumen, tipo (`BrainRequestKind`: `view`, `automate`,
  `build`) y el modelo al que se refiere, con cuántos registros tenía en la última lectura.
  Un tipo que no sea uno de los tres se toma como `build`, y un modelo que este Odoo no
  tiene se descarta.
- Protocolo: `BrainAskArgs`, `BrainUnderstandArgs`, `BrainTurn`, `BrainTurnRole`,
  `ProcessState`, `MemoryKind.UNANSWERED`, `AgentCapability.BRAIN_ASK` (`brain/ask`),
  `QUESTION_MAX_CHARACTERS` y `HISTORY_TURNS_MAX`.

### Changed
- `ReplyJson` y `OpenedAccount` reúnen lo que comparten los borradores, las preguntas y las
  solicitudes: sacar el JSON de la respuesta y abrir la cuenta sellada en memoria.
- Los estados de un proceso son `ProcessState` en lugar de textos sueltos.

## [3.25.1] — 2026-10-14

### Added
- `SealedAiAccount.max_output_tokens`: lo más que puede escribir una respuesta, que el
  orquestador elige por tarea para que ninguna llamada dispare la factura. El agente lo
  usa con Anthropic y con los servicios compatibles con OpenAI; con 0, de un orquestador
  anterior, conserva su propio techo.

## [3.25.0] — 2026-10-15

### Added
- **El cerebro del proyecto** (`dooservice_sdk.brain`). Trabajos nuevos `brain.facts`,
  `brain.read`, `brain.draft`, `brain.review` y `brain.note` (`dooservice_protocol.brain`).
  - Los hechos se leen de producción en una sesión de solo lectura de PostgreSQL y del
    código desplegado (con `ast` y `defusedxml`): módulos y su origen, modelos con datos,
    campos propios y hechos a mano, automatizaciones, tareas programadas, acciones,
    grupos, reglas, integraciones y lo que define cada módulo propio. Nunca registros,
    datos personales ni secretos: cada columna se nombra una a una.
  - Se guardan en `{projects_dir}/{proyecto}/brain/` con 14 lecturas anteriores, la
    diferencia con la última, los procesos y la memoria.
  - Se leen cada noche en la ventana de mantenimiento (`BrainNightly`), después de cada
    despliegue a producción (`git.pull`, `submodule.sync`) y a petición.
  - `brain.draft` redacta los procesos con la cuenta de IA que trae el trabajo, con la
    clave sellada para el servidor y abierta solo en memoria; devuelve los tokens usados.
  - Las consolas de desarrollo montan el cerebro en solo lectura en `/opt/dooservice/brain`.
- Dependencia nueva del SDK: `defusedxml`.
- `AgentCapability` (`dooservice_protocol`): las capacidades que anuncia el agente, una sola
  lista para el agente y el orquestador, con los mismos textos de siempre;
  `OPERATOR_CAPABILITY_PREFIX` para las de cada versión de Odoo.
- `dooservice_protocol.constants`: lo que el agente y el orquestador tienen que medir igual,
  definido una vez (`NOTE_MAX_CHARACTERS`, `SUSPICIOUS_RATIO`, `JUDGED_FROM_BYTES`,
  `AGENT_RESTARTED`), y `FactKind` para los tipos de hecho del cerebro.

### Changed
- **El cerebro lee producción como `dooservice_brain_reader`**, un rol sin inicio de sesión
  con permiso de lectura solo sobre las columnas que consulta (`READABLE_COLUMNS`). La
  sesión de solo lectura toma ese rol antes de la primera pregunta: cualquier otra
  columna, un nombre, un importe o una contraseña, la rechaza el propio PostgreSQL. Los
  permisos se renuevan antes de cada lectura.
- El origen de un módulo es Odoo, propio o submódulo; el submódulo lleva su repositorio.
  Fuera la regla que distinguía OCA por el autor del manifiesto.
- **Un `constants.py` por paquete.** Las constantes de cada paquete viven juntas en su
  `constants.py` en lugar de arriba de cada fichero; las que tenían el mismo nombre con
  valores distintos se renombran (`REMOUNT_COLOURS`, `IMAGE_COLOURS`…).

### Removed
- `dooservice_sdk.backup.capabilities` y `dooservice_sdk.console.CAPABILITY`: sus valores son
  `AgentCapability`.

## [3.24.1] — 2026-10-14

### Fixed
- **La prueba de restauración ya no depende de que la contraseña del superusuario coincida
  con la configuración.** El rol `dooservice_admin` conserva la contraseña con la que se
  creó su volumen, y la prueba —la única conexión por red que la usa— entraba con la de
  la configuración: donde no coincidían, fallaba cada domingo. Antes de entrar, la prueba
  fija la contraseña del rol a la configurada por el socket local del contenedor, donde
  no se pide ninguna. Cubre también a un servidor cuya configuración no nombraba una y
  ahora recibe la suya (3.23.0).

## [3.24.0] — 2026-10-14

### Changed
- **Sin funciones sueltas**: lo que eran funciones de módulo vive en una clase pequeña con
  su nombre: `Subjects`, `CredentialsFile`, `AuthOptions`, `OdooConf`, `OdooContainer`,
  `ModuleScan`, `SafePaths`, `BridgeRuntime`, `NoProgress`, `ContainerPayload`, `Frames`,
  `GitdRefusal`, `PendingSubmodules`, `CnameResolver`, `DnsManagerFactory` y
  `AgentDatabase`. Los métodos conservan su nombre (`Subjects.query_inbox_agent`,
  `CredentialsFile.read_jwt`…).
- **Sin expresiones regulares**: las reglas del `.git` que devuelve una consola
  (`GitConfigRules`), el nombre de un entorno, el id de sesión y el idioma de la consola
  usan métodos de texto. Comprobadas contra las regex anteriores en 200 000 casos.
- Los tests que leían código o pantallas con regex usan `ast` y un lector de secuencias
  de escape; tests y docstrings en inglés.

### Fixed
- **`gitd.history` se perdía siempre** al devolver una consola su copia de trabajo: su
  regla (`full` o `tips`) existía, pero la lista de claves conservadas no la incluía.

## [3.23.0] — 2026-10-14

### Security
- **La contraseña del superusuario de PostgreSQL ya no tiene un valor por defecto
  conocido.** Si la configuración del agente no nombra una, el servidor genera una
  aleatoria (`secrets.token_hex(32)`) la primera vez que la necesita, la guarda en
  `{data_dir}/secrets/postgres-superuser` (0600) y usa siempre esa. Nadie tiene que
  escribirla y dos servidores nunca comparten la misma. La que trae la configuración
  sigue mandando.

### Changed
- **El agente escucha a través de protocolos pequeños** (`dooservice_transport.inboxes`,
  `dooservice_sdk.console.bus`): lo que usa de NATS, nada más. `AgentTransport.listen()`
  recibe la conexión y el stream.
- `CutOffJobs` recibe el deshacer del entorno en vez del SDK entero; `PostgresMajor` y
  `ReadRefusal` son clases propias.
- `DockerClient.run_command` dice qué pasó cuando un comando termina sin código de salida
  (`CommandGaveNoResultError`) en vez de suponerlo.
- Tipos propios para `nkeys` y para lo que el puente usa de Odoo (`typings/`).
- **Cero avisos de lint, tipos y formato**, sin un solo `noqa`, `type: ignore`,
  `pyright: ignore` ni `cast`; los tests usan las clases reales con lo justo sustituido.
  `make check` ejecuta lint, formato, tipos y tests; el CI de cada push y el del release
  ejecutan exactamente eso.

### Removed
- `DEFAULT_PG_SUPERUSER_PASSWORD`, excepciones de ruff copiadas de otro proyecto y los
  separadores de sección.

## [3.22.2] — 2026-10-13

### Fixed
- **La prueba de restauración ya no falla en copias sanas.** El `pg_dump` de las imágenes
  de Odoo es el 18 y escribe `SET transaction_timeout = 0;`, un ajuste que el PostgreSQL 16
  de la plataforma no tiene: esa línea da un error y todo lo demás se restaura. La prueba
  contaba ese error y marcaba fallida cada copia, aunque la restauración real de Odoo
  pasa por encima de él (`psql` sin `ON_ERROR_STOP`). Ahora no lo cuenta, y cualquier otro
  error queda en el detalle de la prueba con su texto, hasta tres.

## [3.22.1] — 2026-10-13

### Fixed
- **Un fallo que no es de acceso ya no culpa a la clave del proyecto.** `GitdFetch` solo
  responde «could not read … with the key at …» (`RepositoryNotReadError`) cuando gitd dice
  que el acceso falló (`REASON_AUTH_REQUIRED`, `REASON_AUTH_REFUSED`, `REASON_NOT_FOUND`).
  Cualquier otro fallo llega como gitd lo reportó: el repositorio y lo que git dijo. Un
  submódulo que git no pudo traer salía como si la clave del repositorio principal no
  sirviera.

## [3.22.0] — 2026-10-13

### Removed
- **`ReleaseManifest.internal_servers`**: solo servía para que el panel mostrara la etapa de
  cada servidor, y esa tarjeta ya no existe. `canary` sigue: es lo que dice a un servidor
  nombrado que la plataforma ya le llegó.
- **El anillo `internal`** (`Ring.INTERNAL`): ninguna plataforma lo usa desde que el primer
  anillo es `canary`. Un manifiesto firmado con ese anillo ya no se puede leer.

## [3.21.0] — 2026-10-13

### Changed
- **Las versiones de Odoo salen de la plataforma.** `PlatformImages.odoo_versions` son las
  claves de `odoo`, de la más nueva a la más vieja, y `latest_odoo` la más nueva que Odoo
  ya lanzó; `PlatformImages.preview` lista las que aún no, construidas para probarlas. Una
  versión existe en cuanto tiene imagen en el manifiesto: ningún otro sitio la escribe.
- **Ninguna versión de Odoo se da por supuesta.** `ProjectCreateArgs.odoo_version`,
  `Project.odoo_version` y `Environment.odoo_version` pasan de `"19.0"` a vacío, y
  `ProjectService.build_project` / `create` la exigen: sin ella responden
  `OdooVersionMissingError`. La columna de la base del agente no cambia: siempre se
  escribe la versión recibida.

## [3.20.0] — 2026-10-12

### Changed
- **Una consola en producción lee con un usuario de base de datos propio**
  (`console/read_role.py`, `console/production_access.py`): el agente lo crea al abrir la
  sesión, con contraseña nueva, `SELECT` sobre las tablas del entorno y nada más, lo da
  de alta en PgDog, y lo borra con todo lo concedido al cerrarla. Sin cambios permitidos
  la base rechaza cualquier escritura, venga de la herramienta que venga; `PGOPTIONS` no
  bastaba, porque Odoo abre sus transacciones en lectura y escritura explícitamente.
- **Permitir cambios deja las credenciales del entorno, no solo la hora**
  (`write-credentials` en el directorio de control, que el contenedor solo puede leer),
  y el propio agente las retira al vencer el plazo, aunque nadie se lo diga.
- Odoo 19 borra al arrancar la fila `base.partially_updated_database` de
  `ir_config_parameter`: el usuario de la consola puede borrar esa fila y ninguna otra,
  por seguridad por filas en esa tabla, que nunca se aplica a su dueño.

### Added
- `PgDogConfig.add_user` / `remove_user`; `PostgresProvisioning.sql(database=…)`.

## [3.19.0] — 2026-10-12

### Added
- **Consolas en producción, cuando el orquestador lo pide** (`ConsoleOpenArgs.production`,
  `production_ai`): el agente abre un entorno de producción solo si la petición dice que
  lo es, las herramientas de IA solo si la organización las permite, siempre sin el
  repositorio ni publicación, con todas las conexiones de la base en solo lectura
  (`PGOPTIONS`) y como mucho media hora, diez minutos sin actividad.
- **Permitir cambios por un tiempo** (`console.allow_changes`, `ConsoleAllowChangesArgs`):
  el agente escribe hasta cuándo en el directorio de control de la sesión
  (`changes-until`), donde lo leen las herramientas de la consola.
- **Lo que se ejecuta en producción queda registrado** (`ControlAction.RECORD`,
  `ConsoleEventType.COMMAND`): la consola lo envía por su canal de control y el agente
  lo publica como evento de la sesión para que el orquestador lo guarde.

## [3.18.0] — 2026-10-11

### Added
- **Clonar desde una copia de seguridad** (`EnvCloneArgs.backup_id`, `origin`;
  `backup/cloning.py`): el clon toma una copia completa del entorno en lugar de
  exportarlo como está. La copia tiene que ser del entorno clonado, estar completada,
  ser completa (una de solo base de datos no lleva adjuntos) y coincidir con su huella;
  si no, se rechaza antes de crear nada. El fichero descargado se borra al cargarlo. El
  agente lo anuncia con `clone/from-backup` (`CLONE_CAPABILITY`).

## [3.17.0] — 2026-10-11

### Added
- **Una plataforma dice cuándo se hizo** (`ReleaseManifest.platform_at`, `made_at()`): las
  plataformas se llaman ahora por su mes y su número (`2026.10.3`), y el nombre ya no es
  la fecha. `made_at()` la lee de `platform_at` o, en las de antes, del nombre. Los
  agentes instalados ignoran el campo.

### Changed
- Prueba guardiana de las migraciones del agente: una columna obligatoria sin
  `db_default` no pasa.

## [3.16.1] — 2026-10-11

### Fixed
- **La prueba de restauración semanal entra como el superusuario de la plataforma**
  (`dooservice_admin`). Entraba como `postgres`, un rol que ningún servidor tiene, y la
  primera prueba de cada servidor falló sin llegar a restaurar nada.

## [3.16.0] — 2026-10-10

### Added
- **La lista de backups dice por qué se conserva cada uno** (`backup/keeping.py`):
  diaria, semanal, mensual, manual, previa a despliegue, en revisión o mínimo de
  seguridad, con la misma política que decide qué se elimina. También dice si el fichero
  sigue en el servidor (`backup/listing.py`).
- **Restaurar desde un origen elegido** (`BackupOrigin`: servidor, principal o
  inmutable). Una copia pedida a otra ubicación se descarga junto a la que guarda el
  servidor, sin sustituirla. El agente lo anuncia con `backup/origin`.

### Changed
- `Windows.each()` dice qué guarda cada ventana; `BackupService.policy()` reúne la
  política de un entorno para la retención y para la lista.

## [3.15.1] — 2026-10-10

### Fixed
- **La migración `0002` del agente ya no impide arrancar a un servidor con backups.** La
  columna `sha256` se añadía sin valor por defecto en la base, y SQLite no añade una
  columna `NOT NULL` así a una tabla con filas: el agente 1.102.0 no arrancaba y la
  actualización se deshacía. Ahora lleva `db_default=""`, y la prueba de la migración
  parte de una tabla con un backup guardado.

## [3.15.0] — 2026-10-10

### Added
- **Retención nueva** (`backup/retention.py`, `windows.py`, `suspicion.py`). El predeploy
  caduca por tiempo: 24 h en producción, 6 h en desarrollo y 72 h si el despliegue
  falló, como máximo 3 a la vez. Manuales: 3 en producción y 2 en desarrollo. Una copia
  de una décima parte o menos que la anterior del mismo tipo no ocupa hueco y se conserva
  una semana; tres seguidas del nuevo tamaño son lo normal. En producción quedan siempre
  2 copias buenas completas.
- **Huella SHA-256** de cada backup al crearlo (migración del agente `0002`), enviada al
  orquestador y comprobada antes de restaurar.
- **`BackupUpkeep`**: reenvía durante 24 h las copias que no subieron, y libera las copias
  locales de backups ya guardados cuando queda menos de un tercio del disco.
- **La última nocturna se queda también en el disco** una vez guardada en remoto, si el
  disco lo permite; la restauración la usa sin descargar.
- **`PreDeployBackup`**: reutiliza un backup de menos de 15 minutos; en desarrollo no sale
  del servidor.
- **Restauración de prueba** (`backup.verify`, `BackupVerification`): carga `dump.sql` en
  una base aparte directamente en PostgreSQL, cuenta tablas y usuarios y la borra.
- **Copias selladas** (`dooservice_transport.sealed_backup`): cifrado por partes con una
  clave por organización, para subir y descargar en streaming.
- `StorageClient.objects()` para listar un bucket.

### Changed
- **Un backup solo se marca retirado cuando sus copias remotas se borraron**; si no, la
  ronda siguiente lo intenta otra vez. Antes se marcaba igual y el objeto quedaba en el
  bucket sin registro.
- **El log de subida dice el error real** (`Failure`): el tipo del fallo y el código y el
  mensaje del proveedor. Antes, un corte de conexión salía en blanco.
- Se retira `latest_only` de la retención y del protocolo.

## [3.14.2] — 2026-10-10

### Added
- **Reglas de los pull requests escritos en la consola** (`code/pull_rules.py`): título
  `[TAG] modulo: resumen` (etiquetas de Odoo, módulos en minúscula, 80 caracteres como
  máximo) y descripción con `Resumen`, `Motivo`, `Cambios`, `Cómo probar`, `Despliegue`,
  `Riesgos` y `Referencias`, en ese orden y en el idioma de quien publica (en inglés si no
  es español). Se comprueban antes de empujar nada; si no se cumplen, `PullRulesError`
  dice qué falla y trae la plantilla.

### Changed
- **Cada pull request termina con «🤖 Generado con Dooservice»** (o «Generated with
  Dooservice»), en el idioma de quien publica, también el de cada submódulo. El texto
  generado desde los commits ya no dice «con dooservice».

## [3.14.1] — 2026-10-10

### Fixed
- **PostgreSQL se vuelve a actualizar dentro de su versión mayor.** La comprobación de que la
  imagen fijada no cambia de mayor cortaba la etiqueta por el punto, y las etiquetas fechadas
  (`16-20261009-3`) no lo llevan: comparaba `16` con `16-20261009-3`, lo tomaba por otra
  mayor y se negaba, sin tocar el contenedor. `InfrastructureUpdate.major_of` lee `16`,
  `16.4` y `16-20261009-3` como 16.

## [3.14.0] — 2026-10-10

### Added
- **`ReleaseManifest.internal_servers`**: todos los servidores de los anillos `internal` y
  `canary`, en el anillo que esté la plataforma. `canary` solo nombra a los que ya alcanzó, y
  con eso el panel mostraba a un servidor de prueba como «Acceso anticipado» mientras la
  plataforma seguía en `internal`. Los agentes anteriores ignoran el campo.

## [3.13.0] — 2026-10-09

### Added
- **`platform.requested.RequestedPlatform`**: la plataforma que alguien pidió con «Actualizar
  ahora», apuntada por el agente en `update/requested-platform`. Su ronda la da por alcanzada
  aunque el anillo no haya llegado al servidor, y solo esa: la siguiente va por anillos. Lo
  que corta servicio sigue esperando a la ventana de mantenimiento.

## [3.12.0] — 2026-10-09

Los entornos de desarrollo dejan de congelarse.

### Fixed
- **`odoo.conf` ya no lleva `dbfilter`.** Con `db_name` y un filtro a la vez, Odoo lista las
  bases del servidor —una conexión a `postgres`— en cada petición sin sesión: bots, `/`,
  estáticos y el health check. PgDog da tres de esas por entorno, y un Odoo sin workers (los
  de desarrollo) esperaba la cuarta con todas sus peticiones detrás, congelado 15 s cada vez
  hasta llenar su pool. Con solo `db_name` Odoo no lista nada y sigue sirviendo solo esa
  base. El filtro entró el 17 de septiembre, cuando se corrigió su nombre (`db_filter`), que
  Odoo ignoraba.

### Added
- **`environments.conf_refresh.ConfRefresh`**: al arrancar el agente, el `odoo.conf` de cada
  entorno activo se reescribe si difiere del que escribe esta versión. Los de desarrollo se
  reinician en el momento; los de producción toman el fichero nuevo en su próximo despliegue
  o renovación de imagen, nunca por sorpresa.

## [3.11.0] — 2026-10-09

Los horarios de actualización de cada servidor se ponen desde el panel.

### Added
- **`UpdateSchedule` y `UpdateWindow`** (`dooservice_transport.protocol.update_schedule`): zona
  horaria, actualizaciones automáticas, ventana de mantenimiento (la que corta servicio:
  PostgreSQL, PgDog, Traefik y recrear los entornos con su imagen nueva) y ventana del agente
  (su reinicio, que no corta nada; sin ella, a cualquier hora sin trabajos). Por defecto: zona
  del sistema, automáticas, mantenimiento 02:00–05:00 y sin ventana de agente.
- **`AgentSettingsArgs.schedule`**: el horario que manda el orquestador. El agente lo guarda
  en `data_dir/update/schedule.json` (`dooservice_sdk.platform.schedule.ScheduleFile`), que
  leen su ronda de plataforma y el actualizador; una zona que el sistema no conoce se rechaza.
- **`UpdateClock`**: la hora en la zona del horario, con horario de verano y ventanas que
  cruzan la medianoche, y la zona del sistema.
- `PlatformState.schedule` y `PlatformState.system_timezone` en el latido.
- **`ReleaseManifest.notes`** (`ReleaseNote`): las novedades para el cliente de cada versión
  del agente y de cada build de las imágenes (`kind`), con la plataforma con la que llegaron y
  una lista de líneas por idioma (`es`, `en`). Van firmadas con el resto, así que nadie puede
  colar texto en el panel de los clientes; cada manifiesto conserva las anteriores y añade las
  suyas.
- **`Ring.minimum_hours`** y `RING_MINIMUM_HOURS`: lo mínimo que una plataforma pasa en cada
  anillo (2, 24 y 48 horas), que antes solo sabía el workflow del agente; con ellas el
  orquestador estima cuándo llega a cada etapa.

## [3.10.1] — 2026-10-09

### Fixed
- Las pruebas del diario de trabajos y de la reversión pasan la comprobación de tipos. Con
  ellas falló el release de 3.10.0, que se quedó sin su página en GitHub; el código es el
  mismo.

## [3.10.0] — 2026-10-09

Un trabajo cortado por un reinicio del agente ya no se queda «en curso» para siempre ni deja
nada a medias en el servidor.

### Added
- **Diario de trabajos** (`dooservice_sdk.jobs.journal.JobJournal`): cada trabajo deja una
  entrada en `data_dir/jobs/running` al empezar, apunta qué entorno está creando y qué
  ficheros temporales deja, y la quita al terminar. Un trabajo cancelado conserva la suya.
- **`WorkflowDispatcher.settle_cut_off`**: al arrancar, cada trabajo que el proceso anterior
  dejó sin terminar se resuelve una vez. Si ya había guardado su entorno se informa como
  completado; si no, se deshace lo que creaba y se informa como fallido. La entrada solo se
  borra cuando el informe sale, así que con el orquestador caído se resuelve al siguiente
  arranque.
- `WorkflowDispatcher.running` (los trabajos en marcha) y `on_change`, que avisa cuando cambia.
- **`AgentHeartbeat.running_jobs`**: los ids de los trabajos que el agente está ejecutando.
  `None` en agentes más antiguos.
- `JobContext.creating(environment)` y `JobContext.leaving(path)`.

### Changed
- **Un aprovisionamiento o una clonación fallidos se deshacen enteros**
  (`environments.rollback.EnvironmentRollback`): el contenedor, el volumen `odoo_data_…`, la
  entrada de PgDog, la base y su usuario, el rol antiguo de casos, la carpeta del entorno y la
  copia temporal de la clonación. Antes quedaban el volumen, la carpeta y la copia. Cada paso
  se intenta aunque falle otro, y la carpeta solo se borra si ningún entorno guardado del
  proyecto se llama igual.

## [3.9.0] — 2026-10-09

La consola abre la IA para lo que se eligió: código o funcional.

### Added
- **`ConsoleOpenArgs.ai_mode`** (`ConsoleAiMode.CODE` | `FUNCTIONAL`, por defecto `code`): el
  contenedor de la consola lo recibe como `DOOSERVICE_AI_MODE_CHOSEN`.

### Changed
- **En modo funcional el repositorio se monta en solo lectura**: la IA no escribe código
  aunque lo intente, no basta con decírselo.
- La prueba de punta a punta de la consola usa `ODOO_ADDONS_DIR` (`/mnt/addons`), donde se
  monta el repositorio, y no `/mnt/extra-addons`.

## [3.8.0] — 2026-10-10

Las imágenes de la plataforma, coherentes de punta a punta: cada imagen tiene un estado
conocido en el servidor, nada se borra mientras se use y el latido dice con verdad dónde está
cada servidor. Todo lo nuevo del latido son campos con valor por defecto.

### Added
- **El latido dice qué revisión corre cada cosa:** `adopted` (la plataforma con la que se
  crea todo lo nuevo, antes de que `applied` diga que el resto la alcanzó), la revisión de
  cada pieza compartida y la fijada (`revision`, `pinned`), la de cada entorno
  (`environment_revisions`) y la fijada para cada versión de Odoo (`odoo_revisions`).
- **Inventario de imágenes** (`dooservice_sdk.platform.inventory`): cada imagen de la
  plataforma en el servidor, fijada, anterior, en uso o sobrante, y `clean` para borrar solo lo
  sobrante. Solo mira los repositorios de la plataforma y, de los ajenos, lo que una plataforma
  fijó: nunca otro Traefik ni las imágenes del orquestador.
- `DockerClient.remove_unused`, `in_use`, `ids_in_use`, `every_image`, `image_name_of`, `tag_of`.

### Changed
- **Solo Odoo y Postgres guardan su imagen anterior** para volver atrás; las consolas,
  Traefik y PgDog viejos se borran en cuanto nadie los usa.
- **Un entorno nuevo se rechaza antes de llenar el disco**: si su imagen de Odoo no está aquí
  y quedan menos de 5 GB, falla con `NotEnoughDiskError` y lo dice.
- Las imágenes de consola se descargan al arrancar el agente y en cada vuelta de la
  plataforma, no en un refresco aparte.

### Fixed
- **Un entorno que no arranca con la imagen nueva ya no se reintenta cada noche.** Al volver
  a la imagen que tenía se apuntaba el rechazo con un digest vacío, así que nunca constaba.
- **El agente ya no quita el nombre de una imagen que usa un contenedor.** Al adoptar una
  plataforma quitaba los nombres viejos (`dooservice-postgres:16`, `dooservice-odoo:19.0`…)
  aunque un contenedor en marcha los usara, y `docker ps` pasaba a mostrar un id.
- **El latido dice «descargando» mientras descarga**, en vez de «al día» a mitad de vuelta.

### Removed
- El refresco de las imágenes de consola cada 6 horas y `OPERATOR_IMAGE_REFRESH_SECONDS`.

## [3.7.0] — 2026-10-09

Necesita gitd 0.4.0 para los commits; con uno anterior llegan vacíos.

### Changed
- `repo.branches` devuelve también `commits`: el commit al que apunta cada rama, leído
  con `ls-remote` desde el servidor. Es lo que el orquestador pone en el gitlink de un
  submódulo cuando la API de GitHub no enseña el repositorio.

## [3.6.0] — 2026-10-09

### Added
- `repo.branches` (`RepoBranchesArgs`): las ramas de un repositorio leídas desde el
  servidor por gitd, con la credencial que usaría un checkout del proyecto. Para los que
  la API de GitHub no enseña a la cuenta conectada, como el fork de Odoo Enterprise.
  `Git.branches` las pide con `RepositoryService/Probe`.

## [3.5.0] — 2026-10-09

Necesita gitd 0.3.0 para el trabajo nuevo; con uno anterior, ese trabajo falla y lo demás
sigue igual.

### Added
- `gitd.free_space` (`GitdFreeSpaceArgs`): quita ya las copias de repositorios que ningún
  entorno usa y que llevan sin usarse `unused_days`, lo que gitd hace solo al mes. Devuelve
  cuántas quitó y los bytes liberados. `Git.free_space` llama a `ServerService/Retire`.

## [3.4.0] — 2026-10-09

### Fixed
- **Cada imagen sale una sola vez en `docker image ls`.** Con el almacén de imágenes de
  Docker 29, una imagen bajada por digest guarda `repositorio@sha256:…` como un nombre más, y
  ese nombre no se puede quitar sin quitar también el legible. Ahora una imagen fijada se baja
  por su nombre con fecha (`dooservice-odoo:18.0-20261009-0718`), que el registro no mueve, y
  solo se queda si es el digest firmado; si no lo es, o el registro no tiene ese nombre, se
  baja por digest y se le pone el nombre. `DockerClient.carries` dice si un nombre es
  exactamente un digest.

### Removed
- **`extra-addons`**: los entornos ya no crean ese directorio, el contenedor de Odoo no lo
  monta en `/mnt/extra-addons` y `addons_path` solo lleva el repositorio del proyecto con
  sus submódulos. Lo mismo para las operaciones puntuales (neutralizar, cargar copias) y el
  puente de consolas. `scan_both` pasa a ser `scan_environment`; fuera
  `ODOO_EXTRA_ADDONS_DIR`, `ODOO_EXTRA_ADDONS_MOUNT` y `Layout.extra_dir`.
  Lo que hubiera en ese directorio se queda en disco, pero Odoo deja de cargarlo en cuanto
  se reescribe el `odoo.conf` del entorno: hay que declararlo antes como submódulo.

## [3.3.1] — 2026-10-09

### Changed
- **Las imágenes se ven por un nombre legible** en el servidor: cada imagen fijada se baja
  por digest y se etiqueta con el nombre que le da la plataforma
  (`dooservice-odoo:18.0-20261009-0450`). Los contenedores se crean con ese nombre, así que
  `docker ps` dice qué compilación corre cada entorno.
- Ese nombre siempre apunta al digest fijado: si falta o alguien lo cambió, se corrige en la
  siguiente vuelta, y al crear un contenedor se vuelve a bajar por digest.

### Fixed
- Las imágenes bajadas antes de las plataformas por una etiqueta que se movía
  (`dooservice-odoo:18.0`, `traefik:latest`…) no se borraban nunca. Ahora se borran al adoptar
  una plataforma, en cuanto ningún contenedor las usa.

## [3.3.0] — 2026-10-09

Un solo tipo de addon, el submódulo, y una sola forma de hacer git en el servidor: gitd.
Necesita gitd 0.2.0, que lee cada repositorio con la credencial que se le manda y no prueba
una tras otra. Incluye el arreglo de 3.2.1, que no llegó a etiquetarse.

### Changed
- **Credencial por repositorio** (`dooservice_git.checkout.Reading`): cada trabajo que trae
  código recibe `sealed_token` y `token_repos`, los repositorios privados donde la cuenta
  conectada solo colabora. Esos se leen con el token; el resto, con su clave propia o con la
  del proyecto. El token ya no se ofrece para todo GitHub.
- **gitd es la única vía**: `Git.backend()` falla con `GitdUnavailableError` si gitd no
  contesta, en vez de hacer el trabajo de otra forma. Fuera el ajuste `git_backend`.
- El informe de `submodule.sync`, `git.pull`, `env.provision`, `env.clone` y `env.rebuild`
  trae cada submódulo con su ruta, rama de `.gitmodules`, commit y si está en disco.
- `EnvRebuildArgs` y `EnvRollbackArgs` llevan `sealed_token` y `token_repos`.

### Removed
- El backend local de git (`Fetch`, `Submodules`, `ExtraAddons`, `probe`, `Choice`).
- Los repositorios añadidos junto al código (`ExtraAddonArgs`, `SubmoduleSyncArgs.extra`).
- `repo.probe` y `RepoProbeArgs`: la plataforma decide cómo leer con lo que dice GitHub.

## [3.2.1] — 2026-10-09

### Fixed
- Una plataforma urgente renovaba los entornos de Odoo en el momento, fuera de la ventana de
  mantenimiento, reiniciando la producción de un cliente a cualquier hora. La urgencia solo
  les quita los 14 días de espera; el reinicio sigue siendo en la ventana.

## [3.2.0] — 2026-10-09

El servidor entero pasa a tener versión: el manifiesto firmado fija también las imágenes
por digest, el agente converge a él paso a paso con vuelta atrás por pieza, y la base del
agente tiene migraciones. Compatible hacia atrás: un agente antiguo ignora los campos
nuevos del manifiesto y del latido.

### Added
- **Plataforma en el manifiesto** (`dooservice_transport.releases`): `platform`, imágenes
  fijadas por digest (`images.infrastructure`, `images.odoo`, `images.operator`), anillos
  `internal → canary → early → all`, `early`, `ring_since` y `halted`.
- **Convergencia** (`dooservice_sdk.platform`): descarga todo antes de tocar nada (y no
  empieza sin 5 GB libres), toma las imágenes cuando el agente ya corre la versión con la
  que vinieron, cambia PgDog, Traefik y PostgreSQL de uno en uno en la ventana con prueba
  de salud y vuelta al contenedor anterior, y no cambia de versión mayor de PostgreSQL.
  Una pieza que se deshizo no se reintenta en la misma plataforma.
- **Entornos sin sorpresas**: un entorno toma la imagen nueva de Odoo en su próximo
  despliegue, en la ventana pasados 14 días (antes si es urgente) o cuando se pide
  (`env.renew_image`); en producción con copia previa, y si no arranca vuelve a la imagen
  que tenía y no se le vuelve a intentar con esa.
- `agent.settings`: el anillo «early» que decide el dueño del servidor.
- El latido lleva `platform`: plataforma aplicada y objetivo, estado, paso deshecho, qué
  bloquea, cada pieza compartida y los entornos con imagen pendiente o rechazada.
- **Migraciones de la base del agente** (`dooservice_db_agent/migrations`), como las del
  orquestador. Una base anterior recibe las tablas que le falten y se marca con la
  migración inicial. `make agent-migration NAME=...` para las siguientes.

### Changed
- Todo contenedor se crea desde la imagen que fija la plataforma; sin plataforma, desde la
  etiqueta de siempre. Traefik queda fijado en `v3.7.14` en lugar de `latest`.
- Las imágenes de consola se descargan por digest en lugar de por etiqueta cada 6 horas.

## [3.1.0] — 2026-10-09

El git de los servidores pasa a gitd, se puede publicar código desde la consola y las
conversaciones de IA de la consola sobreviven al cierre. Todo es compatible hacia atrás: un
agente sin gitd sigue haciendo git como hasta ahora, y los campos nuevos tienen valor por
defecto.

### Added
- **gitd** (`dooservice_git.gitd`): cliente del servicio por su socket Unix, hablando el
  protocolo Connect en JSON con `httpx`, sin pila gRPC. `Git.backend()` elige gitd cuando
  responde y lo de siempre cuando no; `git_backend = auto | gitd | local` y `gitd_socket`
  en la configuración del SDK. Un clon que gitd no hizo se adopta la primera vez que se toca.
- Los submódulos y repositorios que lee la cuenta conectada se leen por HTTPS con su token,
  también los declarados como `git@`: los forks y Enterprise entran sin clave.
- **Publicar** (`code.publish` y `dooservice publish` en la consola): gitd sube lo
  confirmado a una rama nueva y el agente abre un pull request por cada submódulo que
  cambió y otro para el proyecto, con el título que da la IA o hecho de los commits en el
  idioma de quien publica. Solo en desarrollo y solo para quien puede publicar.
- Los commits de la consola llevan el nombre y el correo de quien la abrió.
- Las conversaciones de Claude Code y opencode se guardan por persona y entorno
  (`console-history`), se retoman al abrir y se borran con el entorno o tras 30 días sin
  uso. El inicio de sesión no se guarda.
- `sealed_token` en provisión, clon y `git.pull`, para traer los submódulos que ninguna
  clave abre al desplegar.
- El latido informa del estado de gitd (`GitdState`) y el manifiesto firmado admite
  binarios acompañantes (`companions`).

### Changed
- La consola monta los pools de gitd en solo lectura, y al recuperar la copia la guarda
  reescribe su enlace al pool desde lo que sabe el agente, no desde lo que dejó la consola.

## [3.0.0] — 2026-10-08

Limpieza del core: se quita lo que ya nadie usa. El orquestador, el agente y el relay no
usan nada de lo retirado (sus suites pasan contra esta versión), pero es API pública
eliminada, de ahí la versión mayor.

### Removed
- El protocolo WebSocket anterior a NATS: `dooservice_protocol.messages`,
  `dooservice_protocol.web_messages` y los errores del handshake (`dooservice_protocol.errors`).
- Argumentos de trabajos sin uso (`BackupDownloadUrlArgs`, `BackupMultipartUrlArgs`,
  `AiAccount`, `TunnelConfigureArgs`, `TunnelForgetArgs`), `TLS_MODES`, `AgentResult`,
  `DnsRecordType`, constantes sin uso de `dooservice_models.constants` y métodos de
  repositorio, cliente Docker, S3 y SDK que nadie llamaba.
- Exportaciones de `__all__` que apuntaban a nombres que ya no existían.
- **Las claves de submódulo ya no se buscan por el nombre antiguo** (hash de la dirección
  con `url.txt`), solo por repositorio (`repo.txt`). Un servidor con claves generadas antes
  del core 2.5.0 tiene que renombrarlas antes de recibir esta versión.

### Changed
- `dooservice-sdk` ya no depende de `dooservice-s3` (boto3); `dooservice-transport` ya no
  depende de `structlog`. `dooservice-s3` declara `dooservice-models`, que ya importaba.
- `DooServiceSDK` guarda lo que necesita Docker y la base en `OpenServices`, y usarlo fuera
  del `async with` lanza `SdkNotOpenError`.
- Sin nombres con guion bajo inicial, como pide la guía del repo.
- El release pasa lint (`ruff check`) y tipos (`basedpyright`) además de los tests;
  `make check` hace lo mismo. Se retira `ruff format` del pre-commit: deshacía la
  alineación a mano del código.

### Fixed
- Clonar solo acepta direcciones que nombran un repositorio: `ext::` y `file://` se
  rechazan antes de llegar a git (`UnreadableAddressError`).
- Los addons extra ya no dependen del orden de los imports: `checkout.probe` se tapaba con
  la función del mismo nombre.
- Arrancar, parar o restaurar un entorno sin contenedor da
  `EnvironmentWithoutContainerError` en lugar de pasar `None` a Docker.
- Clonar un entorno con repositorio pero sin nombre de repositorio da
  `RepositoryNotLinkedError` en lugar de intentar `git@github.com:None.git`.
- 153 errores de tipos y 10 de lint corregidos.

## [2.9.0] — 2026-10-05

### Added
- **Manifiesto de releases firmado** (`dooservice_transport.releases`): versión actual,
  versión mínima, urgencia, porcentaje de despliegue y servidores canario, firmado con
  ed25519. El agente solo instala lo que firma una clave de confianza y el orquestador
  lee de ahí la versión mínima. Admite varias claves públicas para rotarlas.
- El latido lleva la versión del agente (`agent_version`) y la última versión de la que
  tuvo que volver atrás (`update_failed`).
- Trabajo `agent.update`: pide al actualizador del servidor que instale ya.

## [2.8.0] — 2026-10-05

### Security
- **Ningún nombre puede sacar un borrado de su carpeta.** Borrar un proyecto o un entorno
  resuelve la ruta y se niega si no queda dentro de la carpeta de proyectos (`..`, barras,
  enlaces simbólicos). Los proyectos nuevos solo admiten nombres en minúsculas, dígitos y
  guiones sueltos, también en el agente y no solo en el orquestador.

### Changed
- El release del core pasa antes la suite de tests.

## [2.7.0] — 2026-10-05

### Fixed
- **Restaurar ya no destruye producción por una copia mala.** Antes de parar nada se comprueba
  que la copia está completada, es de ese proyecto, el fichero existe y es un zip íntegro con
  `dump.sql`. Después se hace una copia completa del entorno tal como está; si esa copia
  falla, no se restaura. Una copia de solo base de datos conserva el filestore: se aparta
  antes de cargar y se devuelve después, salga bien o mal la carga.
- **El rollback se niega si falta la copia de su revisión**, en lugar de revertir solo el
  código en silencio, y solo vuelve a revisiones que se desplegaron. La restauración que
  hace lleva su copia previa, así que un rollback se puede deshacer.
- **Reconstruir producción hace antes una copia completa**; si no se puede, no reconstruye.
- Un dump fallido ya no deja el zip a medias en el disco.

### Security
- **Los resultados llevan el id del agente**: `results.<job>.<agent>.<estado>`. Las
  credenciales de un agente pueden limitarse a sus propios resultados (`agent_results`) y
  quien los lee puede comprobar que ese agente ejecutó el trabajo. El navegador sigue
  escuchando `results.<job>.>`.
- **Prueba de posesión de la credencial**: `prove_possession` firma un instante con la seed,
  que nunca sale de la máquina, y `possession_holds` lo verifica contra el usuario del JWT.

### Changed
- Los streams tienen límites: JOBS caduca a los 3 días y RESULTS a los 7, con 512 MB como
  máximo; se aplican también a los streams ya creados. El orquestador reconecta a NATS sin
  límite de intentos.

## [2.6.1] — 2026-10-04

### Changed
- **La purga deja dos copias por entorno: la última y la última pre-despliegue.** Antes
  conservaba además todas las pre-despliegue que señalaba algún despliegue, y un entorno
  con tres despliegues recientes se quedaba con cuatro copias después de «dejar solo la
  última». Los despliegues anteriores a esa última pre-despliegue dejan de poder
  deshacerse, que es justamente lo que se pide al purgar.

## [2.6.0] — 2026-10-04

### Fixed
- **Una copia grande ya no se pierde por una parte que falla.** La subida se tiraba
  entera en cuanto cualquiera de sus partes de 50 MB fallaba: una copia de 6 GB son ciento
  veinte partes, así que las pequeñas subían siempre y las grandes casi nunca, y cada una
  que fallaba se quedaba en el disco del servidor como su única copia — noventa gigas en
  una sola máquina. Ahora cada parte se reintenta hasta cuatro veces con una espera que
  crece.
- **Una subida que se abandona se aborta.** Sus partes ya enviadas se quedaban en el bucket
  sin aparecer en ningún listado —tres gigas y medio en uno— y el orquestador seguía
  esperando la copia para siempre. El agente avisa en `/agents/backup-storage/uploads/abort`.

### Added
- `BackupRetentionArgs.latest_only`: purga una vez cada entorno hasta su copia más
  reciente, conservando las que señala un despliegue. No es una política: la noche
  siguiente las ventanas vuelven a llenarse.
- `BackupRetentionArgs.forget_history`: borra, después de la política, los registros de
  copias que ya no tienen archivo —retiradas o fallidas—, para que lo que queda describa
  exactamente lo que existe.
- Los agentes anuncian `retention/purge` en el latido, para que el orquestador solo mande
  una purga a quien la entiende: uno antiguo ignoraría la opción y aplicaría la política
  normal.
- `StorageClient.open_multipart_uploads()`, para encontrar las subidas que nadie terminó.

## [2.5.3] — 2026-10-02

### Fixed
- **La clave de un repositorio volvía a ser invisible para la sonda.** El manejador
  construía su ruta con el nombre nuevo —por repositorio— en vez de preguntársela a
  `Keys`, que es quien sabe leer los dos nombres. Así que toda clave emitida antes del
  cambio quedaba fuera, y un submódulo que clona todos los días contestaba «esperando
  clave» con su clave autorizada en GitHub desde hace meses. Lo mismo en
  `dooservice-agent repo probe`, que además llamaba a un método que ya no existía.

### Added
- La prueba que lo fija: una clave escrita bajo el nombre antiguo se sigue ofreciendo, y
  un repositorio sin clave propia solo ofrece la del proyecto.

## [2.5.2] — 2026-10-02

### Fixed
- **La sonda de repositorios reventaba en todos.** `'function' object has no attribute
  'probe'`: al renombrar el módulo `repos.py` a `probe.py`, el paquete pasó a exportar
  `probe` como **función**, y el manejador seguía llamándola como si fuera el módulo
  —`probe.probe(...)`—. Así que cada repositorio de cada entorno contestaba con ese error
  y la pantalla los dejaba en «sin comprobar», incluidos los que ya estaban comprobados.
  Mismo fallo en el `dooservice-agent repo probe` de la línea de órdenes.

### Added
- **El trabajo de la sonda, ejecutado de verdad en una prueba.** Lo de alrededor
  comprobaba que los métodos existen y que la sonda contesta bien, pero nadie ejecutaba
  el manejador entero: un error que solo aparece al ejecutar la línea exige una prueba que
  la ejecute. Verificada reproduciendo el `AttributeError` palabra por palabra.

## [2.5.1] — 2026-10-02

### Fixed
- **El `git.pull` se caía antes de hacer nada.** Al partir `GitService` renombré el campo
  `pending_submodules` del resultado a `pending`, y los trabajos siguieron pidiendo el
  nombre largo: `AttributeError` en mitad del pull, con el submódulo ya sincronizado y la
  copia de seguridad ya hecha. El renombrado no aportaba nada —`pending_submodules` es el
  nombre que viaja en el resultado del trabajo, el que lee el orquestador y el que ve una
  pantalla— así que vuelve, y `Fetched` es un struct como el resto.

### Added
- La prueba que lo habría cazado. `test_handlers_reach_what_exists` miraba los **métodos**
  del servicio de git y no lo que **devuelven**: ahora lee cada
  `x = await ctx.sdk.git.algo(...)` de los trabajos y comprueba que cada `x.campo` que
  leen después existe de verdad. Verificada rompiéndolo a propósito.

## [2.5.0] — 2026-09-27

### Added
- **`dooservice-git`: todo lo que la plataforma sabe de git, en un paquete.** Estaba
  repartido entre el protocolo, el módulo de GitHub del orquestador y el SDK del agente,
  y había que buscarlo en tres sitios para entender uno. Ahora el nivel de arriba es
  **saber** —qué repositorio nombra una dirección, qué dice un `.gitmodules`— y no
  depende de nada pesado; `checkout/` es **hacer** —clonar, claves, submódulos, repos al
  lado— y llega con `dooservice-git[checkout]`, que trae pygit2. El orquestador importa
  lo primero y nunca lo segundo.
- Lee el `.gitmodules` con **dulwich**, que implementa el formato de configuración de git
  de verdad: secciones con subsección entrecomillada, valores sin comillas, comentarios
  con `;`, continuaciones y nombres sin distinguir mayúsculas. Escribirlo sigue siendo
  cirugía sobre el texto, porque volver a renderizarlo se come los comentarios del
  cliente y ese fichero es suyo.

### Fixed
- **Los submódulos vuelven a traerse con git y no con libgit2.** `--depth 1` en un
  submódulo significa el commit que fija el superproyecto, y libgit2 lo lee como la punta
  de una rama: un commit fijado que no es la punta volvía como `object not found`. Estuvo
  así desde el 20 de septiembre, cuando todo pasó a libgit2 para sacar las credenciales
  de la línea de órdenes — razón buena para un token y que nunca aplicó aquí, porque lo
  que lleva un submódulo es la **ruta** de una clave, no la clave.
- **La clave de despliegue se guarda y se busca por repositorio**, no por el texto de la
  dirección. Una generada para `git@github.com:OCA/web.git` era invisible para un
  checkout que leía `https://github.com/OCA/web` en el `.gitmodules` del cliente: el
  submódulo salía «esperando clave» con la clave ya pegada en GitHub. Las escritas antes
  se siguen leyendo, así que ningún servidor tiene que remigrar nada.
- **Quitar un submódulo con la sección nombrada distinta de su ruta no hacía nada.** Git
  deja llamar `[submodule "web"]` a uno cuyo `path` es `addons/web`, y se buscaba por el
  nombre de la sección. Ahora se busca por la ruta de dentro.
- Un `.gitmodules` que no se puede leer ya no se confunde con uno que no declara nada.

### Changed
- `addons.py` se va con Odoo como `environments/modules.py`: recorrer el disco buscando
  `__manifest__.py` no es git.
- El `guard` se va con la consola como `console/working_copy.py`: prestar una copia de
  trabajo y recuperarla es trabajo de quien la presta. Eran 207 líneas, el fichero más
  grande del paquete de git, y de git no tenía nada.
- **Un solo lector de configuración de git** en toda la plataforma. El `.git/config` se
  saneaba con `pygit2.Config` y el `.gitmodules` con dulwich: mismo formato, dos
  implementaciones.
- `GitService` desaparece. Era rutas, claves y clonado en una clase sin docstring; ahora
  son `Layout`, `Keys` y `Fetch`, y `Git` los compone.

## [2.4.0] — 2026-09-26

### Removed
- **Las sesiones de configuración salen del SDK.** El paquete `sessions`, su manejador de
  trabajos y los tipos `session.read`, `session.plan` y `session.propose` del protocolo.
  Era el cuarto intento de la misma funcionalidad y el tercero en retirarse: configurar
  Odoo desde dentro de Odoo es el terreno que Odoo ocupa con la IA que ya trae, y le pedía
  a la plataforma lo único que no debe hacer, escribir en los datos de un cliente.
- Restos de los **casos** de IA del intento anterior, vivos sin que nadie los usara: los
  sujetos NATS `case.*.*.evt` y los límites del contenedor corredor.
- Tres directorios vacíos del SDK: `network`, `changesets` y `ai`.

### Changed
- **Una sola verdad sobre las direcciones de repositorio.** `Address` vive en
  `dooservice-protocol`, que el orquestador y el agente ya importaban los dos. Antes
  estaba escrita dos veces, en repositorios que se versionan por separado: una regla
  corregida en un lado seguía mal en el otro, y la diferencia solo aparecía en el servidor
  de un cliente. Lo que la plataforma guarda y aquello con lo que lo trae tienen que ser
  la misma dirección, o la credencial no le encaja.
- El paquete del protocolo estrena pruebas propias: qué direcciones se entienden, cuáles
  se rechazan en vez de repararse, y qué credencial admite cada forma.

## [2.3.1] — 2026-09-26

### Fixed
- **Una sesión no llegaba a abrir el puente.** El camino entero —argumentos del trabajo,
  servicio, puente, contenedor del corredor— no tenía ninguna prueba y se había roto por
  dos sitios: se llamaba a `EnvironmentRepository.get_by_id`, que se llama `get` y quiere
  un UUID, y el `Turn` seguía recibiendo una clave suelta cuando quien lo construye ya le
  pasaba la cuenta entera. En pantalla salía «type object 'EnvironmentRepository' has no
  attribute 'get_by_id'», tanto al leer el entorno como al preparar el plan.
- Un corredor que se muere a media conversación devuelve un resultado con el motivo, en
  vez de dejar escapar un `EOFError` pelado.

### Added
- Pruebas del turno de sesión con dobles: qué llega al corredor, que la cuenta de la
  organización es lo único que viaja, y que un corredor mudo es un resultado y no un
  cuelgue.
- Una prueba comprueba que **todo** `<Algo>Repository.metodo(` que escribe el SDK existe
  de verdad en la base del agente. Es la que habría cazado esto antes de desplegarlo.

## [2.3.0] — 2026-09-26

### Changed
- **La cuenta del modelo deja de ser del servidor y pasa a viajar con el trabajo.**
  `[sdk.ai]` desaparece del `agent.toml`: el proveedor, la clave y el modelo llegan en
  `session.plan` y `session.propose` dentro de `account`, y viven lo que dura el turno
  dentro del contenedor que habla con el proveedor. La clave la pone la organización que
  paga los tokens, y una copia suya en cada máquina que corre entornos era una copia que
  nadie pidió.

## [2.2.0] — 2026-09-26

### Added
- **El agente atiende los tres trabajos de una sesión de configuración.** `session.read`
  abre un puente contra el entorno y cuenta qué hay —versión, compañía, país, moneda,
  módulos y si la base está sin estrenar—; `session.plan` propone las tareas que suelen
  hacer falta; `session.propose` convierte una petición en acciones con los datos que
  falten. Los tres corren el modelo en un contenedor sin Docker, sin base y sin Odoo, y
  hablan con el puente en modo lectura: **en esta versión no se escribe nada**.
- `[sdk.ai]` en la configuración del agente: la clave y el modelo con los que ese servidor
  habla con el proveedor. Vive en el servidor porque la paga quien pone la clave, y sin
  ella no hay sesiones — que es una respuesta clara, no una sesión que abre y no piensa.

## [2.1.0] — 2026-09-26

### Added
- **Los tres trabajos de una sesión de configuración**, que no escriben nada:
  `session.read` dice qué hay en un entorno —versión, compañía, país, moneda, idioma,
  módulos y si la base está sin estrenar—, `session.plan` propone las tareas que suelen
  hacer falta, y `session.propose` convierte una petición en una lista de acciones con los
  datos que le falten. Aquí van sus argumentos; los manejadores llegan con el agente.

## [2.0.0] — 2026-09-26

### Removed
- **El modo funcional de IA sale del SDK**: `cases` (turnos, herramientas, enmascarado),
  `passes` (ensayo, deriva, aplicación, reversión) y `configuration` (catálogo,
  fotografías, comparaciones, barrido, guiones de prueba), con sus manejadores de trabajo
  y sus pruebas. Con ellos se van los tipos `case.turn`, `script.draft`, `config.snapshot`,
  `config.diff`, `config.sweep`, `pass.rehearse`, `pass.apply` y `tests.run`, y los
  argumentos que los acompañaban en el protocolo.
- El SDK ya no expone `configuration`, y el despachador de trabajos ya no lleva casos.

Se construyó la red de seguridad para escribir en producción antes que la función que la
necesitaba, y en tres intentos nada de aquello llegó a venderse. Lo que se aprendió está
escrito en `docs/ia-lo-aprendido.md` del orquestador; lo que viene —una sesión de
configuración sobre entornos de desarrollo— se construye desde cero y más pequeño.

**Se conservan a propósito** el puente sobre `odoo shell` (`sdk/bridge`) y los canales de
casos del transporte: son la plomería que la versión nueva usa tal cual.

## [1.62.0] — 2026-09-23

### Fixed
- **El pooler reciclaba justo las conexiones que nunca deben reciclarse.** El bus de
  websockets escucha con `LISTEN imbus` sobre la base `postgres`, y cada worker de cron
  con `LISTEN cron_trigger`: son conexiones que están ociosas durante horas porque su
  trabajo es esperar. Con `server_lifetime` en una hora, PgDog las retiraba una vez por
  hora y los websockets dejaban de entregar avisos hasta el siguiente reintento, con el
  cron muriéndose por el mismo motivo. Ahora viven siete días, y las ociosas un día.
- **Los pools sumaban cuatro veces las conexiones que el servidor tiene.** Ocho por
  worker más veinte de mantenimiento por entorno pedían 856 contra 197 utilizables: un
  pool que no cabe no reparte nada, sólo traslada el fallo al siguiente que llegue —que
  acababa viendo `FATAL 53300` traducido a un error de red en su pantalla. El pool de un
  entorno se calcula ahora por procesos (dos por worker sobre un suelo de diez) y el de
  mantenimiento baja de veinte a tres, con `max_connections` en 450: veintitrés entornos
  caben con margen.
- **Un entorno arrancaba con dos workers de cron sin haberlo pedido**, cada uno
  reteniendo su escucha. `max_cron_threads` se escribe explícitamente.
- **El proxy cortaba los websockets a los cinco minutos.** Odoo los mantiene una hora y
  el plazo de escritura del entrypoint era de trescientos segundos; ahora no tiene plazo
  y el de inactividad supera al de la aplicación. El servicio de websockets vacía además
  lo que recibe al momento, en vez de retenerlo hasta que el long-poll expira.

### Added
- `autovacuum_work_mem`, que faltaba: sin él cada worker hereda `maintenance_work_mem`,
  y ocho workers con dos gigas pueden reclamar dieciséis de golpe.
- `superuser_reserved_connections`, para poder entrar a mirar cuando está lleno.
- `ODOO_DB_MAX_IDLE_TIMEOUT` a cinco minutos en cada contenedor: un entorno poco usado
  devuelve antes lo que no está usando.

## [1.61.0] — 2026-09-22

### Fixed
- **El repaso de montajes no decía nada de lo que hacía.** "No había nada que rehacer" y
  "no se pudo mirar" dejaban exactamente el mismo rastro —ninguno—, así que un servidor
  con quince entornos sin `/mnt/addons` parecía un servidor al día. Ahora contesta entorno
  por entorno: recreado, ya montaba, sin contenedor o falló, con el recuento en el log.
- **Un contenedor rehecho por fuera dejaba al entorno sin contenedor a ojos del agente.**
  El identificador que guarda la fila cambia cada vez que se vuelve a crear, y quien lo
  rehizo no siempre lo escribe de vuelta; el nombre, en cambio, no cambia nunca. Se busca
  por el identificador y, si ya no existe, por el nombre, y la fila queda corregida.

## [1.60.0] — 2026-09-22

### Fixed
- **Un entorno creado antes del reparto de addons no cargaba ninguno.** Un contenedor
  conserva los montajes con los que nació, así que los entornos anteriores a que los
  addons vivieran en dos árboles —`/mnt/addons` para el repositorio del cliente y
  `/mnt/extra-addons` para lo que la plataforma añade— no veían ni lo uno ni lo otro por
  bien escritos que estuvieran los directorios. Al arrancar, el agente rehace esos
  contenedores: reescribe `odoo.conf`, reapunta `addons_path` a lo que hay en disco y
  vuelve a crear el contenedor con los dos montajes. No borra directorios, el volumen con
  los datos es nombrado y sobrevive, y un entorno parado se queda parado.
- **`odoo.conf` se reescribía copiando el `addons_path` anterior**, que es lo que había
  que corregir: ahora se calcula recorriendo el disco, como hace la sincronización.

## [1.59.0] — 2026-09-21

### Fixed
- **Un clon o un fetch que falla dice qué intentó y contra qué.** `remote rejected
  authentication: Failed getting response` es lo que contesta el otro extremo, y no
  menciona ni el repositorio ni la clave: averiguarlo costaba pedir los mismos datos a
  mano tres veces. Ahora el error lleva la dirección y la ruta de la clave con la que se
  intentó.

## [1.58.1] — 2026-09-21

### Fixed
- El orden de los imports de una prueba.

## [1.58.0] — 2026-09-21

### Fixed
- **Clonar o reconstruir un entorno sin la clave del proyecto decía `remote rejected
  authentication: Failed getting response`**, un mensaje sobre SSH que no dice nada de lo
  que falta: es lo que contesta el otro extremo cuando se le ofrece una clave que no está
  en disco. Ahora se comprueba antes de intentarlo —las dos mitades, porque libgit2 quiere
  la pública al lado de la privada— y el error dice qué proyecto no la tiene y dónde se
  esperaba.

## [1.57.0] — 2026-09-21

### Fixed
- **Un Odoo ya no se queda con todo el pool.** Pedía ocho conexiones por worker —treinta y
  dos con cuatro— contra un pooler que en modo sesión reparte doce por base y no
  multiplexa: las llenaba él solo. Lo siguiente que pedía una conexión, como el volcado de
  la copia previa de cada despliegue, esperaba los diez segundos del `checkout_timeout` y
  se encontraba la puerta cerrada. Ahora `db_maxconn` se ajusta a lo que el pooler puede
  dar y deja dos libres para volcar, restaurar y crear bases.

### Added
- **Traer un repositorio suelto en vez de revisar el entorno entero.** Añadir uno —o
  pulsar el botón de su fila— trae ese y nada más: ni se vuelven a buscar los demás ni se
  barre un directorio donde nada ha cambiado. La revisión completa sigue siendo lo que
  hace el botón general.
- **`fetch_only`**, para poner la copia del proyecto en la punta de su rama sin tocar los
  submódulos: es lo que hace falta cuando se acaba de declarar uno, porque hasta que ese
  commit está aquí el `.gitmodules` no lo menciona.

## [1.56.0] — 2026-09-21

### Fixed
- **La copia previa de un despliegue moría con "remaining connection slots are reserved
  for roles with the SUPERUSER attribute".** El volcado, la restauración y la creación de
  la base iban directos al PostgreSQL con su nombre escrito a mano, mientras el entorno
  habla con él a través del pooler. En un servidor cuyo `max_connections` está bajo a
  propósito —porque el pooler reparte— eso es pedir una conexión cruda de las que ya no
  quedan: PostgreSQL guarda las últimas para superusuarios, y quien volcaba no lo es.
  Ahora hablan por donde habla el entorno.

## [1.55.0] — 2026-09-21

### Removed
- **Los módulos que aporta un repositorio dejan de contarse.** Era una lista que solo se
  sabía después de clonar, que envejecía con el siguiente commit y con la que no se
  decidía nada. Lo que hace falta para el `addons_path` es la carpeta, y eso sigue igual.

### Changed
- Las funciones sueltas de `repos` se agrupan donde pertenecen: `Address` para lo que se
  lee de una dirección —si se entiende, qué carpeta le toca y qué credencial puede
  llevar— y `Refs` para lo que se lee de lo que el remoto lista. El nombre de una clave lo
  decide el servicio que la genera, no una función a un lado del fichero.

## [1.54.0] — 2026-09-20

### Changed
- **Cada lista de addons tiene un transporte y una credencial, y solo una.** Un submódulo
  del repositorio del cliente se lee por SSH con su clave de despliegue; un repositorio
  que añade la plataforma se lee por HTTPS, con nada si es público y con la cuenta del
  proyecto si no. Mezclarlos era lo que hacía falta explicar, y ya no hay nada que
  explicar: desaparecen el token de los submódulos, las claves de los añadidos y el
  `key_path` que los ponía en el mismo saco.

## [1.53.0] — 2026-09-20

### Fixed
- **Una credencial que no encaja con el transporte ya no tumba el trabajo entero.**
  Ofrecerle a libgit2 una clave SSH sobre una dirección HTTPS levanta
  `TypeError: invalid credential type`, que no es `GitError` y por tanto no lo recogía
  nadie: el sondeo moría en la primera dirección y nunca llegaba a la `git@…` que sí
  abre. Desde fuera se veía como trece submódulos pidiendo autorizar claves que llevaban
  meses puestas, mientras se clonaban cada día sin problema.
- **Una clave se ofrece solo por SSH y un token solo por HTTPS.** No es una preferencia:
  es lo único que cada transporte entiende.
- Comprobar un repositorio y traerlo recogen también `TypeError`, para que el fallo de una
  dirección se conteste en esa dirección y no arrastre al resto del entorno.

## [1.52.0] — 2026-09-20

### Added
- **Cada pregunta a un repositorio deja un renglón en el registro del agente**: con qué
  proyecto se buscaron las claves, cuáles había y qué contestó el servidor. Desde fuera
  "denegado" y "no encontré ninguna clave" se leen igual, y esa diferencia es justo la que
  hay que ver cuando la pantalla pide autorizar una clave que ya está puesta.

## [1.51.0] — 2026-09-20

### Fixed
- **Comprobar el acceso probaba una sola clave; clonar prueba todas.** Un submódulo con
  clave propia que en GitHub está autorizado con la del proyecto se clonaba cada día y el
  sondeo contestaba "denegado": la pantalla pedía autorizar una clave ya instalada. Ahora
  el sondeo recorre la misma escalera que el checkout —nada, la clave del submódulo, la
  del proyecto, la cuenta— y en el mismo orden.

### Changed
- **El comentario de una clave es `dooservice-<proyecto>-deploy`**, que es el patrón con
  el que están puestas las que ya hay instaladas en GitHub.

## [1.50.0] — 2026-09-20

### Changed
- **La clave de un submódulo lleva el nombre del proyecto**, como la del repositorio
  principal: `dooservice-<proyecto>`. Es lo que se lee en la lista de claves de despliegue
  de GitHub, y "dooservice-submodule" no decía de quién era ni distinguía una de otra.

## [1.49.3] — 2026-09-20

### Fixed
- Los imports de una prueba, arriba del fichero.

## [1.49.2] — 2026-09-20

### Fixed
- **Sincronizar un repositorio añadido moría con `'str' object has no attribute
  'exists'`.** El trabajo describe un addon con `url`, `branch` y `slug`, y el struct que
  lo recibía tenía una ruta de clave en el tercer sitio: el slug acababa donde se esperaba
  un fichero.
- **Dos repositorios con el mismo nombre compartían carpeta.** `OCA/web` y `acme/web` se
  llaman los dos `web`, así que el segundo checkout borraba el primero. Cada uno usa ahora
  el identificador que la plataforma le asigna, que dice también de quién es.
- **Una referencia sin nombre ya no rompe la lectura de ramas**, y los reinicios de git
  usan el enum de pygit2 en vez de un entero suelto.

## [1.49.1] — 2026-09-20

### Fixed
- **Sincronizar los submódulos fallaba con `'GitService' object has no attribute
  'move_out_of_the_root'`.** La reescritura del servicio de git se llevó por delante dos
  métodos y los trabajos siguieron llamándolos: sincronizar reventaba al empezar y abrir
  una consola de operador leía el repositorio del proyecto por una ruta que ya no existía.
- **`may_fetch` decía que sí a cualquier dirección.** Comparaba contra `None` el booleano
  que devuelve `understood`, de modo que la comprobación entera no hacía nada: `ext::sh -c`
  llega a una shell y `file://` a otro proyecto del mismo disco.

### Added
- Una prueba que recorre los trabajos y exige que todo lo que le piden al servicio de git
  exista. Un trabajo corre en el servidor de un cliente, donde una llamada a lo que no
  está no la ve nadie hasta que alguien pulsa el botón.

## [1.49.0] — 2026-09-20

### Added
- **Las ramas vienen con la respuesta.** Preguntarle a un repositorio si se puede leer ya
  abría la conexión y pedía sus refs, así que ahora devuelve también qué ramas tiene y
  cuál llama suya. Una rama escrita de memoria es un checkout que falla en el servidor
  horas más tarde; elegirla de lo que existe no.

### Changed
- **`list_heads()` en lugar de `ls_remotes()`**, que pygit2 da por obsoleta y avisaba de
  ello en cada sondeo.

## [1.48.0] — 2026-09-20

### Added
- **Los addons de un entorno, en dos árboles separados.** `/mnt/addons` es el repositorio
  del cliente, con sus submódulos dentro y tal como su repositorio los ordena.
  `/mnt/extra-addons` es lo que la plataforma añade, una carpeta por repositorio. Están
  apartados a propósito: así se pueden añadir módulos sin escribir jamás dentro de la
  copia de trabajo de otro, y su `git status` nunca ve nada nuestro.
- **Preguntarle a un repositorio si se puede leer, y con qué.** Un `ls-remote` sin nada
  —porque un repositorio público no debería costarle una clave a nadie—, luego la clave, y
  solo al final la cuenta. Lo que vuelve es una palabra, y de ahí sale lo que la pantalla
  le pide a una persona.
- **Un secreto sellado para un solo agente.** Cada agente publica en su latido la mitad
  pública de su clave; el orquestador sella con ella lo que le manda. NATS va cifrado en
  tránsito, pero en tránsito no es de extremo a extremo: esto lo cierra también frente al
  broker, a una captura del tráfico y a una copia de la base del orquestador.

### Changed
- **Clonar, traer y actualizar pasan por libgit2** en lugar de por la línea de comandos.
  Una clave es un objeto y un token es un objeto; ninguno es ya una cadena en un `argv`
  que cualquier proceso de la máquina puede leer. Desaparecen el ayudante de credenciales
  escrito en shell, las variables de entorno con secretos y la lista de banderas de
  endurecimiento de git.
- **Las direcciones se usan como se escribieron.** Se aceptan `git@host:owner/repo` y
  `https://host/owner/repo`, y lo demás se rechaza en vez de arreglarlo: ya no se
  reescribe una en otra ni se normaliza nada. Una dirección que nadie tecleó es una
  dirección que nadie quiso clonar.

## [1.47.0] — 2026-09-20

### Fixed
- **La primera comparación de verdad salía llena de ruido.** El catálogo fotografiaba los
  parámetros que dicen *qué base es esta* —su secreto, su uuid, cuándo se creó, la
  dirección a la que responde y la marca que deja el neutralizador—, así que un clon
  contra el entorno del que salió difería en cinco cosas que nadie tocó. Dos de ellas
  además no deben repetirse nunca en otra base: el uuid es la identidad con la que Odoo
  habla con sus servicios, y la url base es cada enlace que el cliente ha enviado. Ahora
  quedan fuera de la fotografía.

## [1.46.0] — 2026-09-20

### Fixed
- **El puente no arrancaba en un servidor de verdad.** Montaba su payload desde el árbol
  de código del SDK, que solo existe cuando el agente corre desde un checkout; el agente
  de un cliente es un binario, así que Docker creaba el directorio vacío sin quejarse, el
  contenedor arrancaba y python moría dentro diciendo que `payload.py` no existe. Ahora el
  payload se escribe en el directorio del propio agente la primera vez que se necesita —y
  se reescribe cuando el agente se actualiza— y el puente monta ese.

### Added
- `BridgeSpec.runtime_dir`, para decirle al puente desde dónde montar su payload, y
  `materialize()`, que lo deja en disco venga de un checkout o de un binario.

## [1.45.0] — 2026-09-19

### Added
- **Un puente contra el ORM de Odoo.** Un contenedor por trabajo, construido con la imagen
  del propio entorno y con su `odoo.conf` montado de solo lectura, que atiende órdenes JSON
  por entrada y salida. Lo que puede hacer se decide al abrirlo: en modo lectura los verbos
  que escriben no existen en el proceso, y cada llamada va dentro de un `SET TRANSACTION
  READ ONLY`, así que una equivocación en el código tampoco alcanza la base.
- **Fotografías de la configuración y su diferencia.** Un catálogo de 20 modelos, una foto
  que se guarda en el servidor del cliente y una comparación que se calcula sobre dos
  ficheros —sin Odoo y sin red—, de modo que dos entornos distintos pueden compararse
  entre sí. Lo que sale son operaciones con claves naturales, que es lo único que viaja
  entre bases de datos.
- **Ensayo y aplicación de un pase.** El ensayo aplica las operaciones sobre un clon y
  luego prueba el guion dentro de una transacción que se deshace. La aplicación copia la
  base antes de nada, lee cada registro que va a tocar y se detiene si algo se movió desde
  la captura, repite las operaciones, compara lo que hizo producción con lo que hizo el
  ensayo y, si algo no cuadra, deshace paso a paso al revés con los valores que devolvió
  cada escritura.
- **Verbos `peek` y `restore` en el puente**: leer un registro sin tocarlo —incluido uno
  archivado— y deshacer un archivado, que es lo que una reversión necesita y nada más usa.
- **El turno de un caso y el borrador de un guion**, atendidos por el corredor de casos:
  el modelo habla con el agente, el agente con el puente, y lo que sale de ahí son
  referencias a registros, nunca sus filas.
- **Barrido de lo no capturado**: qué se movió mientras la sesión estaba abierta en tablas
  que el catálogo no mira, preguntado por SQL, porque una foto no puede contar lo que nunca
  miró.

### Fixed
- **Un proceso sin terminal se abría con terminal.** `ExecStream` fijaba `Tty: True` al
  arrancar, así que la salida enmarcada de Docker no llegaba entera y quien abría un
  proceso no interactivo no recibía nada. Ahora `tty` viaja de punta a punta.

## [1.44.0] — 2026-09-18

### Fixed
- **El túnel se levantaba y no pasaba nada por él.** `wg set` no crea rutas —a diferencia
  de `wg-quick`— y la dirección de la interfaz es una `/32`, que tampoco crea ninguna, así
  que el servidor respondía al relé por su puerta de enlace por defecto: el saludo
  funcionaba, el túnel parecía sano y toda conexión a través de él agotaba el tiempo
  dentro de la red del cliente. Ahora se añade la ruta hacia el relé por la interfaz del
  túnel.

## [1.43.0] — 2026-09-18

### Added
- **El túnel de salida de un servidor privado.** `TunnelService` en el SDK levanta una
  interfaz WireGuard con un solo par —el relé— y la mantiene viva con un saludo cada
  25 segundos, que es lo que impide que el router del cliente cierre el camino de
  vuelta. `allowed-ips` se limita a la dirección del relé: ni el servidor manda nada
  más por ahí, ni acepta nada que venga de otro sitio, así que un relé comprometido no
  alcanza el resto de la red de la oficina. La clave privada se genera en el servidor,
  se guarda en `0600` y nunca viaja ni aparece en una línea de comandos.
- **Siete trabajos nuevos en el protocolo**: `tunnel.key`, `tunnel.connect`,
  `tunnel.disconnect` y `query.tunnel` los atiende el servidor; `relay.identity`,
  `tunnel.configure`, `tunnel.forget` y `tunnel.status`, el relé.

## [1.42.0] — 2026-09-18

### Fixed
- **Un entorno con workers no respondía en un servidor privado.** Las etiquetas del
  contenedor omitían el `certresolver` en sus routers salvo en el de long polling, que
  seguía nombrando `letsencrypt` —un resolver que en modo privado no existe, porque el
  certificado llega por fichero—. Traefik descarta sin ruido un router que nombra un
  resolver que no tiene, así que el entorno se quedaba sin ruta y la petición HTTPS
  moría por tiempo de espera. El test que cubría esto usaba un entorno sin workers, que
  es justo el caso en el que ese router no se genera.

## [1.41.0] — 2026-09-18

### Fixed
- **PgDog salía siempre como «unhealthy» estando sano.** Su comprobación de salud usaba
  `nc`, que su imagen no trae, así que fallaba cada dos segundos desde el primer arranque.
  Ahora abre el puerto con bash, que sí está.
- **Postgres mataba las conexiones del pool.** Tenía `idle_session_timeout` en diez
  minutos, y como todo el mundo llega a través de PgDog, lo que cerraba eran conexiones
  agrupadas que estaban haciendo su trabajo —con el error saliendo por donde no debe: a
  quien pregunte después, que es Odoo (`FATAL 57P05 terminating connection due to
  idle-session timeout`)—. Queda desactivado; el pooler es quien decide la vida de sus
  conexiones. `idle_in_transaction_session_timeout` y `statement_timeout` no cambian.

## [1.40.0] — 2026-09-18

### Fixed
- **Una descarga de imagen fallida decía «No such image».** La librería de Docker se comía
  los errores del proceso de descarga y después preguntaba por la imagen: como no había
  traído nada, respondía que no existe. Quien instalaba un servidor leía que falta una
  imagen que sí está publicada, en lugar del motivo real —un DNS que el demonio no puede
  usar, una VPN por delante, un registro que rechaza—. Ahora se lee ese flujo y el error
  lleva la frase literal del demonio.

## [1.39.0] — 2026-09-18

### Removed
- **El servicio de capturas.** Corría en todos los servidores, respondía en el subdominio
  de la propia máquina y sostenía un certificado para él, y nada de la plataforma le pidió
  nunca una captura: un nombre público y un contenedor de terceros en la máquina de cada
  cliente, para nadie. Se van `CaptureService`, sus constantes y los ajustes
  `capture_api_secret` y `capture_hostname`; el arranque del agente retira el contenedor de
  las máquinas que todavía lo tienen, así que se limpia solo al actualizar.
- `Bootstrap.status()` devuelve tres servicios en vez de cuatro.

## [1.38.1] — 2026-09-17

### Fixed
- **Los entornos de Odoo 20 respondían 502.** La 20 cambió el valor por defecto de
  `http_interface` de `0.0.0.0` a `127.0.0.1`, así que Odoo escuchaba solo dentro de su
  contenedor y Traefik no lo alcanzaba, ni en HTTP ni en websockets. El `odoo.conf` lo
  escribe ahora explícitamente para todas las versiones: en la 18 y la 19 es lo que ya
  hacían y además silencia su aviso de obsolescencia.
- **El healthcheck preguntaba a `localhost`**, dentro del propio contenedor, así que daba
  `healthy` aunque el entorno fuera inalcanzable desde fuera: por eso un entorno que
  devolvía 502 se veía sano y la vigilancia no lo detectó. Ahora pregunta a la dirección
  del contenedor, la misma que usa el proxy.

## [1.38.0] — 2026-09-17

### Fixed
- **El filtro de base de datos de un entorno nunca se aplicó.** El `odoo.conf` escribía
  `db_filter` y la opción se llama `dbfilter`: Odoo guardaba la línea, avisaba una vez en
  el arranque y seguía sin filtro. Cada entorno servía una sola base porque `db_name` lo
  decía, no porque el filtro lo impusiera. Se corrige al regenerar la configuración, es
  decir al crear, reconstruir o cambiar el enrutado de un entorno.

### Removed
- Los temas NATS de los casos de IA, que ya no usa nadie desde que el orchestrator dejó de
  concederlos.

### Added
- Tests del `odoo.conf`: el nombre del filtro, que solo se escriben opciones que Odoo
  conoce, y que el puerto de eventos solo aparece cuando hay workers.

## [1.37.0] — 2026-09-16

### Removed
- **El agente implementador de IA.** Fuera del SDK los casos (`ai/`) y los conjuntos de
  cambios (`changesets/`), sus trabajos `ai.case.turn`, `ai.case.stop`,
  `ai.profile.discover`, `ai.changeset.rehearse` y `ai.changeset.apply`, y del protocolo
  sus argumentos, `CaseEvent`, `RevealRequest`, `AiProvider`, `MaskRule` y `ModelPrice`.
- `AgentTransport.can_serve_cases`, `Config.cases_dir` y las constantes de los casos.
- La consola con Claude Code y opencode no cambia.

### Changed
- Al borrar un entorno se sigue eliminando el rol de solo lectura que crearon los casos,
  para que ninguno quede con acceso a la base.
- Los temas NATS de los casos siguen en `dooservice_transport.subjects`: el orchestrator
  los necesita para los permisos de los agentes que aún no se han actualizado.

## [1.36.1] — 2026-09-16

### Fixed
- **Un paso que actualiza sin valores falla en vez de dar un éxito vacío.** Escribir nada
  en Odoo funciona, así que un plan sin payload se ensayaba como correcto sin cambiar nada.
  Crear un registro solo con su clave sigue siendo válido.

## [1.36.0] — 2026-09-16

### Added
- **Conjuntos de cambios.** Dos trabajos nuevos, `ai.changeset.rehearse` y
  `ai.changeset.apply`, con `ChangeStepArgs`: cada paso lleva, además de lo que lee una
  persona, un `payload` que localiza los registros por claves naturales (código, referencia,
  XML id), nunca por id, para que el paso ensayado sea el mismo que llega a producción.
- El agente ejecuta los pasos en un Odoo de un solo uso junto al entorno, con el ORM de
  Odoo y no con SQL: instalar módulos, actualizar la compañía, cambiar ajustes, crear,
  actualizar y archivar registros. Cada paso devuelve su estado antes y después, y repetirlo
  no duplica nada.
- **Ensayar** nunca corre en producción, lo pida quien lo pida. **Aplicar** hace copia de
  seguridad, comprueba que producción sigue como la encontró el ensayo —si no, para sin
  escribir—, ejecuta los pasos y restaura la copia si alguno falla. Un entorno al que se le
  instalaron módulos se reinicia para que el servidor cargue el registro nuevo.
- `EnvironmentService.odoo_volumes`: lo que necesita un Odoo de un solo uso para actuar
  sobre un entorno, compartido con la neutralización.

## [1.35.0] — 2026-09-16

### Added
- **Servidores en redes privadas.** `ProxyConfigureArgs` lleva `tls_mode`: un servidor al
  que no se llega desde internet no contesta ningún desafío y Traefik sirve su certificado
  desde un directorio vigilado, sin resolutor ACME y sin reiniciarse al renovar. Dos
  trabajos nuevos, `proxy.certificate_request` y `proxy.certificate`: el servidor genera su
  clave y devuelve una CSR, y recibe la cadena firmada. La clave privada no viaja nunca.
- `DnsManager` sabe añadir y quitar registros TXT, que es con lo que se responde un
  desafío DNS-01; en Cloudflare se añaden sin pisar los valores que ya estaban.

## [1.34.0] — 2026-09-15

### Added
- **El Implementer.** `AiAgent.IMPLEMENTER` (`implementer`) nombra al agente del caso y
  `ai.case.turn` lo lleva junto con el perfil de empresa ya redactado. El runner audita la
  configuración área por área, para cualquier país y de Odoo 16 a 19, con hallazgos de
  código y severidad fijos, y termina con un evento `plan`: pasos con área, operación, qué,
  valor, dónde, motivo y riesgo, y qué verificar después. En esta fase no aplica nada.
- **Perfil de empresa.** Trabajo nuevo `ai.profile.discover`: el agente arranca el runner
  endurecido en modo perfil, con el rol de solo lectura del entorno, y devuelve los hechos de
  cada área y los hallazgos vigentes, sin datos personales. `ProfileNotReadError` si no se pudo leer.

## [1.33.0] — 2026-09-15

### Added
- **Casos de IA de solo lectura.** Dos trabajos nuevos, `ai.case.turn` y `ai.case.stop`, y
  los eventos de un caso en `ai.{agente}.{caso}.evt`. El agente arranca por cada pregunta un
  contenedor `dooservice-case-runner` endurecido, sin addons ni filestore, que responde con
  herramientas de negocio y publica un evento por paso. El turno lleva el proveedor
  (Anthropic u OpenAI), la clave de la organización, el modelo, su precio y el presupuesto
  que queda en micro-USD; viaja por request-reply y nunca por JetStream.
- **Rol de Postgres de solo lectura por entorno** (`ro_<hex8>`), con su usuario en pgdog y
  contraseña derivada de la del entorno. No puede escribir y no ve contraseñas, claves de
  API, servidores de correo, proveedores de pago ni parámetros del sistema; de `res_users`
  solo lee las columnas que dicen quién es cada uno. Se asegura antes de cada turno y se
  borra con el entorno.
- **Revelado de datos personales desde el servidor.** Los textos salen enmascarados
  («CONTACTO_4»); la página pide los valores reales en `ai.{agente}.{caso}.reveal`, que
  responde el agente con la tabla del caso y que el orchestrator no tiene concedido.
- `AgentTransport.can_serve_cases()` y la capacidad `ai-case/1`.

### Changed
- `PgDogConfig.remove_database` quita también los usuarios de lectura de esa base.

## [1.32.0] — 2026-09-15

### Added
- **La IA de la consola responde en el idioma del usuario.** `ConsoleOpenArgs.language`
  (el idioma del panel, como `es` o `en`) llega al operator como `DOOSERVICE_LANGUAGE`, y
  la imagen se lo fija a Claude Code y opencode para toda la sesión: antes empezaban en el
  idioma del usuario y se pasaban al inglés tras leer logs y código. Solo se acepta un
  código de idioma, porque acaba en el mensaje de sistema del agente.

## [1.31.0] — 2026-09-15

### Changed
- **Claude Code y opencode abren también en entornos sin repositorio**, en modo
  configuración: configuran Odoo (parámetros, usuarios, compañías, módulos estándar,
  datos) pero no crean ni modifican módulos. La imagen operator elige el modo según haya
  repositorio o no. El agente ya no lo exige.

### Security
- **Sin repositorio, `/mnt/extra-addons` del operator se monta vacío y de solo lectura.**
  La imagen de Odoo declara ese directorio como volumen, y Docker lo daría con escritura
  aun con la raíz de solo lectura; Odoo carga módulos de ahí, así que se podría instalar
  código que el Odoo del entorno no tiene y dejarlo sin arrancar.

## [1.30.0] — 2026-09-15

### Changed
- **El límite de memoria de un Odoo va en megabytes exactos**, no redondeado hacia arriba
  a gigabytes enteros: `(1024 + 512 × workers) × 1,25` MB. En un servidor pequeño ese
  redondeo decidía si un entorno cabía o no. Se aplica a los contenedores que se creen
  o reconstruyan desde esta versión.
- **Un entorno sin workers pesa en CPU lo mismo que uno de un worker.** Docker lee
  `cpu_shares=0` como su valor por defecto, que es más de lo que recibe un Odoo de
  producción de un worker.

### Fixed
- **Clonar un entorno ya no copia los workers del origen.** Un clon de una producción de
  cuatro workers era un entorno de desarrollo del tamaño de producción, mientras el
  orchestrator había comprobado memoria para uno de desarrollo. `EnvCloneArgs` lleva
  ahora `base_workers`, que decide quien comprobó que cabe.

## [1.29.0] — 2026-09-11

### Removed
- **La herramienta de consola `odoo`.** Era un shell dentro del contenedor que sirve el
  entorno: lo que se lanzaba ahí contaba contra la memoria del Odoo de los usuarios y
  veía su `odoo.conf`, con la contraseña de la base y la de administración. Toda consola
  corre ahora en su operator (`shell`, `claude` u `opencode`), que tiene lo mismo y
  ninguno de esos riesgos; `ConsoleOpenArgs.tool` pasa a valer `shell` por defecto. Con
  ella se van el objetivo que colgaba el shell por su pid y `ConsoleTool.needs_operator`.

### Fixed
- **opencode no arrancaba en la consola** (`Failed to initialize OpenTUI render
  library … failed to map segment`). Desempaqueta una biblioteca nativa en `/tmp` y la
  carga, y Docker monta los tmpfs con `noexec` salvo que se pida `exec`. `/tmp` del
  operator se monta ahora con `exec`; siguen `nosuid`, `no-new-privileges` y sin
  capacidades, así que nada de lo que corra desde ahí gana privilegios.

## [1.28.0] — 2026-09-11

### Added
- **Consolas operator: terminal, Claude Code y opencode.** Además del shell dentro del
  contenedor Odoo, una sesión puede abrir `shell`, `claude` u `opencode` en un
  contenedor operator propio (`ghcr.io/dooservice/dooservice-operator:{versión}`), con
  el código y la base del entorno y ninguno de sus privilegios: sin capacidades,
  `no-new-privileges`, raíz de solo lectura, `/tmp` y home en memoria, límites de
  memoria, CPU y procesos. Va en una red propia de la sesión con solo pgdog; Postgres
  con su superusuario, el proxy y los Odoo de otros entornos quedan fuera. Se borra
  con la sesión, red incluida.

  El operator no tiene socket de Docker ni credenciales de git. Pide lo que no puede
  hacer por un socket unix de la sesión, montado de solo lectura: `status`, `restart`,
  `logs` y el turno de IA. Qué socket es decide qué entorno, así que no hay
  identificador que falsificar. No hay push desde la consola.

  Solo en desarrollo, y una sesión de IA por entorno. Las imágenes se descargan en
  segundo plano por cada versión de Odoo con entornos de desarrollo, y el heartbeat
  anuncia `operator/{versión}` cuando están.

- **Copia de trabajo prestada y saneada.** La copia del entorno se presta a la primera
  consola y se recupera cuando cierra la última, nunca con otra escribiendo. Al
  recuperarla se cierra a cualquiera que no sea el agente, se reescribe cada config
  de git con una lista blanca de claves, se quitan hooks, redirecciones y enlaces que
  salgan de la copia; si no se puede sanear, `.git` se aparta y el siguiente deploy
  falla en vez de ejecutar nada. Al arrancar, el agente limpia los operator que dejó
  una ejecución anterior.

- **Deploys retenidos mientras hay una consola.** `git.pull`, `env.rebuild`,
  `env.rollback`, `submodule.sync`, `backup.restore` y los borrados se niegan mientras
  una consola tiene el código del entorno, y una consola no abre durante un deploy.

- `DockerClient.run_hardened`, `create_network`, `image_present`, `find_containers` y
  `open_log_stream` (`LogStream`), y volúmenes de solo lectura con el sufijo `:ro`.

### Security
- **Los addons se montan de solo lectura** en el Odoo del entorno y en los contenedores
  de un solo uso que ejecutan su código (clonado, neutralizado). El agente ejecuta git
  en el host sobre esa copia, y un `.git/config` escrito desde dentro de un contenedor
  le haría ejecutar lo que nombre. Aplica a los contenedores creados desde esta
  versión: los existentes lo reciben al reconstruirse.
- `git submodule update` corre con hooks, fsmonitor y los transportes `file` y `ext`
  desactivados desde la línea de comandos, donde la config del repositorio no puede
  cambiarlos.

## [1.27.0] — 2026-09-11

### Added
- **Consolas de terminal sobre los entornos.** El agente abre un shell con PTY dentro
  del contenedor Odoo de un entorno y lo puentea con el navegador por Core NATS, en
  cuatro sujetos por sesión: `console.{agent}.{sesión}.in|ctl|out|evt`. Bajo el agente
  primero para que un solo permiso en su JWT cubra todas sus sesiones y ninguna ajena;
  bajo la sesión después para que a un navegador se le pueda dar exactamente una.
  Solo fuera de producción: el handler lo rechaza también aquí, porque es este lado el
  que sabe qué se abriría.

  El exec se arranca contra `docker.sock` con el upgrade de conexión que documenta la
  API de Docker, y no sacando el socket de la respuesta HTTP de docker-py: así ningún
  byte se queda en el búfer de esa respuesta, ninguna sesión ocupa un hilo del pool
  que comparten deploys y backups, y la contrapresión sale sola.

  La salida va numerada por byte y el navegador confirma hasta dónde ha pintado; con
  más de 256 KB sin confirmar se deja de leer el PTY. Se guardan los últimos 256 KB
  para que una reconexión retome donde se quedó. Abrir se contesta antes de que la
  sesión esté lista, y el navegador pide `resume` al conectar, así nadie tiene que
  ganar una carrera por suscribirse primero.

  Cerrar cuelga el shell de verdad: Docker no tiene ninguna llamada que termine un
  exec, y cortar la conexión no lo termina — comprobado contra un daemon real. El
  proceso deja su pid al entrar y la sesión manda HUP a su grupo al salir. Límites:
  60 s sin ping, 30 min sin actividad, 4 h en total, 8 sesiones por servidor.

- **`capabilities` en el heartbeat.** Un agente anuncia `console/1` solo si el JWT con
  el que conectó le permite los sujetos de consola, no según el fichero en disco: el
  cliente lo lee al conectar y solo entonces.

- `DockerClient.create_exec`, `open_exec_stream`, `resize_exec` e `inspect_exec`, y
  `credentials.grants()` para leer los permisos de un JWT.

### Fixed
- **Una consulta síncrona lenta dejaba mudo a todo el servidor.** El cliente NATS
  ejecuta los callbacks de una suscripción uno tras otro, así que cada consulta al
  agente esperaba detrás de la más lenta hasta que el orchestrator se rendía a los 30
  segundos. Ahora cada una va en su propia tarea.

### Changed
- Los tests contra Docker y NATS reales van marcados `docker` y no corren por defecto,
  como en el orchestrator: `uv run pytest -m docker`.

## [1.26.2] — 2026-08-26

### Fixed
- **Clonar un entorno neutralizaba antes de que sus addons existieran.** Completa el
  arreglo de 1.26.1, que por sí solo no alcanzaba al caso que más importa.

  `env.clone` importa los datos —y neutraliza— en el paso 55, y clona el repositorio en
  el 88. En el momento de neutralizar, el directorio de addons del destino todavía no
  existe, así que montarlo no servía de nada: la copia de producción seguía llegando a
  staging con los módulos propios sin tocar.

  Ahora se neutraliza dos veces. La primera sigue donde estaba, en la importación, y
  desactiva de inmediato los cron y los servidores de correo de los módulos base: es lo
  que cierra la ventana en la que un clon recién arrancado podría mandar correo real.
  La segunda va después de clonar el repositorio, ya con los módulos en disco, y es la
  que aplica su `neutralize.sql`. Neutralizar es idempotente, así que repetirlo no
  cuesta nada.

  Un `provision` no necesita el segundo paso: su base se inicializa vacía y no tiene
  ningún módulo propio instalado que neutralizar.

## [1.26.1] — 2026-08-26

### Fixed
- **Neutralizar dejaba intactos todos los módulos que no son de Odoo.** Un entorno
  clonado desde producción decía haberse neutralizado, y sus módulos propios y de la OCA
  seguían con las credenciales, los cron y los servidores de correo de producción.

  Odoo aplica el `neutralize.sql` de un módulo solo si encuentra ese módulo en disco, y
  descarta con un aviso —no con un error— cualquier entrada de `addons_path` que no sea
  un directorio real. El contenedor efímero que neutraliza montaba el `odoo.conf`, que
  nombraba `/mnt/extra-addons`, pero no montaba ese volumen: Odoo leía la ruta, no la
  encontraba, la descartaba y neutralizaba únicamente los módulos base. Todo ello sin
  fallar en ningún punto, que es lo que lo hacía invisible.

  Ahora ambos caminos —`neutralize_database` y el `db load --neutralize` del clonado—
  montan el directorio de addons y pasan `--addons-path` explícito. La lista sale de
  `addons.scan`, la misma función que escribe el `odoo.conf`, y no de releer ese fichero:
  así sigue siendo correcta en un entorno cuyo conf no se reescribió tras un sync.

  La opción va **antes** del subcomando: `odoo db load` analiza sus propios argumentos y
  responde `unrecognized arguments: --addons-path` si va después. Hay tests que fijan
  tanto su presencia como su posición.

## [1.26.0] — 2026-08-26

### Changed
- **El agente ya no propone dónde va un objeto, solo dice qué está subiendo.** Manda el
  proyecto y el origen junto al entorno y el fichero; la clave la compone el
  orchestrator, que es quien sabe a qué organización pertenece este servidor.

  Y al confirmar una subida ya no manda la clave: el orchestrator la lee de la fila que
  él mismo escribió al firmar. Un servidor podía cerrar una subida contra una ruta que
  nunca se le dio, lo cual era raro de permitir teniendo la respuesta ya archivada.

- **El nombre del fichero dice qué es**: `20260826T143000Z-scheduled-full.zip` en vez de
  `20260826_143000-full.zip`. Ordenable, y con el origen a la vista sin abrirlo ni
  cruzarlo con la base.

### Removed
- `InvalidBackupObjectKeyError` y la comprobación de prefijo que la usaba. Existían para
  que un entorno no reclamara un objeto de otro, y eso dejó de poder pasar cuando la
  clave la construye entera el orchestrator: una que este lado pudiera objetar no le
  llega nunca.

## [1.25.0] — 2026-08-26

### Added
- **Una política de retención, fija y del sistema.** Hasta ahora un entorno conservaba
  **un solo backup programado**: el planificador retiraba todos los anteriores. Quien
  descubría el lunes que algo se rompió el viernes solo tenía el de anoche, que ya
  contenía el problema.

  Ahora se conservan tres ventanas — 7 diarios, 4 semanales, 3 mensuales — más los 3
  últimos pre-deploy y los 5 últimos manuales. Sobre 90 días de backups diarios eso
  deja 11, no 14: el del lunes es a la vez el más reciente de su día y de su semana, y
  se conserva **una vez**. Nada se copia para ascender de categoría.

  La clase se deriva de `created_at`; no hay columna nueva, que además era obligatorio
  — la base del agente se crea con `generate_schemas(safe=True)` y no tiene migraciones,
  así que un campo nuevo nunca llegaría a un agente ya instalado. `retention.py` es una
  función pura: sin base de datos, sin reloj, sin red, y por eso comprobable con fechas
  inventadas en vez de con noventa días reales.

- **`backup.retention`**, para pasar la política por un entorno a demanda. Con
  `dry_run` por defecto: responde qué retiraría y cuánto liberaría sin tocar nada, que
  es lo que hace seguro apuntarlo a una flota que lleva meses guardándolo todo.

### Fixed
- **Un rollback dejaba bytes que nadie volvía a ver.** `EnvRollback` marcaba los
  backups de las revisiones descartadas con `mark_dropped` directamente, sin borrar el
  fichero: los bytes se quedaban en el disco o en el bucket **y** dejaban de contarse,
  porque el uso solo suma lo que sigue `completed`. Ahora pasa por `BackupService.drop`,
  que retira el fichero y luego marca la fila.

## [1.24.2] — 2026-08-26

### Changed
- **`orchestrator_url` se configura en un solo sitio.** El `Config` del SDK dejó de
  leerlo de la tabla `[sdk]` y del entorno; ahora solo lo rellena el agente desde el
  `orchestrator_url` del nivel raíz de su `agent.toml`, que es la misma dirección con
  la que se enrola y renueva credenciales.

  Estaba en dos sitios, y eso costó una hora de diagnóstico en producción: la clave
  escrita unas líneas por debajo de `[sdk]` la asignaba TOML a esa sección, el SDK la
  leía bien, y el agente la sobrescribía con el valor vacío de la raíz. Nada fallaba —
  los backups simplemente se quedaban en el servidor, y solo se notó al intentar
  descargar uno.

## [1.24.1] — 2026-08-26

### Fixed
- **Un agente que dejaba el backup en su disco no decía por qué.** Si no tenía
  `orchestrator_url`, o no encontraba su identidad de NATS, devolvía una lista vacía de
  destinos sin registrar nada — y un backup que se queda en el servidor a propósito es
  indistinguible de uno que se quedó por un fallo de configuración. La diferencia solo
  aparecía al intentar descargarlo.

  Ahora lo dice en cada caso: qué falta en la configuración, que el orchestrator no
  ofreció destinos, o a cuáles va.

## [1.24.0] — 2026-08-26

### Changed
- **Un agente ya no tiene credenciales de almacenamiento.** `S3Config` y la sección
  `[sdk.s3]` desaparecen, y con ellas la última clave que vivía en texto plano en
  hardware que administra un cliente. Es el mismo viaje que hizo el DNS en 1.23.0.

  Con una diferencia: el backup se genera aquí y son gigabytes, así que el
  orchestrator no puede subirlo él. Lo que hace es firmar. `OrchestratorStorage`
  pregunta dónde poner un backup, sube con las URLs que recibe y confirma; el
  `BackupBackend` y su `S3Backend` sobran y se van enteros.

  `BackupService.create` decide **después** del dump y no antes: hasta que el fichero
  existe no hay nada que colocar. Sube a todos los destinos que le den, y basta con
  que uno responda para contarlo como guardado — un backup no debería perderse porque
  el tercer bucket estuviera caído. Si no responde ninguno, se queda en este disco,
  que es donde vivían todos antes de que hubiera otro sitio.

- **Firmar deja de ser cosa del agente.** `query.backup.download_url` y
  `query.backup.multipart_url` desaparecen del registro de jobs: el orchestrator tiene
  las credenciales y firma directamente, sin dar un salto por NATS.
  `backup.multipart.complete` sigue existiendo, pero ahora solo escribe la fila — el
  orchestrator ya cerró la subida. Sus args llevan `backup_id` porque el orchestrator
  tiene que archivar la copia antes de que el agente escriba nada.

- **`Config` gana `orchestrator_url`** y `BackupRepository.update_status` acepta
  `storage_type`, que ahora se conoce al terminar y no al empezar.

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
