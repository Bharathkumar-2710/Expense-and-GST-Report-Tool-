from pathlib import Path
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    APP_NAME: str = "VyaparPulse — Smart Expense & GST Studio"
    APP_VERSION: str = "1.0.0"
    DATABASE_URL: str = ""
    JWT_SECRET_KEY: str = "vyaparpulse-dev-secret-key-please-override-in-prod-2026"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days for mobile owner convenience
    ENCRYPTION_KEY: str = ""
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://localhost:8000"
    UPLOAD_DIR: Path = BASE_DIR / "uploads"
    BACKUP_DIR: Path = BASE_DIR / "backups"
    DATA_DIR: Path = BASE_DIR / "data"
    ML_ARTIFACT_DIR: Path = BASE_DIR / "ml_artifacts"
    BACKUP_RETENTION_DAYS: int = 14
    AUTO_BACKUP_INTERVAL_HOURS: int = 24

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def resolved_database_url(self) -> str:
        if self.DATABASE_URL and self.DATABASE_URL.strip():
            url = self.DATABASE_URL.strip()
            if url.startswith("postgres://"):
                url = "postgresql+psycopg2://" + url[len("postgres://") :]
            elif url.startswith("postgresql://"):
                url = "postgresql+psycopg2://" + url[len("postgresql://") :]
            return url
        self.DATA_DIR.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{(self.DATA_DIR / 'vyaparpulse.db').as_posix()}"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    for folder in (settings.UPLOAD_DIR, settings.BACKUP_DIR, settings.DATA_DIR, settings.ML_ARTIFACT_DIR):
        folder.mkdir(parents=True, exist_ok=True)
    return settings
