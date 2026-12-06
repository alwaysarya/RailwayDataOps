#!/usr/bin/env python3
"""Start the RailGuard app in production mode.

Uses Waitress when installed, otherwise falls back to the Flask development
server with an explicit warning (never silently claims production readiness).
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv=None):
    parser = argparse.ArgumentParser(description='Run the production server.')
    parser.add_argument('--host', default=None)
    parser.add_argument('--port', type=int, default=None)
    args = parser.parse_args(argv)

    from backend.app.factory import create_app
    from backend.core.settings import load_config_file

    profile = load_config_file('production.yaml')
    server = profile.get('server', {})
    host = args.host or server.get('host', '0.0.0.0')  # container bind; TLS/reverse proxy in front  # nosec B104
    port = args.port or int(server.get('port', 5000))

    app = create_app('production')
    try:
        from waitress import serve
        print(f'Serving with Waitress on http://{host}:{port}')
        serve(app, host=host, port=port)
    except ImportError:
        print('Waitress is not installed; using the Flask server.')
        print('Install it with: pip install waitress')
        app.run(host=host, port=port, debug=False)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
