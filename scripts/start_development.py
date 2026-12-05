#!/usr/bin/env python3
"""Start the RailGuard app in development mode using configs/development.yaml."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv=None):
    parser = argparse.ArgumentParser(description='Run the development server.')
    parser.add_argument('--host', default=None)
    parser.add_argument('--port', type=int, default=None)
    parser.add_argument('--no-reloader', action='store_true')
    args = parser.parse_args(argv)

    from backend.app.factory import create_app
    from backend.core.settings import load_config_file

    profile = load_config_file('development.yaml')
    server = profile.get('server', {})
    host = args.host or server.get('host', '127.0.0.1')
    port = args.port or int(server.get('port', 5000))

    app = create_app('development')
    print(f'Starting development server on http://{host}:{port}')
    app.run(host=host, port=port, debug=True, use_reloader=not args.no_reloader)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
