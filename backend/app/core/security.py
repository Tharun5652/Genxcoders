"""Authentication, role guards and audit.

The browser sends a Cognito ID token. Its signature is checked locally, then the
profile and store list are cached per token for 60 seconds so a screen that fires
several requests does the lookup once. Endpoints that change roles clear the cache.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from . import aws
from .config import service_client, user_client

bearer = HTTPBearer(auto_error=False)

ROLE_RANK = {
    "store_manager": 1,
    # The warehouse team sits alongside a store manager rather than above one:
    # it is not scoped to a single store, but it cannot touch the catalogue,
    # settings or users either. Its permissions are granted explicitly through
    # require_warehouse rather than by rank.
    "warehouse": 1,
    "inventory_manager": 2,
    "admin": 3,
    "super_admin": 4,
}

# How long a resolved identity may be reused. Short enough that a role or
# deactivation change lands promptly, long enough to collapse the burst of
# requests a single screen makes.
IDENTITY_TTL_SECONDS = 60
IDENTITY_CACHE_MAX = 512


@dataclass
class CurrentUser:
    id: str
    email: str
    role: str
    full_name: str | None
    is_active: bool
    email_verified: bool
    token: str
    store_ids: list[str] = field(default_factory=list)

    @property
    def is_admin(self) -> bool:
        return self.role in ("super_admin", "admin")

    @property
    def is_super(self) -> bool:
        return self.role == "super_admin"

    @property
    def is_staff(self) -> bool:
        return self.role in (
            "super_admin",
            "admin",
            "inventory_manager",
        )

    @property
    def is_warehouse(self) -> bool:
        """Can move orders through pick / pack / ship.

        Admins keep the capability so a single-operator deployment does not
        need a second account just to ship an order.
        """
        return self.role in ("warehouse", "super_admin", "admin", "inventory_manager")

    def can_access_store(self, store_id: str | None) -> bool:
        if store_id is None:
            return True
        if self.role != "store_manager":
            return True
        return store_id in self.store_ids

    def db(self):
        """RLS-scoped client for this user."""
        return user_client(self.id)


# ---------------------------------------------------------------- identity cache

_cache: dict[str, tuple[float, "CurrentUser"]] = {}
_cache_lock = threading.Lock()


def _cache_get(token: str) -> CurrentUser | None:
    now = time.time()
    with _cache_lock:
        entry = _cache.get(token)
        if not entry:
            return None
        expires_at, user = entry
        if expires_at <= now:
            _cache.pop(token, None)
            return None
        return user


def _cache_put(token: str, user: CurrentUser, token_exp: Any = None) -> None:
    expires_at = time.time() + IDENTITY_TTL_SECONDS
    if token_exp:
        try:
            expires_at = min(expires_at, float(token_exp))
        except (TypeError, ValueError):
            pass
    with _cache_lock:
        if len(_cache) >= IDENTITY_CACHE_MAX:
            now = time.time()
            for key in [k for k, (exp, _) in _cache.items() if exp <= now]:
                _cache.pop(key, None)
            if len(_cache) >= IDENTITY_CACHE_MAX:
                oldest = min(_cache, key=lambda k: _cache[k][0])
                _cache.pop(oldest, None)
        _cache[token] = (expires_at, user)


def invalidate_identity(user_id: str | None = None) -> None:
    """Drop cached identities after a role, store-assignment or activation change."""
    with _cache_lock:
        if user_id is None:
            _cache.clear()
            return
        for key in [k for k, (_, u) in _cache.items() if u.id == user_id]:
            _cache.pop(key, None)


# ---------------------------------------------------------------- dependency


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> CurrentUser:
    """Resolve the signed-in user.

    Deliberately ``def`` rather than ``async def``: everything underneath is
    blocking I/O, so FastAPI should run it in a worker thread instead of on the
    event loop.
    """
    if creds is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Sign in to continue.",
        )

    token = creds.credentials

    cached = _cache_get(token)
    if cached is not None:
        return cached

    try:
        person = aws.identity(token)
    except aws.AuthError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from exc
    user_id = person.id

    from ..services.profiles import ensure_profile, role_of

    svc = service_client()

    row, _ = ensure_profile(
        user_id, person.email, person.full_name, email_verified=True,
    )

    if not row["is_active"]:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "This account has been deactivated. Contact an administrator.",
        )

    role = role_of(row)

    # Only store managers are scoped by assignment, so only they need the extra
    # query — everyone else sees all stores regardless of what it returns.
    store_ids: list[str] = []
    if role == "store_manager":
        stores = (
            svc.table("user_store_assignments")
            .select("store_id")
            .eq("user_id", user_id)
            .execute()
        ).data
        store_ids = [s["store_id"] for s in stores]

    user = CurrentUser(
        id=row["id"],
        email=row["email"],
        role=role,
        full_name=row.get("full_name"),
        is_active=row["is_active"],
        email_verified=row["email_verified"],
        token=token,
        store_ids=store_ids,
    )

    _cache_put(token, user, person.exp)
    return user


def require_roles(*roles: str):
    allowed = set(roles)

    def guard(
        user: CurrentUser = Depends(current_user),
    ) -> CurrentUser:

        if user.role not in allowed:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"This action needs one of: {', '.join(sorted(allowed))}.",
            )

        return user

    return guard


def require_min_role(role: str):
    floor = ROLE_RANK[role]

    def guard(
        user: CurrentUser = Depends(current_user),
    ) -> CurrentUser:

        if ROLE_RANK.get(user.role, 0) < floor:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "You don't have access to this.",
            )

        return user

    return guard


require_admin = require_roles("super_admin", "admin")

require_staff = require_roles(
    "super_admin",
    "admin",
    "inventory_manager",
)

require_super = require_roles("super_admin")

require_warehouse = require_roles(
    "warehouse",
    "super_admin",
    "admin",
    "inventory_manager",
)


def scope_stores(
    user: CurrentUser,
    requested: str | None,
) -> list[str] | None:

    """Resolve which stores a query may touch. None means 'all stores'."""

    if user.role != "store_manager":
        return [requested] if requested else None

    if requested:
        if requested not in user.store_ids:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "You aren't assigned to that store.",
            )

        return [requested]

    return user.store_ids


def audit(
    user: CurrentUser,
    action: str,
    entity_type: str | None = None,
    entity_id: str | None = None,
    detail: dict | None = None,
) -> None:

    try:
        service_client().table("audit_logs").insert({
            "user_id": user.id,
            "user_email": user.email,
            "action": action,
            "entity_type": entity_type,
            "entity_id": str(entity_id) if entity_id else None,
            "detail": detail,
        }).execute()

    except Exception:
        # Auditing must never break the request.
        pass
