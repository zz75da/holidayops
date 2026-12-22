"""API settings, read from environment variables (never from a committed file)."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from holidayops_core.auth.tokens import TokenConfig


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    database_url: str = Field(
        default="postgresql+psycopg://api_owner@localhost:5432/holidayops",
        validation_alias="DATABASE_URL",
    )
    jwt_public_key_path: Path = Field(
        default=Path("secrets/jwt_public.pem"), validation_alias="JWT_PUBLIC_KEY_PATH"
    )
    jwt_issuer: str = Field(default="holidayops-backoffice", validation_alias="JWT_ISSUER")
    jwt_audience: str = Field(default="holidayops-api", validation_alias="JWT_AUDIENCE")
    # GDPR storage limitation (ADR 022): health and diet data are purged this many days after
    # the guest's departure.
    health_retention_days: int = Field(default=30, ge=1, validation_alias="HEALTH_RETENTION_DAYS")

    @property
    def token_config(self) -> TokenConfig:
        return TokenConfig(issuer=self.jwt_issuer, audience=self.jwt_audience)

    def jwt_public_key(self) -> bytes:
        return self.jwt_public_key_path.read_bytes()


@lru_cache
def get_settings() -> Settings:
    return Settings()
