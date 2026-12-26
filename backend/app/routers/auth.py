"""Authentication, backed by Amazon Cognito.

Codes are generated, emailed and checked by Cognito. This service never logs or
stores one, and never stores a password.
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, EmailStr, Field

from ..core.db import utcnow_iso
from ..core import aws
from ..core.config import get_settings, service_client
from ..core.security import CurrentUser, audit, bearer, current_user, require_super
from ..services.captcha import verify_captcha
from ..services.profiles import ensure_profile, public_user

router = APIRouter(prefix="/auth", tags=["auth"])

PASSWORD_HELP = ("Use at least 8 characters with a mix of upper and lower case, "
                 "a number and a symbol.")


def check_password_strength(password: str) -> None:
    checks = [
        len(password) >= 8,
        any(c.islower() for c in password),
        any(c.isupper() for c in password),
        any(c.isdigit() for c in password),
        any(not c.isalnum() for c in password),
    ]
    if sum(checks) < 4:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, PASSWORD_HELP)


def client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


# ---------------------------------------------------------------- schemas


class SignUpIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=120)
    captcha_token: str | None = None


class EmailIn(BaseModel):
    email: EmailStr
    captcha_token: str | None = None


class VerifyOtpIn(BaseModel):
    email: EmailStr
    token: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    purpose: str = Field(default="signup", pattern="^(signup|email|recovery|magiclink)$")


class SignInIn(BaseModel):
    email: EmailStr
    password: str
    captcha_token: str | None = None


class SessionIn(BaseModel):
    access_token: str
    refresh_token: str | None = None


class ResetPasswordIn(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)


class UpdateProfileIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)


# ---------------------------------------------------------------- public config


@router.get("/config")
def auth_config():
    """Lets the frontend render the right controls without guessing.

    Only public values: the site key is designed to be embedded in a page.
    """
    settings = get_settings()
    return {
        "captcha_enabled": settings.captcha_enabled,
        "google_enabled": True,
        "oauth_redirect_url": settings.oauth_redirect_url,
        "environment": settings.environment,
    }


# ---------------------------------------------------------------- sign up


@router.post("/sign-up", status_code=201)
async def sign_up(payload: SignUpIn, request: Request):
    """Creates the account and triggers Cognito to email a six-digit code."""
    await verify_captcha(payload.captcha_token, client_ip(request))
    check_password_strength(payload.password)
    try:
        aws.sign_up(payload.email, payload.password, payload.full_name)
    except Exception as exc:
        message = str(exc)
        if "already registered" in message.lower() or "already been" in message.lower():
            raise HTTPException(status.HTTP_409_CONFLICT,
                                "An account already exists for this email.") from exc
        raise HTTPException(status.HTTP_400_BAD_REQUEST, message) from exc

    return {"message": f"We sent a six-digit code to {payload.email}.",
            "purpose": "signup"}


@router.post("/resend-otp")
async def resend_otp(payload: EmailIn):
    try:
        aws.resend_code(payload.email)
    except Exception as exc:
        text = str(exc).lower()
        if "rate" in text or "seconds" in text:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                                "Wait a moment before requesting another code.") from exc
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    return {"message": "A new code is on its way."}


# ---------------------------------------------------------------- verify


@router.post("/verify-otp")
def verify_otp(payload: VerifyOtpIn):
    """Confirms a new account, or carries a recovery code to the new-password screen."""
    if payload.purpose == "recovery":
        # Cognito checks this code when the new password is submitted.
        return {"access_token": aws.recovery_ticket(payload.email, payload.token),
                "refresh_token": None}
    try:
        aws.confirm_sign_up(payload.email, payload.token)
    except aws.AuthError as exc:
        expired = "expired" in str(exc).lower()
        raise HTTPException(
            status.HTTP_410_GONE if expired else status.HTTP_400_BAD_REQUEST,
            "That code has expired. Request a new one." if expired else
            "That code isn't valid. Check the digits and try again.") from exc
    # Confirming proves the email but not the password, so sign-in comes next.
    return {"access_token": None, "refresh_token": None}


# ---------------------------------------------------------------- sign in


def _open_session(token: str) -> dict:
    """Resolves the profile behind a verified token and records the sign-in."""
    try:
        person = aws.identity(token)
    except aws.AuthError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from exc
    profile, created = ensure_profile(
        person.id, person.email, person.full_name, email_verified=True)
    if not profile["is_active"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "This account has been deactivated. Contact an administrator.")
    service_client().table("profiles").update(
        {"last_login_at": utcnow_iso()}).eq("id", profile["id"]).execute()
    return {"user": public_user(profile), "profile_created": created}


@router.post("/sign-in")
async def sign_in(payload: SignInIn, request: Request):
    await verify_captcha(payload.captcha_token, client_ip(request))
    try:
        tokens = await run_in_threadpool(aws.sign_in, payload.email, payload.password)
    except aws.AuthError as exc:
        message = str(exc)
        if "not confirmed" in message.lower():
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                "Verify your email before signing in.") from exc
        code = (status.HTTP_429_TOO_MANY_REQUESTS if "rate limit" in message
                else status.HTTP_401_UNAUTHORIZED)
        if "Google" in message:   # don't reveal which addresses have accounts
            message = "Email or password is incorrect."
        raise HTTPException(code, message) from exc

    session = await run_in_threadpool(_open_session, tokens["IdToken"])
    return {"access_token": tokens["IdToken"], "refresh_token": None,
            "expires_at": int(time.time()) + tokens["ExpiresIn"], **session}


@router.post("/session")
def exchange_session(payload: SessionIn):
    """Completes Google sign-in through the same path as password sign-in."""
    return _open_session(payload.access_token)


# ---------------------------------------------------------------- recovery


@router.post("/forgot-password")
async def forgot_password(payload: EmailIn, request: Request):
    """Sends a recovery code. Verified with purpose='recovery', not 'magiclink'.

    Returns an identical response whether or not the account exists, so this
    endpoint can't be used to discover which emails are registered.
    """
    await verify_captcha(payload.captcha_token, client_ip(request))
    try:
        aws.send_recovery(payload.email)
    except Exception:
        pass
    return {"message": f"If an account exists for {payload.email}, a reset code is on its way.",
            "purpose": "recovery"}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordIn,
                   creds: HTTPAuthorizationCredentials | None = Depends(bearer)):
    """Sets a new password using the ticket from verify-otp (purpose='recovery')."""
    check_password_strength(payload.new_password)
    try:
        if creds is None or not aws.redeem_recovery(creds.credentials, payload.new_password):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED,
                                "Request a reset code to change your password.")
    except aws.AuthError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    return {"message": "Password updated. Sign in with your new password."}


# ---------------------------------------------------------------- profile


@router.get("/me")
def me(user: CurrentUser = Depends(current_user)):
    from ..services.profiles import load_profile
    profile = load_profile(user.id)
    if not profile:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile not found.")
    return public_user(profile)


@router.patch("/me")
def update_me(payload: UpdateProfileIn, user: CurrentUser = Depends(current_user)):
    service_client().table("profiles").update(
        {"full_name": payload.full_name}).eq("id", user.id).execute()
    audit(user, "profile.update", "profile", user.id)
    return {"message": "Profile updated."}


@router.post("/change-password")
def change_password(payload: ResetPasswordIn, user: CurrentUser = Depends(current_user)):
    check_password_strength(payload.new_password)
    try:
        aws.set_password(user.email, payload.new_password)
    except Exception as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    audit(user, "password.change", "profile", user.id)
    return {"message": "Password changed."}


# ---------------------------------------------------------------- admin


class CreateUserIn(BaseModel):
    email: EmailStr
    full_name: str
    role_id: int = Field(ge=1, le=4)
    store_ids: list[str] = []
    password: str = Field(min_length=8, max_length=128)
    is_active: bool = True


@router.post("/admin/users", status_code=201)
def create_user(payload: CreateUserIn, admin: CurrentUser = Depends(require_super)):
    """Create a user directly — no invitation email, no acceptance flow.

    The password is handed to Cognito, which
    hashes it server-side; this service never sees or stores a plain-text
    password. The account is confirmed immediately so the user can sign in
    with email + password right away.
    """
    check_password_strength(payload.password)
    svc = service_client()
    try:
        user_id = aws.create_user(payload.email, payload.full_name, payload.password)
    except Exception as exc:
        message = str(exc)
        if "already" in message.lower() and ("registered" in message.lower()
                                             or "exists" in message.lower()):
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"An account already exists for {payload.email}.") from exc
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    ensure_profile(user_id, payload.email.lower(), payload.full_name, email_verified=True)
    svc.table("profiles").update({
        "full_name": payload.full_name,
        "role_id": payload.role_id,
        "is_active": payload.is_active,
        "email_verified": True,
    }).eq("id", user_id).execute()

    if payload.store_ids:
        svc.table("user_store_assignments").upsert(
            [{"user_id": user_id, "store_id": s} for s in payload.store_ids]).execute()

    audit(admin, "user.create", "profile", user_id,
          {"email": payload.email, "role_id": payload.role_id})
    return {"id": user_id, "message": f"User {payload.full_name} created. They can sign in now."}
