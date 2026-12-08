#!/usr/bin/env python3
"""Local development server.

Always uses the development profile. Production deployments must use
``scripts/start_production.py`` so the production security checks run.
"""
import os

from backend.app.factory import create_app

if os.environ.get('FLASK_ENV', '').strip().lower() in ('production', 'staging'):
    raise SystemExit(
        'run_server.py always runs the development profile. '
        'Use scripts/start_production.py for production deployments.'
    )

app = create_app('development')
app.run(host='127.0.0.1', port=5000, debug=False)