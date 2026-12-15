#!/usr/bin/env python3
"""Start the RailGuard app in production mode with graceful shutdown.

Uses Waitress when installed, otherwise falls back to the Flask development
server with an explicit warning (never silently claims production readiness).

Shutdown contract (SIGTERM/SIGINT):
1. stop accepting new connections;
2. drain in-flight HTTP requests (bounded);
3. wait for in-flight background processing jobs (bounded);
4. close the database pool;
5. exit 0. A second signal forces an immediate exit.
"""
import argparse
import logging
import os
import signal
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

LOGGER = logging.getLogger('railguard.lifecycle')
_STOP = threading.Event()
_FORCED = threading.Event()


def _install_signal_handlers():
    def _handle(signum, _frame):
        if _STOP.is_set():
            # Second signal: operators asked twice, so do not block exit.
            _FORCED.set()
            LOGGER.warning('Forced shutdown requested (signal %s)', signum)
            return
        _STOP.set()
        LOGGER.info('Shutdown requested (signal %s); draining', signum)

    for name in ('SIGTERM', 'SIGINT'):
        sig = getattr(signal, name, None)
        if sig is not None:
            try:
                signal.signal(sig, _handle)
            except (ValueError, OSError):  # non-main thread or unsupported host
                LOGGER.warning('Could not install %s handler', name)


def _drain(grace_seconds: float) -> int:
    """Wait for background jobs; return the number still running."""
    from backend.services import job_service

    remaining = job_service.wait_for_active_jobs(timeout=grace_seconds)
    if remaining:
        LOGGER.warning(
            'Shutdown deadline reached with %s job(s) still running; they will '
            'be recovered as failed on the next startup', remaining,
        )
    else:
        LOGGER.info('Background jobs drained')
    return remaining


def _close_resources():
    try:
        from backend.core.db import reset_adapter

        reset_adapter()
        LOGGER.info('Database pool closed')
    except Exception:  # noqa: BLE001 - shutdown must never crash
        LOGGER.exception('Could not close the database pool cleanly')


def resolve_port(cli_port, server_port, env=None):
    """Resolve listen port with strict validation.

    Precedence: explicit CLI ``--port`` > ``PORT`` env (Render/platform) >
    profile server port > 5000. Invalid PORT values fall back to 5000 with a
    warning (never crash-loop on bad platform metadata).
    """
    if cli_port is not None:
        port = int(cli_port)
        if 1 <= port <= 65535:
            return port
        LOGGER.warning('Invalid --port %r; falling back to 5000', cli_port)
        return 5000

    env = os.environ if env is None else env
    raw = env.get('PORT')
    if raw is not None and str(raw).strip() != '':
        raw_text = str(raw).strip()
        try:
            port = int(raw_text)
        except (TypeError, ValueError):
            LOGGER.warning('Invalid PORT environment value; falling back to 5000')
            return 5000
        if 1 <= port <= 65535:
            return port
        LOGGER.warning('Invalid PORT environment value; falling back to 5000')
        return 5000

    try:
        port = int(server_port)
    except (TypeError, ValueError):
        port = 5000
    return port if 1 <= port <= 65535 else 5000


def build_parser():
    """Return the argument parser (exposed so tests can assert the contract)."""
    parser = argparse.ArgumentParser(description='Run the production server.')
    parser.add_argument(
        '--profile',
        default=os.environ.get('RAILGUARD_PROFILE', 'production'),
        choices=('production', 'staging', 'demo'),
        help=(
            'Runtime profile. production/staging are fail-closed deployment '
            'profiles; demo is a restricted, fail-closed demo profile (5MB '
            'uploads, 1 active job, Hadoop disabled) and is NOT production '
            'readiness evidence. Defaults to $RAILGUARD_PROFILE or "production".'
        ),
    )
    parser.add_argument('--host', default=None)
    parser.add_argument('--port', type=int, default=None)
    parser.add_argument('--threads', type=int, default=None)
    parser.add_argument(
        '--graceful-timeout', type=float,
        default=float(os.environ.get('GRACEFUL_SHUTDOWN_TIMEOUT', '30')),
        help='Seconds to wait for in-flight requests and jobs on shutdown.',
    )
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    from backend.app.factory import create_app
    from backend.core.settings import load_config_file

    profile = load_config_file(f'{args.profile}.yaml')
    server = profile.get('server', {})
    host = args.host or server.get('host', '0.0.0.0')  # nosec B104 - container bind; TLS ends at the reverse proxy
    port = resolve_port(args.port, server.get('port', 5000))
    threads = args.threads or int(server.get('threads', 8) or 8)

    app = create_app(args.profile)
    logging.basicConfig(level=os.environ.get('LOG_LEVEL', 'INFO'))
    LOGGER.info('Starting RailGuard with the %s profile', args.profile)
    _install_signal_handlers()

    try:
        from waitress import create_server
    except ImportError:
        LOGGER.error(
            'Waitress is not installed; refusing to run the Flask development '
            'server as production. Install waitress or use the container image.'
        )
        return 2

    http_server = create_server(app, host=host, port=port, threads=threads)
    runner = threading.Thread(
        target=http_server.run, name='waitress', daemon=True,
    )
    runner.start()
    LOGGER.info('Serving with Waitress on http://%s:%s (%s threads)', host, port, threads)

    try:
        while not _STOP.wait(0.5):
            if not runner.is_alive():
                LOGGER.error('HTTP server stopped unexpectedly')
                return 1
    except KeyboardInterrupt:  # pragma: no cover - defensive
        _STOP.set()

    LOGGER.info('Stopping HTTP listener')
    try:
        http_server.close()
        http_server.task_dispatcher.shutdown(
            cancel_pending=False, timeout=max(1.0, args.graceful_timeout),
        )
    except Exception:  # noqa: BLE001 - keep shutting down
        LOGGER.exception('Error while draining HTTP requests')

    if _FORCED.is_set():
        LOGGER.warning('Forced exit before background jobs drained')
        _close_resources()
        return 1

    _drain(args.graceful_timeout)
    _close_resources()
    LOGGER.info('Shutdown complete')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
