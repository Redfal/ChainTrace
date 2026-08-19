from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"
    groq_timeout_seconds: float = 60.0
    database_url: str = "sqlite:///./data/forensics.db"
    trace_directory: str = "data/traces"
    log_level: str = "INFO"
    classification_confidence_threshold: float = 0.65
    confidence_degraded_threshold: float = 0.65
    pipeline_version: str = "0.1.0"
    frontend_origin: str = "http://localhost:5173"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

settings = Settings()
