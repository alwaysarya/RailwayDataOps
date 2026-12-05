#!/usr/bin/env python3
from backend.app.factory import create_app
app = create_app('development')
app.run(host='127.0.0.1', port=5000, debug=False)