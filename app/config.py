from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    TITLE: str = "FastAPI Webhook Service"
    VERSION: str = "1.0.0"
    
    # Environment configs
    DATABASE_URL: str = "sqlite+aiosqlite:////data/app.db"
    LOG_LEVEL: str = "INFO"
    WEBHOOK_SECRET: str
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()
