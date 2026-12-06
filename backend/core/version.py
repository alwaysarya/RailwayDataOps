"""Single source of truth for application version metadata."""
import os

__version__ = '1.0.0'
__author__ = 'Railway Data Quality Team'
__description__ = 'Enterprise Big Data Railway Data Quality & Cleaning Platform'

# Version components
MAJOR = 1
MINOR = 0
PATCH = 0

VERSION = f'{MAJOR}.{MINOR}.{PATCH}'

# Build metadata
BUILD = os.environ.get('BUILD_NUMBER', 'dev')


def version_info() -> dict:
    """Return a JSON-serialisable version payload for health and status APIs."""
    return {
        'name': 'railway-data-quality-system',
        'version': VERSION,
        'build': BUILD,
    }
