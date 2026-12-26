"""AWS implementations of what Supabase used to provide.

* Database: PostgreSQL behind PostgREST, both private to the server. The routers
  keep using ``.table(...)`` and row-level security works exactly as before.
* Sign-in: Amazon Cognito, including Google.
* Files: one private S3 bucket. Public assets live under ``media/`` and are
  served through CloudFront; import files live under ``private/``.
"""
from __future__ import annotations

import logging
import secrets
import threading
import time
from types import SimpleNamespace
from typing import Any

import boto3
import httpx
from botocore.exceptions import ClientError
from jose import jwt as jose_jwt
from jose.exceptions import ExpiredSignatureError, JWTError
from postgrest import SyncPostgrestClient

from .config import get_settings

log = logging.getLogger("retailmind.aws")

PUBLIC_BUCKETS = {"product-images", "website-media"}
RECOVERY_TTL_SECONDS = 600


class AuthError(Exception):
    """A sign-in failure whose message is safe to show."""


# ---------------------------------------------------------------- database


def _db_token(role: str, user_id: str | None = None) -> str:
    claims: dict[str, Any] = {"role": role, "exp": int(time.time()) + 300}
    if user_id:
        claims["sub"] = user_id
    return jose_jwt.encode(claims, get_settings().postgrest_jwt_secret, algorithm="HS256")


def database(role: str, user_id: str | None = None) -> SyncPostgrestClient:
    """A client whose token lasts five minutes. Make one per request."""
    return SyncPostgrestClient(
        get_settings().postgrest_url,
        headers={"Authorization": f"Bearer {_db_token(role, user_id)}"},
        timeout=60,
    )


_service: tuple[float, SyncPostgrestClient] | None = None


def service_database() -> SyncPostgrestClient:
    """Shared so its connections are reused; renewed well before its token expires."""
    global _service
    current = _service
    if current is None or time.time() - current[0] > 120:
        current = _service = (time.time(), database("service_role"))
    return current[1]


# ---------------------------------------------------------------- files


class Bucket:
    def __init__(self, name: str):
        self.name = name
        self.prefix = f"{'media' if name in PUBLIC_BUCKETS else 'private'}/{name}/"

    def upload(self, path: str, content: bytes, options: dict | None = None) -> None:
        extra = {"ContentType": (options or {}).get("content-type", "application/octet-stream")}
        if self.name in PUBLIC_BUCKETS:
            # Keys are versioned by timestamp, so they can be cached for good.
            extra["CacheControl"] = "public, max-age=31536000, immutable"
        _s3().put_object(Bucket=get_settings().files_bucket, Key=self.prefix + path,
                         Body=content, **extra)

    def download(self, path: str) -> bytes:
        return _s3().get_object(Bucket=get_settings().files_bucket,
                                Key=self.prefix + path)["Body"].read()

    def remove(self, paths: list[str]) -> None:
        for path in paths:
            _s3().delete_object(Bucket=get_settings().files_bucket, Key=self.prefix + path)


class Storage:
    def from_(self, name: str) -> Bucket:
        return Bucket(name)


def public_url(bucket: str, key: str) -> str:
    return f"{get_settings().media_base_url.rstrip('/')}/{bucket}/{key}"


# ---------------------------------------------------------------- Cognito

_clients: dict[str, Any] = {}
_lock = threading.Lock()


def _client(name: str):
    with _lock:
        if name not in _clients:
            _clients[name] = boto3.client(name, region_name=get_settings().aws_region)
        return _clients[name]


def _s3():
    return _client("s3")


def _cognito():
    return _client("cognito-idp")


_MESSAGES = {
    "UsernameExistsException": "User already registered.",
    "UserNotConfirmedException": "Email not confirmed.",
    "ExpiredCodeException": "That code has expired.",
    "CodeMismatchException": "That code isn't valid.",
    "LimitExceededException": "Too many attempts: rate limit reached. Try again later.",
    "TooManyRequestsException": "Too many attempts: rate limit reached. Try again later.",
    "TooManyFailedAttemptsException": "Too many attempts: rate limit reached. Try again later.",
    "InvalidPasswordException": "That password isn't strong enough.",
    "UserNotFoundException": "This account signs in with Google and has no password here.",
}


def _call(operation: str, **kwargs):
    try:
        return getattr(_cognito(), operation)(**kwargs)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code == "NotAuthorizedException":
            raise AuthError("Email or password is incorrect.") from exc
        if code not in _MESSAGES:
            log.exception("Cognito %s failed", operation)
        raise AuthError(_MESSAGES.get(code, "The sign-in service didn't respond as expected.")) from exc


def _email(value: str) -> str:
    return value.strip().lower()


def sign_up(email: str, password: str, full_name: str) -> None:
    _call("sign_up", ClientId=get_settings().cognito_client_id, Username=_email(email),
          Password=password, UserAttributes=[
              {"Name": "email", "Value": _email(email)}, {"Name": "name", "Value": full_name}])


def resend_code(email: str) -> None:
    _call("resend_confirmation_code", ClientId=get_settings().cognito_client_id,
          Username=_email(email))


def confirm_sign_up(email: str, code: str) -> None:
    _call("confirm_sign_up", ClientId=get_settings().cognito_client_id,
          Username=_email(email), ConfirmationCode=code)


def sign_in(email: str, password: str) -> dict[str, Any]:
    result = _call("initiate_auth", ClientId=get_settings().cognito_client_id,
                   AuthFlow="USER_PASSWORD_AUTH",
                   AuthParameters={"USERNAME": _email(email), "PASSWORD": password})
    tokens = result.get("AuthenticationResult")
    if not tokens:
        raise AuthError("Reset your password to continue.")
    return tokens


def send_recovery(email: str) -> None:
    _call("forgot_password", ClientId=get_settings().cognito_client_id, Username=_email(email))


def recovery_ticket(email: str, code: str) -> str:
    """Cognito checks the emailed code and sets the password in one step, but the
    app asks for them on two screens. This carries the code between the two."""
    return jose_jwt.encode(
        {"use": "recovery", "email": _email(email), "code": code,
         "exp": int(time.time()) + RECOVERY_TTL_SECONDS},
        get_settings().postgrest_jwt_secret, algorithm="HS256")


def redeem_recovery(ticket: str, password: str) -> bool:
    """False when the token isn't a recovery ticket, so the caller can treat it as a session."""
    try:
        claims = jose_jwt.decode(ticket, get_settings().postgrest_jwt_secret, algorithms=["HS256"])
    except ExpiredSignatureError as exc:
        raise AuthError("That code has expired. Request a new one.") from exc
    except JWTError:
        return False
    if claims.get("use") != "recovery":
        return False
    _call("confirm_forgot_password", ClientId=get_settings().cognito_client_id,
          Username=claims["email"], ConfirmationCode=claims["code"], Password=password)
    return True


def set_password(email: str, password: str) -> None:
    _call("admin_set_user_password", UserPoolId=get_settings().cognito_user_pool_id,
          Username=_email(email), Password=password, Permanent=True)


def create_user(email: str, full_name: str, password: str | None = None) -> str:
    """A confirmed account. Without a password it gets an unknown random one, and
    the person chooses their own through "Forgot password"."""
    result = _call("admin_create_user", UserPoolId=get_settings().cognito_user_pool_id,
                   Username=_email(email), MessageAction="SUPPRESS", UserAttributes=[
                       {"Name": "email", "Value": _email(email)},
                       {"Name": "email_verified", "Value": "true"},
                       {"Name": "name", "Value": full_name or _email(email)}])
    set_password(email, password or secrets.token_urlsafe(24) + "aA1!")
    attributes = {a["Name"]: a["Value"] for a in result["User"]["Attributes"]}
    return attributes["sub"]


def _usernames(email: str) -> list[str]:
    """Every sign-in for this address: the password account and any Google one."""
    if '"' in email or "\\" in email:
        raise AuthError("That email address isn't valid.")
    result = _call("list_users", UserPoolId=get_settings().cognito_user_pool_id,
                   Filter=f'email = "{_email(email)}"')
    return [u["Username"] for u in result["Users"]]


def delete_user(email: str) -> None:
    for username in _usernames(email):
        _call("admin_delete_user", UserPoolId=get_settings().cognito_user_pool_id,
              Username=username)


_jwks: dict[str, Any] = {"keys": {}, "at": 0.0}


def _signing_key(kid: str) -> dict | None:
    key = _jwks["keys"].get(kid)
    if key is None and time.time() - _jwks["at"] > 30:
        response = httpx.get(f"{get_settings().cognito_issuer}/.well-known/jwks.json", timeout=10)
        response.raise_for_status()
        _jwks["keys"] = {k["kid"]: k for k in response.json()["keys"]}
        _jwks["at"] = time.time()
        key = _jwks["keys"].get(kid)
    return key


def verify_id_token(token: str) -> dict[str, Any]:
    """Claims of a genuine Cognito ID token for this app, or AuthError."""
    settings = get_settings()
    try:
        header = jose_jwt.get_unverified_header(token)
        key = _signing_key(header.get("kid", ""))
        if header.get("alg") != "RS256" or key is None:
            raise AuthError("Invalid or expired token.")
        claims = jose_jwt.decode(
            token, key, algorithms=["RS256"], audience=settings.cognito_client_id,
            issuer=settings.cognito_issuer, options={"verify_at_hash": False})
    except ExpiredSignatureError as exc:
        raise AuthError("Your session expired. Sign in again.") from exc
    except (JWTError, httpx.HTTPError) as exc:
        raise AuthError("Invalid or expired token.") from exc
    if claims.get("token_use") != "id" or not claims.get("sub") or not claims.get("email"):
        raise AuthError("Invalid or expired token.")
    # Accounts are matched to profiles by email, so an unproven address is refused.
    if str(claims.get("email_verified")).lower() != "true":
        raise AuthError("Verify your email before signing in.")
    return claims


def identity(token: str) -> SimpleNamespace:
    """Who a token belongs to. ``id`` is the profile id, which stays the same for
    people moved from Supabase and for anyone using both Google and a password."""
    claims = verify_id_token(token)
    email = _email(claims["email"])
    rows = (service_database().table("profiles").select("id,email")
            .eq("email", email).limit(1).execute()).data
    return SimpleNamespace(id=rows[0]["id"] if rows else claims["sub"], email=email,
                           full_name=claims.get("name"), exp=claims.get("exp"))
