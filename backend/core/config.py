"""Configuration module for the Railway Data Quality System backend."""
import os
import re
from pathlib import Path

from backend.core.settings import load_config_file


BASE_DIR = Path(__file__).resolve().parent.parent.parent


def _load_env_file():
    env_path = BASE_DIR / '.env'
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding='utf-8').splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        os.environ.setdefault(key, value)


_load_env_file()
_HADOOP_DEFAULTS = load_config_file('hadoop.yaml')


_CONTROL_ESCAPES = {'\r': r'\r', '\n': r'\n', '\t': r'\t'}


def _clean_env_value(value: str) -> str:
    """Repair an environment value that contains stray control characters.

    Some external tooling writes a Windows path after interpreting escape
    sequences, so ``\\raw`` becomes a carriage return followed by ``aw``.
    Re-escape those control characters and strip surrounding whitespace.
    """
    return re.sub(
        r'[\r\n\t]',
        lambda match: _CONTROL_ESCAPES[match.group()],
        value.strip(),
    )


def _env_path(name: str, default: Path) -> Path:
    """Resolve a directory/file path from the environment with a fallback."""
    raw = os.environ.get(name)
    if not raw:
        return Path(default)
    return Path(_clean_env_value(raw))


def _env_str(name: str, default: str = '') -> str:
    """Return a cleaned string from the environment or ``default``."""
    raw = os.environ.get(name)
    if raw is None or raw == '':
        return str(default or '').strip()
    return _clean_env_value(raw)


def _env_bool(name: str, default: bool) -> bool:
    """Parse a boolean environment value, tolerating common spellings."""
    raw = os.environ.get(name)
    if raw is None or raw.strip() == '':
        return bool(default)
    return raw.strip().lower() in ('1', 'true', 'yes', 'on')


def _env_list(name: str) -> list:
    """Parse a comma-separated environment value into a clean list."""
    return [
        item.strip()
        for item in (os.environ.get(name) or '').split(',')
        if item.strip()
    ]


class BaseConfig:
    """Base configuration with defaults.

    All values are resolved from environment variables where practical so that
    secrets and host-specific paths are never hard-coded into the source tree.
    """

    # Flask configuration
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'railway-data-quality-secret-key'
    DEBUG = os.environ.get('FLASK_DEBUG', 'False').lower() == 'true'
    ENV = os.environ.get('FLASK_ENV', 'development')
    TESTING = False

    # API configuration
    API_TITLE = 'Railway Data Quality System API'
    API_VERSION = 'v1'
    API_DESCRIPTION = 'Enterprise Big Data Railway Data Quality & Cleaning Platform'

    # File upload configuration
    MAX_CONTENT_LENGTH = int(os.environ.get('MAX_UPLOAD_BYTES', 50 * 1024 * 1024))  # 50 MB
    ALLOWED_EXTENSIONS = {'csv'}

    # Processing concurrency. 0 means unlimited (legacy default for dev/tests);
    # demo/production-like deployments should set this to 1 on small instances.
    MAX_CONCURRENT_JOBS = int(os.environ.get('MAX_CONCURRENT_JOBS', '0') or 0)

    # Storage paths (all absolute, derived from project root)
    UPLOAD_DIR = _env_path('UPLOAD_FOLDER', BASE_DIR / 'storage' / 'raw')
    PROCESSED_DIR = _env_path('PROCESSED_FOLDER', BASE_DIR / 'storage' / 'processed')
    QUARANTINE_DIR = _env_path('QUARANTINE_FOLDER', BASE_DIR / 'storage' / 'quarantine')
    INTERIM_DIR = _env_path('INTERIM_FOLDER', BASE_DIR / 'storage' / 'interim')
    METADATA_DIR = BASE_DIR / 'storage' / 'metadata'
    OUTPUT_DIR = _env_path('OUTPUT_FOLDER', BASE_DIR / 'artifacts' / 'reports')
    EXPORT_DIR = BASE_DIR / 'artifacts' / 'exports'

    # Database
    # ``DATABASE_URL`` selects PostgreSQL (backend-only secret). An empty value
    # keeps the existing SQLite backend at ``DATABASE_PATH``. There is no silent
    # fallback when a PostgreSQL URL is configured but unusable.
    DATABASE_URL = _env_str('DATABASE_URL', '')
    DATABASE_PATH = _env_path('DATABASE_PATH', BASE_DIR / 'database' / 'railguard.db')
    # Bounded PostgreSQL pool and timeouts (ignored in SQLite mode).
    DATABASE_POOL_MIN = int(_env_str('DATABASE_POOL_MIN', '1') or 1)
    DATABASE_POOL_MAX = int(_env_str('DATABASE_POOL_MAX', '10') or 10)
    DATABASE_POOL_TIMEOUT = int(_env_str('DATABASE_POOL_TIMEOUT', '30') or 30)
    DATABASE_CONNECT_TIMEOUT = int(_env_str('DATABASE_CONNECT_TIMEOUT', '10') or 10)
    DATABASE_STATEMENT_TIMEOUT_MS = int(
        _env_str('DATABASE_STATEMENT_TIMEOUT_MS', '30000') or 30000
    )
    DATABASE_IDLE_TRANSACTION_TIMEOUT_MS = int(
        _env_str('DATABASE_IDLE_TRANSACTION_TIMEOUT_MS', '60000') or 60000
    )
    DATABASE_MAX_LIFETIME = int(_env_str('DATABASE_MAX_LIFETIME', '1800') or 1800)
    DATABASE_MAX_IDLE = int(_env_str('DATABASE_MAX_IDLE', '300') or 300)
    # Empty means "use the DSN's sslmode". Production validation requires
    # ``require`` or ``verify-full`` from one of the two places.
    DATABASE_SSL_MODE = _env_str('DATABASE_SSL_MODE', '')
    # Production refuses to start if migrations are missing or behind. Applying
    # migrations is always an explicit operator action; auto-migrate is a
    # non-production convenience and is rejected in production/staging.
    DATABASE_MIGRATIONS_REQUIRED = _env_bool('DATABASE_MIGRATIONS_REQUIRED', True)
    DATABASE_AUTO_MIGRATE = _env_bool('DATABASE_AUTO_MIGRATE', False)
    DATABASE_DISABLE_PREPARED_STATEMENTS = _env_bool(
        'DATABASE_DISABLE_PREPARED_STATEMENTS', False
    )
    # Used only by scripts/migrate_database.py. The runtime application must not
    # use the migration/owner role.
    DATABASE_MIGRATION_URL = _env_str('DATABASE_MIGRATION_URL', '')

    # Hadoop configuration (environment overrides configs/hadoop.yaml).
    # ``HADOOP_HOME``/``JAVA_HOME`` are native-host paths. WSL installations are
    # configured separately below so Windows and Linux paths never get mixed.
    HADOOP_HOME = _env_str('HADOOP_HOME', _HADOOP_DEFAULTS.get('hadoop_home', ''))
    HADOOP_STREAMING_JAR = _env_str(
        'HADOOP_STREAMING_JAR', _HADOOP_DEFAULTS.get('streaming_jar', '')
    )
    JAVA_HOME = _env_str('JAVA_HOME', _HADOOP_DEFAULTS.get('java_home', ''))
    YARN_RM_ADDRESS = _env_str(
        'YARN_RM_ADDRESS', _HADOOP_DEFAULTS.get('yarn_resourcemanager', 'localhost:8032')
    )
    HDFS_NAMENODE_ADDRESS = _env_str(
        'HDFS_NAMENODE_ADDRESS', _HADOOP_DEFAULTS.get('hdfs_namenode', 'localhost:9000')
    )
    ENABLE_HADOOP_INTEGRATION = _env_bool(
        'ENABLE_HADOOP_INTEGRATION', _HADOOP_DEFAULTS.get('enabled', True)
    )

    # How Hadoop commands are executed: ``auto`` (prefer WSL on Windows when
    # configured), ``wsl`` (force WSL) or ``native`` (run binaries on this host).
    HADOOP_EXECUTION_MODE = _env_str(
        'HADOOP_EXECUTION_MODE', _HADOOP_DEFAULTS.get('execution_mode', 'auto')
    ).lower()
    WSL_DISTRO = _env_str('WSL_DISTRO', _HADOOP_DEFAULTS.get('wsl_distro', ''))
    WSL_USER = _env_str('WSL_USER', _HADOOP_DEFAULTS.get('wsl_user', ''))
    WSL_HADOOP_HOME = _env_str(
        'WSL_HADOOP_HOME', _HADOOP_DEFAULTS.get('wsl_hadoop_home', '')
    )
    WSL_JAVA_HOME = _env_str(
        'WSL_JAVA_HOME', _HADOOP_DEFAULTS.get('wsl_java_home', '')
    )
    WSL_HADOOP_CONF_DIR = _env_str(
        'WSL_HADOOP_CONF_DIR', _HADOOP_DEFAULTS.get('wsl_hadoop_conf_dir', '')
    )
    WSL_PYTHON = _env_str(
        'WSL_PYTHON', _HADOOP_DEFAULTS.get('wsl_python', 'python3')
    ) or 'python3'

    # Processing
    HADOOP_JOB_TIMEOUT = int(
        _env_str('HADOOP_JOB_TIMEOUT', _HADOOP_DEFAULTS.get('job_timeout', 600)) or 600
    )
    HADOOP_PROBE_TIMEOUT = int(
        _env_str('HADOOP_PROBE_TIMEOUT', _HADOOP_DEFAULTS.get('probe_timeout', 15)) or 15
    )
    MAPREDUCE_REDUCERS = int(
        _env_str('MAPREDUCE_REDUCERS', _HADOOP_DEFAULTS.get('reducers', 2)) or 2
    )

    # Never silently pretend Hadoop ran. When a requested Hadoop job cannot
    # reach the cluster the service falls back to local mode and records that.
    ALLOW_LOCAL_FALLBACK = _env_bool(
        'HADOOP_ALLOW_LOCAL_FALLBACK', _HADOOP_DEFAULTS.get('allow_local_fallback', True)
    )

    # Edge security. Rate limiting is disabled by default for local development
    # and enabled by deploying with RATE_LIMIT_PER_MINUTE > 0.
    RATE_LIMIT_PER_MINUTE = int(os.environ.get('RATE_LIMIT_PER_MINUTE', '0') or 0)
    CORS_ORIGINS = [
        origin.strip()
        for origin in (os.environ.get('CORS_ORIGINS') or '').split(',')
        if origin.strip()
    ]
    # When a trusted reverse proxy terminates the connection (the supported
    # Compose/nginx deployment) the client address is the *last* entry of
    # X-Forwarded-For, because nginx appends the peer it actually saw. The
    # left-most entries are attacker-controlled. Keep this false for a directly
    # reachable backend so a forged header can never invent a new client.
    TRUST_PROXY_HEADERS = _env_bool('TRUST_PROXY_HEADERS', False)
    # Exact Host header allow-list. Empty disables the check (Flask default) and
    # is reported as a warning in production-like profiles.
    TRUSTED_HOSTS = _env_list('TRUSTED_HOSTS')

    # --- Authentication (Supabase Auth) ---
    # Access tokens are verified against the project's JWKS. These settings are
    # server-side only; the frontend uses VITE_SUPABASE_URL/VITE_SUPABASE_ANON_KEY.
    AUTH_REQUIRED = _env_bool('AUTH_REQUIRED', True)
    SUPABASE_URL = _env_str('SUPABASE_URL', '').rstrip('/')
    # Public anon key, used only by the legacy Jinja screens to start a Supabase
    # login. It is safe to expose; the service_role key must never be used here.
    SUPABASE_ANON_KEY = _env_str('SUPABASE_ANON_KEY', '')
    SUPABASE_JWT_ISSUER = _env_str(
        'SUPABASE_JWT_ISSUER',
        f'{SUPABASE_URL}/auth/v1' if SUPABASE_URL else '',
    ).rstrip('/')
    SUPABASE_JWT_AUDIENCE = _env_str('SUPABASE_JWT_AUDIENCE', 'authenticated')
    SUPABASE_JWKS_URL = _env_str(
        'SUPABASE_JWKS_URL',
        f'{SUPABASE_URL}/auth/v1/.well-known/jwks.json' if SUPABASE_URL else '',
    )
    AUTH_JWT_ALGORITHMS = _env_list('AUTH_JWT_ALGORITHMS') or ['RS256', 'ES256']
    # Server-side authorisation. Roles are never taken from the token or from
    # Supabase user_metadata; only these explicit ID lists grant access.
    AUTH_ALLOWED_USER_IDS = _env_list('AUTH_ALLOWED_USER_IDS')
    AUTH_ADMIN_USER_IDS = _env_list('AUTH_ADMIN_USER_IDS')
    # Local pytest profile only. Rejected by production/staging validation.
    AUTH_TESTING_BYPASS = False
    # Tests and local diagnostics may inject a callable ``verifier(token) ->
    # claims`` instead of reaching a real JWKS endpoint. Never set in deploy.
    AUTH_VERIFIER = None

    # Logging configuration
    LOG_LEVEL = os.environ.get('LOG_LEVEL', 'INFO')
    LOG_FILE = BASE_DIR / 'logs' / 'railguard.log'

    @classmethod
    def configured_execution_mode(cls) -> str:
        """Return the configured mode, normalised to ``auto``/``wsl``/``native``."""
        mode = (cls.HADOOP_EXECUTION_MODE or 'auto').strip().lower()
        return mode if mode in ('auto', 'wsl', 'native') else 'auto'

    @classmethod
    def wsl_configured(cls) -> bool:
        """True when enough WSL settings exist to attempt a Hadoop command."""
        return bool(cls.WSL_HADOOP_HOME and cls.WSL_PYTHON)

    @classmethod
    def effective_execution_mode(cls) -> str:
        """Resolve the mode that will actually be used on this host.

        ``wsl`` only makes sense on Windows. ``auto`` prefers a configured WSL
        installation there; otherwise the native host binaries are used.
        """
        mode = cls.configured_execution_mode()
        if mode == 'wsl':
            return 'wsl' if os.name == 'nt' else 'native'
        if mode == 'native':
            return 'native'
        if os.name == 'nt' and cls.wsl_configured():
            return 'wsl'
        return 'native'

    @classmethod
    def effective_hadoop_home(cls) -> str:
        """Return the Hadoop home for the mode that will actually run commands."""
        if cls.effective_execution_mode() == 'wsl':
            return cls.WSL_HADOOP_HOME
        return cls.HADOOP_HOME

    @classmethod
    def effective_java_home(cls) -> str:
        if cls.effective_execution_mode() == 'wsl':
            return cls.WSL_JAVA_HOME
        return cls.JAVA_HOME

    @classmethod
    def effective_hadoop_conf_dir(cls) -> str:
        if cls.effective_execution_mode() == 'wsl':
            return cls.WSL_HADOOP_CONF_DIR or (
                f'{cls.WSL_HADOOP_HOME}/etc/hadoop' if cls.WSL_HADOOP_HOME else ''
            )
        return ''

    @classmethod
    def wsl_path_warnings(cls) -> list:
        """Report WSL settings that accidentally contain Windows paths."""
        warnings = []
        for name in ('WSL_HADOOP_HOME', 'WSL_JAVA_HOME', 'WSL_HADOOP_CONF_DIR'):
            value = getattr(cls, name) or ''
            if value and ('\\' in value or (len(value) > 1 and value[1] == ':')):
                warnings.append(f'{name} must be a Linux path, got {value!r}')
        return warnings

    @classmethod
    def database_backend(cls) -> str:
        """Return the configured backend name without exposing the DSN."""
        return 'postgresql' if (cls.DATABASE_URL or '').strip() else 'sqlite'

    @classmethod
    def ensure_dirs(cls):
        """Create all required storage directories if they do not exist."""
        for d in (
            cls.UPLOAD_DIR, cls.PROCESSED_DIR, cls.QUARANTINE_DIR,
            cls.INTERIM_DIR, cls.METADATA_DIR, cls.OUTPUT_DIR, cls.EXPORT_DIR,
            cls.DATABASE_PATH.parent,
        ):
            Path(d).mkdir(parents=True, exist_ok=True)


class DevelopmentConfig(BaseConfig):
    DEBUG = True
    ENV = 'development'


class ProductionConfig(BaseConfig):
    ENV = 'production'
    DEBUG = False


class StagingConfig(BaseConfig):
    ENV = 'staging'
    DEBUG = False


class DemoConfig(BaseConfig):
    """Restricted public-demo profile.

    Production-like security is preserved, but resource limits are tighter.
    This profile is for a limited demo only and is not production/staging
    readiness evidence.
    """

    ENV = 'demo'
    DEBUG = False


class TestingConfig(BaseConfig):
    ENV = 'testing'
    DEBUG = True
    TESTING = True
    # Existing API/service tests exercise business behaviour without Supabase.
    # Auth-specific tests switch this off and inject a verifier.
    AUTH_TESTING_BYPASS = True


config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'staging': StagingConfig,
    'demo': DemoConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig,
}
