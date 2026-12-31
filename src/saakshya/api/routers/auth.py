"""Login, who-am-I and logout. Owner: Rishith.

Unknown user, wrong password, disabled account and over-long password all give the SAME E-AUTH-001 response
after the same bcrypt work. Every failure and success is audited with ids only (never the raw username).
A locked name and a locked address give the same E-AUTH-005 answer, so the answer tells nothing about names.
"""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from saakshya.api.auth import AuthDep, CurrentUserDep, TokenClaimsDep, subject_ref_for_username
from saakshya.api.deps import AuditEntry, AuthenticatedUser, ClientIpDep, RequestIdDep, ServicesDep
from saakshya.api.errors import ApiError, error_responses
from saakshya.api.schemas import AuditAction, LoginRequest, TokenResponse, UserView

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
_ERRORS = error_responses(401, 403, 422, 429, 503)


@router.post("/login", response_model=TokenResponse, responses=_ERRORS)
def login(
    body: LoginRequest,
    services: ServicesDep,
    auth: AuthDep,
    request_id: RequestIdDep,
    client_ip: ClientIpDep,
) -> TokenResponse:
    key = auth.limiter.key(body.username, client_ip)
    address = auth.limiter.address_key(client_ip)
    subject = subject_ref_for_username(body.username)

    if auth.limiter.is_locked(key) or auth.limiter.is_locked(address):
        auth.hasher.verify(body.password, None)  # same work as any other attempt
        services.record_audit(
            AuditEntry(
                AuditAction.AUTH_LOGIN_FAILED,
                request_id,
                subject_ref=subject,
                error_code="E-AUTH-005",
            )
        )
        raise ApiError("E-AUTH-005")

    user = services.get_user_by_username(body.username)
    usable = user is not None and not user.disabled
    ok = auth.hasher.verify(body.password, user.password_hash if usable and user else None)
    if not ok or user is None or user.disabled:
        name_locked = auth.limiter.record_failure(key)
        # the address counts every failure, also the one that locks the name
        address_locked = auth.limiter.record_address_failure(address)
        started_lockout = name_locked or address_locked
        actor = user.user_id if user else None
        services.record_audit(
            AuditEntry(
                AuditAction.AUTH_LOGIN_FAILED,
                request_id,
                actor,
                subject_ref=subject,
                error_code="E-AUTH-001",
            )
        )
        if started_lockout:
            services.record_audit(
                AuditEntry(AuditAction.AUTH_LOCKED_OUT, request_id, actor, subject_ref=subject)
            )
        raise ApiError("E-AUTH-001")

    auth.limiter.record_success(key)
    current = AuthenticatedUser(user_id=user.user_id, username=user.username, role=user.role)
    token = auth.tokens.issue(current)
    services.record_audit(AuditEntry(AuditAction.AUTH_LOGIN_SUCCEEDED, request_id, user.user_id))
    return TokenResponse(
        access_token=token,
        token_type="bearer",  # noqa: S106 - the OAuth token type name, not a password
        expires_in=auth.tokens.lifetime_seconds,
        user=UserView(user_id=user.user_id, username=user.username, role=user.role),
    )


@router.get("/me", response_model=UserView, responses=_ERRORS)
def me(user: CurrentUserDep) -> UserView:
    return UserView(user_id=user.user_id, username=user.username, role=user.role)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, responses=_ERRORS)
def logout(
    user: CurrentUserDep,
    claims: TokenClaimsDep,
    auth: AuthDep,
    services: ServicesDep,
    request_id: RequestIdDep,
) -> Response:
    """Revokes this token until it would have expired (in the database on the store, so a restart keeps it) and
    audits the logout."""
    auth.tokens.revoke(claims)
    services.record_audit(AuditEntry(AuditAction.AUTH_LOGOUT, request_id, user.user_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
