"""Version information for the Railway Data Quality System."""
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