"""Database configuration, availability and migration errors.

The application must fail closed when PostgreSQL is configured but unusable.
These exceptions give callers a stable type to catch without translating driver
errors, and their messages are written so a DSN or password can never leak into
logs or API responses.
"""


class DatabaseError(RuntimeError):
    """Base class for database failures that are safe to report."""


class DatabaseConfigurationError(DatabaseError):
    """The configured backend or DSN is malformed or unsupported."""


class DatabaseUnavailableError(DatabaseError):
    """The configured database could not be reached or used."""


class DatabaseMigrationError(DatabaseError):
    """The PostgreSQL schema is missing, behind, ahead or inconsistent."""


__all__ = [
    'DatabaseConfigurationError',
    'DatabaseError',
    'DatabaseMigrationError',
    'DatabaseUnavailableError',
]
