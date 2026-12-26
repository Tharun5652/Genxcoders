import logging
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger("retailmind.config")

# Both spellings of loopback, on the ports Vite uses. A browser that loads the
# page from 127.0.0.1 sends a different Origin than one that loads it from
# localhost, and a missing entry here fails preflight — which surfaces in the
# browser as an indistinguishable "failed to fetch".
DEV_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "RetailMind AI"
    environment: str = "development"

    aws_region: str = "ap-south-1"
    cognito_user_pool_id: str
    cognito_client_id: str
    # PostgREST listens on this machine only. The secret signs its short-lived
    # tokens and must never leave the server.
    postgrest_url: str = "http://127.0.0.1:3000"
    postgrest_jwt_secret: str
    files_bucket: str
    # Public address of the bucket's media/ folder, e.g. https://example.com/media
    media_base_url: str

    cors_origins: str = ",".join(DEV_ORIGINS)

    # Cloudflare Turnstile. Secret stays server-side; the site key is public and
    # lives in the frontend env. Leave blank to disable in local development.
    turnstile_secret_key: str = ""

    # Where Cognito sends the browser back after Google sign-in.
    oauth_redirect_url: str = "http://localhost:5173/auth/callback"

    # ------------------------------------------------------------ order email
    #
    # Outbound SMTP for the order-notification workflow (a store manager
    # submits an order -> the manager/admin for that store receives an email
    # with an Excel attachment). All placeholders live in backend/.env.example;
    # leave SMTP_HOST blank to disable email entirely (orders still save).
    email_provider: str = "smtp"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True
    email_from: str = "RetailMind AI <no-reply@retailmind.local>"
    # Comma-separated fallback recipients for order notifications. Used when a
    # store has no notification_email and no admin/inventory-manager profile
    # can be found for it. Never put a real address in .env.example.
    order_notification_emails: str = ""

    @property
    def cognito_issuer(self) -> str:
        return f"https://cognito-idp.{self.aws_region}.amazonaws.com/{self.cognito_user_pool_id}"

    @property
    def email_enabled(self) -> bool:
        return bool(self.smtp_host.strip())

    @property
    def order_notification_list(self) -> list[str]:
        return [e.strip() for e in self.order_notification_emails.split(",") if e.strip()]

    @property
    def is_dev(self) -> bool:
        return self.environment.lower() in ("development", "dev", "local")

    @property
    def captcha_enabled(self) -> bool:
        return bool(self.turnstile_secret_key.strip())

    @property
    def cors_list(self) -> list[str]:
        configured = [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]
        if self.is_dev:
            # Union, so a hand-edited .env can never lock you out locally.
            return sorted(set(configured) | set(DEV_ORIGINS))
        return configured


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]


class ServiceClient:
    """Full-access client. Bypasses RLS — only use behind a verified role check."""

    def table(self, name: str):
        from .aws import service_database
        return service_database().table(name)

    @property
    def storage(self):
        from .aws import Storage
        return Storage()


@lru_cache
def service_client() -> ServiceClient:
    return ServiceClient()


def user_client(user_id: str):
    """Client acting as the signed-in user, so RLS applies normally."""
    from .aws import database
    return database("authenticated", user_id)
