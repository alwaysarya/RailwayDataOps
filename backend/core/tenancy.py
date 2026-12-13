"""Request-scoped identity and dataset ownership enforcement.

RailGuard stores one immutable Supabase user ID on every uploaded dataset.
Every dataset-scoped resource (preview, download, deletion, jobs, reports,
profiles, lineage, analytics) is reached through the dataset, so ownership is
enforced centrally in the service layer rather than duplicated in each route.

Access rules
------------
* ``system``  -- trusted in-process callers (background workers, CLI tools,
  tests). These callers have already been authorised when the work was
  created.
* ``user``    -- may only reach datasets whose ``owner_id`` equals their own
  immutable user ID. ``owner_id IS NULL`` (legacy or imported rows) is NOT
  visible to ordinary users.
* ``admin``   -- may reach any dataset, but every cross-owner and legacy
  (``owner_id IS NULL``) access is written to the audit log. Admin override is
  explicit and never silent.

Unauthorised access raises a ``404``-shaped error (see the services) so that
response bodies never reveal whether a resource exists.
"""
from __future__ import annotations

import contextvars
import logging
from dataclasses import dataclass
from typing import Optional

from backend.core import metrics

AUDIT_LOGGER_NAME = 'railguard.audit'

logger = logging.getLogger(AUDIT_LOGGER_NAME)


@dataclass(frozen=True)
class Identity:
    """A caller identity used for ownership checks."""

    user_id: Optional[str]
    role: str  # 'user' | 'admin' | 'system'
    source: str = 'request'

    @property
    def is_system(self) -> bool:
        return self.role == 'system'

    @property
    def is_admin(self) -> bool:
        return self.role == 'admin'

    @property
    def is_user(self) -> bool:
        return self.role == 'user'


SYSTEM_IDENTITY = Identity(user_id=None, role='system', source='internal')

_current_identity: contextvars.ContextVar[Optional[Identity]] = contextvars.ContextVar(
    'railguard_identity', default=None
)


def identity_from_user(user: Optional[dict]) -> Optional[Identity]:
    """Build an :class:`Identity` from ``g.user`` or return ``None``."""
    if not user:
        return None
    user_id = str(user.get('id') or '').strip() or None
    role = str(user.get('role') or 'user')
    if role not in ('user', 'admin'):
        role = 'user'
    return Identity(user_id=user_id, role=role, source='request')


def bind_identity(identity: Optional[Identity]) -> contextvars.Token:
    """Bind an identity to the current execution context."""
    return _current_identity.set(identity)


def clear_identity() -> None:
    """Remove any identity bound to the current execution context."""
    _current_identity.set(None)


def current_identity() -> Identity:
    """Return the active identity.

    A missing identity means a trusted in-process caller (background thread,
    CLI script or direct unit-test call). Request handling always binds an
    identity in ``backend.app.auth`` before any route executes.
    """
    return _current_identity.get() or SYSTEM_IDENTITY


def is_admin(identity: Optional[Identity] = None) -> bool:
    return (identity or current_identity()).is_admin


def is_system(identity: Optional[Identity] = None) -> bool:
    return (identity or current_identity()).is_system


def can_access_owner(owner_id: Optional[str], identity: Optional[Identity] = None,
                     resource: str = 'dataset', resource_id: str = '',
                     audit: bool = True) -> bool:
    """Decide whether ``identity`` may access a resource owned by ``owner_id``.

    ``owner_id is None`` is legacy/imported data: denied for ordinary users,
    allowed for admins with an audit record.
    """
    identity = identity or current_identity()
    owner = str(owner_id).strip() if owner_id is not None else None
    owner = owner or None

    if identity.is_system:
        return True
    if identity.is_admin:
        if audit and (owner is None or owner != identity.user_id):
            logger.info(
                'admin_override actor=%s resource=%s id=%s owner=%s',
                identity.user_id or '<unknown>', resource, resource_id or '<unknown>',
                owner or '<legacy-unowned>',
            )
            metrics.inc('railguard_admin_override_total', {'resource': resource})
            if owner is None:
                metrics.inc('railguard_legacy_owner_access_total', {'resource': resource})
        return True
    if identity.is_user:
        return bool(identity.user_id) and owner == identity.user_id
    return False


def filter_clause(column: str = 'd.owner_id') -> tuple[str, list]:
    """Return an SQL predicate and parameters restricting rows to the caller.

    Admins and system callers receive an empty predicate (they may see all
    rows; admin reads are audited at the point of access).
    """
    identity = current_identity()
    if identity.is_system or identity.is_admin:
        return '', []
    if not identity.user_id:
        return ' AND 1 = 0', []
    return f' AND {column} = ?', [identity.user_id]  # nosec B608 - column is a code-owned identifier


def dataset_scope_clause(column: str = 'dataset_id') -> tuple[str, list]:
    """SQL predicate restricting rows to datasets owned by the caller.

    Use for child tables (jobs, reports, profiles, evaluations) that carry a
    ``dataset_id`` but no owner column of their own.
    """
    identity = current_identity()
    if identity.is_system or identity.is_admin:
        return '', []
    if not identity.user_id:
        return ' AND 1 = 0', []
    return (
        f' AND {column} IN (SELECT id FROM datasets WHERE owner_id = ?)',  # nosec B608 - column is a code-owned identifier
        [identity.user_id],
    )
