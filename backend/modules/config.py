"""Settings, read from the environment (backend/.env in development)."""

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"


@dataclass(frozen=True)
class MySQLSettings:
    host: str
    port: int
    user: str
    password: str = field(repr=False)
    database: str


@dataclass(frozen=True)
class FirebaseSettings:
    """Firebase calls these public: they name the project, they do not open it."""
    project_id: str
    api_key: str
    auth_domain: str


@dataclass(frozen=True)
class Settings:
    data_dir: Path = BACKEND_DIR / "data"
    allowed_origins: tuple[str, ...] = tuple(DEFAULT_ORIGINS.split(","))
    max_upload_mb: int = 25
    max_rows_per_table: int = 500_000
    max_columns: int = 500
    max_datasets: int = 20
    max_result_rows: int = 5_000
    max_result_mb: float = 5
    query_timeout_seconds: float = 15
    session_memory_mb: int = 512
    session_disk_mb: int = 500
    min_free_disk_mb: int = 200  # below this, nothing new is stored
    session_ttl_hours: float = 72
    account_ttl_days: float = 30  # the same, for data that belongs to an account
    max_sessions: int = 200
    sessions_per_hour: int = 20
    # Header holding the visitor's address when the app is behind a proxy.
    client_ip_header: str = ""
    # Each session in use runs in its own process, so one query cannot take the
    # server down. Processes above this many, or idle ones, are put to sleep.
    isolate_sessions: bool = True
    max_awake_sessions: int = 8
    worker_memory_mb: int = 1536
    questions_per_minute: int = 20
    questions_per_day: int = 2_000
    questions_per_visitor: int = 200  # each day
    allowed_hosts: tuple[str, ...] = ("localhost", "127.0.0.1", "[::1]")
    api_docs: bool = True
    llm_model: str = ""
    groq_api_key: str = field(default="", repr=False)
    mysql: MySQLSettings | None = None
    firebase: FirebaseSettings | None = None  # None means the app has no accounts

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @classmethod
    def from_env(cls) -> "Settings":
        env = os.environ

        def number(name, default, kind=int):
            raw = env.get(name, "").strip()
            if not raw:
                return default
            try:
                value = kind(raw)
            except ValueError:
                raise ValueError(f"{name} in .env must be a number, but it is {raw!r}.") from None
            if value <= 0:
                raise ValueError(f"{name} in .env must be greater than zero.")
            return value

        origins = tuple(
            o.strip().rstrip("/")
            for o in (env.get("ALLOWED_ORIGINS") or DEFAULT_ORIGINS).split(",")
            if o.strip()
        )
        if "*" in origins:
            raise ValueError("ALLOWED_ORIGINS must list exact origins; '*' is not allowed.")

        hosts = tuple(h.strip().lower() for h in env.get("ALLOWED_HOSTS", "").split(",")
                      if h.strip())

        # MySQL is optional: leaving DB_HOST empty switches it off.
        mysql = None
        if env.get("DB_HOST", "").strip():
            mysql = MySQLSettings(
                host=env["DB_HOST"].strip(),
                port=number("DB_PORT", 3306),
                user=env.get("DB_USER", ""),
                password=env.get("DB_PASSWORD", ""),
                database=env.get("DB_NAME", "").strip() or "northwind",
            )

        # Accounts are optional too, but half a setup must not leave the app open.
        firebase = None
        project_id, api_key, domain = (env.get(f"FIREBASE_{name}", "").strip() for name in
                                       ("PROJECT_ID", "API_KEY", "AUTH_DOMAIN"))
        if project_id or api_key or domain:
            if not (project_id and api_key):
                raise ValueError("Accounts need both FIREBASE_PROJECT_ID and FIREBASE_API_KEY "
                                 "in .env. Remove both to switch accounts off.")
            firebase = FirebaseSettings(project_id, api_key,
                                        domain or f"{project_id}.firebaseapp.com")

        return cls(
            data_dir=Path(env.get("DATA_DIR", "").strip() or cls.data_dir),
            allowed_origins=origins,
            max_upload_mb=number("MAX_UPLOAD_MB", cls.max_upload_mb),
            max_rows_per_table=number("MAX_ROWS_PER_TABLE", cls.max_rows_per_table),
            max_result_rows=number("MAX_RESULT_ROWS", cls.max_result_rows),
            max_result_mb=number("MAX_RESULT_MB", cls.max_result_mb, float),
            query_timeout_seconds=number(
                "QUERY_TIMEOUT_SECONDS", cls.query_timeout_seconds, float
            ),
            session_memory_mb=number("SESSION_MEMORY_MB", cls.session_memory_mb),
            session_ttl_hours=number("SESSION_TTL_HOURS", cls.session_ttl_hours, float),
            account_ttl_days=number("ACCOUNT_TTL_DAYS", cls.account_ttl_days, float),
            max_sessions=number("MAX_SESSIONS", cls.max_sessions),
            sessions_per_hour=number("SESSIONS_PER_HOUR", cls.sessions_per_hour),
            client_ip_header=env.get("CLIENT_IP_HEADER", "").strip(),
            max_awake_sessions=number("MAX_AWAKE_SESSIONS", cls.max_awake_sessions),
            worker_memory_mb=number("WORKER_MEMORY_MB", cls.worker_memory_mb),
            questions_per_minute=number("QUESTIONS_PER_MINUTE", cls.questions_per_minute),
            questions_per_day=number("QUESTIONS_PER_DAY", cls.questions_per_day),
            questions_per_visitor=number("QUESTIONS_PER_VISITOR", cls.questions_per_visitor),
            session_disk_mb=number("SESSION_DISK_MB", cls.session_disk_mb),
            allowed_hosts=hosts or cls.allowed_hosts,
            api_docs=env.get("API_DOCS", "").strip().lower() not in ("false", "0", "no", "off"),
            llm_model=env.get("LLM_MODEL", "").strip(),
            groq_api_key=env.get("GROQ_API_KEY", "").strip(),
            mysql=mysql,
            firebase=firebase,
        )
