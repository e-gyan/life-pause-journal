"""Authentication, profile, and GDPR/CCPA compliance endpoints."""

from __future__ import annotations

import secrets
from urllib.parse import quote_plus

from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.models import AuditLog, User, utc_now
from app.routers.deps import (
    SESSION_COOKIE_NAME,
    get_current_auth,
    get_current_user,
    get_current_user_allow_unaccepted,
)
from app.schemas import (
    LegalAcceptRequest,
    LoginRequest,
    NeonGoogleExchangeRequest,
    PrivacyConfigUpdateRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    RevokeSessionsRequest,
    SnapshotImportRequest,
    UserProfileResponse,
)
from app.security import (
    create_session_token,
    generate_wrapped_dek,
    get_login_rate_limiter,
    get_user_vault,
    get_vault,
    hash_password,
    verify_password,
)
from app.services.compliance import (
    erase_user_account,
    export_user_data,
    import_user_data,
    record_audit,
    rotate_user_envelope_key,
)
from app.services.defaults import (
    default_privacy_config,
    default_user_studio_config,
    load_default_pillars,
    resolve_privacy_config,
)
from app.services.google_auth import (
    GOOGLE_STATE_COOKIE_NAME,
    GOOGLE_STATE_TTL_SEC,
    build_google_authorize_request,
    exchange_google_code_for_name_only,
    google_oauth_status,
)
from app.services.legal import (
    CURRENT_TERMS_VERSION,
    get_legal_policies_document,
    user_needs_terms_acceptance,
)
from app.services.neon_auth import neon_auth_sign_in, neon_auth_sign_up, verify_neon_jwt

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_session_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return forwarded[:64]
    if request.client and request.client.host:
        return str(request.client.host)[:64]
    return "local"


def _profile_out(user: User, csrf_token: str | None = None) -> UserProfileResponse:
    vault = get_user_vault(user)
    try:
        email = vault.decrypt(user.email_encrypted) or ""
        full_name = vault.decrypt(user.full_name_encrypted) or ""
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to decrypt account profile; verify ENCRYPTION_KEYS includes the key used for this database.",
        ) from exc
    auth_provider = str(getattr(user, "auth_provider", "local") or "local")
    display_email = "Google Account" if auth_provider == "google" else email
    return UserProfileResponse(
        id=user.id,
        email=display_email,
        full_name=full_name,
        timezone=user.timezone,
        business_role=user.business_role,
        studio_config=user.studio_config or default_user_studio_config(),
        pillars_config=user.pillars_config or load_default_pillars(),
        privacy_config=resolve_privacy_config(getattr(user, "privacy_config", None)),
        envelope_encryption=bool(getattr(user, "dek_wrapped", None)),
        encryption_version=int(getattr(user, "encryption_version", 1) or 1),
        token_version=int(getattr(user, "token_version", 1) or 1),
        auth_provider=auth_provider,
        terms_accepted_version=getattr(user, "terms_accepted_version", None),
        terms_accepted_at=getattr(user, "terms_accepted_at", None),
        current_terms_version=CURRENT_TERMS_VERSION,
        needs_terms_acceptance=user_needs_terms_acceptance(user),
        csrf_token=csrf_token,
    )


@router.get("/legal")
async def get_legal_policies() -> dict:
    """Return the versioned Terms of Service, Privacy Policy, and AI and Data Notice."""
    return get_legal_policies_document()


@router.post("/legal/accept", response_model=UserProfileResponse)
async def accept_legal_policies(
    payload: LegalAcceptRequest,
    auth: tuple[User, dict] = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    """Record explicit user consent to the current Terms of Service and Privacy Policy before onboarding."""
    user, token_payload = auth
    if not payload.agreed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must check the agreement box to accept the Terms of Service and Privacy Policy.",
        )
    if payload.terms_version.strip() != CURRENT_TERMS_VERSION:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Policy version mismatch; please review and accept version {CURRENT_TERMS_VERSION}.",
        )

    user.terms_accepted_version = CURRENT_TERMS_VERSION
    user.terms_accepted_at = utc_now()
    await record_audit(
        db,
        user_id=user.id,
        action="accept_legal_terms",
        resource="legal_consent",
        detail=f"Accepted Terms of Service and Privacy Policy version {CURRENT_TERMS_VERSION}.",
    )
    await db.commit()
    return _profile_out(user, csrf_token=str(token_payload.get("csrf", "")))


def _resolve_google_redirect_uri(request: Request) -> str:
    settings = get_settings()
    if settings.google_redirect_uri.strip():
        return settings.google_redirect_uri.strip()
    base = str(request.base_url).rstrip("/")
    return f"{base}/api/auth/google/callback"


@router.get("/google/status")
async def get_google_auth_status() -> dict:
    """Report Google Name-Only OAuth availability and minimal data scope."""
    return google_oauth_status()


@router.get("/google/start")
async def start_google_oauth(request: Request):
    """Redirect caller to Google OAuth 2.0 + PKCE requesting strictly openid profile (full name only)."""
    redirect_uri = _resolve_google_redirect_uri(request)
    try:
        auth_url, state_cookie = build_google_authorize_request(redirect_uri=redirect_uri)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))

    settings = get_settings()
    resp = RedirectResponse(url=auth_url, status_code=status.HTTP_302_FOUND)
    resp.set_cookie(
        key=GOOGLE_STATE_COOKIE_NAME,
        value=state_cookie,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        max_age=GOOGLE_STATE_TTL_SEC,
        path="/api/auth/google",
    )
    return resp


async def _provision_or_login_google_user(
    db: AsyncSession,
    *,
    google_sub: str,
    full_name: str,
    source_label: str,
) -> User:
    """Create or sign in a Google user storing strictly encrypted Full Name and keyed-hash subject ID."""
    vault = get_vault()
    sub_hash = vault.blind_index(f"google:{google_sub}")
    clean_name = " ".join(str(full_name or "").split())[:120] or "Google Member"

    res = await db.execute(select(User).where(User.google_sub_hash == sub_hash))
    user = res.scalar_one_or_none()

    if user is None:
        synthetic_handle = f"google-{sub_hash[:16]}@name-only.local"
        _, wrapped_dek = generate_wrapped_dek()
        user_vault = vault.for_user_dek(wrapped_dek)
        user = User(
            email_hash=vault.blind_index(synthetic_handle),
            email_encrypted=user_vault.encrypt(synthetic_handle) or "",
            full_name_encrypted=user_vault.encrypt(clean_name) or "",
            password_hash=hash_password(secrets.token_urlsafe(32)),
            timezone="UTC",
            business_role="Builder and Strategist",
            studio_config=default_user_studio_config(),
            pillars_config=load_default_pillars(),
            privacy_config=default_privacy_config(),
            token_version=1,
            dek_wrapped=wrapped_dek,
            encryption_version=2,
            auth_provider="google",
            google_sub_hash=sub_hash,
            terms_accepted_version=None,
            terms_accepted_at=None,
        )
        db.add(user)
        await db.flush()
        await record_audit(
            db,
            user_id=user.id,
            action="register_google",
            resource="user",
            detail=f"Account created via {source_label} (full name stored only).",
        )
    else:
        user_vault = get_user_vault(user)
        user.full_name_encrypted = user_vault.encrypt(clean_name) or user.full_name_encrypted
        await record_audit(
            db,
            user_id=user.id,
            action="login_google",
            resource="session",
            detail=f"User signed in via {source_label}.",
        )

    await db.commit()
    return user


@router.get("/google/callback")
async def google_oauth_callback(
    request: Request,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    lpj_google_oauth: str | None = Cookie(default=None),
    db: AsyncSession = Depends(get_db),
):
    """Complete Google OAuth, storing strictly encrypted Full Name and keyed-hash subject ID."""
    if error or not code or not state:
        msg = "Google sign-in was cancelled." if error == "access_denied" else "Google sign-in could not be completed."
        resp = RedirectResponse(url=f"/?auth_error={quote_plus(msg)}", status_code=status.HTTP_302_FOUND)
        resp.delete_cookie(GOOGLE_STATE_COOKIE_NAME, path="/api/auth/google")
        return resp

    try:
        google_sub, full_name = await exchange_google_code_for_name_only(
            code=code,
            state=state,
            signed_state_cookie=lpj_google_oauth or "",
        )
    except ValueError as exc:
        resp = RedirectResponse(url=f"/?auth_error={quote_plus(str(exc))}", status_code=status.HTTP_302_FOUND)
        resp.delete_cookie(GOOGLE_STATE_COOKIE_NAME, path="/api/auth/google")
        return resp

    user = await _provision_or_login_google_user(
        db,
        google_sub=google_sub,
        full_name=full_name,
        source_label="Google OAuth",
    )
    token, _csrf = create_session_token(user.id, token_version=int(getattr(user, "token_version", 1) or 1))
    resp = RedirectResponse(url="/?auth=google", status_code=status.HTTP_302_FOUND)
    _set_session_cookie(resp, token)
    resp.delete_cookie(GOOGLE_STATE_COOKIE_NAME, path="/api/auth/google")
    return resp


@router.post("/google/neon-exchange", response_model=UserProfileResponse)
async def exchange_neon_google_jwt(
    payload: NeonGoogleExchangeRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    """Verify a Neon Managed Auth JWT from Google sign-in and store strictly Full Name and hashed sub."""
    if not get_settings().is_neon_auth_enabled():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Neon Managed Auth is not configured on this server.",
        )

    claims = await verify_neon_jwt(payload.token)
    if not claims or not str(claims.get("sub") or "").strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unable to verify Google sign-in token. Please try again.",
        )

    google_sub = str(claims["sub"]).strip()
    # Strictly extract Full Name only; explicitly ignore email, picture, and all other JWT claims
    resolved_name = str(claims.get("name") or payload.full_name or "").strip() or "Google Member"
    user = await _provision_or_login_google_user(
        db,
        google_sub=google_sub,
        full_name=resolved_name,
        source_label="Neon Auth Google",
    )
    token, csrf_token = create_session_token(user.id, token_version=int(getattr(user, "token_version", 1) or 1))
    _set_session_cookie(response, token)
    return _profile_out(user, csrf_token=csrf_token)


@router.get("/demo-status")
async def demo_status() -> dict:
    """Expose demo credentials only outside production when demo seeding is enabled."""
    settings = get_settings()
    if not settings.is_demo_allowed():
        return {"enabled": False}
    return {
        "enabled": True,
        "email": settings.demo_email,
        "password": settings.demo_password,
        "full_name": settings.demo_full_name,
    }


@router.post("/register", response_model=UserProfileResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    vault = get_vault()
    email_hash = vault.blind_index(payload.email)
    existing = await db.execute(select(User.id).where(User.email_hash == email_hash))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    neon_res = await neon_auth_sign_up(
        email=payload.email,
        password=payload.password,
        name=payload.full_name.strip(),
    )
    neon_user_id = str((neon_res.get("user") or {}).get("id", "")).strip()[:36]
    if neon_user_id:
        existing_id = await db.execute(select(User.id).where(User.id == neon_user_id))
        if existing_id.scalar_one_or_none() is not None:
            neon_user_id = ""

    _, wrapped_dek = generate_wrapped_dek()
    user_vault = vault.for_user_dek(wrapped_dek)

    accepted_ver = (
        CURRENT_TERMS_VERSION
        if payload.terms_accepted and (not payload.terms_version or payload.terms_version.strip() == CURRENT_TERMS_VERSION)
        else None
    )

    user = User(
        **({"id": neon_user_id} if neon_user_id else {}),
        email_hash=email_hash,
        email_encrypted=user_vault.encrypt(payload.email) or "",
        full_name_encrypted=user_vault.encrypt(payload.full_name.strip()) or "",
        password_hash=hash_password(payload.password),
        timezone=payload.timezone.strip() or "UTC",
        business_role=payload.business_role.strip() or "Builder and Strategist",
        studio_config=default_user_studio_config(),
        pillars_config=load_default_pillars(),
        privacy_config=default_privacy_config(),
        token_version=1,
        dek_wrapped=wrapped_dek,
        encryption_version=2,
        auth_provider="local",
        terms_accepted_version=accepted_ver,
        terms_accepted_at=utc_now() if accepted_ver else None,
    )
    db.add(user)
    await db.flush()
    await record_audit(db, user_id=user.id, action="register", resource="user", detail="Account created with per-user envelope DEK.")
    await db.commit()

    token, csrf_token = create_session_token(user.id, token_version=user.token_version)
    _set_session_cookie(response, token)
    if neon_res.get("token"):
        response.headers["X-Neon-Auth-Token"] = str(neon_res["token"])
    return _profile_out(user, csrf_token=csrf_token)


@router.post("/login", response_model=UserProfileResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    vault = get_vault()
    normalized_email = payload.email.strip().lower()
    email_hash = vault.blind_index(normalized_email)
    client_ip = _client_ip(request)
    limiter = get_login_rate_limiter()

    allowed, retry_after = limiter.check(client_ip=client_ip, email_hash=email_hash)
    if not allowed:
        await record_audit(
            db,
            user_id=None,
            action="login_rate_limited",
            resource="session",
            detail=f"Blocked login attempt due to rate limit (retry in {retry_after}s).",
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many sign-in attempts. Wait {retry_after} seconds before trying again.",
            headers={"Retry-After": str(retry_after)},
        )

    res = await db.execute(select(User).where(User.email_hash == email_hash))
    user = res.scalar_one_or_none()

    neon_res = await neon_auth_sign_in(email=normalized_email, password=payload.password)
    if user is None and neon_res.get("ok"):
        neon_user = neon_res.get("user") or {}
        neon_user_id = str(neon_user.get("id", "")).strip()[:36]
        if neon_user_id:
            existing_by_id = await db.execute(select(User).where(User.id == neon_user_id))
            user = existing_by_id.scalar_one_or_none()

        if user is not None:
            user.email_hash = email_hash
            user.password_hash = hash_password(payload.password)
            try:
                u_vault = get_user_vault(user)
                u_vault.decrypt(user.email_encrypted)
            except ValueError:
                _, new_wrapped = generate_wrapped_dek()
                u_vault = vault.for_user_dek(new_wrapped)
                user.dek_wrapped = new_wrapped
                user.encryption_version = max(2, int(getattr(user, "encryption_version", 1) or 1) + 1)
                user.email_encrypted = u_vault.encrypt(normalized_email) or ""
                user.full_name_encrypted = u_vault.encrypt(str(neon_user.get("name") or "Journal Member")) or ""
        else:
            _, wrapped_dek = generate_wrapped_dek()
            user_vault = vault.for_user_dek(wrapped_dek)
            user = User(
                **({"id": neon_user_id} if neon_user_id else {}),
                email_hash=email_hash,
                email_encrypted=user_vault.encrypt(normalized_email) or "",
                full_name_encrypted=user_vault.encrypt(str(neon_user.get("name") or "Journal Member")) or "",
                password_hash=hash_password(payload.password),
                timezone="UTC",
                business_role="Builder and Strategist",
                studio_config=default_user_studio_config(),
                pillars_config=load_default_pillars(),
                privacy_config=default_privacy_config(),
                token_version=1,
                dek_wrapped=wrapped_dek,
                encryption_version=2,
            )
            db.add(user)
        await db.flush()

    if user is None or (not verify_password(payload.password, user.password_hash) and not neon_res.get("ok")):
        limiter.record_failure(client_ip=client_ip, email_hash=email_hash)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    limiter.clear(client_ip=client_ip, email_hash=email_hash)
    await record_audit(db, user_id=user.id, action="login", resource="session", detail="User signed in.")
    await db.commit()

    token, csrf_token = create_session_token(user.id, token_version=int(getattr(user, "token_version", 1) or 1))
    _set_session_cookie(response, token)
    if neon_res.get("token"):
        response.headers["X-Neon-Auth-Token"] = str(neon_res["token"])
    return _profile_out(user, csrf_token=csrf_token)


@router.post("/logout")
async def logout(
    response: Response,
    user: User = Depends(get_current_user_allow_unaccepted),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    await record_audit(db, user_id=user.id, action="logout", resource="session", detail="User signed out.")
    await db.commit()
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"status": "signed_out"}


@router.get("/me", response_model=UserProfileResponse)
async def me(auth: tuple[User, dict] = Depends(get_current_auth)) -> UserProfileResponse:
    user, payload = auth
    return _profile_out(user, csrf_token=str(payload.get("csrf", "")))


@router.patch("/profile", response_model=UserProfileResponse)
async def update_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    auth: tuple[User, dict] = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    _, token_payload = auth
    vault = get_user_vault(user)
    if payload.full_name is not None:
        user.full_name_encrypted = vault.encrypt(payload.full_name.strip()) or user.full_name_encrypted
    if payload.timezone is not None:
        user.timezone = payload.timezone.strip()
    if payload.business_role is not None:
        user.business_role = payload.business_role.strip()
    await record_audit(db, user_id=user.id, action="update", resource="profile", detail="Profile updated.")
    await db.commit()
    return _profile_out(user, csrf_token=str(token_payload.get("csrf", "")))


@router.get("/privacy-status")
async def get_privacy_status(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return Privacy Vault controls, envelope encryption status, and redacted security activity log."""
    settings = get_settings()
    logs = (
        await db.execute(
            select(AuditLog)
            .where(AuditLog.user_id == user.id)
            .order_by(AuditLog.created_at.desc())
            .limit(15)
        )
    ).scalars().all()
    return {
        "privacy_config": resolve_privacy_config(getattr(user, "privacy_config", None)),
        "envelope_encryption": bool(getattr(user, "dek_wrapped", None)),
        "encryption_version": int(getattr(user, "encryption_version", 1) or 1),
        "token_version": int(getattr(user, "token_version", 1) or 1),
        "rate_limit": {
            "max_attempts": settings.login_rate_limit_max_attempts,
            "window_seconds": settings.login_rate_limit_window_sec,
        },
        "audit_logs": [
            {
                "id": item.id,
                "action": item.action,
                "resource": item.resource,
                "detail": item.detail_redacted,
                "created_at": item.created_at.isoformat(),
            }
            for item in logs
        ],
    }


@router.patch("/privacy")
async def update_privacy_settings(
    payload: PrivacyConfigUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Update per-user AI consent toggles and weekly automation preference."""
    merged = resolve_privacy_config(getattr(user, "privacy_config", None))
    if payload.ai_local_only is not None:
        merged["ai_local_only"] = bool(payload.ai_local_only)
    if payload.ai_exclude_private is not None:
        merged["ai_exclude_private"] = bool(payload.ai_exclude_private)
    if payload.weekly_auto_review is not None:
        merged["weekly_auto_review"] = bool(payload.weekly_auto_review)
    if payload.auto_extract_business is not None:
        merged["auto_extract_business"] = bool(payload.auto_extract_business)

    user.privacy_config = merged
    await record_audit(
        db,
        user_id=user.id,
        action="update_privacy",
        resource="privacy_vault",
        detail=(
            f"Updated AI consent: local_only={merged['ai_local_only']}; "
            f"exclude_private={merged['ai_exclude_private']}; "
            f"weekly_auto_review={merged['weekly_auto_review']}."
        ),
    )
    await db.commit()
    return {"privacy_config": merged}


@router.post("/sessions/revoke-all")
async def revoke_all_sessions(
    payload: RevokeSessionsRequest,
    response: Response,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Invalidate all existing sessions across devices by rotating the user's token version."""
    user.token_version = int(getattr(user, "token_version", 1) or 1) + 1
    await record_audit(
        db,
        user_id=user.id,
        action="revoke_all_sessions",
        resource="session",
        detail=f"Revoked all prior sessions (token_version={user.token_version}).",
    )
    await db.commit()

    if payload.keep_current:
        new_token, new_csrf = create_session_token(user.id, token_version=user.token_version)
        _set_session_cookie(response, new_token)
        return {
            "status": "revoked_others",
            "token_version": user.token_version,
            "csrf_token": new_csrf,
        }

    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {
        "status": "revoked_all",
        "token_version": user.token_version,
        "csrf_token": None,
    }


@router.post("/vault/rotate-key")
async def rotate_personal_encryption_key(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Upgrade account to per-user envelope encryption or rotate the user's unique DEK."""
    return await rotate_user_envelope_key(db, user)


@router.get("/export")
async def gdpr_export(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await record_audit(db, user_id=user.id, action="export", resource="pii", detail="GDPR portable data export.")
    await db.commit()
    return await export_user_data(db, user)


@router.post("/import")
async def gdpr_import_snapshot(
    payload: SnapshotImportRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Restore an exported portable JSON snapshot into the authenticated user's encrypted vault."""
    try:
        return await import_user_data(
            db,
            user,
            payload.snapshot,
            restore_preferences=payload.restore_preferences,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.delete("/account")
async def gdpr_erase(
    response: Response,
    user: User = Depends(get_current_user_allow_unaccepted),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    await erase_user_account(db, user)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"status": "erased"}
