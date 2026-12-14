"""Flask application factory for the Railway Data Quality System."""
import re
import uuid
from pathlib import Path

from flask import Flask, jsonify, request, g

from backend.core.config import BaseConfig, config as config_map
from backend.core.config_validation import enforce_security_config
from backend.core import metrics
from backend.core.database import init_db
from backend.core.logging_setup import configure_logging
from backend.app.extensions import (
    configure_cors,
    configure_host_validation,
    configure_rate_limit,
)
from backend.app.auth import install_auth
from backend.api.v1.responses import ok, fail, not_found, bad_request, unauthorized, forbidden, too_large, method_not_allowed

BASE_DIR = Path(__file__).resolve().parents[2]

# Client-supplied request IDs are echoed in a response header and error payloads,
# so only accept a conservative charset and length.
_REQUEST_ID_RE = re.compile(r'^[A-Za-z0-9._:-]{1,128}$')


def _clean_request_id(value):
    if value and _REQUEST_ID_RE.match(value):
        return value
    return uuid.uuid4().hex


def create_app(config_name: str = 'development') -> Flask:
    """Create and configure the Flask application."""
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / 'templates'),
        static_folder=str(BASE_DIR / 'static'),
        static_url_path='/static',
    )
    profile = config_name if config_name in config_map else 'development'
    app.config.from_object(config_map.get(config_name, BaseConfig))
    app.config['MAX_CONTENT_LENGTH'] = BaseConfig.MAX_CONTENT_LENGTH
    app.config['SECRET_KEY'] = BaseConfig.SECRET_KEY

    # Fail closed: a production-like profile with an unsafe configuration must
    # never start serving requests.
    enforce_security_config(app.config, profile, app.logger)

    BaseConfig.ensure_dirs()
    init_db()
    try:
        # Defensive startup recovery: interrupted queued/running jobs must never
        # remain active or be reported as successful after restart/crash/sleep.
        from backend.services import job_service as _job_service
        recovered = _job_service.recover_interrupted_jobs()
        if recovered:
            app.logger.warning('Recovered %s interrupted job(s) as failed on startup', recovered)
    except Exception:  # noqa: BLE001 - never block startup; DB adapter also recovers
        app.logger.warning('Could not run startup job recovery check', exc_info=True)
    try:
        from backend.services.quality_rules_service import ensure_builtin_rules
        ensure_builtin_rules()
    except Exception:  # noqa: BLE001 - seeding is best-effort, never fatal
        app.logger.warning('Could not seed built-in quality rules', exc_info=True)
    if not app.config.get('TESTING'):
        configure_logging(BaseConfig.LOG_LEVEL)
        if BaseConfig.ENABLE_HADOOP_INTEGRATION:
            try:
                from backend.integrations.hadoop.hadoop_health import ensure_background_refresh
                ensure_background_refresh()
            except Exception:  # noqa: BLE001 - status is best-effort, never fatal
                app.logger.warning('Could not start the Hadoop status refresher', exc_info=True)
    configure_cors(app)
    configure_host_validation(app)

    connect_src = "'self'"
    supabase_url = (app.config.get('SUPABASE_URL') or '').rstrip('/')
    if supabase_url:
        connect_src = f"'self' {supabase_url}"

    content_security_policy = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdnjs.cloudflare.com; "
        "font-src 'self' data: https://fonts.gstatic.com https://cdnjs.cloudflare.com; "
        "img-src 'self' data:; "
        f"connect-src {connect_src}; "
        "object-src 'none'; "
        "frame-ancestors 'self'; base-uri 'self'; form-action 'self'"
    )

    @app.after_request
    def record_api_metrics(response):
        """Record low-cardinality request counters for the /metrics endpoint."""
        if request.path.startswith('/api/'):
            metrics.inc('railguard_http_requests_total', {
                'method': request.method,
                'status': str(response.status_code),
                'endpoint': request.endpoint or 'unknown',
            })
        return response

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault('X-Content-Type-Options', 'nosniff')
        response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
        response.headers.setdefault('X-XSS-Protection', '1; mode=block')
        response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
        response.headers.setdefault('Permissions-Policy', 'geolocation=(), microphone=(), camera=()')
        response.headers.setdefault('Content-Security-Policy', content_security_policy)
        if request.path.startswith('/api/'):
            response.headers.setdefault('Cache-Control', 'no-store')
            # Echo only a validated request ID; never reflect arbitrary header
            # bytes back to the client.
            response.headers.setdefault(
                'X-Request-Id',
                getattr(g, 'request_id', None) or _clean_request_id(None),
            )
        return response


    # Add request ID before each request
    @app.before_request
    def add_request_id():
        # Allow opt-out for health checks
        if request.path in ('/health', '/ready', '/live', '/metrics'):
            return
        # Use a validated client header if provided, otherwise generate one.
        g.request_id = _clean_request_id(request.headers.get('X-Request-Id'))

    # Rate limiting runs after the request ID is assigned so a 429 can still be
    # correlated with a support report; it is still ahead of the API guard.
    configure_rate_limit(app)


    # The API guard runs after the request ID is assigned so 401/403 responses
    # still echo a validated request ID for correlation.
    install_auth(app)


    register_blueprints(app)
    register_error_handlers(app)

    @app.context_processor
    def inject_auth_config():
        """Expose public Supabase settings to the legacy Jinja screens."""
        return {
            'railguard_auth': {
                'supabase_url': app.config.get('SUPABASE_URL') or '',
                'supabase_anon_key': app.config.get('SUPABASE_ANON_KEY') or '',
                'storage_key': 'railguard-auth',
            }
        }

    return app


def register_blueprints(app: Flask) -> None:
    from backend.api.v1.routes.pages import bp as pages_bp
    from backend.api.v1.routes.health import bp as health_bp
    from backend.api.v1.routes.auth import bp as auth_bp
    from backend.api.v1.routes.uploads import bp as uploads_bp
    from backend.api.v1.routes.datasets import bp as datasets_bp
    from backend.api.v1.routes.profiling import bp as profiling_bp
    from backend.api.v1.routes.quality_rules import bp as quality_rules_bp
    from backend.api.v1.routes.anomalies import bp as anomalies_bp
    from backend.api.v1.routes.lineage import bp as lineage_bp
    from backend.api.v1.routes.comparison import bp as comparison_bp
    from backend.api.v1.routes.distributed import bp as distributed_bp
    from backend.api.v1.routes.cluster import bp as cluster_bp
    from backend.api.v1.routes.cleaning import bp as cleaning_bp
    from backend.api.v1.routes.jobs import bp as jobs_bp
    from backend.api.v1.routes.analytics import bp as analytics_bp
    from backend.api.v1.routes.reports import bp as reports_bp
    from backend.api.v1.routes.system import bp as system_bp

    app.register_blueprint(pages_bp)
    app.register_blueprint(health_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(uploads_bp)
    app.register_blueprint(datasets_bp)
    app.register_blueprint(profiling_bp)
    app.register_blueprint(quality_rules_bp)
    app.register_blueprint(anomalies_bp)
    app.register_blueprint(lineage_bp)
    app.register_blueprint(comparison_bp)
    app.register_blueprint(distributed_bp)
    app.register_blueprint(cluster_bp)
    app.register_blueprint(cleaning_bp)
    app.register_blueprint(jobs_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(system_bp)


def register_error_handlers(app: Flask) -> None:
    def _is_api() -> bool:
        return request.path.startswith('/api/')

    @app.errorhandler(404)
    def not_found(error):
        if _is_api():
            return fail('Endpoint not found', status=404)
        return fail('Page not found', status=404)

    @app.errorhandler(405)
    def method_not_allowed(error):
        return fail('Method not allowed', status=405)

    @app.errorhandler(413)
    def too_large(error):
        return fail('File exceeds the maximum size', status=413)

    @app.errorhandler(500)
    def internal_error(error):
        # Log the full traceback for internal errors
        app.logger.error('Internal error: %s', error, extra={'request_id': g.get('request_id', 'unknown')})
        return fail('Internal server error', status=500)

    @app.errorhandler(400)
    def bad_request(error):
        return fail('Bad request', status=400)