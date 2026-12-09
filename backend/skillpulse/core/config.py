from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    app_name: str = "SkillPulse API"
    app_version: str = "0.1.0"
    environment: Literal["local", "test", "staging", "production"] = "local"
    api_prefix: str = "/api/v1"
    firebase_project_id: str | None = None
    # Service account key (JSON text) used only to create invited users.
    firebase_service_account_json: SecretStr | None = None
    jwt_clock_skew_seconds: int = Field(default=30, ge=0, le=300)
    postgres_db: str = "skillpulse"
    postgres_user: str = "skillpulse"
    postgres_password: SecretStr = SecretStr("skillpulse_local_only")
    postgres_host: str = "localhost"
    postgres_port: int = Field(default=55432, ge=1, le=65535)
    database_connect_timeout_seconds: int = Field(default=3, ge=1, le=30)

    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173"]
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
    def validated_firebase_project_id(self) -> str:
        """Return the Firebase project ID or fail closed."""

        if not self.firebase_project_id or not self.firebase_project_id.strip():
            raise ValueError("Firebase authentication settings are incomplete.")

        return self.firebase_project_id.strip()

    @property
    def firebase_issuer(self) -> str:
        """Return the trusted Firebase ID-token issuer for this project."""

        return f"https://securetoken.google.com/{self.validated_firebase_project_id()}"

    @property
    def database_url(self) -> URL:
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
