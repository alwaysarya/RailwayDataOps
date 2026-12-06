"""Flask application factory for the Railway Data Quality System."""
from pathlib import Path

from flask import Flask, jsonify, request, g

from backend.core.config import BaseConfig, config as config_map
from backend.core.database import init_db
from backend.core.logging_setup import configure_logging
from backend.app.extensions import configure_cors, configure_rate_limit
from backend.api.v1.responses import ok, fail, not_found, bad_request, unauthorized, forbidden, too_large, method_not_allowed

BASE_DIR = Path(__file__).resolve().parents[2]


def create_app(config_name: str = 'development') -> Flask:
    """Create and configure the Flask application."""
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / 'templates'),
        static_folder=str(BASE_DIR / 'static'),
        static_url_path='/static',
    )
    app.config.from_object(config_map.get(config_name, BaseConfig))
    app.config['MAX_CONTENT_LENGTH'] = BaseConfig.MAX_CONTENT_LENGTH
    app.config['SECRET_KEY'] = BaseConfig.SECRET_KEY

    BaseConfig.ensure_dirs()
    init_db()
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
    configure_rate_limit(app)

    content_security_policy = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdnjs.cloudflare.com; "
        "font-src 'self' data: https://fonts.gstatic.com https://cdnjs.cloudflare.com; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "frame-ancestors 'self'; base-uri 'self'; form-action 'self'"
    )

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
            response.headers.setdefault('Access-Control-Allow-Origin', request.host_url.rstrip('/'))
            response.headers.setdefault('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
            response.headers.setdefault('Access-Control-Allow-Headers', 'Content-Type, Authorization')
            # Add request ID for tracing
            request_id = request.headers.get('X-Request-Id', None)
            if request_id:
                g.request_id = request_id
            else:
                g.request_id = request.headers.get('X-Request-Id', 'unknown')
            response.headers.setdefault('X-Request-Id', g.request_id)
        return response


    # Add request ID before each request
    @app.before_request
    def add_request_id():
        # Allow opt-out for health checks
        if request.path in ('/health', '/ready', '/live'):
            return
        # Use custom header if provided, otherwise generate
        request_id = request.headers.get('X-Request-Id')
        if request_id:
            g.request_id = request_id
        else:
            import uuid
            g.request_id = str(uuid.uuid4())
            # Add it to the response for the client
            # Note: We can't set it here since after_request runs later,
            # but we track it in g for use in error handlers


    register_blueprints(app)
    register_error_handlers(app)
    return app


def register_blueprints(app: Flask) -> None:
    from backend.api.v1.routes.pages import bp as pages_bp
    from backend.api.v1.routes.health import bp as health_bp
    from backend.api.v1.routes.uploads import bp as uploads_bp
    from backend.api.v1.routes.datasets import bp as datasets_bp
    from backend.api.v1.routes.profiling import bp as profiling_bp
    from backend.api.v1.routes.quality_rules import bp as quality_rules_bp
    from backend.api.v1.routes.anomalies import bp as anomalies_bp
    from backend.api.v1.routes.lineage import bp as lineage_bp
    from backend.api.v1.routes.cleaning import bp as cleaning_bp
    from backend.api.v1.routes.jobs import bp as jobs_bp
    from backend.api.v1.routes.analytics import bp as analytics_bp
    from backend.api.v1.routes.reports import bp as reports_bp
    from backend.api.v1.routes.system import bp as system_bp

    app.register_blueprint(pages_bp)
    app.register_blueprint(health_bp)
    app.register_blueprint(uploads_bp)
    app.register_blueprint(datasets_bp)
    app.register_blueprint(profiling_bp)
    app.register_blueprint(quality_rules_bp)
    app.register_blueprint(anomalies_bp)
    app.register_blueprint(lineage_bp)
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