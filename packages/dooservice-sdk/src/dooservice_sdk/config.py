"""DooService runtime configuration — loaded from a TOML file or environment variables."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path

from dotenv import load_dotenv
import tomlkit

from dooservice_models import DEFAULT_DATA_DIR, DEFAULT_PG_SUPERUSER_PASSWORD


@dataclass(slots=True)
class ProxyDefaults:
    base_domain:       str       = field(default="")
    secondary_domains: list[str] = field(default_factory=list)
    acme_email:        str       = field(default="")
    acme_staging:      bool      = field(default=False)
    dashboard_enabled: bool      = field(default=False)
    dashboard_domain:  str       = field(default="")
    server_ip:         str       = field(default="")

    @classmethod
    def from_env(cls) -> ProxyDefaults:
        return cls(
            base_domain=os.environ.get("DOOSERVICE_BASE_DOMAIN", ""),
            secondary_domains=json.loads(os.environ.get("DOOSERVICE_SECONDARY_DOMAINS", "[]")),
            acme_email=os.environ.get("DOOSERVICE_ACME_EMAIL", ""),
            acme_staging=bool(os.environ.get("DOOSERVICE_ACME_STAGING")),
            dashboard_enabled=bool(os.environ.get("DOOSERVICE_DASHBOARD_ENABLED")),
            dashboard_domain=os.environ.get("DOOSERVICE_DASHBOARD_DOMAIN", ""),
            server_ip=os.environ.get("DOOSERVICE_SERVER_IP", ""),
        )

    @classmethod
    def from_dict(cls, data: dict) -> ProxyDefaults:
        return cls(
            base_domain=data.get("base_domain", ""),
            secondary_domains=data.get("secondary_domains", []),
            acme_email=data.get("acme_email", ""),
            acme_staging=data.get("acme_staging", False),
            dashboard_enabled=data.get("dashboard_enabled", False),
            dashboard_domain=data.get("dashboard_domain", ""),
            server_ip=data.get("server_ip", ""),
        )


@dataclass(slots=True)
class PostgresSettings:
    superuser_password:                    str = DEFAULT_PG_SUPERUSER_PASSWORD
    max_connections:                       int = 450
    #: Slots nobody else may take, so somebody can still get in and look when it is full.
    superuser_reserved_connections:        int = 5
    shared_buffers:                        str = "128MB"
    effective_cache_size:                  str = "512MB"
    work_mem:                              str = "8MB"
    maintenance_work_mem:                  str = "64MB"
    #: Without this each autovacuum worker inherits `maintenance_work_mem`: with eight
    #: workers and 2 GiB, the server can claim 16 GiB at once.
    autovacuum_work_mem:                   str = "256MB"
    random_page_cost:                      str = "1.1"
    effective_io_concurrency:              int = 200
    wal_compression:                       str = "on"
    checkpoint_completion_target:          str = "0.9"
    max_wal_size:                          str = "2GB"
    min_wal_size:                          str = "512MB"
    autovacuum_max_workers:                int = 4
    autovacuum_naptime:                    str = "30s"
    autovacuum_vacuum_scale_factor:        str = "0.05"
    tcp_keepalives_idle:                   int = 60
    tcp_keepalives_interval:               int = 10
    tcp_keepalives_count:                  int = 6
    idle_in_transaction_session_timeout:   str = "300s"
    # Disabled on purpose: every client reaches this server through PgDog, and a
    # pooled connection sitting idle is the pool doing its job. Postgres killing it
    # after ten minutes does not free anything worth freeing —the pooler opens
    # another— and the error surfaces to whoever asks next, which is Odoo.
    idle_session_timeout:                  str = "0"
    #: Odoo kills its own worker at 600 s, but the query stays alive in Postgres holding
    #: a slot nobody is going to release.
    statement_timeout:                     str = "900s"

    @classmethod
    def from_env(cls) -> PostgresSettings:
        return cls(
            superuser_password=os.environ.get("DOOSERVICE_PG_SUPERUSER_PASSWORD", DEFAULT_PG_SUPERUSER_PASSWORD),
            max_connections=int(os.environ.get("DOOSERVICE_PG_MAX_CONNECTIONS", "450")),
            superuser_reserved_connections=int(
                os.environ.get("DOOSERVICE_PG_SUPERUSER_RESERVED_CONNECTIONS", "5")
            ),
            shared_buffers=os.environ.get("DOOSERVICE_PG_SHARED_BUFFERS", "128MB"),
            effective_cache_size=os.environ.get("DOOSERVICE_PG_EFFECTIVE_CACHE_SIZE", "512MB"),
            work_mem=os.environ.get("DOOSERVICE_PG_WORK_MEM", "8MB"),
            maintenance_work_mem=os.environ.get("DOOSERVICE_PG_MAINTENANCE_WORK_MEM", "64MB"),
            autovacuum_work_mem=os.environ.get("DOOSERVICE_PG_AUTOVACUUM_WORK_MEM", "256MB"),
            random_page_cost=os.environ.get("DOOSERVICE_PG_RANDOM_PAGE_COST", "1.1"),
            effective_io_concurrency=int(os.environ.get("DOOSERVICE_PG_EFFECTIVE_IO_CONCURRENCY", "200")),
            wal_compression=os.environ.get("DOOSERVICE_PG_WAL_COMPRESSION", "on"),
            checkpoint_completion_target=os.environ.get("DOOSERVICE_PG_CHECKPOINT_COMPLETION_TARGET", "0.9"),
            max_wal_size=os.environ.get("DOOSERVICE_PG_MAX_WAL_SIZE", "2GB"),
            min_wal_size=os.environ.get("DOOSERVICE_PG_MIN_WAL_SIZE", "512MB"),
            autovacuum_max_workers=int(os.environ.get("DOOSERVICE_PG_AUTOVACUUM_MAX_WORKERS", "4")),
            autovacuum_naptime=os.environ.get("DOOSERVICE_PG_AUTOVACUUM_NAPTIME", "30s"),
            autovacuum_vacuum_scale_factor=os.environ.get("DOOSERVICE_PG_AUTOVACUUM_VACUUM_SCALE_FACTOR", "0.05"),
            tcp_keepalives_idle=int(os.environ.get("DOOSERVICE_PG_TCP_KEEPALIVES_IDLE", "60")),
            tcp_keepalives_interval=int(os.environ.get("DOOSERVICE_PG_TCP_KEEPALIVES_INTERVAL", "12")),
            tcp_keepalives_count=int(os.environ.get("DOOSERVICE_PG_TCP_KEEPALIVES_COUNT", "6")),
            idle_in_transaction_session_timeout=os.environ.get(
                "DOOSERVICE_PG_IDLE_IN_TRANSACTION_SESSION_TIMEOUT", "300s"
            ),
            idle_session_timeout=os.environ.get("DOOSERVICE_PG_IDLE_SESSION_TIMEOUT", "0"),
            statement_timeout=os.environ.get("DOOSERVICE_PG_STATEMENT_TIMEOUT", "900s"),
        )

    @classmethod
    def from_dict(cls, data: dict) -> PostgresSettings:
        return cls(
            superuser_password=data.get("superuser_password", DEFAULT_PG_SUPERUSER_PASSWORD),
            max_connections=int(data.get("max_connections", 450)),
            superuser_reserved_connections=int(data.get("superuser_reserved_connections", 5)),
            shared_buffers=data.get("shared_buffers", "128MB"),
            effective_cache_size=data.get("effective_cache_size", "512MB"),
            work_mem=data.get("work_mem", "8MB"),
            maintenance_work_mem=data.get("maintenance_work_mem", "64MB"),
            autovacuum_work_mem=data.get("autovacuum_work_mem", "256MB"),
            random_page_cost=data.get("random_page_cost", "1.1"),
            effective_io_concurrency=int(data.get("effective_io_concurrency", 200)),
            wal_compression=data.get("wal_compression", "on"),
            checkpoint_completion_target=data.get("checkpoint_completion_target", "0.9"),
            max_wal_size=data.get("max_wal_size", "2GB"),
            min_wal_size=data.get("min_wal_size", "512MB"),
            autovacuum_max_workers=int(data.get("autovacuum_max_workers", 4)),
            autovacuum_naptime=data.get("autovacuum_naptime", "30s"),
            autovacuum_vacuum_scale_factor=data.get("autovacuum_vacuum_scale_factor", "0.05"),
            tcp_keepalives_idle=int(data.get("tcp_keepalives_idle", 60)),
            tcp_keepalives_interval=int(data.get("tcp_keepalives_interval", 10)),
            tcp_keepalives_count=int(data.get("tcp_keepalives_count", 6)),
            idle_in_transaction_session_timeout=data.get("idle_in_transaction_session_timeout", "300s"),
            idle_session_timeout=data.get("idle_session_timeout", "0"),
            statement_timeout=data.get("statement_timeout", "900s"),
        )


@dataclass(slots=True)
class PgDogSettings:
    """How the pooler shares connections out, and how long they last.

    `pooler_mode` is session and stays that way: the websocket bus listens with `LISTEN
    imbus` and each cron worker with `LISTEN cron_trigger`, and a listen is session state.
    In transaction mode the connection goes back to the pool on every commit, the listen
    is lost, and the notification is delivered to another connection or to none.

    That is why both recycling times are enormous: those connections sit idle for hours
    because waiting is their job, and closing them by age turns off that environment's
    websockets without saying anything. An hour of `server_lifetime` was enough to knock
    them down once an hour.
    """

    workers:              int = 4
    pooler_mode:          str = "session"
    default_pool_size:    int = 14
    maintenance_pool_size: int = 3
    min_pool_size:        int = 1
    connect_timeout:      int = 5000
    #: Queueing is normal in session mode, and waiting beats failing.
    checkout_timeout:     int = 15000
    idle_timeout:         int = 86400000
    server_lifetime:      int = 604800000

    @classmethod
    def from_env(cls) -> PgDogSettings:
        return cls(
            workers=int(os.environ.get("DOOSERVICE_PGDOG_WORKERS", "4")),
            pooler_mode=os.environ.get("DOOSERVICE_PGDOG_POOLER_MODE", "session"),
            default_pool_size=int(os.environ.get("DOOSERVICE_PGDOG_DEFAULT_POOL_SIZE", "14")),
            maintenance_pool_size=int(os.environ.get("DOOSERVICE_PGDOG_MAINTENANCE_POOL_SIZE", "3")),
            min_pool_size=int(os.environ.get("DOOSERVICE_PGDOG_MIN_POOL_SIZE", "1")),
            connect_timeout=int(os.environ.get("DOOSERVICE_PGDOG_CONNECT_TIMEOUT", "5000")),
            checkout_timeout=int(os.environ.get("DOOSERVICE_PGDOG_CHECKOUT_TIMEOUT", "15000")),
            idle_timeout=int(os.environ.get("DOOSERVICE_PGDOG_IDLE_TIMEOUT", "86400000")),
            server_lifetime=int(os.environ.get("DOOSERVICE_PGDOG_SERVER_LIFETIME", "604800000")),
        )

    @classmethod
    def from_dict(cls, data: dict) -> PgDogSettings:
        return cls(
            workers=int(data.get("workers", 4)),
            pooler_mode=data.get("pooler_mode", "session"),
            default_pool_size=int(data.get("default_pool_size", 14)),
            maintenance_pool_size=int(data.get("maintenance_pool_size", 3)),
            min_pool_size=int(data.get("min_pool_size", 1)),
            connect_timeout=int(data.get("connect_timeout", 5000)),
            checkout_timeout=int(data.get("checkout_timeout", 15000)),
            idle_timeout=int(data.get("idle_timeout", 86400000)),
            server_lifetime=int(data.get("server_lifetime", 604800000)),
        )


@dataclass(slots=True)
class AiSettings:
    """The account a configuration session talks to a model with.

    It lives on the server and not in this platform's database on purpose: the key belongs
    to whoever pays for the tokens, and a copy of it here would be a copy of somebody
    else's credential on our side. No key, no sessions — which is a plain answer rather
    than a session that opens and then cannot think.
    """

    api_key: str = ""
    model:   str = ""

    @classmethod
    def from_env(cls) -> AiSettings:
        return cls(
            api_key=os.environ.get("DOOSERVICE_AI_API_KEY", ""),
            model=os.environ.get("DOOSERVICE_AI_MODEL", ""),
        )

    @classmethod
    def from_dict(cls, data: dict) -> AiSettings:
        return cls(api_key=data.get("api_key", ""), model=data.get("model", ""))

    @property
    def usable(self) -> bool:
        return bool(self.api_key.strip())


@dataclass(slots=True)
class Config:
    """Agent runtime config. Only `data_dir` is configurable — all subpaths derive from it."""

    data_dir:           Path = DEFAULT_DATA_DIR
    debug:              bool = False
    #: Where this server asks for somewhere to put a backup. Empty means it has
    #: nobody to ask, and every backup stays on this disk.
    #:
    #: Set by the agent from the `orchestrator_url` at the top of its config, never
    #: read from the `[sdk]` table. One key in one place: it is the same address the
    #: agent enrols and renews credentials with, and two copies of it is two things
    #: that can disagree.
    orchestrator_url:   str  = ""
    postgres: PostgresSettings    = field(default_factory=PostgresSettings)
    pgdog:    PgDogSettings       = field(default_factory=PgDogSettings)
    proxy:    ProxyDefaults          = field(default_factory=ProxyDefaults)
    ai:       AiSettings          = field(default_factory=AiSettings)


    # ── Derived paths (read-only, always rooted at data_dir) ────────────────
    @property
    def db_path(self) -> Path:
        return self.data_dir / "agent.db"

    @property
    def pgdog_config_dir(self) -> Path:
        return self.data_dir / "pgdog"

    @property
    def letsencrypt_dir(self) -> Path:
        return self.data_dir / "letsencrypt"

    @property
    def certificates_dir(self) -> Path:
        """Where a certificate issued elsewhere lives, with the key that never left."""
        return self.data_dir / "certs"

    @property
    def projects_dir(self) -> Path:
        return self.data_dir / "projects"

    @property
    def consoles_dir(self) -> Path:
        """One directory per operator console, holding the socket its container talks to."""
        return self.data_dir / "consoles"

    @property
    def nats_creds_path(self) -> Path:
        """This agent's own NATS identity, issued and refreshed by the orchestrator."""
        return self.data_dir / "nats.creds"

    @classmethod
    def from_env(cls) -> Config:
        load_dotenv()
        return cls(
            data_dir=Path(os.environ.get("DOOSERVICE_DATA_DIR", DEFAULT_DATA_DIR)),
            debug=bool(os.environ.get("DOOSERVICE_DEBUG")),
            postgres=PostgresSettings.from_env(),
            pgdog=PgDogSettings.from_env(),
            proxy=ProxyDefaults.from_env(),
            ai=AiSettings.from_env(),
        )

    @classmethod
    def from_dict(cls, data: dict) -> Config:
        return cls(
            data_dir=Path(data.get("data_dir", DEFAULT_DATA_DIR)),
            debug=data.get("debug", False),
            postgres=PostgresSettings.from_dict(data.get("postgres", {})),
            pgdog=PgDogSettings.from_dict(data.get("pgdog", {})),
            proxy=ProxyDefaults.from_dict(data.get("proxy", {})),
            ai=AiSettings.from_dict(data.get("ai", {})),
        )

    @classmethod
    def from_toml(cls, path: Path) -> Config:
        with open(path) as file:
            data = tomlkit.load(file).unwrap()
        return cls.from_dict(data)
