"""Local login for the PoC (D10): bcrypt password hashes, HS256 signed tokens, lockout, role checks.

Owner: Rishith. Parameters come from spike R1 (docs/architecture/api/spike_verdicts.md):
- bcrypt raises ValueError above 72 bytes, so the length is checked before hashing/verifying;
- unknown or disabled users still cost one bcrypt check (dummy hash) so timing does not reveal who exists;
- tokens are decoded with algorithms=["HS256"], required exp/iat/sub/jti, leeway 0; every `jwt.PyJWTError`
  (not only InvalidTokenError: InvalidKeyError sits outside it) becomes E-AUTH-004, expiry becomes E-AUTH-002.
Lockout counters and revoked token ids live in the database when the API runs on the store (`StoredAuthState`,
migration 0012), so a restart keeps them; the DEV ONLY in-memory services keep them in memory, as before. If the
database cannot be read, the request is refused (fail closed, E-SYS-002): never "not locked" or "not revoked".
Nothing here logs a password, a token, a hash or a username.
"""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, Final, Protocol

import bcrypt
import jwt
import structlog
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from saakshya.api.deps import AuthenticatedUser, Clock, ServicesDep
from saakshya.api.errors import ApiError
from saakshya.api.masking import MASK_ROLE_KEY
from saakshya.api.schemas import Role
from saakshya.store import db
from saakshya.store.repos import auth_state as auth_rows

log = structlog.get_logger(__name__)

BCRYPT_MAX_BYTES: Final = 72
ALGORITHM: Final = "HS256"
_REQUIRED_CLAIMS: Final = ["exp", "iat", "sub", "jti"]
_MAX_TRACKED_KEYS: Final = 10_000
ADDRESS_LIMIT_FACTOR: Final = (
    10  # one address may fail this many times the per-name limit, across all names
)


def subject_ref_for_username(username: str) -> str:
    """Audit reference for a login attempt: never the raw username (people type passwords into it)."""
    return hashlib.sha256(username.casefold().encode()).hexdigest()[:16]


class PasswordHasher:
    """bcrypt with a fixed cost. `verify` always does one bcrypt check, whatever the input."""

    def __init__(self, cost: int) -> None:
        self._cost = cost
        self._dummy_hash = bcrypt.hashpw(
            secrets.token_hex(16).encode(), bcrypt.gensalt(rounds=cost)
        )

    def hash(self, password: str) -> bytes:
        """Raises ValueError when the password is empty or longer than 72 UTF-8 bytes."""
        raw = password.encode()
        if not 1 <= len(raw) <= BCRYPT_MAX_BYTES:
            raise ValueError("password must be 1 to 72 UTF-8 bytes")
        return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=self._cost))

    def verify(self, password: str, stored_hash: bytes | None) -> bool:
        """True only for a correct password. Unknown user (None), bad length or a corrupt hash -> False."""
        raw = password.encode()
        if stored_hash is None or not 1 <= len(raw) <= BCRYPT_MAX_BYTES:
            bcrypt.checkpw(b"dummy-password", self._dummy_hash)
            return False
        try:
            return bcrypt.checkpw(raw, stored_hash)
        except ValueError:
            log.error("stored_password_hash_invalid")
            return False


@dataclass(frozen=True)
class TokenClaims:
    user_id: str
    role: str
    jti: str
    expires_at: datetime


class AuthState(Protocol):
    """Where revoked token ids and sign-in counters are kept when they must survive a restart.

    `key` is always `LoginLimiter.key(...)`, a SHA-256 hex text. Raises ApiError E-SYS-002 when it cannot answer."""

    def is_revoked(self, jti: str) -> bool: ...

    def revoke(self, jti: str, expires_at: datetime, now: datetime) -> None: ...

    def is_locked(self, key: str, now: datetime) -> bool: ...

    def record_failure(
        self, key: str, now: datetime, max_failures: int, lockout: timedelta
    ) -> bool: ...

    def record_success(self, key: str, now: datetime, lockout: timedelta) -> None: ...


class StoredAuthState:
    """`AuthState` in the database (tables of migration 0012). `connection` gives this thread's connection.

    Every database error becomes E-SYS-002 (503, retryable) and is logged by its class name only: a sign-in is
    refused rather than let through unchecked."""

    def __init__(self, connection: Callable[[], sqlite3.Connection]) -> None:
        self._connection = connection

    def _fail_closed(self, exc: sqlite3.Error) -> ApiError:
        log.error("auth_state_unreadable", error=type(exc).__name__)
        return ApiError("E-SYS-002")

    def is_revoked(self, jti: str) -> bool:
        try:
            return auth_rows.is_revoked(self._connection(), jti)
        except sqlite3.Error as exc:
            raise self._fail_closed(exc) from exc

    def revoke(self, jti: str, expires_at: datetime, now: datetime) -> None:
        try:
            with db.transaction(self._connection()) as conn:
                auth_rows.revoke(
                    conn, jti, expires_at=auth_rows.at(expires_at), now=auth_rows.at(now)
                )
        except sqlite3.Error as exc:
            raise self._fail_closed(exc) from exc

    def is_locked(self, key: str, now: datetime) -> bool:
        try:
            conn = self._connection()
            until = auth_rows.locked_until(conn, key)
            if until is None:
                return False
            if until > auth_rows.at(now):
                return True
            with db.transaction(conn):  # the lock has ended: start counting again from zero
                auth_rows.clear(conn, key)
            return False
        except sqlite3.Error as exc:
            raise self._fail_closed(exc) from exc

    def record_failure(
        self, key: str, now: datetime, max_failures: int, lockout: timedelta
    ) -> bool:
        """Same rule as the memory version: True for every failure from the `max_failures`-th on.
        Counters untouched for one lockout period are dropped, like ended locks."""
        try:
            with db.transaction(self._connection()) as conn:
                auth_rows.drop_stale(
                    conn, now=auth_rows.at(now), stale_before=auth_rows.at(now - lockout)
                )
                count = auth_rows.add_failure(conn, key, now=auth_rows.at(now))
                if count < max_failures:
                    return False
                auth_rows.lock(conn, key, until=auth_rows.at(now + lockout))
                return True
        except sqlite3.Error as exc:
            raise self._fail_closed(exc) from exc

    def record_success(self, key: str, now: datetime, lockout: timedelta) -> None:
        """Clears this name's counter, and drops counters untouched for one lockout period (as on a failure)."""
        try:
            with db.transaction(self._connection()) as conn:
                auth_rows.drop_stale(
                    conn, now=auth_rows.at(now), stale_before=auth_rows.at(now - lockout)
                )
                auth_rows.clear(conn, key)
        except sqlite3.Error as exc:
            raise self._fail_closed(exc) from exc


class TokenService:
    """Issues and checks HS256 tokens. Logout revokes a token id until its expiry: in `state` when one is given
    (the store), otherwise in memory (DEV ONLY services)."""

    def __init__(
        self, secret: bytes, lifetime: timedelta, clock: Clock, state: AuthState | None = None
    ) -> None:
        self._secret = secret
        self._lifetime = lifetime
        self._clock = clock
        self._state = state
        self._revoked: dict[str, datetime] = {}
        self._lock = threading.Lock()

    @property
    def lifetime_seconds(self) -> int:
        return int(self._lifetime.total_seconds())

    @property
    def persistent(self) -> bool:
        """True when a signed-out token stays refused after a restart."""
        return self._state is not None

    def issue(self, user: AuthenticatedUser) -> str:
        now = self._clock.now()
        claims = {
            "sub": user.user_id,
            "role": user.role.value,
            "iat": int(now.timestamp()),
            "exp": int((now + self._lifetime).timestamp()),
            "jti": secrets.token_hex(16),
        }
        return jwt.encode(claims, self._secret, algorithm=ALGORITHM)

    def decode(self, token: str) -> TokenClaims:
        """Raises ApiError E-AUTH-002 (expired) or E-AUTH-004 (anything else wrong, or revoked)."""
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[ALGORITHM],
                options={"require": _REQUIRED_CLAIMS},
                leeway=0,
            )
        except jwt.ExpiredSignatureError as exc:
            raise ApiError("E-AUTH-002") from exc
        except jwt.PyJWTError as exc:
            raise ApiError("E-AUTH-004") from exc
        sub, jti, role, exp = (
            payload.get("sub"),
            payload.get("jti"),
            payload.get("role"),
            payload["exp"],
        )
        if not (isinstance(sub, str) and isinstance(jti, str) and isinstance(role, str)):
            raise ApiError("E-AUTH-004")
        if self._state is not None:
            if self._state.is_revoked(jti):
                raise ApiError("E-AUTH-004")
        else:
            with self._lock:
                if jti in self._revoked:
                    raise ApiError("E-AUTH-004")
        expires_at = datetime.fromtimestamp(int(exp), tz=self._clock.now().tzinfo)
        return TokenClaims(user_id=sub, role=role, jti=jti, expires_at=expires_at)

    def revoke(self, claims: TokenClaims) -> None:
        now = self._clock.now()
        if self._state is not None:
            self._state.revoke(claims.jti, claims.expires_at, now)
            return
        with self._lock:
            self._revoked = {j: e for j, e in self._revoked.items() if e > now}
            self._revoked[claims.jti] = claims.expires_at


class LoginLimiter:
    """Counts consecutive failed logins per (username, client ip); locks for a while after too many.
    A second counter per client ip, across all names, locks the address after `ADDRESS_LIMIT_FACTOR` times as
    many failures, so one address cannot try a few guesses on every name. A success clears only the name counter.
    Kept in `state` when one is given (the store), otherwise in memory (DEV ONLY services)."""

    def __init__(
        self, max_failures: int, lockout: timedelta, clock: Clock, state: AuthState | None = None
    ) -> None:
        self._max = max_failures
        self._max_per_address = ADDRESS_LIMIT_FACTOR * max_failures
        self._lockout = lockout
        self._clock = clock
        self._state = state
        self._failures: dict[str, int] = {}
        self._locked_until: dict[str, datetime] = {}
        self._lock = threading.Lock()

    @property
    def persistent(self) -> bool:
        """True when a lock stays after a restart."""
        return self._state is not None

    @staticmethod
    def key(username: str, client_ip: str) -> str:
        """SHA-256 of the case-folded user name and the client address, with a separator that cannot appear in
        a user name. The only form in which a sign-in counter is kept: never the name itself."""
        return hashlib.sha256(f"{username.casefold()}\x00{client_ip}".encode()).hexdigest()

    @staticmethod
    def address_key(client_ip: str) -> str:
        """SHA-256 of the client address alone, after a leading separator: no user name can be empty or hold the
        separator, so this never equals a name key."""
        return hashlib.sha256(f"\x00address\x00{client_ip}".encode()).hexdigest()

    def is_locked(self, key: str) -> bool:
        now = self._clock.now()
        if self._state is not None:
            return self._state.is_locked(key, now)
        with self._lock:
            until = self._locked_until.get(key)
            if until is None:
                return False
            if until <= now:
                del self._locked_until[key]
                self._failures.pop(key, None)
                return False
            return True

    def record_failure(self, key: str) -> bool:
        """Count a failure of a name key. Returns True when this failure starts a lockout."""
        return self._count(key, self._max)

    def record_address_failure(self, address_key: str) -> bool:
        """Count a failure of an address key, with the higher limit. Returns True when it starts a lockout."""
        return self._count(address_key, self._max_per_address)

    def _count(self, key: str, max_failures: int) -> bool:
        now = self._clock.now()
        if self._state is not None:
            return self._state.record_failure(key, now, max_failures, self._lockout)
        with self._lock:
            if len(self._failures) >= _MAX_TRACKED_KEYS and key not in self._failures:
                self._failures.clear()  # bounded memory; worst case a counter restarts
            count = self._failures.get(key, 0) + 1
            self._failures[key] = count
            if count >= max_failures:
                self._locked_until[key] = now + self._lockout
                return True
            return False

    def record_success(self, key: str) -> None:
        if self._state is not None:
            self._state.record_success(key, self._clock.now(), self._lockout)
            return
        with self._lock:
            self._failures.pop(key, None)
            self._locked_until.pop(key, None)


@dataclass(frozen=True)
class AuthComponents:
    hasher: PasswordHasher
    tokens: TokenService
    limiter: LoginLimiter


def get_auth(request: Request) -> AuthComponents:
    auth: AuthComponents = request.app.state.auth
    return auth


AuthDep = Annotated[AuthComponents, Depends(get_auth)]
_bearer = HTTPBearer(auto_error=False, description="Token from POST /api/v1/auth/login")


def get_token_claims(
    auth: AuthDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> TokenClaims:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise ApiError("E-AUTH-004")
    return auth.tokens.decode(credentials.credentials)


TokenClaimsDep = Annotated[TokenClaims, Depends(get_token_claims)]


def get_current_user(
    request: Request, claims: TokenClaimsDep, services: ServicesDep
) -> AuthenticatedUser:
    """The caller. The role is RE-READ from the users store on every request (a demoted or disabled user
    cannot act with an old token); the token's role claim is informational only. For an analyst the request is
    marked, so `masking.AnalystMaskMiddleware` masks every PAN and account number in the answer."""
    user = services.get_user_by_id(claims.user_id)
    if user is None:
        raise ApiError("E-AUTH-004")
    if user.disabled:
        raise ApiError("E-AUTH-006")
    setattr(request.state, MASK_ROLE_KEY, user.role == Role.ANALYST)
    return AuthenticatedUser(user_id=user.user_id, username=user.username, role=user.role)


CurrentUserDep = Annotated[AuthenticatedUser, Depends(get_current_user)]


def require_role(*roles: Role) -> Callable[[AuthenticatedUser], AuthenticatedUser]:
    """Dependency factory: 403 E-AUTH-003 unless the caller has one of `roles`.
    A convenience check only; the store re-checks the role inside the transaction (HA-3)."""
    allowed = frozenset(roles)

    def _check(user: CurrentUserDep) -> AuthenticatedUser:
        if user.role not in allowed:
            raise ApiError("E-AUTH-003")
        return user

    return _check


DeciderDep = Annotated[AuthenticatedUser, Depends(require_role(Role.OFFICER, Role.ADMIN))]
AnyRoleDep = Annotated[
    AuthenticatedUser, Depends(require_role(Role.OFFICER, Role.ANALYST, Role.ADMIN))
]
AdminDep = Annotated[AuthenticatedUser, Depends(require_role(Role.ADMIN))]
