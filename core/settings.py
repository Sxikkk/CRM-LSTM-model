from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    DATABASE_URL: str
    DEBUG: bool = False
    CRM_BASE_URL: str = "http://localhost:5206"
    CRM_TIMEOUT_SECONDS: float = 15.0
    MODEL_STORAGE_DIR: str = "artifacts/kpi_models"

settings = Settings()
