from typing import Literal
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")
    database_url: str = "sqlite:///day100.sqlite"
    checkpoint_path: str = "workflow.sqlite"
    redis_url: str = ""
    dispatch: Literal["inline", "thread", "celery"] = "thread"
    jwt_secret: SecretStr
    secure_cookie: bool = False
    allowed_origins: str = ""
    staff_cookie: str = "day100_staff"
    admin_origins: str = (
        "http://localhost:8100,http://127.0.0.1:8100,http://localhost:5173,http://127.0.0.1:5173"
    )
    app_origins: str = (
        "http://localhost:8102,http://127.0.0.1:8102,http://localhost:5174,http://127.0.0.1:5174"
    )
    requests_per_minute: int = 180
    llm_provider: Literal["mock", "openai"] = "mock"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = "gpt-4o-mini"
    agent_models: dict[str, str] = {}
    llm_timeout: float = Field(default=45, gt=0, le=180)
    llm_max_retries: int = Field(default=2, ge=0, le=4)
    llm_max_tokens: int = Field(default=4096, ge=128, le=16384)
    llm_temperature: float = Field(default=0.2, ge=0, le=2)
    ai_endpoints: dict[str, str] = {}
    ai_credentials: dict[str, SecretStr] = {}
    daily_token_budget: int = Field(default=180000, ge=1000)
    llm_concurrency: int = Field(default=3, ge=1, le=32)
    call_budget: int = 18
    token_budget: int = 60000
    embedding_base_url: str = ""
    embedding_api_key: SecretStr = SecretStr("")
    embedding_model: str = "text-embedding-3-small"
    similarity_threshold: float = 0.65
    completion_threshold: float = Field(default=0.7, ge=0, le=1)
    effort_threshold: float = Field(default=0.65, ge=0, le=1)
    inactive_days: int = Field(default=3, ge=1, le=100)

    @model_validator(mode="after")
    def valid_secrets(self) -> "Settings":
        if len(self.jwt_secret.get_secret_value()) < 32:
            raise ValueError("Set JWT_SECRET to a random secret of at least 32 characters")
        if self.llm_provider == "openai" and not self.llm_api_key.get_secret_value():
            raise ValueError("LLM_API_KEY required")
        if self.dispatch == "celery" and not self.redis_url:
            raise ValueError("REDIS_URL required")
        return self


settings = Settings()
