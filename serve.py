"""Serve the saved local Railway Data Quality project state."""
import os
import threading
import webbrowser

from waitress import serve

from backend.app.factory import create_app
from backend.core.config import BaseConfig

if os.environ.get('FLASK_ENV', '').strip().lower() in ('production', 'staging'):
    raise SystemExit(
        'serve.py always runs the development profile. '
        'Use scripts/start_production.py for production deployments.'
    )

app = create_app('development')


def _open_browser(url):
    webbrowser.open(url)


if __name__ == '__main__':
    host = os.environ.get('HOST', '127.0.0.1')
    port = int(os.environ.get('PORT', '5000'))
    url = f'http://{host}:{port}/'
    print('=' * 60)
    print('RAILWAY DATA QUALITY SYSTEM')
    print('=' * 60)
    print(f'Database backend: {BaseConfig.database_backend()}')
    if BaseConfig.database_backend() == 'sqlite':
        print(f'Saved state: {app.config["DATABASE_PATH"]}')
    print(f'Open: {url}')
    print('Press Ctrl+C to stop.')
    if os.environ.get('OPEN_BROWSER', 'true').lower() != 'false':
        threading.Timer(1.0, _open_browser, args=(url,)).start()
    serve(app, host=host, port=port, threads=8)
